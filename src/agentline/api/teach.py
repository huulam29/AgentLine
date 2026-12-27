"""`POST /runs/{id}/teach` `{node}` -> `{rule, cost_usd}`: the rule behind a person's edit of
what that step wrote (one AI call; `rule` null for a one-off correction).
`POST /teach` `{pipeline, node, rule}` -> `{added, rule}`: add a rule to the step's
instructions (agentline.teach)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import teach
from agentline.errors import ValidationError


class StepBody(BaseModel):
    node: str


class RuleBody(BaseModel):
    pipeline: str
    node: str
    rule: str


def create_teach_router(app: Any, files: Any) -> APIRouter:
    router = APIRouter()

    @router.post("/runs/{run_id}/teach")
    async def suggest(run_id: str, body: StepBody) -> dict[str, Any]:
        from agentline.assistant import AssistantError

        try:
            return await teach.suggest(app, files, run_id, body.node)
        except AssistantError as e:
            raise HTTPException(e.status, str(e)) from None
        except ValidationError as e:
            raise HTTPException(404 if str(e).startswith("no run") else 409, str(e)) from None

    @router.post("/teach")
    def add(body: RuleBody) -> dict[str, Any]:
        try:
            return teach.add(files, body.pipeline, body.node, body.rule)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None

    return router
