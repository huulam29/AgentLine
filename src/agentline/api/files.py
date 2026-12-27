"""Files in and out of the run pages (phase 83). Nothing is stored or logged; the file's name
comes in a header, not the address, so it stays out of access logs.

POST /files/text   the file's bytes, `X-File-Name` (percent-encoded) -> {name, text, words, notes};
                   422 with a plain sentence when it can't be read (agentline.textfiles)
POST /files/picture  a PNG, JPEG, GIF or WebP picture -> the same plus `by`, the model that read it:
                   a real model call (agentline.vision), counted as an interactive job
POST /files/docx   {blocks} (agentline.docxwrite) -> a Word file
POST /files/docx-zip  {documents: [{name, blocks}]} -> a zip with a Word file for each
POST /files/xlsx   {sheets: [{title, rows}]} (agentline.xlsxwrite) -> an Excel file
"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from agentline import docxwrite, tables, textfiles, vision, xlsxwrite
from agentline.errors import AgentlineError, ValidationError
from agentline.runners.common import RunnerError

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_BLOCKS = 20_000
MAX_PICTURE = 5 * 1024 * 1024  # what the providers take; the page makes them smaller first


class DocxBody(BaseModel):
    blocks: list[dict[str, Any]] = Field(max_length=MAX_BLOCKS)


class Document(DocxBody):
    name: str = Field("", max_length=500)


class ZipBody(BaseModel):
    documents: list[Document] = Field(min_length=1, max_length=tables.MAX_ROWS)


class Sheet(BaseModel):
    title: str = ""
    rows: list[list[str | int | float | bool | None]] = Field(max_length=100_000)


class XlsxBody(BaseModel):
    sheets: list[Sheet] = Field(min_length=1, max_length=100)


async def _body(request: Request, limit: int) -> bytes:
    """The body, read only up to one byte past the limit (a huge upload never fills memory)."""
    chunks, size = [], 0
    async for chunk in request.stream():
        chunks.append(chunk)
        size += len(chunk)
        if size > limit:
            break
    return b"".join(chunks)


def _name(request: Request) -> str:
    name = unquote(request.headers.get("x-file-name", ""))[:255]
    return name.replace("\\", "/").rsplit("/", 1)[-1].strip() or "file"


def create_files_router(app: Any, files: Any, runner: Any = None) -> APIRouter:
    router = APIRouter()
    # one at a time: a crafted file can cost a second or two of work
    reading = asyncio.Semaphore(1)

    @router.post("/files/text")
    async def text(request: Request) -> dict[str, Any]:
        name = _name(request)
        data = await _body(request, textfiles.MAX_BYTES)
        try:
            async with reading:
                r = await asyncio.to_thread(textfiles.read_file, name, data)
        except textfiles.FileProblem as e:
            raise HTTPException(422, str(e)) from None
        return {"name": name, "text": r.text, "words": r.words, "notes": r.notes}

    @router.post("/files/picture")
    async def picture(request: Request) -> dict[str, Any]:
        from agentline.api.triage import interactive
        from agentline.words import plain_error

        name = _name(request)
        data = await _body(request, MAX_PICTURE)
        kind = textfiles.picture_type(data)
        if kind is None:
            raise HTTPException(422, "This isn't a PNG, JPEG, GIF or WebP picture.")
        if len(data) > MAX_PICTURE:
            raise HTTPException(422, "This picture is too big: the limit is 5 MB.")

        async def go(ctx: Any = None) -> dict[str, Any]:
            got = await vision.read_picture(files, data, kind)
            if ctx is not None:
                ctx.cost = float(got["cost_usd"] or 0.0)
            return got

        try:
            got = await (go() if runner is None else interactive(runner, "picture", "picture", go))
        except ValidationError as e:  # nothing set up that can read it
            raise HTTPException(422, str(e)) from None
        except (AgentlineError, RunnerError) as e:
            raise HTTPException(502, plain_error(app.redactor.redact(str(e)))) from None
        text = got["text"][: textfiles.MAX_CHARS]
        if not text:
            raise HTTPException(422, "No text was found in this picture.")
        notes = ["Some of it couldn't be read."] if "[unreadable]" in text.lower() else []
        words = textfiles.word_count(text)
        return {"name": name, "text": text, "words": words, "notes": notes, "by": got["by"]}

    @router.post("/files/xlsx")
    def xlsx(body: XlsxBody) -> Response:
        data = xlsxwrite.write_xlsx([(s.title, s.rows) for s in body.sheets])
        return Response(data, media_type=xlsxwrite.MEDIA_TYPE)

    @router.post("/files/docx")
    def docx(body: DocxBody) -> Response:
        return Response(docxwrite.write_docx(body.blocks), media_type=DOCX)

    @router.post("/files/docx-zip")
    def docx_zip(body: ZipBody) -> Response:
        data = docxwrite.write_zip([(d.name, d.blocks) for d in body.documents])
        return Response(data, media_type="application/zip")

    return router
