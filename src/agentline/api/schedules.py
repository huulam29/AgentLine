"""Schedules API (spec 014): see, set, pause and turn off when pipelines run by themselves.

- `GET    /schedules?hour12=`          every scheduled pipeline: sentence, next times, input, last
                                       scheduled run, setup status
- `GET    /schedules/preview?cron=&timezone=&hour12=`   `{ok, error, sentence, choice, notes, next}`
- `GET    /schedules/{name}?hour12=`   one pipeline: `{name, pipeline, starts: manual | schedule |
                                       webhook | poll, starts_from, schedule, start, setup,
                                       problem}`
- `PUT    /schedules/{name}`           `{cron, timezone?, catchup?, input?, enabled?, replace?}`.
                                       What is left out keeps its value. 409 when the pipeline
                                       starts from something else and `replace` isn't true.
- `POST   /schedules/{name}/pause` / `/resume`
- `DELETE /schedules/{name}`           back to started by hand

`{name}` is the pipeline's file name (as in `/pipelines/{name}`). A write changes only the
`trigger:` section of the file (comments kept), is recorded in the pipeline history and in the
audit log, and tells `ScheduleState` since when the schedule counts, so no time before it runs.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from agentline import history
from agentline.api.editor import PipelineFiles, _read, _write
from agentline.api.identity import actor_of
from agentline.app import App
from agentline.pipeline.roundtrip import apply_model
from agentline.pipeline.spec import SCHEDULE_FIELDS, SpecError, parse_spec
from agentline.redact import credential_in
from agentline.schedule_words import choice, describe, notes
from agentline.schedules import (
    CATCHUP_POLICIES,
    DEFAULT_CATCHUP,
    CronError,
    Schedule,
    ScheduleState,
    fire_iso,
    utc_now,
)

NEXT = 3
RECENT_RUNS = 500  # looked through for each pipeline's last scheduled run


class ScheduleBody(BaseModel):
    cron: str
    timezone: str | None = None
    catchup: str | None = None
    input: dict[str, Any] | None = None
    enabled: bool | None = None
    replace: bool = False


def _plain_error(e: CronError) -> str:
    text = str(e)
    if "timezone" in text:
        return "This computer doesn't know that timezone. Pick one from the list."
    if text.startswith("expected 5 fields") or text.startswith("empty cron"):
        return "This needs five parts: minute, hour, day of the month, month, day of the week."
    if "never" in text:
        return "This would never run: no month has that day."
    return f"This isn't a time Agentline understands ({text})."


def _times(s: Schedule, now: datetime, n: int = NEXT) -> list[str]:
    try:
        return [fire_iso(t) for t in s.upcoming(now, n)]
    except CronError:  # e.g. February 30
        return []


def _entry(trigger: dict[str, Any], now: datetime, hour12: bool) -> dict[str, Any]:
    """A schedule trigger as the UI shows it."""
    cron, zone = str(trigger.get("schedule") or ""), trigger.get("timezone")
    enabled = trigger.get("enabled") is not False
    out: dict[str, Any] = {
        "cron": cron,
        "timezone": str(zone or "UTC"),
        "catchup": str(trigger.get("catchup") or DEFAULT_CATCHUP),
        "enabled": enabled,
        "input": trigger.get("input") if isinstance(trigger.get("input"), dict) else None,
        "sentence": None,
        "choice": None,
        "notes": [],
        "next": [],
        "error": None,
    }
    try:
        s = Schedule.parse(cron, zone if isinstance(zone, str) else None)
    except CronError as e:
        return {**out, "error": _plain_error(e)}
    out |= {"sentence": describe(s, hour12), "choice": choice(s.cron), "notes": notes(s)}
    if enabled:
        out["next"] = _times(s, now)
    return out


def _starts_from(trigger: dict[str, Any]) -> str | None:
    """What starts a pipeline now, for "a schedule replaces that" (None: by hand or schedule)."""
    kind = trigger.get("type") or "manual"
    if kind in ("manual", "schedule"):
        return None
    names = {"github": "GitHub", "jira": "Jira", "slack": "Slack"}
    source = str(trigger.get("source") or "")
    name = names.get(source, source or "another service")
    return f"{name} has new work for you" if kind == "poll" else f"{name} sends an event"


def create_schedules_router(app: App, files: PipelineFiles) -> APIRouter:
    router = APIRouter()

    def load(name: str) -> tuple[Path, str, dict[str, Any]]:
        path = files.resolve(name)
        if not path.is_file():
            raise HTTPException(404, f"no pipeline {name!r}")
        text = _read(path)
        return path, text, files.model(text, path, validate=False)

    def trigger_of(model: dict[str, Any]) -> dict[str, Any]:
        t = model.get("trigger")
        return t if isinstance(t, dict) else {}

    def last_runs() -> dict[str, dict[str, Any]]:
        with app.ledger.read() as tx:
            runs = tx.list_runs(None, RECENT_RUNS)
        out: dict[str, dict[str, Any]] = {}
        for r in runs:  # newest first
            if r.flow not in out and (r.dedupe_key or "").startswith(f"schedule:{r.flow}:"):
                out[r.flow] = {"id": r.id, "status": r.status, "created_at": r.created_at}
        return out

    @router.get("/schedules")
    def list_schedules(hour12: bool = True) -> dict[str, Any]:
        now, last, rows = utc_now(), last_runs(), []
        for path in files.files():
            text = _read(path)
            trigger = trigger_of(files.model(text, path, validate=False))
            if trigger.get("type") != "schedule":
                continue
            m = files.model(text, path)
            flow = m.get("name") or files.name_of(path)
            rows.append(
                {
                    "name": files.name_of(path),
                    "pipeline": flow,
                    "issues": len(m["issues"]),
                    "setup": m.get("setup"),
                    "last_run": last.get(flow),
                    **_entry(trigger, now, hour12),
                }
            )
        rows.sort(key=lambda r: (not r["enabled"], not r["next"], r["next"], r["pipeline"]))
        return {"now": fire_iso(now), "schedules": rows}

    @router.get("/schedules/preview")
    def preview(cron: str, timezone: str = "UTC", hour12: bool = True) -> dict[str, Any]:
        e = _entry({"schedule": cron, "timezone": timezone}, utc_now(), hour12)
        if e["error"] is None and not e["next"]:
            e["error"] = "This would never run: no month has that day."
        keep = ("error", "sentence", "choice", "notes", "next")
        return {"ok": e["error"] is None, **{k: e[k] for k in keep}}

    @router.get("/schedules/{name:path}")
    def get_schedule(name: str, hour12: bool = True) -> dict[str, Any]:
        path, text, model = load(name)
        trigger = trigger_of(model)
        kind = str(trigger.get("type") or "manual")
        start: dict[str, Any] | None = None
        problem = None
        try:
            from agentline.pipeline.start import start_info

            start = start_info(parse_spec(text, path=path))
            start["fields"] = [f for f in start["fields"] if f not in SCHEDULE_FIELDS]
            if start["template"]:  # the engine fills these in, nobody types them
                start["template"] = {
                    k: v for k, v in start["template"].items() if k not in SCHEDULE_FIELDS
                }
        except (SpecError, ValueError, KeyError):
            problem = "This pipeline has something to fix first. Open it to see what."
        return {
            "name": files.name_of(path),
            "pipeline": model.get("name") or files.name_of(path),
            "starts": kind,
            "starts_from": _starts_from(trigger),
            "schedule": _entry(trigger, utc_now(), hour12) if kind == "schedule" else None,
            "start": start,
            "setup": files.model(text, path).get("setup"),
            "problem": problem,
        }

    def save(name: str, change: Any, what: str, audit: str, request: Request) -> dict[str, Any]:
        """Write the trigger `change(old trigger, model)` returns (None: no trigger section)."""
        who = actor_of(request)
        with files.lock:
            path, text, model = load(name)
            trigger = change(dict(trigger_of(model)), model, path)
            try:
                source, warnings = apply_model(text, {"trigger": trigger})
            except ValueError as e:
                raise HTTPException(422, str(e)) from None
            checked = files.model(source, path)
            bad = [i for i in checked["issues"] if str(i["path"]).startswith("trigger")]
            if bad and trigger is not None:
                raise HTTPException(422, str(bad[0]["message"]))
            flow = model.get("name") or files.name_of(path)
            active = trigger is not None and trigger.get("enabled") is not False
            if source != text:
                history.record(files.root, "before edit")
                _write(path, source)
                history.record(files.root, f"{what} of {files.name_of(path)}")
                t = trigger or {}
                app.audit(
                    audit,
                    {
                        "pipeline": flow,
                        **{k: t[k] for k in ("schedule", "timezone", "catchup") if k in t},
                    },
                    actor=who,
                )
            now = utc_now()
            on = Schedule.parse(trigger["schedule"], trigger.get("timezone")) if active else None
            ScheduleState().note(flow, on, now)
        return {**get_schedule(name), "warnings": warnings}

    @router.put("/schedules/{name:path}")
    def put_schedule(name: str, body: ScheduleBody, request: Request) -> dict[str, Any]:
        given = body.model_fields_set

        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            source = _starts_from(old)
            if source and not body.replace:
                raise HTTPException(
                    409,
                    f"This pipeline starts when {source}. A schedule replaces that:"
                    " say so to go on.",
                )
            new = dict(old) if old.get("type") == "schedule" else {"type": "schedule"}
            new["schedule"] = body.cron.strip()
            if body.timezone is not None or "timezone" not in new:
                new["timezone"] = body.timezone or "UTC"
            try:
                s = Schedule.parse(new["schedule"], new["timezone"])
                s.next_after(utc_now())
            except CronError as e:
                raise HTTPException(422, _plain_error(e)) from None
            if body.catchup is not None:
                if body.catchup not in CATCHUP_POLICIES:
                    raise HTTPException(422, f"catchup must be {', '.join(CATCHUP_POLICIES)}")
                if body.catchup != DEFAULT_CATCHUP or "catchup" in new:
                    new["catchup"] = body.catchup
            if body.enabled is not None:
                _set_enabled(new, body.enabled)
            if "input" in given:
                clean = {k: v for k, v in (body.input or {}).items() if k not in SCHEDULE_FIELDS}
                refuse_credentials(clean)
                new.pop("input", None)
                if clean:
                    new["input"] = clean
            needs_text(new, path)
            return new

        return save(name, change, "schedule", "schedule.set", request)

    def refuse_credentials(value: dict[str, Any]) -> None:
        where = credential_in(value)
        if where is None and app.redactor.redact_value(value) != value:
            where = next(
                (k for k, v in value.items() if app.redactor.redact_value({k: v}) != {k: v}), "text"
            )
        if where is not None:
            raise HTTPException(
                422,
                f"{where!r} looks like a password or a key. It would be stored in the pipeline"
                " file, so it wasn't saved. Add it in Settings instead.",
            )

    def needs_text(trigger: dict[str, Any], path: Path) -> None:
        """A pipeline that works on a text can't start by itself without one."""
        from agentline.pipeline.start import input_kind

        try:
            kind = input_kind(parse_spec(_read(path), path=path))
        except (SpecError, ValueError, KeyError):
            return
        text = (trigger.get("input") or {}).get("text")
        if kind in ("text", "chat") and not (isinstance(text, str) and text.strip()):
            raise HTTPException(
                422, "Say what the scheduled runs should work on: this pipeline starts from a text."
            )

    def _set_enabled(trigger: dict[str, Any], on: bool) -> None:
        if on:
            trigger.pop("enabled", None)
        else:
            trigger["enabled"] = False

    def set_enabled(name: str, on: bool, request: Request) -> dict[str, Any]:
        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            if old.get("type") != "schedule":
                raise HTTPException(409, "This pipeline has no schedule.")
            _set_enabled(old, on)
            return old

        verb = "resume" if on else "pause"
        return save(name, change, f"{verb} the schedule", f"schedule.{verb}", request)

    @router.post("/schedules/{name:path}/pause")
    def pause(name: str, request: Request) -> dict[str, Any]:
        return set_enabled(name, False, request)

    @router.post("/schedules/{name:path}/resume")
    def resume(name: str, request: Request) -> dict[str, Any]:
        return set_enabled(name, True, request)

    @router.delete("/schedules/{name:path}")
    def clear(name: str, request: Request) -> dict[str, Any]:
        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> None:
            if old.get("type") != "schedule":
                raise HTTPException(409, "This pipeline has no schedule.")

        return save(name, change, "turn off the schedule", "schedule.off", request)

    return router
