"""Run a list: one pipeline started once per row (spec 021, phase 89).

A list and its rows live in the ledger (`batches`, `batch_rows`). `ListRunner`, a loop in `serve`,
keeps up to `at_once` of a list's runs going and holds no state of its own: a row's run is created
in the transaction that marks the row started, so a kill at any point leaves every row with one
run or none. Runs that wait for a person don't take a place, so a list never stands still because
nobody has approved yet; runs that wait for a provider's usage limit do.

A list pauses itself, with a sentence that says why, when the monthly budget is used up, the
pipeline lost its setup, or `FAILURES` runs in a row failed.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import mean
from typing import Any

from agentline import costs, plainvalue, preflight, runtitles, tables
from agentline.errors import ValidationError
from agentline.ids import new_id
from agentline.ledger.base import Batch, BatchRow, Execution, LedgerTx, Run
from agentline.pipeline.start import form, input_kind, payload_fields
from agentline.states import TERMINAL_RUN
from agentline.tables import MAX_ROWS
from agentline.textfiles import MAX_CHARS

log = logging.getLogger(__name__)

AT_ONCE, MAX_AT_ONCE = 3, 10
FAILURES = 5  # in a row: something is wrong with all of them, stop spending
IDLE_S = 2.0
ESTIMATE_RUNS, ESTIMATE_FROM = 10, 3
MAX_PROBLEMS = 50  # shown
WORKING = ("pending", "running", "failed")  # "failed" tries again by itself
NEEDS_YOU = ("waiting", "needs-review")
_CELL = 160  # of a cell on the list's page
_NAME = 80  # a first cell this short names its row's result


@dataclass
class Wanted:
    """What someone wants to run: the rows as read, a header row too."""

    pipeline: str
    rows: list[list[str]]
    header: bool
    mapping: dict[str, int] | None = None  # question -> column; None: match the names
    shared: dict[str, Any] = field(default_factory=dict)  # the same answer for every row


@dataclass
class Checked:
    questions: list[dict[str, Any]]
    columns: list[str]
    mapping: dict[str, int]
    cells: list[list[str]]
    payloads: list[dict[str, Any] | None]  # None: this row can't run
    problems: list[dict[str, Any]]  # {row (1 = first), text}
    missing: list[str]  # required questions no column and no shared answer covers


def list_id_of(run: Run) -> str | None:
    """The list that started the run, from its dedupe key (`list:<list>:<row>`)."""
    kind, _, rest = (run.dedupe_key or "").partition(":")
    return rest.partition(":")[0] if kind == "list" else None


# -- checking -----------------------------------------------------------------------------------
def questions_of(app: Any, pipeline: str) -> list[dict[str, Any]]:
    """What a run of the pipeline asks for, as `{name, kind, label?, required, choices?}`."""
    if pipeline not in app.flow_names():
        raise ValidationError(f"There is no pipeline {pipeline!r} any more.")
    spec = app.graph(pipeline).meta.get("spec")
    kind = "json" if spec is None else input_kind(spec)
    if kind == "chat":
        raise ValidationError(
            "This pipeline starts with a conversation, so it can't run a list. Pick another one."
        )
    given = form(spec) if spec is not None else []
    if kind == "text":
        one = next((q for q in given if q["name"] == "text"), {"label": "Your text"})
        return [{"kind": "long", "required": True, **one, "name": "text"}]
    if spec is None:
        return given
    have = {q["name"] for q in given}
    rest = dict.fromkeys(p.split(".")[0] for p in payload_fields(spec))
    given += [{"name": n, "kind": "text", "required": False} for n in rest if n not in have]
    if not given:
        raise ValidationError("This pipeline asks for nothing, so every row would do the same.")
    return given


def check(app: Any, w: Wanted) -> Checked:
    questions = questions_of(app, w.pipeline)
    if not w.rows:
        raise ValidationError("Add some rows first.")
    columns = tables.columns_of(w.rows, w.header)
    names = {q["name"] for q in questions}
    if w.mapping is None:
        mapping = tables.match(questions, columns)
    else:
        mapping = {n: i for n, i in w.mapping.items() if n in names and 0 <= i < len(columns)}
    shared = {n: v for n, v in w.shared.items() if n in names and n not in mapping and _given(v)}
    label = {q["name"]: str(q.get("label") or q["name"].replace("_", " ")) for q in questions}
    missing = [
        label[q["name"]]
        for q in questions
        if q.get("required") and q["name"] not in mapping and q["name"] not in shared
    ]
    cells = [list(r) + [""] * (len(columns) - len(r)) for r in (w.rows[1:] if w.header else w.rows)]
    payloads: list[dict[str, Any] | None] = []
    problems: list[dict[str, Any]] = []
    for n, row in enumerate(cells, 1):
        own: dict[str, Any] = {}
        wrong: list[str] = []
        for q in questions:
            if q["name"] not in mapping:
                continue
            value, why = tables.convert(q, row[mapping[q["name"]]])
            if why:
                wrong.append(f"{label[q['name']].rstrip('?: ')}: {why}.")
            elif value is None and q.get("required"):
                wrong.append(f"{label[q['name']].rstrip('?: ')}: this is empty.")
            elif value is not None:
                own[q["name"]] = value
        if not wrong and mapping and not own:
            wrong.append("This row is empty.")
        problems += [{"row": n, "text": t} for t in wrong]
        payloads.append(None if wrong else own)
    return Checked(questions, columns, mapping, cells, payloads, problems, missing)


def _given(v: Any) -> bool:
    return v is not None and v != "" and v != []


def preview(app: Any, w: Wanted) -> dict[str, Any]:
    c = check(app, w)
    ready = sum(p is not None for p in c.payloads)
    return {
        "questions": c.questions,
        "columns": c.columns,
        "mapping": c.mapping,
        "rows": len(c.cells),
        "ready": ready,
        "problems": c.problems[:MAX_PROBLEMS],
        "more_problems": max(0, len(c.problems) - MAX_PROBLEMS),
        "missing": c.missing,
        "max_rows": MAX_ROWS,
        "estimate": estimate(app, w.pipeline, ready),
        "stopped_by": _refusal(c, ready) or _over_budget(app),
        "setup": preflight.status(preflight.for_flow(app, w.pipeline)),
    }


def _refusal(c: Checked, ready: int) -> str | None:
    if c.missing:
        words = " and ".join(f"\u201c{m}\u201d" for m in c.missing)
        return f"Pick a column or give an answer for {words}."
    if not c.mapping:
        return "Pick the column to use. Without one, every run would do the same."
    if not ready:
        return "No row can run yet. See what is wrong below."
    if ready > MAX_ROWS:
        return f"A list has at most {MAX_ROWS} rows, and this has {ready:,}. Split it in parts."
    return None


def estimate(app: Any, pipeline: str, n: int) -> dict[str, Any] | None:
    """What `n` runs may cost, from this pipeline's last runs; None with too few of them."""
    with app.ledger.read() as tx:
        past = tx.flow_costs(pipeline, ESTIMATE_RUNS)
    if len(past) < ESTIMATE_FROM or not n:
        return None
    return {"usd": round(mean(past) * n, 4), "each": round(mean(past), 6), "from_runs": len(past)}


def _over_budget(app: Any) -> str | None:
    limit = costs.read_budget().get("monthly_usd")
    if not limit:
        return None
    month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with app.ledger.read() as tx:
        spent = tx.cost_since(month.timestamp())
    if spent < float(limit):
        return None
    return (
        f"This month's budget is used up (${spent:.2f} of ${float(limit):.2f})."
        " Raise it under More > Costs, then go on."
    )


# -- what people do ------------------------------------------------------------------------------
def start(
    app: Any,
    w: Wanted,
    *,
    actor: str,
    title: str = "",
    at_once: int = AT_ONCE,
    leave_out: bool = False,
    request_key: str | None = None,
) -> tuple[str, bool]:
    """(list id, created). `leave_out`: start without the rows that have a problem. The same
    `request_key` finds the first list, also after a retry of the request."""
    if request_key:
        with app.ledger.read() as tx:
            if (b := tx.get_batch_by_key(request_key)) is not None:
                return b.id, False
    c = check(app, w)
    bad = {p["row"]: p["text"] for p in reversed(c.problems)}
    if why := _refusal(c, len(c.cells) - len(bad)):
        raise ValidationError(why)
    if bad and not leave_out:
        raise ValidationError(
            f"{_count(len(bad), 'row')} can't run (row {min(bad)}: {bad[min(bad)]})"
            " Fix them, or start without them."
        )
    if why := _over_budget(app):
        raise ValidationError(why)
    preflight.require_ready(app, w.pipeline)
    now, red = time.time(), app.redactor.redact_value
    shared = {k: v for k, v in w.shared.items() if k not in c.mapping and _given(v)}
    known = {q["name"] for q in c.questions}
    b = Batch(
        id=new_id("l"),
        flow=w.pipeline,
        title=runtitles.shorten(red(" ".join(title.split())), runtitles.NAME_MAX)
        or _count(len(c.cells) - len(bad), "row"),
        state="active",
        at_once=max(1, min(at_once, MAX_AT_ONCE)),
        created_by=actor,
        columns=red(c.columns),
        shared=red({k: v for k, v in shared.items() if k in known}),
        request_key=request_key,
        active_since=now,
        created_at=now,
        updated_at=now,
    )
    rows = [
        BatchRow(
            b.id,
            n,
            "left-out" if p is None else "queued",
            cells=red(cells),
            payload=red(p or {}),
            note=red(bad.get(n)),
            queued_by=actor,
        )
        for n, (cells, p) in enumerate(zip(c.cells, c.payloads, strict=True), 1)
    ]
    with app.ledger.tx() as tx:
        if not tx.insert_batch(b, rows):  # the same request, a moment earlier
            found = tx.get_batch_by_key(request_key or "")
            assert found is not None
            return found.id, False
        tx.add_audit(actor, "list-start", detail={"list": b.id, "flow": b.flow, "rows": len(rows)})
    return b.id, True


def _get(tx: LedgerTx, list_id: str) -> Batch:
    if (b := tx.get_batch(list_id)) is None:
        raise ValidationError(f"no list {list_id}")
    return b


def pause(app: Any, list_id: str, *, actor: str) -> None:
    with app.ledger.tx() as tx:
        b = _get(tx, list_id)
        if b.state == "stopped":
            raise ValidationError("This list was stopped.")
        if tx.update_batch(list_id, expect_state="active", state="paused",
                           paused_because="person", note=None):  # fmt: skip
            tx.add_audit(actor, "list-pause", detail={"list": list_id})


def _go(tx: LedgerTx, list_id: str) -> None:
    tx.update_batch(
        list_id, state="active", paused_because=None, note=None, active_since=time.time()
    )


def _may_go(app: Any, list_id: str) -> None:
    with app.ledger.read() as tx:
        b = _get(tx, list_id)
    if b.state == "stopped":
        raise ValidationError("This list was stopped. Start a new one with the rows you need.")
    questions_of(app, b.flow)  # it still exists
    preflight.require_ready(app, b.flow)
    if why := _over_budget(app):
        raise ValidationError(why)


def resume(app: Any, list_id: str, *, actor: str) -> None:
    _may_go(app, list_id)
    with app.ledger.tx() as tx:
        if _get(tx, list_id).state == "paused":
            _go(tx, list_id)
            tx.add_audit(actor, "list-resume", detail={"list": list_id})


def stop(app: Any, list_id: str, *, actor: str) -> None:
    """Nothing more starts. Runs that have started go on; they can be cancelled one by one."""
    with app.ledger.tx() as tx:
        if _get(tx, list_id).state == "stopped":
            return
        tx.update_batch(list_id, state="stopped", paused_because=None, note=None)
        for r in tx.list_batch_rows(list_id):
            if r.state == "queued" and r.run_id is None:
                tx.update_batch_row(list_id, r.idx, state="left-out", note="The list was stopped.")
            elif r.state == "queued":
                tx.update_batch_row(list_id, r.idx, state="started")
        tx.add_audit(actor, "list-stop", detail={"list": list_id})


def retry_failed(app: Any, list_id: str, *, actor: str) -> int:
    """Queue the rows whose run failed again; they start as there is room."""
    _may_go(app, list_id)
    with app.ledger.tx() as tx:
        _get(tx, list_id)
        failed = [
            r
            for r in tx.list_batch_rows(list_id)
            if r.state == "started" and r.run_status == "dead"
        ]
        for r in failed:
            tx.update_batch_row(list_id, r.idx, state="queued", queued_by=actor)
        if failed:
            _go(tx, list_id)
            tx.add_audit(actor, "list-retry", detail={"list": list_id, "rows": len(failed)})
    return len(failed)


# -- the loop ------------------------------------------------------------------------------------
class ListRunner:
    """Starts rows as there is room; `step()` returns how many it started."""

    def __init__(self, app: Any) -> None:
        self.app = app

    def step(self) -> int:
        with self.app.ledger.read() as tx:
            due = tx.due_batches()
        n = 0
        for b in due:
            try:
                n += self._top_up(b)
            except Exception:  # one list must not stop the others
                log.exception("list %s: starting its next row failed", b.id)
        return n

    def _top_up(self, b: Batch) -> int:
        with self.app.ledger.read() as tx:
            rows = tx.list_batch_rows(b.id)
        if _working(rows) >= b.at_once:
            return 0
        if any(r.state == "started" and r.run_status == "failed" for r in rows):
            return 0  # one waits for its next try, mostly for a busy provider: don't add to it
        if why := self._why_pause(b, rows):
            because, note = why
            with self.app.ledger.tx() as tx:
                if tx.update_batch(b.id, expect_state="active", state="paused",
                                   paused_because=because, note=note):  # fmt: skip
                    log.warning("list %s paused: %s", b.id, note)
            return 0
        started = 0
        while self._start_next(b.id):
            started += 1
        return started

    def _why_pause(self, b: Batch, rows: Sequence[BatchRow]) -> tuple[str, str] | None:
        ended = sorted(
            (r for r in rows if r.state == "started" and r.run_status in TERMINAL_RUN
             and (r.run_updated_at or 0) >= b.active_since),
            key=lambda r: r.run_updated_at or 0,
        )  # fmt: skip
        last = ended[-FAILURES:]
        if len(last) == FAILURES and all(r.run_status == "dead" for r in last):
            return "failing", (
                f"The last {FAILURES} runs failed, so nothing more was started."
                " Look at one of them, fix the cause, then go on."
            )
        if b.flow not in self.app.flow_names():
            return "setup", f"The pipeline {b.flow} isn't there any more."
        if issues := preflight.for_flow(self.app, b.flow):
            return "setup", f"The pipeline needs setup: {issues[0].sentence()}"
        if why := _over_budget(self.app):
            return "budget", why
        return None

    def _start_next(self, list_id: str) -> bool:
        """One row, one transaction: the room, the run and the row's state are read and written
        together, so nothing can start twice."""
        app = self.app
        with app.ledger.tx() as tx:
            b = tx.get_batch(list_id)
            if b is None or b.state != "active":
                return False
            if _working(tx.list_batch_rows(list_id)) >= b.at_once:
                return False
            row = tx.next_batch_row(list_id)
            if row is None:
                return False
            actor = row.queued_by or b.created_by
            detail = {"list": b.id, "row": row.idx}
            if row.run_id is None:
                payload = preflight._payload(app, b.flow, {**b.shared, **row.payload})
                key = f"list:{b.id}:{row.idx}"
                run_id, created = app.scheduler.submit(tx, b.flow, payload, key)
                if created:
                    tx.add_audit(actor, "run-start", run_id, detail=detail)
            else:
                run_id = row.run_id
                run = tx.get_run(run_id)
                if run is not None and run.status == "dead":  # nobody retried it by hand
                    app.scheduler.retry_run(tx, run_id)
                    tx.add_audit(actor, "retry", run_id, detail=detail)
                    tx.add_journal(run_id, "retry", f"retry by {actor} (list)", detail=detail)
            tx.update_batch_row(list_id, row.idx, state="started", run_id=run_id)
        return True

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await asyncio.to_thread(self.step)
            except Exception:
                log.exception("starting rows of lists failed; trying again")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), IDLE_S)


def _working(rows: Sequence[BatchRow]) -> int:
    return sum(r.state == "started" and r.run_status in WORKING for r in rows)


# -- what people see -----------------------------------------------------------------------------
def _count(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _counts(groups: Sequence[tuple[str, str | None, int]]) -> dict[str, int]:
    out = dict.fromkeys(
        ("total", "done", "working", "needs_you", "failed", "rejected", "cancelled", "queued",
         "left_out"), 0,
    )  # fmt: skip
    for state, status, n in groups:
        out["total"] += n
        if state == "queued":
            out["queued"] += n
        elif state == "left-out":
            out["left_out"] += n
        elif status in WORKING:
            out["working"] += n
        elif status in NEEDS_YOU:
            out["needs_you"] += n
        elif status == "dead":
            out["failed"] += n
        elif status is not None:
            out[status] += n  # done, rejected, cancelled
    return out


def _summary(b: Batch, groups: Sequence[tuple[str, str | None, int]], usd: float) -> dict[str, Any]:
    c = _counts(groups)
    going = c["queued"] + c["working"] + c["needs_you"]
    state = b.state if b.state == "paused" and c["queued"] else "active" if going else "done"
    return {
        "id": b.id,
        "flow": b.flow,
        "title": b.title,
        "state": "stopped" if b.state == "stopped" and not going else state,
        "stopped": b.state == "stopped",
        "at_once": b.at_once,
        "paused_because": b.paused_because if state == "paused" else None,
        "note": b.note if state == "paused" else None,
        "counts": c,
        "cost_usd": usd,
        "created_by": b.created_by,
        "created_at": b.created_at,
    }


def overview(app: Any, limit: int = 50) -> list[dict[str, Any]]:
    """The newest lists with their counts."""
    with app.ledger.read() as tx:
        lists = tx.list_batches(limit)
        rows = tx.batch_counts([b.id for b in lists])
    return [
        _summary(
            b,
            [(state, status, n) for i, state, status, n, _ in rows if i == b.id],
            sum(usd for i, _, _, _, usd in rows if i == b.id),
        )
        for b in lists
    ]


def _asks(x: Execution) -> bool:
    return x.detail.get("kind") in ("gate", "chat") or (x.correlation_key or "").startswith("gate:")


def view(app: Any, list_id: str) -> dict[str, Any]:
    """A list's page: the summary, its rows, and the rows whose approval waits."""
    from agentline.scheduler import is_limit_wait

    with app.ledger.read() as tx:
        b = _get(tx, list_id)
        rows = tx.list_batch_rows(list_id)
        waiting = [
            {"row": idx, "run_id": x.run_id, "node_id": x.node_id}
            for idx, x in tx.batch_waiting(list_id)
            if _asks(x)
        ]
    out = _summary(
        b, [(r.state, r.run_status, 1) for r in rows], sum(r.run_cost or 0 for r in rows)
    )
    return {
        **out,
        "columns": b.columns,
        "shared": b.shared,
        "waiting": waiting,
        "rows": [
            {
                "row": r.idx,
                "state": r.state,
                "note": r.note,
                "cells": [runtitles.shorten(" ".join(c.split()), _CELL) for c in r.cells],
                "run_id": r.run_id,
                "status": r.run_status,
                "error": r.run_error if r.run_status == "dead" else None,
                "limit_wait": bool(r.run_status)
                and is_limit_wait(
                    Run(r.run_id or "", b.flow, "", None, r.run_status or "", error=r.run_error)
                ),
                "title": r.run_title,
            }
            for r in rows
        ],
    }


STATUS_WORDS = {
    "done": "Done",
    "dead": "Failed",
    "rejected": "Rejected",
    "cancelled": "Cancelled",
    "waiting": "Waiting for you",
    "needs-review": "Needs a decision",
    "pending": "Running",
    "running": "Running",
    "failed": "Trying again",
}


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list) and all(not isinstance(x, (dict, list)) for x in v):
        return "\n".join(map(_cell, v))
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)


def column_words(name: str) -> str:
    text = name.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:]


def _results(app: Any, list_id: str) -> tuple[Batch, list[BatchRow], dict[int, dict[str, Any]]]:
    """The list, its rows, and what each row's run made so far (redacted), by row."""
    results: dict[int, dict[str, Any]] = {}
    with app.ledger.read() as tx:
        b = _get(tx, list_id)
        rows = tx.list_batch_rows(list_id)
        for r in rows:
            if r.run_id is None or (run := tx.get_run(r.run_id)) is None:
                continue
            for x in runtitles.result_steps(app, run, tx.list_executions(run.id))[:1]:
                with contextlib.suppress(Exception):  # e.g. an artifact file someone deleted
                    v = runtitles.shown_result(app, tx, run, x)
                    results[r.idx] = v if isinstance(v, dict) else {"result": v}
    return b, rows, results


def _finished(rows: list[BatchRow], results: dict[int, dict[str, Any]]) -> list[tuple[str, Any]]:
    """(name, result) of each row that is done: a short first cell names it, else its run does."""
    out = []
    for r in rows:
        if r.run_status == "done" and (v := results.get(r.idx)) is not None:
            given = " ".join((r.cells[0] if r.cells else "").split())
            name = given if 0 < len(given) <= _NAME else (r.run_title or f"Row {r.idx}")
            out.append((name, v["result"] if list(v) == ["result"] else v))
    if not out:
        raise ValidationError("No row of this list has finished with a result yet.")
    return out


def finished(app: Any, list_id: str) -> dict[str, Any]:
    """The finished rows' results one by one, for a document of each: {title, results: [{name,
    value}]}."""
    b, rows, results = _results(app, list_id)
    done = _finished(rows, results)
    return {"title": b.title, "results": [{"name": n, "value": v} for n, v in done]}


def together(app: Any, list_id: str) -> dict[str, Any]:
    """The finished rows' results as one text, for another pipeline to go on with:
    {title, text, results, rows}. A text that is too long is refused, never cut."""
    b, rows, results = _results(app, list_id)
    done = _finished(rows, results)
    parts = [f"## {name}\n\n{plainvalue.to_text(v, 1).strip()}" for name, v in done]
    text = "\n\n".join([f"# {b.title}", *parts])
    if len(text) > MAX_CHARS:
        raise ValidationError(
            f"These results are too long together (over {MAX_CHARS:,} characters)."
            " Save them as an Excel file instead."
        )
    going = sum(r.state != "left-out" for r in rows)
    return {"title": b.title, "text": text, "results": len(done), "rows": going}


def again(app: Any, list_id: str) -> dict[str, Any]:
    """The list as it was started, to fill in Run a list with: {pipeline, title, rows (the column
    names first), mapping, shared}. Which column answered which question isn't stored: it is the
    one whose cells give the answers the rows have."""
    with app.ledger.read() as tx:
        b = _get(tx, list_id)
        stored = tx.list_batch_rows(list_id, payloads=True)
        rows = [r for r in stored if any(r.cells)]  # not the deleted ones
    if not rows:
        raise ValidationError("The rows of this list were deleted.")
    questions = questions_of(app, b.flow)
    named = tables.match(questions, b.columns)
    mapping: dict[str, int] = {}
    for q in questions:
        name = q["name"]
        had = [r for r in rows if name in r.payload]
        order = [named[name]] if name in named else []
        for i in [*order, *range(len(b.columns))]:
            if had and i not in mapping.values() and all(_gave(q, r, i) for r in had):
                mapping[name] = i
                break
    return {
        "pipeline": b.flow,
        "title": b.title,
        "rows": [b.columns, *(r.cells for r in rows)],
        "mapping": mapping,
        "shared": {k: v for k, v in b.shared.items() if k in {q["name"] for q in questions}},
    }


def _gave(q: dict[str, Any], r: BatchRow, column: int) -> bool:
    cell = r.cells[column] if column < len(r.cells) else ""
    return bool(tables.convert(q, cell)[0] == r.payload[q["name"]])


def spreadsheet(app: Any, list_id: str) -> tuple[str, list[list[str]]]:
    """(title, table): the rows as given, what became of each, and every field of its result."""
    b, rows, results = _results(app, list_id)
    fields = {f: None for v in results.values() for f in v}

    def status(r: BatchRow) -> str:
        if r.state == "queued":
            return "Not started"
        if r.state == "left-out":
            return f"Left out: {r.note}" if r.note else "Left out"
        return STATUS_WORDS.get(r.run_status or "", r.run_status or "")

    head = [*b.columns, "Status", *map(column_words, fields)]
    body = [
        [*r.cells, *[""] * (len(b.columns) - len(r.cells)), status(r),
         *(_cell(results.get(r.idx, {}).get(f)) for f in fields)]
        for r in rows
    ]  # fmt: skip
    return b.title, [head, *body]
