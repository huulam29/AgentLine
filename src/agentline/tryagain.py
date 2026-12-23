"""Try again with feedback (phase 72): after a person rejects a run, start a NEW run of the same
pipeline with the same input plus what they said, so the AI step can do better.

The new run's payload is the old one with one more field, `feedback` (a string). A pipeline's
prompts read it when present, inside an optional block, so a first run renders nothing:

    {{#payload.feedback?}}
    ## Feedback on an earlier try
    {{payload.feedback}}
    {{/payload.feedback?}}

`feedback` is never listed among the fields the Start run form asks for
(`pipeline.start.payload_fields`). A second try keeps the earlier feedback and adds the new one.
This differs from `App.retry`, which keeps the run and asks the same step again with the same
inputs (shown as "Ask again without changes").
"""

from __future__ import annotations

from typing import Any

from agentline.errors import ValidationError

FEEDBACK_FIELD = "feedback"
LOOK_BACK = 50  # runs searched for the one a run was tried again from


def rejection(app: Any, run_id: str) -> dict[str, Any]:
    """{node, by, comment} of the run's latest rejection (from the audit log, else the gate's
    message); raises ValidationError for a missing run or one that wasn't rejected."""
    with app.ledger.read() as tx:
        run = tx.get_run(run_id)
        if run is None:
            raise ValidationError(f"no run {run_id}")
        if run.status != "rejected":
            raise ValidationError(
                f"run {run_id} is {run.status}, not rejected: only a rejected run can be tried"
                " again with feedback"
            )
        audit = [a for a in tx.list_audit(run_id) if a.action == "reject"]
        gates = [x for x in tx.list_executions(run_id) if x.status == "rejected"]
    if audit:
        a = audit[-1]
        return {"node": a.node_id, "by": a.actor, "comment": str(a.detail.get("comment") or "")}
    gate = gates[-1] if gates else None
    text = str((gate.error if gate else run.error) or "")
    _, _, comment = text.partition(": ")
    return {"node": gate.node_id if gate else None, "by": None, "comment": comment.strip()}


def feedback_text(rej: dict[str, Any], typed: str | None = None) -> str:
    """What the AI step is told: what the person typed now, else the rejection's reason."""
    words = (typed if typed is not None else rej.get("comment") or "").strip()
    if words:
        return words
    return "The last result was rejected without a reason. Try a different, better answer."


def payload_with_feedback(payload: Any, feedback: str) -> dict[str, Any]:
    """The old payload plus `feedback` (earlier feedback kept, the newest last)."""
    if not isinstance(payload, dict):
        raise ValidationError(
            "this run's input isn't a set of named fields, so feedback can't be added to it;"
            " start a new run instead"
        )
    out = dict(payload)
    old = str(out.get(FEEDBACK_FIELD) or "").strip()
    out[FEEDBACK_FIELD] = f"{old}\n\nThen: {feedback}" if old and old != feedback else feedback
    return out


def try_again(app: Any, run_id: str, feedback: str | None = None) -> dict[str, Any]:
    """Start the new run (refused like any start when this computer isn't set up:
    preflight.SetupNeeded). Returns {run_id, previous_run, feedback}."""
    from agentline import preflight

    rej = rejection(app, run_id)
    run = app.get_run(run_id)
    text = feedback_text(rej, feedback)
    payload = payload_with_feedback(run.payload, text)
    sub = preflight.submit_sync(app, run.flow, payload)
    return {"run_id": sub.run_id, "previous_run": run_id, "pipeline": run.flow, "feedback": text}


def _is_try_of(payload: dict[str, Any], earlier: Any) -> bool:
    """`payload` is `earlier` plus newer feedback (what `payload_with_feedback` makes)."""
    if not isinstance(earlier, dict):
        return False
    new, old = dict(payload), dict(earlier)
    said = str(new.pop(FEEDBACK_FIELD, "") or "")
    before = str(old.pop(FEEDBACK_FIELD, "") or "").strip()
    return new == old and said != before and (not before or said.startswith(f"{before}\n\nThen: "))


def compare_with(app: Any, run_id: str) -> dict[str, Any] | None:
    """The run worth comparing this one with, as a run list row plus `why`: `tried-again` (this run
    is a second try of that one) or `previous` (the run before it of the same pipeline). None when
    there is no earlier run. Nothing records what a run was tried again from, so it is found by its
    input among the last `LOOK_BACK` runs before it."""
    from agentline import runtitles

    with app.ledger.read() as tx:
        run = tx.get_run(run_id)
        if run is None:
            raise ValidationError(f"no run {run_id}")
        before = (run.created_at, run.id)
        rows = tx.search_runs(flow=run.flow, archived=None, before=before, limit=LOOK_BACK)
        if not rows:
            return None
        hit, why = rows[0], "previous"
        if isinstance(run.payload, dict) and run.payload.get(FEEDBACK_FIELD):
            for row in rows:
                earlier = tx.get_run(row.id)
                if earlier is not None and _is_try_of(run.payload, earlier.payload):
                    hit, why = row, "tried-again"
                    break
        return {**runtitles.row_dict(app, tx, hit), "why": why}
