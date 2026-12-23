"""Pipeline templates for the web's template gallery (agentline.templates).

GET  /templates                    [{name, description, needs, starter, ready, missing, group,
                                   title, give, get, example}], everyday ones first, the starter
                                   at the top; `group`: everyday | software; `give` / `get`: what
                                   you put in and what comes out; `example`: the start form has a
                                   sample to try it with; `ready`: this computer can run it now
                                   (preflight), `missing`: the `needs` labels not set up yet,
                                   plus "your own values" while it holds example values
POST /templates/{template}/create  {name} -> {name, path}: the new pipeline's editor name
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import history
from agentline.errors import ValidationError
from agentline.templates import (
    GROUPS,
    PIPELINE_FILE,
    STARTER_TEMPLATE,
    copy_template,
    get_template,
    list_templates,
)

# What a template needs besides a model, read from its pipeline text (display only).
_NEEDS = (
    ("Claude Code", re.compile(r"^\s*(harness|agent):\s*claude-code\b", re.M)),
    ("GitHub", re.compile(r"\buses:\s*github\.|cmd:\s*'gh\s")),
    ("Jira", re.compile(r"\buses:\s*jira\.|source:\s*jira\b")),
)


class CreateBody(BaseModel):
    name: str


def needs_of(text: str) -> list[str]:
    return [label for label, rx in _NEEDS if rx.search(text)]


def readiness(model: dict[str, Any] | None, needs: list[str]) -> tuple[bool | None, list[str]]:
    """(ready, missing) for a template on this computer, from the same preflight a run start
    uses. `missing` is the `needs` labels that the setup issues name (e.g. "Jira"), plus
    "an AI provider" when no model is ready. (None, needs) when it can't be checked."""
    setup = (model or {}).get("setup")
    if not setup:
        return None, list(needs)
    issues = setup.get("issues") or []
    if not issues:
        return True, []
    words = " ".join(f"{i.get('message', '')} {i.get('fix', '')}" for i in issues)
    missing = [n for n in needs if n.lower() in words.lower()]
    if any(i.get("kind") in ("model", "key") for i in issues) and not missing:
        missing.append("an AI provider")
    if any(i.get("kind") == "value" for i in issues):
        missing.append("your own values")  # example values left from the template (phase 72)
    return False, missing


def has_example(model: dict[str, Any] | None) -> bool:
    fields = ((model or {}).get("start") or {}).get("fields") or {}
    return any(isinstance(f, dict) and f.get("example") is not None for f in fields.values())


def create_templates_router(files: Any) -> APIRouter:
    router = APIRouter()

    @router.get("/templates")
    def templates() -> list[dict[str, Any]]:
        out = []
        for t in list_templates():
            path = t.root / PIPELINE_FILE
            text = path.read_text(encoding="utf-8")
            needs = needs_of(text)
            try:
                model = files.model(text, path)
            except Exception:  # the card still shows, without a live check
                model = None
            ready, missing = readiness(model, needs)
            card = t.gallery()
            out.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "needs": needs,
                    "starter": t.name == STARTER_TEMPLATE,
                    "ready": ready,
                    "missing": missing,
                    "group": card.get("group") if card.get("group") in GROUPS else "software",
                    "title": card.get("title"),
                    "give": card.get("give") or "",
                    "get": card.get("get") or "",
                    "example": has_example(model),
                    "order": card.get("order", 1000),
                }
            )
        out.sort(key=lambda t: (not t["starter"], GROUPS.index(t["group"]), t.pop("order")))
        return out

    @router.post("/templates/{template}/create")
    def create(template: str, body: CreateBody) -> dict[str, Any]:
        try:
            get_template(template)
        except ValidationError as e:
            raise HTTPException(404, str(e)) from None
        name = body.name.strip()
        with files.lock:
            if (files.root / name).exists() or (files.root / f"{name}.yaml").exists():
                raise HTTPException(409, f"a pipeline named {name!r} already exists")
            try:
                written = copy_template(template, files.root, name=name)
            except ValidationError as e:
                raise HTTPException(422, str(e)) from None
            history.record(files.root, f"new {name} from template {template}")
        path = written[0]
        return {"name": files.name_of(path), "path": path.relative_to(files.root).as_posix()}

    return router
