"""POST /connections/{jira|github|email}/test  {values?: {NAME: value}}: does this connection work?
(agentline.connections; typed values are used for the test only, never saved)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import connections


class TestBody(BaseModel):
    values: dict[str, str] = {}


def create_connections_router() -> APIRouter:
    router = APIRouter()

    @router.post("/connections/{kind}/test")
    async def test(kind: str, body: TestBody | None = None) -> dict[str, Any]:
        if kind not in connections.KINDS:
            raise HTTPException(404, f"no connection test for {kind!r}")
        values = body.values if body else {}
        return await asyncio.to_thread(connections.test, kind, values)

    return router
