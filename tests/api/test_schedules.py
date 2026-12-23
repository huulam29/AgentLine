"""Schedules API: list, preview, set, pause, resume, turn off (spec 014)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, history
from agentline.api.server import create_server
from agentline.ledger.base import Run
from agentline.live import LivePipelines
from agentline.schedules import ScheduleState, scheduled

FORM = """\
# my digest
version: 1
name: digest
description: A digest   # shown on the card

nodes:
  a: { type: action, uses: shell.run, with: { cmd: "echo {{payload.topic}}" } }
edges: []
"""
TEXT = (
    FORM.replace("name: digest", "name: words")
    .replace("{{payload.topic}}", "hi")
    .replace("nodes:", "start: { input: text }\nnodes:")
)
HOOK = FORM.replace("name: digest", "name: hook").replace(
    "nodes:", "trigger: { type: webhook, source: github, event: pull_request }\nnodes:"
)
ODD = FORM.replace("name: digest", "name: odd").replace(
    "nodes:",
    'trigger:\n  type: schedule\n  schedule: "0 8 1,15 * *"   # paydays\n'
    "  timezone: Europe/Berlin\n"
    "nodes:",
)


@pytest.fixture
def c(tmp_path: Path) -> tuple[TestClient, Path, App]:
    root = tmp_path / "pipelines"
    root.mkdir()
    for name, text in (("digest", FORM), ("words", TEXT), ("hook", HOOK), ("odd", ODD)):
        (root / f"{name}.yaml").write_text(text)
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.redactor.add("MY_TOKEN", "correct-horse-battery")
    return TestClient(create_server(app, [], pipelines_dir=root)), root, app


WEEKDAYS = {"cron": "0 8 * * 1-5", "timezone": "America/Chicago"}


def test_set_keeps_the_file_and_records_it(c: tuple[TestClient, Path, App]) -> None:
    client, root, app = c
    body = {**WEEKDAYS, "input": {"topic": "news", "pipeline": "x"}, "catchup": "latest"}
    r = client.put("/api/schedules/digest", json=body)
    assert r.status_code == 200, r.text
    s = r.json()["schedule"]
    assert s["sentence"] == "Every weekday at 8:00 AM, Chicago time"
    assert s["choice"] == {"kind": "weekdays", "time": "08:00"} and len(s["next"]) == 3
    text = (root / "digest.yaml").read_text()
    assert text == FORM.replace(
        "\nnodes:",
        "\ntrigger:\n  type: schedule\n  schedule: 0 8 * * 1-5\n  timezone: America/Chicago\n"
        "  input: {topic: news}\n\nnodes:",
    ).replace("card\n\ntrigger", "card\ntrigger")
    [row] = [a for a in app.audit_log() if a.action == "schedule.set"]
    assert row.detail["pipeline"] == "digest" and row.actor
    assert "news" not in json.dumps(row.detail)
    if history.available():
        commits = client.get("/api/history?name=digest").json()["commits"]
        assert commits[0]["message"] == "schedule of digest"


def test_what_is_left_out_keeps_its_value(c: tuple[TestClient, Path, App]) -> None:
    client, _, _ = c
    client.put(
        "/api/schedules/digest",
        json={**WEEKDAYS, "input": {"topic": "news"}, "catchup": "none", "enabled": False},
    )
    s = client.put("/api/schedules/digest", json={"cron": "0 9 * * *"}).json()["schedule"]
    assert (s["timezone"], s["catchup"], s["input"]) == (
        "America/Chicago", "none", {"topic": "news"},
    )  # fmt: skip
    assert s["enabled"] is False and s["next"] == []
    s = client.put("/api/schedules/digest", json={"cron": "0 9 * * *", "input": None}).json()
    assert s["schedule"]["input"] is None


def test_an_odd_schedule_is_shown_and_kept_as_written(c: tuple[TestClient, Path, App]) -> None:
    client, root, _ = c
    s = client.get("/api/schedules/odd?hour12=false").json()["schedule"]
    assert s["choice"] is None
    assert s["sentence"] == "Every month on the 1st and 15th at 08:00, Berlin time"
    r = client.put("/api/schedules/odd", json={"cron": s["cron"], "input": {"topic": "pay"}})
    assert r.status_code == 200 and r.json()["warnings"] == []
    assert 'schedule: "0 8 1,15 * *"   # paydays' in (root / "odd.yaml").read_text()


def test_pause_resume_and_turn_off(c: tuple[TestClient, Path, App]) -> None:
    client, root, app = c
    before = (root / "odd.yaml").read_text()
    s = client.post("/api/schedules/odd/pause").json()["schedule"]
    assert s["enabled"] is False and s["next"] == [] and s["sentence"]
    assert "enabled: false" in (root / "odd.yaml").read_text()
    s = client.post("/api/schedules/odd/resume").json()["schedule"]
    assert s["enabled"] is True and s["next"]
    assert (root / "odd.yaml").read_text() == before
    r = client.delete("/api/schedules/odd").json()
    assert r["starts"] == "manual" and r["schedule"] is None
    assert "trigger" not in (root / "odd.yaml").read_text()
    assert client.delete("/api/schedules/odd").status_code == 409
    assert client.post("/api/schedules/odd/pause").status_code == 409
    actions = [a.action for a in app.audit_log()]
    assert {"schedule.pause", "schedule.resume", "schedule.off"} <= set(actions)


def test_replacing_another_start_needs_a_yes(c: tuple[TestClient, Path, App]) -> None:
    client, root, _ = c
    assert client.get("/api/schedules/hook").json()["starts_from"] == "when GitHub sends an event"
    r = client.put("/api/schedules/hook", json=WEEKDAYS)
    assert r.status_code == 409 and "starts when GitHub sends an event" in r.json()["detail"]
    assert (root / "hook.yaml").read_text() == HOOK
    r = client.put("/api/schedules/hook", json={**WEEKDAYS, "replace": True})
    assert r.status_code == 200 and "github" not in (root / "hook.yaml").read_text()


def test_a_text_pipeline_needs_its_text(c: tuple[TestClient, Path, App]) -> None:
    client, _, _ = c
    r = client.put("/api/schedules/words", json=WEEKDAYS)
    assert r.status_code == 422 and "starts from a text" in r.json()["detail"]
    r = client.put("/api/schedules/words", json={**WEEKDAYS, "input": {"text": "The news"}})
    assert r.status_code == 200 and r.json()["start"]["input"] == "text"


@pytest.mark.parametrize(
    "value",
    [{"password": "hunter2"}, {"topic": "sk-FAKEfakeFAKEfake1234"},
     {"topic": "it is correct-horse-battery"}],
)  # fmt: skip
def test_credentials_are_refused(c: tuple[TestClient, Path, App], value: dict[str, Any]) -> None:
    client, root, _ = c
    r = client.put("/api/schedules/digest", json={**WEEKDAYS, "input": value})
    assert r.status_code == 422 and "looks like a password or a key" in r.json()["detail"]
    assert next(iter(value.values())) not in r.text and "correct-horse" not in r.text
    assert (root / "digest.yaml").read_text() == FORM


def test_preview(c: tuple[TestClient, Path, App]) -> None:
    client, _, _ = c

    def preview(cron: str, **kw: str) -> dict[str, Any]:
        r = client.get("/api/schedules/preview", params={"cron": cron, **kw})
        assert r.status_code == 200
        return r.json()

    p = preview("0 17 * * *", timezone="America/Chicago", hour12="false")
    assert p["ok"] and p["sentence"] == "Every day at 17:00, Chicago time" and len(p["next"]) == 3
    assert "five parts" in preview("hello")["error"]
    assert "timezone" in preview("0 8 * * *", timezone="Mars/Base")["error"]
    assert "never run" in preview("0 8 30 2 *")["error"]
    assert preview("5,17 3 * * *")["sentence"] is None
    assert client.put("/api/schedules/digest", json={"cron": "0 8 30 2 *"}).status_code == 422


def test_list(c: tuple[TestClient, Path, App]) -> None:
    client, _, _ = c
    client.put("/api/schedules/digest", json={**WEEKDAYS, "enabled": False})
    client.put("/api/schedules/hook", json={"cron": "* * * * *", "replace": True})
    rows = client.get("/api/schedules").json()["schedules"]
    assert [r["pipeline"] for r in rows] == ["hook", "odd", "digest"]  # soonest first, paused last
    assert rows[0]["setup"]["status"] == "ready" and rows[0]["last_run"] is None
    assert client.get("/api/schedules/nope").status_code == 404
    assert client.get("/api/schedules/..%2Fx").status_code in (400, 404)


def test_the_running_engine_follows_and_never_goes_back(tmp_path: Path) -> None:
    root = tmp_path / "pipelines"
    root.mkdir()
    (root / "digest.yaml").write_text(FORM)
    app = App(SqliteLedger(tmp_path / "l.db"))
    live = LivePipelines(app, root, None)
    client = TestClient(create_server(app, live, pipelines_dir=root))
    ScheduleState().reconcile([], ["digest"], datetime.now(UTC))
    client.put("/api/schedules/digest", json={**WEEKDAYS, "input": {"topic": "news"}})
    [sp] = scheduled(live)
    assert sp.enabled and sp.input == {"topic": "news"}
    ScheduleState().reconcile([sp], [], datetime.now(UTC))
    assert sp.since is not None and (datetime.now(UTC) - sp.since).total_seconds() < 5
    client.post("/api/schedules/digest/pause")
    assert not scheduled(live)[0].enabled


def test_failures_in_a_row(c: tuple[TestClient, Path, App]) -> None:
    client, _, app = c

    n = 0

    def runs(*statuses: str) -> dict[str, Any]:  # oldest first
        nonlocal n
        with app.ledger.tx() as tx:
            for s in statuses:
                n += 1
                key = None if s == "by hand" else f"schedule:odd:{n}"
                run = Run(f"r{n}", "odd", "h", {}, s if key else "done", key)
                run.created_at = run.updated_at = n
                tx.insert_run(run)
        [row] = client.get("/api/schedules").json()["schedules"]
        return row["last_run"]

    assert runs("dead", "done", "dead")["failed_in_a_row"] == 1
    assert runs("dead", "by hand", "dead", "running")["failed_in_a_row"] == 3
    assert runs("done")["failed_in_a_row"] == 0
