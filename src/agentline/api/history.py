"""Pipeline history API (agentline.history).

GET  /history?name=          commits that touched the pipeline, newest first
GET  /history/show?name=&commit=   `{source, files}`: the pipeline file at that commit, and its
                             other text files that differ from now: `{path: {then, now}}`
GET  /history/compare?name=&a=&b=  `{files: [{path, a, b}]}`: the texts that differ between two
                             versions (null: not there in that version)
POST /history/restore {name, commit}   write that version back (itself a new commit)

A pipeline in its own folder (`<name>/pipeline.yaml`) comes with the folder's other text files
(the steps' instructions, schemas, scripts). Restoring writes back the ones the version had; a
file added since then stays, and so does anything that isn't text.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agentline import history


class RestoreBody(BaseModel):
    name: str
    commit: str


def create_history_router(files: Any) -> APIRouter:
    from agentline.api.editor import _read, _write

    router = APIRouter()

    def rel(name: str) -> str:
        return files.resolve(name).relative_to(files.root).as_posix()

    def folder(name: str) -> str | None:
        """The pipeline's own folder, when it has one that no other pipeline shares."""
        path = files.resolve(name)
        if path.name != "pipeline.yaml" or path.parent == files.root:
            return None
        if any(p != path and p.is_relative_to(path.parent) for p in files.files()):
            return None
        return path.parent.relative_to(files.root).as_posix()

    def others(name: str, commit: str) -> dict[str, dict[str, str | None]]:
        """The pipeline's other files whose text at `commit` isn't what it is now."""
        own = folder(name)
        out: dict[str, dict[str, str | None]] = {}
        for path, then in (history.files_at(files.root, commit, own) if own else {}).items():
            at = files.root / str(own) / path
            if path == "pipeline.yaml" or not at.resolve().is_relative_to(files.root):
                continue
            try:
                now = _read(at) if at.is_file() else None
            except (OSError, UnicodeDecodeError):
                continue
            if now != then:
                out[path] = {"then": then, "now": now}
        return out

    @router.get("/history")
    def get_history(name: str) -> dict[str, Any]:
        own = folder(name)
        commits = history.log(files.root, f"{own}/" if own else rel(name))
        return {"available": history.available(), "commits": commits}

    @router.get("/history/show")
    def show(name: str, commit: str) -> dict[str, Any]:
        text = history.show(files.root, commit, rel(name))
        if text is None:
            raise HTTPException(404, "no such version")
        return {"commit": commit, "source": text, "files": others(name, commit)}

    @router.get("/history/compare")
    def compare(name: str, a: str, b: str) -> dict[str, Any]:
        own, path = folder(name), rel(name)
        sides = []
        for commit in (a, b):
            source = history.show(files.root, commit, path)
            if source is None:
                raise HTTPException(404, "no such version")
            texts = history.files_at(files.root, commit, own) if own else {}
            sides.append({**texts, path.rsplit("/", 1)[-1]: source})
        then, later = sides
        paths = sorted({*then, *later}, key=lambda p: (p != path.rsplit("/", 1)[-1], p))
        return {
            "files": [
                {"path": p, "a": then.get(p), "b": later.get(p)}
                for p in paths
                if then.get(p) != later.get(p)
            ]
        }

    @router.post("/history/restore")
    def restore(body: RestoreBody) -> dict[str, Any]:
        path = files.resolve(body.name)
        text = history.show(files.root, body.commit, rel(body.name))
        if text is None:
            raise HTTPException(404, "no such version")
        with files.lock:
            history.record(files.root, "before restore")
            for path_, change in others(body.name, body.commit).items():
                _write(path.parent / path_, change["then"] or "")
            _write(path, text)
            commit = history.record(
                files.root, f"restore {files.name_of(path)} to {body.commit[:8]}"
            )
        return {"source": text, "commit": commit, "model": files.model(text, path)}

    return router
