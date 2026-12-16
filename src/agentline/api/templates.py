"""Pipeline templates for the web's template gallery (agentline.templates).

GET  /templates                    [{name, description, needs, starter}], the starter first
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


def create_templates_router(files: Any) -> APIRouter:
    router = APIRouter()

    @router.get("/templates")
    def templates() -> list[dict[str, Any]]:
        out = []
        for t in list_templates():
            text = (t.root / PIPELINE_FILE).read_text(encoding="utf-8")
            out.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "needs": needs_of(text),
                    "starter": t.name == STARTER_TEMPLATE,
                }
            )
        out.sort(key=lambda t: not t["starter"])  # stable: the rest keep their order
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
