"""Run titles, search text and tidying up (agentline.runtitles, spec 013)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from agentline import App, SqliteLedger
from agentline import runtitles as rt
from agentline.errors import ValidationError
from agentline.redact import Redactor

SECRET = "fake-secret-value-123456"


@pytest.mark.parametrize(
    ("value", "title"),
    [
        ({"title": "Travel over plan", "summary": "x"}, "Travel over plan"),
        ({"Subject": " **Hello**  there ", "n": 1}, "Hello there"),
        ({"name": "0123456789abcdef0123"}, ""),
        ({"summary": "# Office move\n\nWe move."}, "Office move"),
        ({"summary": "We move.", "points": []}, ""),
        ("## Weekly report ##\ntext", "Weekly report"),
        ("just text", ""),
        ([1, 2], ""),
        (None, ""),
    ],
)
def test_result_title(value: Any, title: str) -> None:
    assert rt.result_title(value) == title


@pytest.mark.parametrize(
    ("payload", "title"),
    [
        ({"text": "\n---\n- First thing\nsecond"}, "First thing"),
        (
            {"text": "Team, travel is running 18% over plan. " + "More words follow here. " * 5},
            "Team, travel is running 18% over plan",
        ),
        (
            {"text": "Hi Anna,\n\nCan we move the visit to Friday?"},
            "Can we move the visit to Friday?",
        ),
        ({"text": "Hi, can you help?"}, "Hi, can you help?"),
        ({"issue_key": "PROJ-7"}, "PROJ-7"),
        ({"issue": {"key": "PROJ-7", "fields": {"summary": "Fix login"}}}, "PROJ-7 Fix login"),
        ({"file": "orders.csv"}, "orders.csv"),
        ({"text": "## Title\n\nOffice move\n\n## Summary\n\nIn March."}, "Office move"),
        ({"text": "Title"}, "Title"),
        ({"text": "## station.jpg\n\nCITY RAIL\n18.40"}, "CITY RAIL"),
        ({"feedback": "too long", "text": "Hi there"}, "Hi there"),
        ({"url": "https://example.com/a"}, ""),
        ({"n": 3}, ""),
        ({}, ""),
        (None, ""),
    ],
)
def test_input_title(payload: Any, title: str) -> None:
    assert rt.input_title(payload) == title


def test_shorten_cuts_between_words_and_fold_drops_accents_and_case() -> None:
    t = rt.shorten("word " * 40)
    assert len(t) <= rt.TITLE_MAX and t.endswith("word…")
    assert rt.fold("  Café\nĐà Nẵng ") == "cafe da nang"


def test_parse_query() -> None:
    q = rt.parse_query("Café  travel #23 travel")
    assert q.words == ("cafe", "travel") and q.number == 23
    assert rt.parse_query("  ") == rt.Query()


@pytest.fixture
def app(tmp_path: Path) -> App:
    app = App(
        SqliteLedger(tmp_path / "l.db"),
        backoff_base=0.0,
        redactor=Redactor({"DEMO_TOKEN": SECRET}),
        artifact_root=tmp_path / "artifacts",
    )
    flow = app.flow("sum-up")

    @flow.step("write", max_attempts=1)
    async def write(ctx: Any, inputs: Any) -> Any:
        if ctx.payload.get("boom"):
            raise ValidationError("no")
        return {"title": ctx.payload.get("as", ""), "summary": "the harbour report " + SECRET}

    return app


def go(app: App, payload: dict[str, Any]) -> str:
    sub = app.submit_sync("sum-up", payload)
    asyncio.run(app.worker().run_until_idle())
    return sub.run_id


def ids(found: dict[str, Any]) -> list[str]:
    return [r["id"] for r in found["runs"]]


def test_input_title_before_the_fill_result_title_after(app: App) -> None:
    run_id = go(app, {"text": "The input line", "as": "Harbour news"})
    (row,) = rt.search(app)["runs"]
    assert row["title"] == "The input line" and row["number"] == 1
    before = app.get_run(run_id)
    assert rt.RunIndex(app).step() == 1
    (row,) = rt.search(app)["runs"]
    assert row["title"] == "Harbour news" and row["named"] is False
    assert app.get_run(run_id) == before  # updated_at included
    for q in ("HARBOUR news", "input line", "sum up", "#1", run_id):
        assert ids(rt.search(app, q)) == [run_id], q
    assert ids(rt.search(app, "harbour boat")) == [] and ids(rt.search(app, "#2")) == []


def test_the_answer_the_form_requires_names_the_run(app: App) -> None:
    from agentline.builtins import default_registry
    from agentline.pipeline import build_pipeline, parse_spec

    text = """\
version: 1
name: asked
start: { fields: { letter: { label: L, required: true }, about: { label: A } } }
nodes: { ok: { type: gate, prompt: "ok?" } }
edges: []
"""
    app.register_pipeline(build_pipeline(parse_spec(text), default_registry()))
    sub = app.submit_sync("asked", {"about": "Only a side note", "letter": "Your parking permit"})
    rt.RunIndex(app).step()
    with app.ledger.read() as tx:
        run = tx.get_run(sub.run_id)
        assert run is not None and rt.derive(app, tx, run)[0] == "Your parking permit"


def test_secrets_are_redacted_before_the_text_is_cut(app: App) -> None:
    near = "x" * (rt.TITLE_MAX - 12)
    run_id = go(app, {"text": f"{near} {SECRET} tail"})
    rt.RunIndex(app).step()
    rt.edit_run(app, run_id, actor="ann", title=f"{'y' * (rt.NAME_MAX - 12)} {SECRET}")
    with app.ledger.read() as tx:
        rows = [dict(r) for r in tx.c.execute("SELECT * FROM run_info")]  # type: ignore[attr-defined]
        audit = str(tx.list_audit(run_id))
    for part in (SECRET, SECRET[:10]):
        assert part not in str(rows) and part not in audit


def test_filling_is_bounded_and_newest_first(app: App) -> None:
    runs = [go(app, {"text": f"run {i}"}) for i in range(5)]
    index = rt.RunIndex(app)
    assert index.step(limit=2) == 2
    assert rt.search(app)["catching_up"] is True
    assert ids(rt.search(app, "run")) == [runs[4], runs[3]]
    assert index.step(limit=2) == 2 and index.step(limit=2) == 1 and index.step(limit=2) == 0
    assert rt.search(app)["catching_up"] is False
    newer = go(app, {"text": "run six"})
    assert index.step(limit=2) == 1 and ids(rt.search(app, "six")) == [newer]


def test_a_run_that_cannot_be_read_does_not_block_the_rest(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = go(app, {"text": "a"})

    def broken(*_: Any) -> Any:
        raise RuntimeError("bad")

    monkeypatch.setattr(rt, "derive", broken)
    index = rt.RunIndex(app)
    assert index.step() == 1 and index.step() == 0
    assert ids(rt.search(app, run_id)) == [run_id]


def test_pages_do_not_repeat_or_skip(app: App) -> None:
    runs = [go(app, {"text": str(i)}) for i in range(5)]
    rt.edit_run(app, runs[2], actor="ann", pinned=True)
    first = rt.search(app, limit=2)
    assert [r["id"] for r in first["pinned"]] == [runs[2]] and first["pipelines"] == ["sum-up"]
    second = rt.search(app, limit=2, cursor=first["next_cursor"])
    assert ids(first) + ids(second) == [runs[4], runs[3], runs[1], runs[0]]
    assert second["next_cursor"] is None and second["pinned"] == []
    assert [r["number"] for r in second["runs"]] == [2, 1]
    with pytest.raises(ValidationError):
        rt.search(app, cursor="nonsense")


def test_edit_run_names_who_did_it_and_leaves_the_run_alone(app: App) -> None:
    run_id = go(app, {"text": "auto"})
    rt.RunIndex(app).step()
    before = app.get_run(run_id)
    row = rt.edit_run(app, run_id, actor="ann", title="  Café   plan ", pinned=True, archived=True)
    assert (row.title, row.archived, row.pinned_at is not None) == ("Café plan", True, True)
    rt.edit_run(app, run_id, actor="ann", archived=True)  # nothing new: no audit row
    assert ids(rt.search(app)) == [] and ids(rt.search(app, "cafe", archived=True)) == [run_id]
    assert app.get_run(run_id) == before
    rows = [(a.actor, a.action) for a in app.audit_log(run_id)]
    assert rows == [("ann", "rename_run"), ("ann", "pin_run"), ("ann", "archive_run")]
    row = rt.edit_run(app, run_id, actor="ann", title="", archived=False)
    assert row.title is None and rt.title_of(row) == "auto" and not row.archived
    with pytest.raises(ValidationError, match="no run"):
        rt.edit_run(app, "nope", actor="ann", title="x")


def test_only_ended_runs_can_be_archived(app: App) -> None:
    done = go(app, {"text": "a"})
    going = app.submit_sync("sum-up", {"text": "b"}).run_id
    with app.ledger.tx() as tx:
        tx.update_run(going, status="waiting")
    with pytest.raises(ValidationError, match="waiting"):
        rt.edit_run(app, going, actor="ann", title="kept out", archived=True)
    with app.ledger.read() as tx:
        assert tx.get_run_info(going) is None  # all or nothing
    out = rt.archive_runs(app, [done, going, "nope", done], True, actor="ann")
    assert out["changed"] == [done] and [s["id"] for s in out["skipped"]] == [going, "nope"]
    assert rt.archive_runs(app, [done], False, actor="ann")["changed"] == [done]
    with pytest.raises(ValidationError, match="at most"):
        rt.archive_runs(app, [str(i) for i in range(rt.MAX_ARCHIVE + 1)], True, actor="ann")


def test_a_retried_run_leaves_the_archive(app: App) -> None:
    run_id = go(app, {"boom": True})
    rt.edit_run(app, run_id, actor="ann", archived=True)
    assert ids(rt.search(app)) == []
    asyncio.run(app.retry(run_id, actor="ann"))
    assert ids(rt.search(app)) == [run_id]


def test_catch_up_for_the_command_line(app: App) -> None:
    run_id = go(app, {"text": "alpha"})
    assert rt.RunIndex(app).catch_up() is True
    assert ids(rt.search(app, "alpha")) == [run_id]


def test_a_run_that_ends_by_saving_is_named_after_what_it_saved(tmp_path: Path) -> None:
    from agentline.builtins import default_registry
    from agentline.config import Config
    from agentline.pipeline import build_pipeline, parse_spec

    spec = parse_spec(
        """\
version: 1
name: digest
nodes:
  write: { type: action, uses: shell.run, with: { cmd: "echo '# News'", idempotent: true } }
  ok: { type: gate, prompt: "Save it?" }
  save: { type: action, uses: file.save, with: { content: "{{write}}", name: N.md }, in: [write] }
edges: [write -> ok -> save]
"""
    )
    app = App(SqliteLedger(tmp_path / "l.db"), artifact_root=tmp_path / "artifacts")
    app.register_pipeline(build_pipeline(spec, default_registry(), Config()))

    async def go() -> str:
        sub = await app.submit("digest", {})
        await app.worker().run_until_idle()
        await app.approve(sub.run_id, actor="ann", via="cli")
        await app.worker().run_until_idle()
        return sub.run_id

    run = app.get_run(asyncio.run(go()))
    assert run.status == "done"
    with app.ledger.read() as tx:
        steps = rt.result_steps(app, run, tx.list_executions(run.id))
    assert [x.node_id for x in steps] == ["write"]
