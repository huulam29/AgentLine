"""Writing and trying one step from the editor (spec 018; agentline.steptext, agentline.trystep).

GET  /step-text?pipeline=&path=   `{path, text}`: a step's instructions file; `text` null when
                                  there is no such file yet. Saved with the model
                                  (`PUT /pipelines/{name}/model` `files`, `base_files`).
POST /try-step/inputs {pipeline, source, files?, node, run?}   what the step reads, filled in
                                  from a run (trystep.describe)
POST /try-step {pipeline, source, files?, node, inputs}        run it once (trystep.try_step)

`source` and `files` are the editor's text, saved or not. A try is a real model call: it runs as
an interactive job, listed with the background AI and outside its daily budget.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agentline import steptext, trystep
from agentline.errors import ValidationError


class StepBody(BaseModel):
    pipeline: str
    source: str
    node: str
    files: dict[str, str] = Field(default_factory=dict)


class InputsBody(StepBody):
    run: str | None = None


class TryBody(StepBody):
    inputs: dict[str, Any] = Field(default_factory=dict)


def create_steps_router(app: Any, files: Any, runner: Any = None) -> APIRouter:
    router = APIRouter()

    @router.get("/step-text")
    def step_text(pipeline: str, path: str) -> dict[str, Any]:
        try:
            return {"path": path, "text": steptext.read(files.resolve(pipeline), path)}
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None

    @router.post("/try-step/inputs")
    def inputs(body: InputsBody) -> dict[str, Any]:
        try:
            return trystep.describe(
                app, files, body.pipeline, body.source, body.files, body.node, body.run
            )
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None

    @router.post("/try-step")
    async def try_step(body: TryBody) -> dict[str, Any]:
        from agentline.api.triage import interactive

        async def go(ctx: Any = None) -> dict[str, Any]:
            got = await trystep.try_step(
                app, files, body.pipeline, body.source, body.files, body.node, body.inputs
            )
            if ctx is not None:
                ctx.cost = float(got["cost_usd"] or 0.0)
            return got

        try:
            if runner is None:
                return await go()
            return await interactive(runner, "trystep", f"{body.pipeline}#{body.node}", go)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None

    return router
