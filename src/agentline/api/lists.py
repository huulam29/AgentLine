"""Lists API (spec 021): run a pipeline once per row.

POST /lists/read               a file's bytes with `X-File-Name` (percent-encoded), or pasted text
                               without it (`?how=table|lines|blocks`) -> {rows, header, how, notes};
                               nothing is stored
POST /lists/check              {pipeline, rows, header, mapping?, shared?} -> what would run
                               (agentline.lists.preview); nothing is stored
POST /lists                    the same + {title?, at_once?, leave_out?, request_key?}
                               -> {id, created}; 409 with `setup` when the pipeline needs setup
GET  /lists                    newest first, with counts
GET  /lists/{id}               one list with its rows and what waits for a person
POST /lists/{id}/pause | resume | stop | retry
GET  /lists/{id}/again         its rows, columns and answers, to fill in Run a list with
GET  /lists/{id}/results       the finished rows' results one by one, for a document of each
GET  /lists/{id}/together      the finished rows' results as one text, for another pipeline
GET  /lists/{id}/xlsx          rows, status and results as an Excel file (`/csv`: for scripts)
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Annotated, Any
from urllib.parse import quote, unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

from agentline import lists, tables, textfiles, xlsxwrite
from agentline.api.files import _body
from agentline.api.identity import actor_of
from agentline.app import App
from agentline.errors import ValidationError
from agentline.preflight import SetupNeeded

Cell = Annotated[str, StringConstraints(max_length=tables.MAX_CELL)]
Row = Annotated[list[Cell], Field(max_length=tables.MAX_COLS)]


class CheckBody(BaseModel):
    pipeline: str
    rows: list[Row] = Field(max_length=tables.READ_ROWS)
    header: bool = False
    mapping: dict[str, int] | None = None
    shared: dict[str, Any] = {}

    def wanted(self) -> lists.Wanted:
        return lists.Wanted(self.pipeline, self.rows, self.header, self.mapping, self.shared)


class StartBody(CheckBody):
    title: str = Field("", max_length=500)
    at_once: int = Field(lists.AT_ONCE, ge=1, le=lists.MAX_AT_ONCE)
    leave_out: bool = False
    request_key: str | None = Field(None, max_length=100)


def _try(fn: Callable[..., Any], *args: Any, **kw: Any) -> Any:
    try:
        return fn(*args, **kw)
    except SetupNeeded as e:
        raise HTTPException(409, e.body()) from None
    except ValidationError as e:
        raise HTTPException(404 if str(e).startswith("no list") else 422, str(e)) from None


def create_lists_router(app: App) -> APIRouter:
    router = APIRouter()
    reading = asyncio.Semaphore(1)  # like /files/text: a crafted file can cost some work

    @router.post("/lists/read")
    async def read(request: Request, how: str | None = None) -> dict[str, Any]:
        name = unquote(request.headers.get("x-file-name", ""))[:255]
        data = await _body(request, textfiles.MAX_BYTES)

        def parse() -> tables.Table:
            if name:
                return tables.read_rows(name, data)
            return tables.rows_of_text(data.decode("utf-8", "replace"), how or None)

        try:
            async with reading:
                t = await asyncio.to_thread(parse)
        except textfiles.FileProblem as e:
            raise HTTPException(422, str(e)) from None
        return {"rows": t.rows, "header": t.header, "how": t.how, "notes": t.notes}

    @router.post("/lists/check")
    def check(body: CheckBody) -> dict[str, Any]:
        return _try(lists.preview, app, body.wanted())  # type: ignore[no-any-return]

    @router.post("/lists")
    def start(body: StartBody, request: Request) -> dict[str, Any]:
        list_id, created = _try(
            lists.start,
            app,
            body.wanted(),
            actor=actor_of(request),
            title=body.title,
            at_once=body.at_once,
            leave_out=body.leave_out,
            request_key=body.request_key,
        )
        return {"id": list_id, "created": created}

    @router.get("/lists")
    def overview(limit: int = 50) -> dict[str, Any]:
        return {"lists": lists.overview(app, max(1, min(limit, 200)))}

    @router.get("/lists/{list_id}")
    def view(list_id: str) -> dict[str, Any]:
        return _try(lists.view, app, list_id)  # type: ignore[no-any-return]

    @router.get("/lists/{list_id}/again")
    def again(list_id: str) -> dict[str, Any]:
        return _try(lists.again, app, list_id)  # type: ignore[no-any-return]

    @router.get("/lists/{list_id}/results")
    def results(list_id: str) -> dict[str, Any]:
        return _try(lists.finished, app, list_id)  # type: ignore[no-any-return]

    @router.get("/lists/{list_id}/together")
    def together(list_id: str) -> dict[str, Any]:
        return _try(lists.together, app, list_id)  # type: ignore[no-any-return]

    @router.get("/lists/{list_id}/csv")
    def csv(list_id: str) -> Response:
        title, rows = _try(lists.spreadsheet, app, list_id)
        return _file(title, "csv", tables.csv_text(rows), "text/csv; charset=utf-8")

    @router.get("/lists/{list_id}/xlsx")
    def xlsx(list_id: str) -> Response:
        title, rows = _try(lists.spreadsheet, app, list_id)
        return _file(title, "xlsx", xlsxwrite.write_xlsx([(title, rows)]), xlsxwrite.MEDIA_TYPE)

    def _file(title: str, kind: str, data: str | bytes, media: str) -> Response:
        name = quote(re.sub(r"[^\w -]+", " ", title).strip()[:80] or "list")
        to = {"Content-Disposition": f"attachment; filename*=UTF-8''{name}.{kind}"}
        return Response(data, media_type=media, headers=to)

    @router.post("/lists/{list_id}/{action}")
    def act(list_id: str, action: str, request: Request) -> dict[str, Any]:
        doing: dict[str, Callable[..., Any]] = {
            "pause": lists.pause,
            "resume": lists.resume,
            "stop": lists.stop,
            "retry": lists.retry_failed,
        }
        if action not in doing:
            raise HTTPException(404, f"no action {action!r}")
        _try(doing[action], app, list_id, actor=actor_of(request))
        return _try(lists.view, app, list_id)  # type: ignore[no-any-return]

    return router
