"""Make a pipeline without a template (spec 023, agentline.scratch).

POST /pipelines                    {title, task, fields, approve, then} -> {name, pipeline, title}
                                   `fields` is the file's `start.fields`; `then` is null,
                                   {uses: file.save} or {uses: email.send, to}
POST /pipelines/{name}/duplicate   {title?} -> {name, pipeline, title, automatic}

`name` is the new pipeline's editor name. 422 says in plain words what to change; nothing is
written then. Both write an audit row.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agentline import scratch
from agentline.api.identity import actor_of
from agentline.errors import ValidationError


class ScratchBody(BaseModel):
    title: str
    task: str
    fields: dict[str, dict[str, Any]] = Field(default_factory=dict)
    approve: bool = True
    then: dict[str, Any] | None = None


class DuplicateBody(BaseModel):
    title: str | None = None


def create_makepipeline_router(app: Any, files: Any) -> APIRouter:
    router = APIRouter()

    @router.post("/pipelines")
    def create(body: ScratchBody, request: Request) -> dict[str, Any]:
        try:
            made = scratch.create(files, **body.model_dump())
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None
        app.audit("pipeline.create", {"pipeline": made["pipeline"]}, actor=actor_of(request))
        return made

    @router.post("/pipelines/{name:path}/duplicate")
    def duplicate(name: str, body: DuplicateBody, request: Request) -> dict[str, Any]:
        path = files.resolve(name)
        if not path.is_file():
            raise HTTPException(404, f"no pipeline {name!r}")
        try:
            made = scratch.duplicate(files, path, body.title)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None
        app.audit(
            "pipeline.duplicate",
            {"pipeline": made["pipeline"], "copy_of": files.name_of(path)},
            actor=actor_of(request),
        )
        return made

    return router
