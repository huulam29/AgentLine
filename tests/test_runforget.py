"""Deleting a run (spec 029): plant a marker wherever a run can hold text, then look everywhere."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, costs, feedback, paths, review, runforget, triage
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.issues import IssueStore
from agentline.pipeline import build_pipeline, parse_spec
from agentline.registry import RunRequest, RunResult
from agentline.runtitles import RunIndex

MARK = "Zebrafink-7731"
SPEC = """\
version: 1
name: letters
start: { node: write, input: text }
nodes:
  write: { type: agent, runner: fake, prompt: "go {{payload.text}}", out: letter }
  approve: { type: gate, in: [letter], prompt: "ok? {{letter}}" }
edges: [write -> approve]
"""


class Fake:
    name = "fake"
    output: Any = f"Dear {MARK}"
    attach: Any = None

    async def run(self, req: RunRequest) -> RunResult:
        return RunResult(output=self.output, cost_usd=0.25)


class World:
    def __init__(self, tmp: Path) -> None:
        self.db = paths.home() / "l.db"
        self.db.parent.mkdir(parents=True, exist_ok=True)
        self.app = App(SqliteLedger(self.db), backoff_base=0)
        registry = default_registry()
        self.fake = Fake()
        registry.add_runner(self.fake)
        self.app.register_pipeline(build_pipeline(parse_spec(SPEC), registry))
        (tmp / "p").mkdir()
        self.client = TestClient(create_server(self.app, [], pipelines_dir=tmp / "p", token=""))

    def run(self, text: str = "hi", *, done: bool = True, key: str | None = None) -> str:
        run = str(self.app.submit_sync("letters", {"text": text}, dedupe_key=key).run_id)
        asyncio.run(self.app.worker(concurrency=2).run_until_idle())
        if done:
            body = {"node": "approve", "comment": f"fine, {text}"}
            assert self.client.post(f"/api/runs/{run}/approve", json=body).status_code == 200
        RunIndex(self.app).catch_up()
        return run

    def delete(self, *runs: str) -> Any:
        r = self.client.post("/api/runs/delete", json={"runs": list(runs)})
        assert r.status_code == 200, r.text
        return r.json()

    def places(self, needle: str = MARK) -> list[str]:
        """Where the text still is: tables, then files (the raw database file too)."""
        self.app.ledger.compact()  # type: ignore[attr-defined]
        conn = sqlite3.connect(self.db)
        found = [t[:80] for t in conn.iterdump() if needle in t]
        conn.close()
        for f in paths.home().rglob("*"):
            if f.is_file() and needle.encode() in f.read_bytes():
                found.append(f.relative_to(paths.home()).as_posix())
        return found


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    yield world
    world.app.ledger.close()


def test_nothing_of_the_run_is_left(w: World) -> None:
    w.fake.output = {"text": f"Dear {MARK}", "long": MARK * 20_000}  # stored as a file
    run = w.run(MARK)
    c = w.client
    c.patch(f"/api/runs/{run}", json={"title": f"About {MARK}", "pinned": True})
    c.post(f"/api/runs/{run}/feedback", json={"rating": "down", "comment": f"not {MARK}"})
    with w.app.ledger.tx() as tx:
        tx.add_run_message(run, "user", f"hello {MARK}")
    IssueStore().ensure("run", run, title=MARK, seen_at=1, detail=MARK)
    triage.TriageStore().save(
        {"id": "t" + "0" * 12, "run": run, "summary": MARK, "created_at": 1.0}
    )
    review.ReviewStore().save({"id": review.review_id(run), "run": run, "summary": MARK})
    before = w.places()
    assert any(p.startswith("artifacts/") for p in before) and len(before) > 8, before

    assert w.delete(run) == {"deleted": [run], "skipped": []}
    assert w.places() == []
    assert run not in feedback.read_pending()
    assert c.get(f"/api/runs/{run}").status_code == 404
    assert c.get(f"/api/runs/{run}/journal").status_code == 404
    assert c.get("/api/runs/search").json()["runs"] == []
    assert c.get("/api/runs").json()["runs"] == []
    assert c.get("/api/runs/latest").json()["runs"] == []
    assert c.get("/api/approvals/history").json() == []
    assert w.delete(run)["skipped"][0]["reason"] == "There is no such run."


def test_costs_numbers_and_the_audit_log_still_count_it(w: World) -> None:
    first, second = w.run("a"), w.run("b")
    spent = costs.report(w.app)["month_usd"]
    w.delete(first)
    assert costs.report(w.app)["month_usd"] == pytest.approx(spent) and spent == pytest.approx(0.5)
    [row] = w.client.get("/api/runs/search").json()["runs"]
    assert (row["id"], row["number"]) == (second, 2)
    assert w.client.get("/api/runs/search?q=%231").json()["runs"] == []
    log = {a.action: a for a in w.app.audit_log(first)}
    assert log["approve"].detail == {"gate": "approve#1", "execution_id": ANY, "via": "app"}
    assert log["run-delete"].detail == {"flow": "letters", "number": 1}


class _Any:
    def __eq__(self, other: object) -> bool:
        return True


ANY = _Any()


def test_an_output_another_run_has_stays(w: World) -> None:
    w.fake.output = "same words " * 20_000
    a, b = w.run("a"), w.run("b")
    w.delete(a)
    assert w.app.result(b, "write") == w.fake.output
    w.delete(b)
    assert not [p for p in paths.artifacts_dir().rglob("*") if p.is_file()]


def test_it_does_not_start_again(w: World) -> None:
    run = w.run(key="folder:invoices:abc")
    w.delete(run)
    again = w.app.submit_sync("letters", {"text": "hi"}, dedupe_key="folder:invoices:abc")
    assert not again.created


def test_only_an_ended_run(w: World) -> None:
    run = w.run(MARK, done=False)
    out = w.delete(run, "nope")
    assert out["deleted"] == [] and "hasn't ended" in out["skipped"][0]["reason"]
    assert w.client.get(f"/api/runs/{run}").status_code == 200
    asyncio.run(w.app.cancel(run))
    with w.app.ledger.tx() as tx:  # cancelled while a worker is still on a step
        x = tx.list_executions(run)[0]
        tx.update_execution(x.id, status="running")
    assert "still stopping" in w.delete(run)["skipped"][0]["reason"]


def test_files_left_by_a_crash_go_at_the_next_start(w: World) -> None:
    w.fake.output = MARK * 20_000
    run = w.run()
    with pytest.MonkeyPatch.context() as mp:  # not `undo()`: that also ends the temporary home
        mp.setattr(runforget, "finish", lambda app: 0)  # killed right after the commit
        w.delete(run)
    assert len(w.places()) == 1
    assert runforget.finish(w.app) == 1
    assert w.places() == [] and runforget.finish(w.app) == 0


def test_a_file_stored_again_meanwhile_stays(w: World) -> None:
    w.fake.output = "again " * 40_000
    run = w.run()
    with pytest.MonkeyPatch.context() as mp:  # not `undo()`: that also ends the temporary home
        mp.setattr(runforget, "finish", lambda app: 0)
        w.delete(run)
    later = w.run()
    runforget.finish(w.app)
    assert w.app.result(later, "write") == w.fake.output


def test_a_list_row_loses_its_data_and_is_not_retried(w: World) -> None:
    from agentline.ledger.base import Batch, BatchRow

    run = w.run(MARK)
    now = time.time()
    with w.app.ledger.tx() as tx:
        b = Batch(id="l1", flow="letters", title="Customers", state="active", at_once=1,
                  created_by="me", columns=["Name"], shared={}, active_since=now, created_at=now,
                  updated_at=now)  # fmt: skip
        tx.insert_batch(b, [BatchRow("l1", 1, "started", cells=[MARK], payload={"n": MARK})])
        tx.update_batch_row("l1", 1, run_id=run)
    w.delete(run)
    assert w.places() == []
    with w.app.ledger.read() as tx:
        [row] = tx.list_batch_rows("l1")
    assert (row.state, row.cells, row.run_id) == ("left-out", [""], None)
    assert row.note == "Its run was deleted."
    assert w.client.get("/api/lists/l1").status_code == 200
