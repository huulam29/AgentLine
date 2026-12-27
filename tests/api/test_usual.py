"""What a run usually takes (phase 126): working time only, from the last finished runs."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.live import LivePipelines
from agentline.usual import _covered

FLOW = """\
version: 1
name: two-ways
nodes:
  a: { type: action, uses: shell.run, with: { cmd: "echo a" }, out: a }
  b: { type: action, uses: shell.run, with: { cmd: "echo b" }, out: b }
  ok: { type: gate, in: [a, b], prompt: OK? }
edges:
  - a -> ok
  - b -> ok
"""


@pytest.fixture
def c(tmp_path: Path) -> tuple[TestClient, App]:
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "two-ways.yaml").write_text(FLOW)
    app = App(SqliteLedger(tmp_path / "l.db"))
    assert not LivePipelines(app, tmp_path / "p", None).reload()["problems"]
    return TestClient(create_server(app, [], pipelines_dir=tmp_path / "p")), app


def finished(app: App, seconds: float, usd: float) -> str:
    """A done run: a works `seconds`, b half of that at the same time, the approval a day."""
    run_id = app.submit_sync("two-ways", {}).run_id
    asyncio.run(app.worker(poll_interval=0.01).run_until_idle())
    asyncio.run(app.approve(run_id, actor="me"))
    asyncio.run(app.worker(poll_interval=0.01).run_until_idle())
    took = {"a": seconds, "b": seconds / 2, "ok": 86400.0}
    with app.ledger.tx() as tx:
        for x in tx.list_executions(run_id):
            tx.update_execution(x.id, started_at=1000.0, finished_at=1000.0 + took[x.node_id])
        tx.add_cost(run_id, tx.list_executions(run_id)[0].id, 1, usd, "")
        assert tx.get_run(run_id).status == "done"
    return run_id


def test_median_of_the_last_runs_without_waiting(c: tuple[TestClient, App]) -> None:
    client, app = c
    info = lambda: client.get("/api/runs/start-info?pipeline=two-ways").json()["usual"]  # noqa: E731
    finished(app, 20, 0.01)
    finished(app, 40, 0.03)
    assert info() is None  # two runs say too little
    finished(app, 400, 0.02)
    assert info() == {"runs": 3, "seconds": 40.0, "usd": 0.02, "steps": {"a": 40.0, "b": 20.0}}


def test_a_going_run_says_it_and_an_ended_one_doesnt(c: tuple[TestClient, App]) -> None:
    client, app = c
    ids = [finished(app, 20, 0.0) for _ in range(3)]
    new = app.submit_sync("two-ways", {}).run_id
    assert client.get(f"/api/runs/{new}").json()["usual"]["steps"]["a"] == 20.0
    assert client.get(f"/api/runs/{ids[0]}").json()["usual"] is None


def test_overlapping_work_counts_once() -> None:
    assert _covered([(0, 10), (5, 12), (6, 7), (20, 21)]) == 13
    assert _covered([]) == 0
