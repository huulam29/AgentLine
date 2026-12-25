"""`GET /about-you` `{text, max}`, `PUT /about-you` `{text}`, `POST /about-you/add` `{line}`:
what every AI step should know about the person (agentline.aboutyou)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import aboutyou
from agentline.errors import ValidationError


class TextBody(BaseModel):
    text: str


class LineBody(BaseModel):
    line: str


def create_about_router() -> APIRouter:
    router = APIRouter()

    def view() -> dict[str, Any]:
        return {"text": aboutyou.read(), "max": aboutyou.MAX_CHARS}

    @router.get("/about-you")
    def get() -> dict[str, Any]:
        return view()

    @router.put("/about-you")
    def put(body: TextBody) -> dict[str, Any]:
        try:
            aboutyou.write(body.text)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None
        return view()

    @router.post("/about-you/add")
    def add(body: LineBody) -> dict[str, Any]:
        try:
            aboutyou.add(body.line)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None
        return view()

    return router
