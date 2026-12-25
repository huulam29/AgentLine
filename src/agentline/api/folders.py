"""Watched folders API (spec 025): a new file in a folder starts a pipeline.

- `GET    /watches`          every pipeline that starts from a folder: folder, field, last run,
                             files that couldn't be read, `stopped` (a sentence, or null)
- `GET    /watches/{name}`   one: `{name, pipeline, starts_from, watch, start, fields, setup,
                             problem}`; `fields`: the start fields that can take the text
- `PUT    /watches/{name}`   `{folder, into?, input?, replace?}`. 409 when the pipeline starts by
                             itself another way and `replace` isn't true.
- `POST   /watches/{name}/pause` / `/resume` (`resume` also goes on after failed runs)
- `DELETE /watches/{name}`   back to started by hand
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from agentline.api.editor import PipelineFiles, _read
from agentline.api.identity import actor_of
from agentline.api.triggers import TriggerFiles, starts_from, switch, trigger_of
from agentline.app import App
from agentline.folders import (
    FAILURES,
    RECENT_RUNS,
    FolderProblem,
    FolderState,
    check_folder,
    feeds_itself,
    held,
    look,
    own_runs,
    short,
    text_fields,
)
from agentline.pipeline.spec import FOLDER_FIELDS, SpecError, parse_spec
from agentline.pipeline.start import start_info


class WatchBody(BaseModel):
    folder: str
    into: str | None = None
    input: dict[str, Any] | None = None
    replace: bool = False


def create_folders_router(app: App, files: PipelineFiles) -> APIRouter:
    router = APIRouter()
    triggers = TriggerFiles(app, files)

    def entry(trigger: dict[str, Any], flow: str, state: dict[str, Any], recent: Any) -> Any:
        e = state.get(flow) or {}
        runs = own_runs(app, flow, recent)
        on = trigger.get("enabled") is not False
        same = e.get("folder") == trigger.get("folder")  # else: the engine hasn't looked yet
        stopped = e.get("error") if on and (same or not e.get("folder")) else None
        if on and not stopped and held(runs, float(e.get("since") or 0)):
            stopped = f"The last {FAILURES} runs failed, so new files wait. See what went wrong,"
            stopped += " then resume."
        last = runs[0] if runs else None
        return {
            "folder": str(trigger.get("folder") or ""),
            "into": trigger.get("into"),
            "input": trigger.get("input") if isinstance(trigger.get("input"), dict) else None,
            "enabled": on,
            "stopped": stopped,
            "problems": (e.get("problems") or []) if same else [],
            "last_run": last
            and {"id": last.id, "status": last.status, "created_at": last.created_at},
        }

    def recent_runs() -> Any:
        with app.ledger.read() as tx:
            return tx.list_runs(None, RECENT_RUNS)

    @router.get("/watches")
    def list_watches() -> dict[str, Any]:
        rows, state, recent = [], FolderState().read(), recent_runs()
        for path in files.files():
            text = _read(path)
            trigger = trigger_of(files.model(text, path, validate=False))
            if trigger.get("type") != "folder":
                continue
            m = files.model(text, path)
            flow = m.get("name") or files.name_of(path)
            rows.append(
                {
                    "name": files.name_of(path),
                    "pipeline": flow,
                    "issues": len(m["issues"]),
                    "setup": m.get("setup"),
                    **entry(trigger, flow, state, recent),
                }
            )
        rows.sort(key=lambda r: (not r["enabled"], r["pipeline"]))
        return {"watches": rows}

    @router.get("/watches/{name:path}")
    def get_watch(name: str) -> dict[str, Any]:
        path, text, model = triggers.load(name)
        trigger = trigger_of(model)
        flow = model.get("name") or files.name_of(path)
        start: dict[str, Any] | None = None
        fields: list[str] = []
        problem = None
        try:
            spec = parse_spec(text, path=path)
            fields, start = text_fields(spec), start_info(spec)
            start["fields"] = [f for f in start["fields"] if f not in FOLDER_FIELDS]
            if start["template"]:
                start["template"] = {
                    k: v for k, v in start["template"].items() if k not in FOLDER_FIELDS
                }
            if not fields:
                problem = (
                    "This pipeline starts with a conversation, so a file can't start it."
                    if start["input"] == "chat"
                    else "This pipeline doesn't ask for a text, so a file has nowhere to go."
                    " Add a text question to its start first."
                )
        except (SpecError, ValueError, KeyError):
            problem = "This pipeline has something to fix first. Open it to see what."
        watched = trigger.get("type") == "folder"
        return {
            "name": files.name_of(path),
            "pipeline": flow,
            "starts_from": starts_from(trigger, "folder"),
            "watch": entry(trigger, flow, FolderState().read(), recent_runs()) if watched else None,
            "start": start,
            "fields": fields,
            "setup": files.model(text, path).get("setup"),
            "problem": problem,
        }

    def not_into_itself(path: Path, folder: str) -> None:
        try:
            spec = parse_spec(_read(path), path=path)
        except (SpecError, ValueError, KeyError):
            return
        spec.trigger.folder = folder
        if feeds_itself(spec):
            raise HTTPException(
                422,
                "This pipeline saves files into that folder, so each result would start another"
                " run. Choose another folder.",
            )

    def save(name: str, change: Any, what: str, audit: str, request: Request) -> dict[str, Any]:
        who = actor_of(request)
        flow, trigger, warnings = triggers.save(name, change, what, audit, ("folder", "into"), who)
        on = trigger is not None and trigger.get("enabled") is not False
        try:
            FolderState().note(flow, trigger["folder"] if on and trigger else None, time.time())
        except FolderProblem as e:  # it went away this moment: the loop says so too
            warnings = [*warnings, str(e)]
        return {**get_watch(name), "warnings": warnings}

    def usable(folder: str) -> None:
        try:
            look(check_folder(folder))
        except FolderProblem as e:
            raise HTTPException(422, str(e)) from None

    @router.put("/watches/{name:path}")
    def put_watch(name: str, body: WatchBody, request: Request) -> dict[str, Any]:
        given = body.model_fields_set
        folder = body.folder.strip()
        usable(folder)
        folder = short(folder)

        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            other = starts_from(old, "folder")
            if other and not body.replace:
                raise HTTPException(
                    409, f"This pipeline starts {other}. A folder replaces that: say so to go on."
                )
            new = dict(old) if old.get("type") == "folder" else {"type": "folder"}
            not_into_itself(path, folder)
            new["folder"] = folder
            if "into" in given:
                new.pop("into", None)
                if body.into:
                    new["into"] = body.into
            if "input" in given:
                skip = {*FOLDER_FIELDS, new.get("into")}
                clean = {k: v for k, v in (body.input or {}).items() if k not in skip}
                triggers.refuse_credentials(clean)
                new.pop("input", None)
                if clean:
                    new["input"] = clean
            return new

        return save(name, change, "folder", "folder.set", request)

    def set_enabled(name: str, on: bool, request: Request) -> dict[str, Any]:
        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            if old.get("type") != "folder":
                raise HTTPException(409, "This pipeline doesn't watch a folder.")
            if on:
                usable(str(old.get("folder") or ""))
            switch(old, on)
            return old

        verb = "resume" if on else "pause"
        return save(name, change, f"{verb} the folder", f"folder.{verb}", request)

    @router.post("/watches/{name:path}/pause")
    def pause(name: str, request: Request) -> dict[str, Any]:
        return set_enabled(name, False, request)

    @router.post("/watches/{name:path}/resume")
    def resume(name: str, request: Request) -> dict[str, Any]:
        return set_enabled(name, True, request)

    @router.delete("/watches/{name:path}")
    def clear(name: str, request: Request) -> dict[str, Any]:
        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> None:
            if old.get("type") != "folder":
                raise HTTPException(409, "This pipeline doesn't watch a folder.")

        return save(name, change, "turn off the folder", "folder.off", request)

    return router
