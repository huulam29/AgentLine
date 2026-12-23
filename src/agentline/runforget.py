"""Delete a run for good (spec 029): its input, results and everything written about it.

What stays is that it ran, when, how it ended, what it cost and who did what (ledger.forget).
The order makes a crash harmless: the records kept as files first (the run is then still whole
and can be deleted again), the ledger in one transaction, then the large outputs' files, which
`finish` removes at the next start if this didn't get to it."""

from __future__ import annotations

import contextlib
import logging
import time
from collections.abc import Sequence
from typing import Any

from agentline.errors import ValidationError
from agentline.ledger.base import LedgerTx
from agentline.states import TERMINAL_RUN

log = logging.getLogger("agentline.runs")
MAX_RUNS = 200


def _cant(tx: LedgerTx, run_id: str) -> str | None:
    run = tx.get_run(run_id)
    if run is None:
        return "There is no such run."
    if run.status not in TERMINAL_RUN:
        return "This run hasn't ended. Finish or cancel it first."
    if any(x.status == "running" for x in tx.list_executions(run_id)):
        return "A step of this run is still stopping. Try again in a moment."
    if any(run_id in str(j.payload) for j in tx.list_jobs("running", 1000)):
        return "An AI check of this run is still going. Try again in a moment."
    return None


def _drop_records(run_id: str) -> None:
    """What the engine keeps about a run in files: its Problem, analysis, review and probes."""
    from agentline import feedback, issues, review, triage
    from agentline.incidents import IncidentStore

    problems = issues.IssueStore()
    if rec := problems.by_source().get(issues.source_key("run", run_id)):
        problems.delete(int(rec["number"]))
    analyses = triage.TriageStore()
    for t in analyses.list(run_id, limit=10_000):
        analyses.delete(str(t["id"]))
    reviews = review.ReviewStore()
    if (path := reviews._path(review.review_id(run_id))).exists():
        path.unlink()
    crashes = IncidentStore()
    for i in crashes.list(10_000):
        full = crashes.get(str(i["id"])) or {}
        if run_id in str(full.get("context") or ""):
            crashes.delete(str(i["id"]))
    feedback.clear_pending(run_id, 1 << 62)


def forget(app: Any, run_ids: Sequence[str], *, actor: str) -> dict[str, Any]:
    """Delete runs: `{deleted: [ids], skipped: [{id, reason}]}`."""
    if len(run_ids) > MAX_RUNS:
        raise ValidationError(f"at most {MAX_RUNS} runs at a time")
    deleted: list[str] = []
    skipped: list[dict[str, str]] = []
    for run_id in dict.fromkeys(run_ids):
        with app.ledger.read() as tx:
            why = _cant(tx, run_id)
        if why is None:
            _drop_records(run_id)
            with app.ledger.tx() as tx:
                why = _cant(tx, run_id)  # retried, or deleted by someone else, meanwhile
                if why is None:
                    row = tx.run_row(run_id)
                    tx.forget_run(run_id, time.time())
                    detail = {"flow": row.flow, "number": row.number} if row else {}
                    tx.add_audit(actor, "run-delete", run_id, None, detail)
        if why is not None:
            skipped.append({"id": run_id, "reason": why})
            continue
        _drop_records(run_id)  # a loop may have written one just before
        deleted.append(run_id)
        log.info("run %s deleted by %s", run_id, actor)
    if deleted:
        finish(app)
    return {"deleted": deleted, "skipped": skipped}


def finish(app: Any) -> int:
    """Remove the files of deleted runs' large outputs. Holds the write lock, so a run that
    produces the same content meanwhile stores it again afterwards."""
    with app.ledger.read() as tx:
        if not tx.forgotten_files():
            return 0
    n = 0
    with app.ledger.tx() as tx:
        for run_id, hashes in tx.forgotten_files().items():
            left = False
            for h in hashes:
                try:
                    app.scheduler.artifacts.file_path(h).unlink()
                    n += 1
                except FileNotFoundError:
                    pass
                except OSError as e:  # open in another program: the next start tries again
                    left = True
                    log.warning("couldn't remove an output of deleted run %s: %s", run_id, e)
            if not left:
                tx.forgotten_done(run_id)
    with contextlib.suppress(Exception):
        app.ledger.compact()
    return n
