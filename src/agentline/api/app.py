"""What the Mac app's native bridge answers, for a plain browser (spec 006).

GET  /auth/check            {token_required, ok, identity} for the bearer (no token
                            dependency: the sign-in screen asks it; never returns the token)
GET  /app/info              version, folders, address, mac_app, local, token_required, ...
POST /engine/restart        202, then `serve` restarts in place (same address); local or token
GET  /app/folders?path=     the sub-folders of `path` (default home), names only
PUT  /app/pipelines-dir     {path}: saved to agentline.toml and live in the running engine
POST /app/reveal            {path} or {target}: the system file manager; local requests only
POST /app/backup            the data folder as a .zip download (`agentline.backup`; never
                            secrets.env); local requests only
GET  /app/storage           how much room the data takes, by kind (`agentline.storage`)
GET|PUT /app/autobackup     a backup every day {on, folder} (`agentline.autobackup`)
POST /app/restore           body: a backup .zip. Checked, staged in <home>/restore-pending/ and
                            restored at the next engine start (this call restarts `serve`; in
                            the Mac app the web asks the app to). Local requests only
GET  /app/restore           {pending, last}: a staged backup, and how the last restore went
DELETE /app/restore         drop the staged backup; DELETE /app/restore/result forgets `last`

"Local" (`is_local_request`) is a loopback client with no proxy headers. `serve` puts its stop
event, restart flag and address on `server.state`; without them (the dev server) a restart is
refused. Inside the Mac app (`AGENTLINE_PARENT_PID`) restart is refused too: the app does it.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agentline import paths
from agentline import reveal as reveal_mod
from agentline.api.identity import actor_of, resolve
from agentline.api.settings import config_path
from agentline.errors import ValidationError
from agentline.people import PeopleStore
from agentline.runmarker import in_mac_app

log = logging.getLogger("agentline.api.app")
_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-real-ip")
RESTORE_MAX_BYTES = 8 * 1024**3


def is_local_request(request: Request) -> bool:
    from agentline.api.server import is_local

    host = request.client.host if request.client else ""
    if not host or not is_local(host):
        return False
    return not any(h in request.headers for h in _PROXY_HEADERS)


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def _home() -> Path:
    return paths.home()


class FolderBody(BaseModel):
    path: str


class AutoBackupBody(BaseModel):
    on: bool
    folder: str | None = None


class RevealBody(BaseModel):
    path: str | None = None
    target: str | None = None


def create_auth_router(token: str | None, people: PeopleStore | None = None) -> APIRouter:
    router = APIRouter()

    @router.get("/auth/check")
    def check(request: Request) -> dict[str, Any]:
        """Is this bearer (a person's token or the shared one) accepted, and who is it?"""
        who = resolve(_bearer(request), token, people, local=is_local_request(request))
        return {
            "token_required": bool(token),
            "ok": who is not None,
            "identity": who.as_dict() if who else None,
        }

    return router


def create_app_router(files: Any, state: Any, token: str | None) -> APIRouter:
    """`files` is the server's PipelineFiles; `state` the FastAPI app's `state`."""
    router = APIRouter()

    def info(request: Request) -> dict[str, Any]:
        from agentline import __version__

        local = is_local_request(request)
        cfg_path = config_path(files.config).resolve()
        return {
            "version": __version__,
            "data_folder": str(_home()),
            "config_path": str(cfg_path),
            "pipelines_dir": str(files.root),
            "pipelines_dir_from_cli": bool(getattr(state, "pipelines_from_cli", False)),
            "address": getattr(state, "address", None),
            "mac_app": in_mac_app(),
            "local": local,
            "token_required": bool(token),
            "can_restart": not in_mac_app()
            and getattr(state, "stop", None) is not None
            and (local or bool(token)),
            "can_reveal": local,
        }

    router.get("/app/info")(info)

    @router.post("/engine/restart", status_code=202)
    def restart(request: Request, background: BackgroundTasks) -> dict[str, Any]:
        if in_mac_app():
            raise HTTPException(409, "the Mac app restarts its engine")
        stop = getattr(state, "stop", None)
        if stop is None:
            raise HTTPException(409, "restart needs agentline serve")
        if not (is_local_request(request) or token):
            raise HTTPException(403, "restart is allowed from this machine or with the API token")
        if getattr(state, "restart", False):
            raise HTTPException(409, "a restart is already under way")
        _restart(request, background, "engine restart")
        return {"restarting": True}

    def _restart(request: Request, background: BackgroundTasks, why: str) -> None:
        state.restart = True
        stop = state.stop
        client = request.client.host if request.client else "unknown"
        log.warning("%s asked by %s from %s", why, actor_of(request), client)
        loop = getattr(state, "loop", None)
        if loop is not None:  # the stop event belongs to serve's event loop
            background.add_task(loop.call_soon_threadsafe, stop.set)
        else:
            background.add_task(stop.set)

    @router.get("/app/folders")
    def folders(path: str = "") -> dict[str, Any]:
        home = Path.home()
        p = Path(path).expanduser() if path else home
        if not p.is_absolute():
            p = home / p
        p = p.resolve()
        if not p.is_dir():
            raise HTTPException(400, f"not a folder: {p}")
        out = []
        try:
            entries = sorted(p.iterdir(), key=lambda x: x.name.lower())
        except OSError as e:
            raise HTTPException(400, f"can't read {p}: {e.strerror or e}") from None
        for e in entries:
            if e.name.startswith("."):
                continue
            try:
                if not e.is_dir():
                    continue
            except OSError:
                continue
            out.append(
                {"name": e.name, "path": str(e), "readable": os.access(e, os.R_OK | os.X_OK)}
            )
        parent = str(p.parent) if p.parent != p else None
        return {"path": str(p), "parent": parent, "home": str(home), "folders": out}

    @router.put("/app/pipelines-dir")
    def set_pipelines_dir(body: FolderBody) -> dict[str, Any]:
        from agentline import tomlwrite

        raw = body.path.strip()
        if not raw:
            raise HTTPException(400, "give a folder")
        p = Path(raw).expanduser()
        if not p.is_absolute():
            raise HTTPException(400, f"use a full path: {raw}")
        p = p.resolve()
        if not p.exists():
            raise HTTPException(400, f"no such folder: {p}")
        if not p.is_dir():
            raise HTTPException(400, f"not a folder: {p}")
        cfg = config_path(files.config).resolve()
        text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
        try:
            new = tomlwrite.set_top_level(text, "pipelines_dir", str(p))
        except Exception as e:
            raise HTTPException(400, str(e)) from None
        seeded = False
        from agentline.pipeline.files import pipeline_files

        if not pipeline_files(p):
            from agentline.templates import STARTER_TEMPLATE, copy_template

            copy_template(STARTER_TEMPLATE, p)
            seeded = True
        cfg.parent.mkdir(parents=True, exist_ok=True)
        tomlwrite.write_file(cfg, new)
        files.set_dir(p)
        note = None
        if getattr(state, "pipelines_from_cli", False):
            note = (
                "The engine was started with --pipelines: that folder is used again after a"
                " restart unless the command changes."
            )
        return {"pipelines_dir": str(p), "seeded": seeded, "note": note}

    @router.post("/app/reveal")
    def reveal(request: Request, body: RevealBody) -> dict[str, Any]:
        if not is_local_request(request):
            raise HTTPException(403, "Show in folder works only on the engine's own machine")
        cfg = config_path(files.config).resolve()
        targets = {
            "data": _home(),
            "pipelines": files.root,
            "config": cfg,
            "incidents": _home() / "incidents",
        }
        if body.target:
            if body.target not in targets:
                raise HTTPException(400, f"target must be one of {', '.join(targets)}")
            path = Path(targets[body.target])
        elif body.path:
            path = Path(body.path).expanduser()
        else:
            raise HTTPException(400, "give a path or a target")
        roots = [_home(), files.root, cfg.parent]
        if not reveal_mod.allowed(path, roots):
            raise HTTPException(400, "only the data, pipelines and settings folders can be shown")
        if not path.exists():
            raise HTTPException(400, f"{path} doesn't exist")
        try:
            reveal_mod.reveal(path)
        except OSError as e:
            raise HTTPException(400, f"couldn't open the file manager: {e}") from None
        return {"revealed": str(path.resolve())}

    @router.get("/app/storage")
    def storage_overview() -> dict[str, Any]:
        from agentline import storage

        ledger = getattr(getattr(state, "agentline", None), "ledger", None)
        path = getattr(ledger, "path", None)
        return storage.overview(Path(path) if path else None, files.root)

    @router.post("/app/backup")
    def backup_now(request: Request, background: BackgroundTasks) -> FileResponse:
        from agentline import backup

        if not is_local_request(request):
            raise HTTPException(403, "Back up works only on the engine's own machine")
        ledger = getattr(getattr(state, "agentline", None), "ledger", None)
        # a SQLite ledger has a path; a Postgres one is named only as such (pg_dump note)
        source = None if ledger is None else getattr(ledger, "path", "postgresql://")
        work = Path(tempfile.mkdtemp(prefix="agentline-backup-"))
        out = work / backup.default_name()
        try:
            result = backup.create(
                out,
                ledger=source,
                config=config_path(files.config),
                pipelines=files.root,
                include_secrets=False,
            )
        except backup.BackupError as e:
            shutil.rmtree(work, ignore_errors=True)
            raise HTTPException(400, str(e)) from None
        log.info(
            "backup of %s by %s (%d files)", result["home"], actor_of(request), result["files"]
        )
        background.add_task(shutil.rmtree, work, True)
        headers = {"X-Agentline-Notes": " ".join(result["notes"])[:500]} if result["notes"] else {}
        return FileResponse(out, media_type="application/zip", filename=out.name, headers=headers)

    @router.get("/app/autobackup")
    def autobackup_status() -> dict[str, Any]:
        from agentline import autobackup

        return autobackup.status()

    @router.put("/app/autobackup")
    def autobackup_change(body: AutoBackupBody, request: Request) -> dict[str, Any]:
        from agentline import autobackup

        if not is_local_request(request):
            raise HTTPException(403, "Backups are set up on the engine's own machine")
        try:
            got = autobackup.change(body.on, body.folder)
        except ValidationError as e:
            raise HTTPException(422, str(e)) from None
        log.info("daily backup turned %s by %s", "on" if body.on else "off", actor_of(request))
        return got

    @router.post("/app/restore")
    async def restore_upload(request: Request, background: BackgroundTasks) -> dict[str, Any]:
        """Stage a backup .zip (the request body) and restart the engine to restore it."""
        from agentline import backup

        if not is_local_request(request):
            raise HTTPException(403, "Restore works only on the engine's own machine")
        work = Path(tempfile.mkdtemp(prefix="agentline-restore-upload-"))
        try:
            upload = work / "upload.zip"
            size = 0
            with open(upload, "wb") as f:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > RESTORE_MAX_BYTES:
                        raise HTTPException(413, "That file is too big to be an agentline backup.")
                    f.write(chunk)
            if size == 0:
                raise HTTPException(400, "Choose a backup .zip first.")
            try:
                summary = backup.stage(upload)
            except backup.BackupError as e:
                why = str(e).replace(f"{upload}: ", "").replace(str(upload), "it")
                raise HTTPException(
                    400, f"This file can't be restored: {why}. Nothing was changed."
                ) from None
        finally:
            shutil.rmtree(work, ignore_errors=True)
        log.warning("restore staged by %s (backup from %s)", actor_of(request), summary["created"])
        if in_mac_app():
            restart = "app"  # the web asks the Mac app to restart its engine
        elif getattr(state, "stop", None) is not None and not getattr(state, "restart", False):
            _restart(request, background, "restore from a backup")
            restart = "restarting"
        else:
            restart = "manual"  # the dev server: restore when it starts again
        return {"staged": summary, "restart": restart}

    @router.get("/app/restore")
    def restore_status() -> dict[str, Any]:
        from agentline import backup

        return {"pending": backup.pending(), "last": backup.last_result()}

    @router.delete("/app/restore")
    def restore_cancel(request: Request) -> dict[str, Any]:
        from agentline import backup

        if not is_local_request(request):
            raise HTTPException(403, "Restore works only on the engine's own machine")
        return {"cancelled": backup.cancel_pending()}

    @router.delete("/app/restore/result")
    def restore_seen() -> dict[str, Any]:
        from agentline import backup

        backup.clear_result()
        return {"ok": True}

    return router
