"""A rejected approval is an outcome, not a failure (phase 69).

The gate and the run end `rejected`; nothing treats that as a failure: no triage, no Problem,
no review signal, not a failure in Insights. Retry asks again. Old databases, where a rejection
was stored as `dead`, still read."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from agentline import App, RunStatus, SqliteLedger
from agentline.pipeline import build_pipeline, parse_spec
from agentline.states import (
    TERMINAL_EXEC,
    TERMINAL_RUN,
    ExecStatus,
    InvalidTransition,
    check_exec_transition,
    derive_run_status,
)

from .fakes import World, make_registry

E = ExecStatus

GATED = """\
name: gated
nodes:
  ok: { type: gate, prompt: "Ship?" }
  deploy: { type: action, uses: env.deploy, with: { env: eod } }
edges:
  - ok -> deploy
"""


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    world = World()
    ledger = SqliteLedger(tmp_path / "l.db")
    app = App(ledger, backoff_base=0)
    app.register_pipeline(build_pipeline(parse_spec(GATED), make_registry(world)))
    app.world = world  # type: ignore[attr-defined]
    yield app
    ledger.close()


def drain(app: App) -> None:
    asyncio.run(app.worker(concurrency=2).run_until_idle())


def rejected_run(app: App, comment: str = "too long") -> str:
    sub = app.submit_sync("gated", {})
    drain(app)
    asyncio.run(app.reject(sub.run_id, actor="alice", comment=comment))
    return sub.run_id


# -- the state machine ----------------------------------------------------------------------
def test_states() -> None:
    assert RunStatus.REJECTED == "rejected" and E.REJECTED == "rejected"
    assert RunStatus.REJECTED in TERMINAL_RUN and E.REJECTED in TERMINAL_EXEC
    check_exec_transition(E.WAITING, E.REJECTED)
    check_exec_transition(E.REJECTED, E.READY)  # retry asks again
    check_exec_transition(E.DEAD, E.READY)
    with pytest.raises(InvalidTransition):
        check_exec_transition(E.REJECTED, E.DONE)
    with pytest.raises(InvalidTransition):
        check_exec_transition(E.REJECTED, E.CANCELLED)  # terminal: cancel leaves it


def test_derive_run_status() -> None:
    assert derive_run_status([E.DONE, E.REJECTED, E.PENDING], True) == RunStatus.REJECTED
    assert derive_run_status([E.REJECTED, E.RUNNING], True) == RunStatus.REJECTED
    assert derive_run_status([E.REJECTED, E.DEAD], True) == RunStatus.DEAD  # a failure wins
    assert derive_run_status([E.DEAD, E.DONE], True) == RunStatus.DEAD


# -- the engine -------------------------------------------------------------------------------
def test_reject_ends_rejected_and_retry_asks_again(app: App) -> None:
    run_id = rejected_run(app)
    run = app.get_run(run_id)
    assert run is not None and run.status == "rejected"
    assert run.error == "Rejected by alice: too long"
    by_node = {x.node_id: x for x in app.executions(run_id)}
    assert by_node["ok"].status == "rejected" and by_node["ok"].finished_at
    assert "deploy" not in by_node  # never created (as with the old dead path)
    assert app.world.deploys == []  # type: ignore[attr-defined]
    drain(app)  # nothing to do: the run stays rejected
    assert app.get_run(run_id).status == "rejected"  # type: ignore[union-attr]
    assert asyncio.run(app.retry(run_id, actor="alice")) == 1
    drain(app)
    assert app.get_run(run_id).status == "waiting"  # type: ignore[union-attr]
    asyncio.run(app.approve(run_id, actor="alice"))
    drain(app)
    assert app.get_run(run_id).status == "done"  # type: ignore[union-attr]


def test_cli_exit_code_and_next_step(app: App) -> None:
    from agentline.cli import view

    run_id = rejected_run(app, "")
    run = app.get_run(run_id)
    assert run is not None and run.error == "Rejected by alice"
    assert f"agentline runs retry {run_id}" in view.next_steps(run, app.executions(run_id))


# -- the consumers: none of them sees a failure --------------------------------------------
def test_no_triage_no_problem_no_review_signal(app: App, tmp_path: Path) -> None:
    from agentline import review, triage
    from agentline.api.runs import node_counts, run_dict
    from agentline.issues import IssueStore

    run_id = rejected_run(app)
    store = triage.TriageStore(tmp_path / "triage")
    assert triage.find_failures(app, store, 0.0) == []
    run = app.get_run(run_id)
    assert run is not None
    issues = IssueStore(tmp_path / "issues")
    assert issues.sync([], [run_dict(run)]) == {"created": 0, "reopened": 0}
    sig = review.signals(app, run_id, triage_store=store)
    assert sig is not None and sig["gate_rejections"][0]["node"] == "ok"
    assert sig["trouble"] == 0 and not review.has_signals(sig)
    assert run_dict(run)["terminal"] is True
    counts = node_counts(app.executions(run_id), [])
    assert counts["ok"]["rejected"] == 1 and counts["ok"]["failed"] == 0


def test_insights_count_rejected_apart(app: App) -> None:
    from agentline import metrics

    rejected_run(app)
    sub = app.submit_sync("gated", {})
    drain(app)
    asyncio.run(app.approve(sub.run_id, actor="alice"))
    drain(app)
    out = metrics.insights(app, days=1)
    f = out["pipelines"][0]
    assert (f["runs"], f["done"], f["dead"], f["rejected"]) == (2, 1, 0, 1)
    assert f["success_rate"] == 1.0  # the rejection is neither a success nor a failure
    assert f["rejections"] == 1
    day = out["by_day"][-1]
    assert (day["done"], day["failed"], day["rejected"]) == (1, 0, 1)
    assert metrics.run_metrics(app, sub.run_id) is not None


def test_chat_link_says_who_rejected(app: App) -> None:
    from agentline.runchat import _notes_due

    run_id = rejected_run(app)
    run = app.get_run(run_id)

    class _N:
        id = "intake"

    notes = _notes_due(app, run, None, _N(), set())  # type: ignore[arg-type]
    assert [(k, t) for _, k, t in notes] == [
        ("rejected", "ok: Rejected by alice: too long"),
        ("rejected", "The run was rejected."),
    ]


# -- old data -------------------------------------------------------------------------------
def test_an_old_database_with_dead_rejections_still_reads(app: App, tmp_path: Path) -> None:
    """Before phase 69 a rejection ended the gate and the run `dead` ("gate ok rejected by
    alice: ..."). No migration: status is plain text with no CHECK constraint; old rows stay
    dead, still read, still retry, and Insights still count them as rejections."""
    from agentline import metrics

    run_id = rejected_run(app)
    app.ledger.close()
    db = sqlite3.connect(tmp_path / "l.db")
    old = "gate ok rejected by alice: too long"
    db.execute("UPDATE executions SET status='dead', error=? WHERE status='rejected'", (old,))
    db.execute("UPDATE runs SET status='dead', error=? WHERE id=?", (f"ok#1: {old}", run_id))
    db.commit()
    db.close()
    ledger = SqliteLedger(tmp_path / "l.db")
    app2 = App(ledger, backoff_base=0)
    app2.register_pipeline(build_pipeline(parse_spec(GATED), make_registry(World())))
    try:
        run = app2.get_run(run_id)
        assert run is not None and run.status == "dead"
        with ledger.read() as tx:
            assert [r.id for r in tx.list_runs("dead", 10)] == [run_id]
        assert metrics.insights(app2, days=1)["pipelines"][0]["rejections"] == 1
        assert asyncio.run(app2.retry(run_id)) == 1
        asyncio.run(app2.worker().run_until_idle())
        assert app2.get_run(run_id).status == "waiting"  # type: ignore[union-attr]
    finally:
        ledger.close()
