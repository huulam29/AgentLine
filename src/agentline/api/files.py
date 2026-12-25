"""Files in and out of the run pages (phase 83). Nothing is stored or logged; the file's name
comes in a header, not the address, so it stays out of access logs.

POST /files/text   the file's bytes, `X-File-Name` (percent-encoded) -> {name, text, words, notes};
                   422 with a plain sentence when it can't be read (agentline.textfiles)
POST /files/docx   {blocks} (agentline.docxwrite) -> a Word file
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from agentline import docxwrite, textfiles

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_BLOCKS = 20_000


class DocxBody(BaseModel):
    blocks: list[dict[str, Any]] = Field(max_length=MAX_BLOCKS)


async def _body(request: Request, limit: int) -> bytes:
    """The body, read only up to one byte past the limit (a huge upload never fills memory)."""
    chunks, size = [], 0
    async for chunk in request.stream():
        chunks.append(chunk)
        size += len(chunk)
        if size > limit:
            break
    return b"".join(chunks)


def create_files_router() -> APIRouter:
    router = APIRouter()
    # one at a time: a crafted file can cost a second or two of work
    reading = asyncio.Semaphore(1)

    @router.post("/files/text")
    async def text(request: Request) -> dict[str, Any]:
        name = unquote(request.headers.get("x-file-name", ""))[:255]
        name = name.replace("\\", "/").rsplit("/", 1)[-1].strip() or "file"
        data = await _body(request, textfiles.MAX_BYTES)
        try:
            async with reading:
                r = await asyncio.to_thread(textfiles.read_file, name, data)
        except textfiles.FileProblem as e:
            raise HTTPException(422, str(e)) from None
        return {"name": name, "text": r.text, "words": r.words, "notes": r.notes}

    @router.post("/files/docx")
    def docx(body: DocxBody) -> Response:
        return Response(docxwrite.write_docx(body.blocks), media_type=DOCX)

    return router
