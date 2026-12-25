"""Schedules API (spec 014): see, set, pause and turn off when pipelines run by themselves.

- `GET    /schedules?hour12=`          every scheduled pipeline: sentence, next times, input, last
                                       scheduled run, setup status
- `GET    /schedules/preview?cron=&timezone=&hour12=`   `{ok, error, sentence, choice, notes, next}`
- `GET    /schedules/{name}?hour12=`   one pipeline: `{name, pipeline, starts: manual | schedule |
                                       webhook | poll | folder, starts_from, schedule, start, setup,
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

from agentline.api.editor import PipelineFiles, _read
from agentline.api.identity import actor_of
from agentline.api.triggers import TriggerFiles, starts_from, switch, trigger_of
from agentline.app import App
from agentline.pipeline.spec import SCHEDULE_FIELDS, SpecError, parse_spec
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


def create_schedules_router(app: App, files: PipelineFiles) -> APIRouter:
    router = APIRouter()

    triggers = TriggerFiles(app, files)
    load, refuse_credentials = triggers.load, triggers.refuse_credentials

    def last_runs() -> dict[str, dict[str, Any]]:
        with app.ledger.read() as tx:
            runs = tx.list_runs(None, RECENT_RUNS)
        out: dict[str, dict[str, Any]] = {}
        ended_well: set[str] = set()
        for r in runs:  # newest first
            if not (r.dedupe_key or "").startswith(f"schedule:{r.flow}:"):
                continue
            row = out.setdefault(
                r.flow,
                {"id": r.id, "status": r.status, "created_at": r.created_at, "failed_in_a_row": 0},
            )
            if r.status == "dead" and r.flow not in ended_well:
                row["failed_in_a_row"] += 1
            elif r.status in ("done", "rejected"):  # one still going says nothing yet
                ended_well.add(r.flow)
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
            "starts_from": starts_from(trigger, "schedule"),
            "schedule": _entry(trigger, utc_now(), hour12) if kind == "schedule" else None,
            "start": start,
            "setup": files.model(text, path).get("setup"),
            "problem": problem,
        }

    def save(name: str, change: Any, what: str, audit: str, request: Request) -> dict[str, Any]:
        """Write the trigger `change(old trigger, model)` returns (None: no trigger section)."""
        flow, trigger, warnings = triggers.save(
            name, change, what, audit, ("schedule", "timezone", "catchup"), actor_of(request)
        )
        active = trigger is not None and trigger.get("enabled") is not False
        on = Schedule.parse(trigger["schedule"], trigger.get("timezone")) if active else None
        ScheduleState().note(flow, on, utc_now())
        return {**get_schedule(name), "warnings": warnings}

    @router.put("/schedules/{name:path}")
    def put_schedule(name: str, body: ScheduleBody, request: Request) -> dict[str, Any]:
        given = body.model_fields_set

        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            source = starts_from(old, "schedule")
            if source and not body.replace:
                raise HTTPException(
                    409,
                    f"This pipeline starts {source}. A schedule replaces that: say so to go on.",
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
                switch(new, body.enabled)
            if "input" in given:
                clean = {k: v for k, v in (body.input or {}).items() if k not in SCHEDULE_FIELDS}
                refuse_credentials(clean)
                new.pop("input", None)
                if clean:
                    new["input"] = clean
            needs_text(new, path)
            return new

        return save(name, change, "schedule", "schedule.set", request)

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

    def set_enabled(name: str, on: bool, request: Request) -> dict[str, Any]:
        def change(old: dict[str, Any], model: dict[str, Any], path: Path) -> dict[str, Any]:
            if old.get("type") != "schedule":
                raise HTTPException(409, "This pipeline has no schedule.")
            switch(old, on)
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
