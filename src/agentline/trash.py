"""Deleted pipelines, kept until someone deletes them for good (spec 026).

`<home>/deleted/<time>-<random>/` holds `deleted.json` (what it was, where, when, by whom) and
`files/`, the pipeline's own folder or its single file, moved there as it was. Nothing here is
removed by itself.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path
from typing import Any

from agentline import fsutil, history, paths
from agentline.errors import ValidationError

NOTE = "deleted.json"
_ID = re.compile(r"^\d{8}T\d{6}-[0-9a-f]{8}$")


def _entry(deleted_id: str) -> Path:
    path = paths.deleted_dir() / deleted_id
    if not _ID.match(deleted_id) or not (path / NOTE).is_file():
        raise FileNotFoundError(deleted_id)
    return path


def _read(path: Path) -> dict[str, Any] | None:
    try:
        note = json.loads((path / NOTE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {**note, "id": path.name} if isinstance(note, dict) and note.get("place") else None


def list_all() -> list[dict[str, Any]]:
    """Newest first: `{id, name, pipeline, title, place, deleted_at, by}`."""
    root = paths.deleted_dir()
    found = sorted(root.iterdir(), reverse=True) if root.is_dir() else []
    return [n for p in found if _ID.match(p.name) and (n := _read(p)) is not None]


class _LeftBehind(Exception):
    """`dest` is complete, but `source` couldn't be removed, or only in part."""


def _move(source: Path, dest: Path) -> None:
    """Rename; on another disk copy everything, then remove the source. A copy that fails is
    removed again and `source` is as it was. _LeftBehind: from then on `dest` is the one to keep."""
    try:
        os.rename(source, dest)
        return
    except OSError:
        pass
    try:
        if source.is_dir():
            shutil.copytree(source, dest, symlinks=True)
        else:
            shutil.copy2(source, dest)
    except (OSError, shutil.Error):
        with contextlib.suppress(OSError):
            fsutil.rmtree(dest) if dest.is_dir() else dest.unlink()
        raise
    try:
        if source.is_dir():
            fsutil.rmtree(source)
        else:
            source.unlink()
    except OSError as e:
        raise _LeftBehind(e.strerror or type(e).__name__) from None


def rest_triggers(pipeline: str) -> None:
    """Its schedule and folder count as off, so whatever comes back under this name starts from
    then on: no run for a time or a file that came while it was deleted."""
    from agentline.folders import FolderState
    from agentline.schedules import ScheduleState, utc_now

    if pipeline in FolderState().read():
        FolderState().note(pipeline, None, time.time())
    ScheduleState().note(pipeline, None, utc_now())


def delete(files: Any, path: Path, model: dict[str, Any], *, by: str) -> dict[str, Any]:
    """Move the pipeline file `path` here: one in its own folder (`<name>/pipeline.yaml` with no
    other pipeline beside it) goes with its folder; a loose `x.yaml` goes alone, since files next
    to it may be shared. Moved in one go where the disk allows it, else copied in full first."""
    folder = path.parent
    others = [p for p in files.files() if p != path and p.is_relative_to(folder)]
    whole = folder != files.root and path.name == "pipeline.yaml" and not others
    source = folder if whole else path
    now = time.time()
    entry = paths.deleted_dir() / (
        time.strftime("%Y%m%dT%H%M%S", time.gmtime(now)) + f"-{secrets.token_hex(4)}"
    )
    note = {
        "name": files.name_of(path),
        "pipeline": model.get("name") or files.name_of(path),
        "title": model.get("title"),
        "place": source.relative_to(files.root).as_posix() + ("/" if whole else ""),
        "deleted_at": now,
        "by": by,
    }
    with files.lock:
        history.record(files.root, "before delete")
        try:
            entry.mkdir(parents=True)
            kept = entry / "files"
            (entry / NOTE).write_text(json.dumps(note, indent=1), encoding="utf-8")
            if not whole:
                kept.mkdir()
            _move(source, kept if whole else kept / source.name)
        except _LeftBehind as e:
            raise ValidationError(
                f"Not all files of this pipeline could be removed ({e}). A complete copy is in"
                " Recently deleted."
            ) from None
        except (OSError, shutil.Error) as e:
            with contextlib.suppress(OSError):
                fsutil.rmtree(entry)
            raise ValidationError(
                "This pipeline couldn't be kept for Recently deleted, so it wasn't deleted"
                f" ({getattr(e, 'strerror', None) or type(e).__name__})."
            ) from None
        history.record(files.root, f"delete {note['name']}")
    return {**note, "id": entry.name}


def restore(files: Any, deleted_id: str) -> dict[str, Any]:
    """Put it back where it was. ValidationError when that place or its name is taken."""
    entry = _entry(deleted_id)
    note = _read(entry)
    if note is None:
        raise FileNotFoundError(deleted_id)
    dest = (files.root / note["place"]).resolve()
    if not dest.is_relative_to(files.root) or dest == files.root:
        raise ValidationError("This pipeline can't be put back: its place isn't known.")
    with files.lock:
        names = {
            files.model(p.read_text(encoding="utf-8"), p, validate=False).get("name")
            for p in files.files()
        }
        if dest.exists() or note["pipeline"] in names:
            raise ValidationError(
                "You have another pipeline with this name now. Delete that one first, or restore"
                " this one after."
                if dest.exists()
                else "Another pipeline uses this one's name now, so it can't be put back beside it."
            )
        rest_triggers(note["pipeline"])  # before the engine can load it again
        kept = entry / "files"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(_LeftBehind):  # what is left goes with the entry
            _move(kept if note["place"].endswith("/") else kept / dest.name, dest)
        (entry / NOTE).unlink(missing_ok=True)  # it is back: not in the list, whatever is left
        fsutil.rmtree(entry, ignore_errors=True)
        history.record(files.root, f"restore deleted {note['name']}")
    return note


def purge(deleted_id: str) -> dict[str, Any]:
    """Delete for good."""
    entry = _entry(deleted_id)
    note = _read(entry) or {"id": deleted_id}
    fsutil.rmtree(entry)
    return note
