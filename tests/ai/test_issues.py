"""Issues: one tracked issue per problem, reopened when a fixed problem comes back."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.issues import create_issues_router
from agentline.api.server import create_server
from agentline.errors import ValidationError
from agentline.incidents import IncidentStore
from agentline.issues import IssueStore, group_of
from agentline.ledger.base import Run


def test_ensure_creates_once_and_reopens_fixed_on_recurrence(tmp_path: Path) -> None:
    s = IssueStore(tmp_path / "issues")
    a, what = s.ensure("incident", "abc", title="KeyError: x", seen_at=10)
    assert what == "created" and a["number"] == 1 and a["status"] == "open"
    assert s.ensure("incident", "abc", title="KeyError: x", seen_at=10)[1] == "unchanged"
    b, _ = s.ensure("run", "r1", title="Run r1", seen_at=5)
    assert b["number"] == 2
    s.update(1, status="in_progress")
    s.update(1, note="looks like a missing default")
    s.update(1, status="fixed", note="fixed in 1.2")
    rec, what = s.ensure("incident", "abc", title="KeyError: x", seen_at=20)
    assert what == "reopened" and rec["status"] == "open" and rec["occurrences"] == 2
    assert [h["to"] for h in rec["history"]] == ["open", "in_progress", "fixed", "open"]
    assert rec["history"][2]["note"] == "fixed in 1.2"
    assert rec["notes"][0]["text"] == "looks like a missing default"
    # won't fix stays closed when it happens again
    s.update(2, status="wont_fix")
    assert s.ensure("run", "r1", title="Run r1", seen_at=9)[0]["status"] == "wont_fix"
    assert [i["number"] for i in s.list("active", app=True)] == [1]
    assert [i["number"] for i in s.list("closed")] == [2]
    assert s.list("active") == []  # #1 is an incident's: an app problem, not on Problems
    with pytest.raises(ValidationError):
        s.update(1, status="done")
    with pytest.raises(KeyError):
        s.update(99, note="x")
    assert s.delete(2) and not s.delete(2)


def test_api_syncs_failed_runs_not_incidents(tmp_path: Path) -> None:
    incidents = IncidentStore(tmp_path / "home" / "incidents")
    app = App(SqliteLedger(tmp_path / "l.db"), incidents=incidents)
    (tmp_path / "pipelines").mkdir()
    incidents.record("worker_error", title="TypeError in step", message="bad")
    with app.ledger.tx() as tx:
        tx.insert_run(
            Run(
                id="r1",
                flow="ticket",
                flow_hash="h",
                payload={},
                status="dead",
                error="boom",
                created_at=1,
                updated_at=2,
            )
        )
        tx.insert_run(
            Run(
                id="r2",
                flow="ticket",
                flow_hash="h",
                payload={},
                status="done",
                created_at=1,
                updated_at=2,
            )
        )
    c = TestClient(create_server(app, [], pipelines_dir=tmp_path / "pipelines"))
    body = c.get("/api/issues").json()
    # the crash report is an app problem: no issue for it (it's on App reports)
    assert body["synced"] == {"created": 1, "reopened": 0}
    assert {i["source"]["kind"] for i in body["issues"]} == {"run"}
    assert body["counts"]["open"] == 1
    reports = c.get("/api/app-reports").json()["reports"]
    assert [r["summary"] for r in reports] == ["TypeError in step"]
    run_issue = next(i for i in body["issues"] if i["source"]["kind"] == "run")
    assert run_issue["source"]["ref"] == "r1" and run_issue["detail"] == "boom"
    n = run_issue["number"]
    r = c.patch(f"/api/issues/{n}", json={"status": "fixed", "note": "retried"})
    assert r.status_code == 200 and r.json()["status"] == "fixed"
    assert c.get("/api/issues?status=closed").json()["issues"][0]["number"] == n
    assert c.get("/api/issues").json()["synced"] == {"created": 0, "reopened": 0}
    # the run fails again later: the issue reopens
    with app.ledger.tx() as tx:
        tx.update_run("r1", updated_at=50)
    again = c.get("/api/issues").json()
    assert again["synced"]["reopened"] == 1 and again["counts"]["fixed"] == 0
    assert c.patch(f"/api/issues/{n}", json={"status": "nope"}).status_code == 422
    assert c.get("/api/issues/999").status_code == 404
    assert c.delete(f"/api/issues/{n}").json() == {"deleted": n}
    assert (tmp_path / "home" / "issues").is_dir()


def test_fix_request_for_a_failed_run(tmp_path: Path) -> None:
    from agentline.pipeline import build_pipeline, parse_spec
    from agentline.registry import ActionCall, Registry

    incidents = IncidentStore(tmp_path / "home" / "incidents")
    app = App(SqliteLedger(tmp_path / "l.db"), incidents=incidents, backoff_base=0.0)
    reg = Registry()

    @reg.action("boom")
    async def boom(ctx: object, call: ActionCall) -> dict[str, str]:
        raise RuntimeError("the API key was refused")

    spec = "version: 1\nname: p\nnodes:\n  a: { type: action, uses: boom, max_attempts: 1 }\n"
    app.register_pipeline(build_pipeline(parse_spec(spec, base_dir=tmp_path), reg))
    sub = app.submit_sync("p", {})
    import asyncio

    asyncio.run(app.worker(concurrency=1).run_until_idle())
    (tmp_path / "pipelines").mkdir()
    (tmp_path / "pipelines" / "p.yaml").write_text(spec)
    c = TestClient(create_server(app, [], pipelines_dir=tmp_path / "pipelines"))
    issue = next(i for i in c.get("/api/issues").json()["issues"] if i["source"]["kind"] == "run")
    fix = c.get(f"/api/issues/{issue['number']}/fix").json()
    assert fix["pipeline"] == "p" and fix["run"] == sub.run_id
    assert "the API key was refused" in fix["prompt"] and "retry action" in fix["prompt"]
    assert "Node a" in fix["prompt"] and "running -> dead" in fix["prompt"]
    assert c.get(f"/api/runs/{sub.run_id}/fix").json()["pipeline"] == "p"
    assert c.get("/api/issues/999/fix").status_code == 404


def test_failed_run_titles_use_plain_words_and_a_summary(tmp_path: Path) -> None:
    """Phase 72: no "dead" or run id in the title; the raw error stays as the detail."""
    s = IssueStore(tmp_path / "issues")
    error = "tests#1: FileNotFoundError: [Errno 2] No such file or directory: '/srv/checkouts/app'"
    runs = [
        {"id": "r1", "flow": "my-nightly-tests", "status": "dead", "error": error, "updated_at": 2},
        {"id": "r2", "flow": "ticket-to-eod", "status": "needs-review", "updated_at": 3},
    ]
    s.sync([], runs)
    by_ref = {i["source"]["ref"]: i for i in s.list()}
    one = by_ref["r1"]
    assert one["title"] == "My nightly tests failed at step tests"
    assert "dead" not in one["title"] and "r1" not in one["title"]
    assert one["summary"] == (
        "A folder or file the step needs doesn't exist on this computer: /srv/checkouts/app."
    )
    assert one["detail"] == error
    assert by_ref["r2"]["title"] == "Ticket to EOD needs your review"


def test_failed_run_summary_uses_the_local_classification(tmp_path: Path) -> None:
    s = IssueStore(tmp_path / "issues")
    error = "notify#1: PermanentError: SLACK_BOT_TOKEN is not set"
    s.sync([], [{"id": "r1", "flow": "x", "status": "dead", "error": error, "updated_at": 1}])
    assert s.list()[0]["summary"] == "The run stopped because SLACK_BOT_TOKEN is not set."


def test_an_old_dead_title_is_renamed_on_sync(tmp_path: Path) -> None:
    s = IssueStore(tmp_path / "issues")
    s.ensure("run", "r1", title="Run r1 of my-flow: dead", seen_at=5, detail="a#1: boom")
    run = {"id": "r1", "flow": "my-flow", "status": "dead", "error": "a#1: boom", "updated_at": 5}
    s.sync([], [run])
    rec = s.list()[0]
    assert rec["title"] == "My flow failed at step a" and rec["summary"] == "Boom."


def test_a_refresh_reads_the_issues_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hundreds of failed runs: each refresh read every issue again for every run (minutes)."""
    s = IssueStore(tmp_path)
    runs = [
        {"id": f"r{i}", "flow": "x", "status": "dead", "error": "boom", "updated_at": i + 1}
        for i in range(60)
    ]
    assert s.sync([], runs)["created"] == 60
    assert sorted(i["number"] for i in s.list()) == list(range(1, 61))
    reads: list[Path] = []
    read = IssueStore._read
    monkeypatch.setattr(
        IssueStore, "_read", staticmethod(lambda p: reads.append(p) or read(p))  # type: ignore[func-returns-value]
    )  # fmt: skip
    assert s.sync([], runs) == {"created": 0, "reopened": 0}
    assert len(reads) == 60


def _hourly(n: int, error: str = "boom", first: int = 0) -> list[dict[str, Any]]:
    return [
        {"id": f"{error}{i}", "flow": "x", "status": "dead", "error": error, "updated_at": i + 1}
        for i in range(first, first + n)
    ]


def test_the_same_problem_is_closed_together(tmp_path: Path) -> None:
    s = IssueStore(tmp_path)
    s.sync([], _hourly(5) + _hourly(1, "another cause"))
    groups = {group_of(i) for i in s.list("active")}
    assert len(groups) == 2
    one = next(i for i in s.list() if i["source"]["ref"] == "boom3")
    same = [i["number"] for i in s.list() if group_of(i) == group_of(one)]
    assert len(same) == 5
    s.update(one["number"], status="fixed", note="new path", same=True)
    closed = s.list("closed")
    assert sorted(i["number"] for i in closed) == sorted(same)
    assert {i["history"][-1]["note"] for i in closed} == {"new path"}
    assert len({group_of(i) for i in closed}) == 1
    # one more failure is a new row; the old ones stay closed
    s.sync([], _hourly(6) + _hourly(1, "another cause"))
    assert len(s.list("closed")) == len(same)


def test_the_api_groups_and_counts_problems(tmp_path: Path) -> None:
    app = App(SqliteLedger(tmp_path / "l.db"))
    incidents, store = IncidentStore(tmp_path / "inc"), IssueStore(tmp_path / "iss")
    web = FastAPI()
    web.include_router(create_issues_router(app, incidents, store))
    c = TestClient(web)
    store.sync([], _hourly(4))
    got = c.get("/issues").json()
    assert got["counts"]["problems"] == 1 and got["counts"]["open"] == 4
    assert len({i["group"] for i in got["issues"]}) == 1
    n = got["issues"][0]["number"]
    assert c.patch(f"/issues/{n}", json={"status": "fixed", "same": True}).status_code == 200
    got = c.get("/issues").json()
    assert got["counts"]["problems"] == 0 and got["counts"]["fixed"] == 4
    assert c.get("/issues?status=active").json()["issues"] == []


def test_the_chat_sees_repeats_once() -> None:
    from agentline.assistant import _issue_rows

    items = [
        {"number": n, "status": "open", "title": "x failed", "summary": "boom", "source": {}}
        for n in (9, 7, 3)
    ]
    assert _issue_rows(items) == [
        {"number": 9, "status": "open", "title": "x failed", "times": 3, "numbers": [9, 7, 3]}
    ]
