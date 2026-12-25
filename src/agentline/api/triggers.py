"""How a pipeline starts by itself, written to its file: shared by the schedules API (spec 014) and
the folders API (spec 025). A write changes only the `trigger:` section (comments kept), and is
recorded in the pipeline history and the audit log."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from agentline import history
from agentline.api.editor import PipelineFiles, _read, _write
from agentline.app import App
from agentline.pipeline.roundtrip import apply_model
from agentline.redact import credential_in
from agentline.schedule_words import describe
from agentline.schedules import CronError, Schedule

Trigger = dict[str, Any]


def trigger_of(model: dict[str, Any]) -> Trigger:
    t = model.get("trigger")
    return t if isinstance(t, dict) else {}


def starts_from(trigger: Trigger, own: str) -> str | None:
    """What starts a pipeline now, as "it starts ...", when that is another way than `own` or by
    hand: setting `own` replaces it."""
    kind = trigger.get("type") or "manual"
    if kind in ("manual", own):
        return None
    if kind == "folder":
        return f"when a file arrives in {trigger.get('folder')}"
    if kind == "schedule":
        try:
            words = describe(Schedule.parse(trigger.get("schedule"), trigger.get("timezone")))  # type: ignore[arg-type]
        except CronError:
            words = None
        return f"on a schedule ({words[0].lower()}{words[1:]})" if words else "on a schedule"
    names = {"github": "GitHub", "jira": "Jira", "slack": "Slack"}
    source = str(trigger.get("source") or "")
    name = names.get(source, source or "another service")
    return f"when {name} has new work for you" if kind == "poll" else f"when {name} sends an event"


def switch(trigger: Trigger, on: bool) -> None:
    if on:
        trigger.pop("enabled", None)
    else:
        trigger["enabled"] = False


class TriggerFiles:
    def __init__(self, app: App, files: PipelineFiles) -> None:
        self.app, self.files = app, files

    def load(self, name: str) -> tuple[Path, str, dict[str, Any]]:
        path = self.files.resolve(name)
        if not path.is_file():
            raise HTTPException(404, f"no pipeline {name!r}")
        text = _read(path)
        return path, text, self.files.model(text, path, validate=False)

    def save(
        self,
        name: str,
        change: Callable[[Trigger, dict[str, Any], Path], Trigger | None],
        what: str,
        audit: str,
        audited: tuple[str, ...],
        who: str,
    ) -> tuple[str, Trigger | None, list[Any]]:
        """Write the trigger `change(old trigger, model, path)` returns (None: no trigger section).
        `audited`: its keys that go into the audit row."""
        with self.files.lock:
            path, text, model = self.load(name)
            trigger = change(dict(trigger_of(model)), model, path)
            try:
                source, warnings = apply_model(text, {"trigger": trigger})
            except ValueError as e:
                raise HTTPException(422, str(e)) from None
            checked = self.files.model(source, path)
            bad = [i for i in checked["issues"] if str(i["path"]).startswith("trigger")]
            if bad and trigger is not None:
                raise HTTPException(422, str(bad[0]["message"]))
            flow = model.get("name") or self.files.name_of(path)
            if source != text:
                history.record(self.files.root, "before edit")
                _write(path, source)
                history.record(self.files.root, f"{what} of {self.files.name_of(path)}")
                t = trigger or {}
                self.app.audit(
                    audit, {"pipeline": flow, **{k: t[k] for k in audited if k in t}}, actor=who
                )
        return flow, trigger, warnings

    def refuse_credentials(self, value: dict[str, Any]) -> None:
        where, red = credential_in(value), self.app.redactor
        if where is None and red.redact_value(value) != value:
            where = next(
                (k for k, v in value.items() if red.redact_value({k: v}) != {k: v}), "text"
            )
        if where is not None:
            raise HTTPException(
                422,
                f"{where!r} looks like a password or a key. It would be stored in the pipeline"
                " file, so it wasn't saved. Add it in Settings instead.",
            )
