"""Dry run API (agentline.dryrun).

POST /dryrun  {name, source?, payload?, routes?: {router: [labels]}, events?: {node: payload}}
              -> {status, nodes, routes, calls, journal}
              422 {detail: {message, issues: [sentence], problems: [{line, where, message,
              hint}]}} when it doesn't validate: plain sentences with line numbers, no file paths.
Harnesses, models and keys aren't needed (every agent is a stub; see agentline.dryrun).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agentline.dryrun import dry_run
from agentline.errors import ValidationError
from agentline.pipeline.spec import Issue, SpecError, parse_spec


def where(path: str) -> str:
    """`nodes.plan.prompt` -> `node plan (prompt)`, `edges[2]` -> `edge 3`."""
    import re

    if m := re.fullmatch(r"nodes\.([^.]+)(?:\.(.+))?", path):
        return f"node {m.group(1)}" + (f" ({m.group(2)})" if m.group(2) else "")
    if m := re.fullmatch(r"edges\[(\d+)\](?:\.(.+))?", path):
        return f"edge {int(m.group(1)) + 1}" + (f" ({m.group(2)})" if m.group(2) else "")
    return path


def sentence(issue: Issue) -> str:
    text = issue.message.strip()
    text = text[:1].upper() + text[1:]
    if not text.endswith((".", "?", "!", ")")):
        text += "."
    line = f"Line {issue.line}" if issue.line else ""
    head = ", ".join(x for x in (line, where(issue.path)) if x)
    out = f"{head}: {text}" if head else text
    if issue.hint:
        out += f" {issue.hint[:1].upper()}{issue.hint[1:]}"
        out += "" if out.endswith((".", "?", "!", ")")) else "."
    return out


def problem(issue: Issue) -> dict[str, Any]:
    return {
        "line": issue.line,
        "where": where(issue.path),
        "message": issue.message,
        "hint": issue.hint,
        "text": sentence(issue),
    }


class DryRunBody(BaseModel):
    name: str
    source: str | None = None  # unsaved editor text; default: the file
    payload: Any = None
    routes: dict[str, list[str]] = Field(default_factory=dict)
    events: dict[str, Any] = Field(default_factory=dict)


def create_dryrun_router(files: Any) -> APIRouter:
    router = APIRouter()

    @router.post("/dryrun")
    async def post_dryrun(body: DryRunBody) -> dict[str, Any]:
        path = files.resolve(body.name)
        text = (
            body.source
            if body.source is not None
            else (path.read_text(encoding="utf-8") if path.exists() else None)
        )
        if text is None:
            raise HTTPException(404, f"no pipeline {body.name!r}")
        try:
            spec = parse_spec(text, path=path, base_dir=path.parent)
            return await dry_run(
                spec, files.registry, files.config,
                payload=body.payload, routes=body.routes, events=body.events,
            )  # fmt: skip
        except SpecError as e:
            n = len(e.issues)
            raise HTTPException(
                422,
                {
                    "message": f"The pipeline can't be dry-run: {n} problem{'s' * (n != 1)}"
                    " to fix first.",
                    "issues": [sentence(i) for i in e.issues],
                    "problems": [problem(i) for i in e.issues],
                },
            ) from None
        except ValidationError as e:
            msg = str(e)
            raise HTTPException(
                422, {"message": f"The pipeline can't be dry-run: {msg}", "issues": [msg]}
            ) from None

    return router
