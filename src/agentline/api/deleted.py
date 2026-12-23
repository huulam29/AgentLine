"""Delete a pipeline, and bring it back (spec 026, agentline.trash).

- `DELETE /pipelines/{name}`         -> `{deleted, removed, id}`; the files are kept
- `GET    /deleted-pipelines`        -> `{pipelines: [{id, name, pipeline, title, deleted_at, by}]}`
- `POST   /deleted-pipelines/{id}/restore`   409 when its place or name is taken
- `DELETE /deleted-pipelines/{id}`   for good
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from agentline import restart, trash
from agentline.api.identity import actor_of
from agentline.errors import ValidationError


def create_deleted_router(app: Any, files: Any) -> APIRouter:
    router = APIRouter()

    def audit(what: str, note: dict[str, Any], request: Request) -> None:
        app.audit(f"pipeline.{what}", {"pipeline": note.get("pipeline")}, actor=actor_of(request))

    @router.delete("/pipelines/{name:path}")
    def delete_pipeline(name: str, request: Request) -> dict[str, Any]:
        path = files.resolve(name)
        if not path.is_file():
            raise HTTPException(404, f"no pipeline {name!r}")
        model = files.model(path.read_text(encoding="utf-8"), path, validate=False)
        try:
            note = trash.delete(files, path, model, by=actor_of(request))
        except ValidationError as e:
            raise HTTPException(500, str(e)) from None
        audit("delete", note, request)
        restart.note(f"pipeline {note['name']} deleted")  # an engine without live reload
        files.changed(f"pipeline {note['name']} deleted")
        trash.rest_triggers(note["pipeline"])  # a new pipeline may take its name
        return {"deleted": note["name"], "removed": note["place"], "id": note["id"]}

    @router.get("/deleted-pipelines")
    def deleted() -> dict[str, Any]:
        return {"pipelines": trash.list_all()}

    @router.post("/deleted-pipelines/{deleted_id}/restore")
    def restore(deleted_id: str, request: Request) -> dict[str, Any]:
        try:
            note = trash.restore(files, deleted_id)
        except FileNotFoundError:
            raise HTTPException(404, "This pipeline isn't in Recently deleted any more.") from None
        except ValidationError as e:
            raise HTTPException(409, str(e)) from None
        audit("restore", note, request)
        files.changed(f"pipeline {note['name']} restored")
        return note

    @router.delete("/deleted-pipelines/{deleted_id}")
    def purge(deleted_id: str, request: Request) -> dict[str, Any]:
        try:
            note = trash.purge(deleted_id)
        except FileNotFoundError:
            raise HTTPException(404, "This pipeline isn't in Recently deleted any more.") from None
        audit("purge", note, request)
        return note

    return router
