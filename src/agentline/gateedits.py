"""Edit before approving (spec 028): a person corrects what an AI step wrote, and approves that.

The corrected value is stored as a new artifact and becomes the step's output, in the transaction
that approves the gate, so the steps after it read it and never anything in between. The AI's
version stays in the store; a lineage link with direction `edited` says what replaced it.
"""

from __future__ import annotations

import json
from typing import Any

from agentline.errors import ValidationError
from agentline.ledger.base import ArtifactLink, Execution, LedgerTx, Run

MAX_CHARS = 1_000_000  # what the page shows whole (api/runs.py cuts longer ones)
EDITED = "edited"  # the link's direction


def _feeding(app: Any, tx: LedgerTx, run: Run, gate: Execution) -> dict[str, tuple[Any, Execution]]:
    """`{step: (its spec, its latest execution)}` for the AI steps that lead into the gate or whose
    output it names, when they are done and wrote one value."""
    from agentline.graph import parse_input

    try:
        graph = app.graph(run.flow, run)
    except Exception:  # deleted since
        return {}
    spec = graph.meta.get("spec")
    node = graph.nodes.get(gate.node_id)
    if spec is None or node is None:
        return {}
    steps = {e.src for e in graph.in_edges(gate.node_id)}
    for name in node.inputs:
        steps |= set(graph.producers(parse_input(name)[0]))
    out: dict[str, tuple[Any, Execution]] = {}
    for x in tx.list_executions(run.id):  # oldest first: the latest iteration wins
        n = spec.nodes.get(x.node_id)
        if x.node_id in steps and n is not None and n.type == "agent" and not n.for_each:
            out[x.node_id] = (n, x)
    return {k: (n, x) for k, (n, x) in out.items() if x.status == "done" and x.result_ref}


def editable(app: Any, tx: LedgerTx, run: Run, gate: Execution) -> dict[str, str]:
    """`{step: hash of its output}` for what can be corrected at this waiting gate."""
    out = {}
    for step, (_, x) in _feeding(app, tx, run, gate).items():
        meta = app.scheduler.artifacts.meta(tx, x.result_ref)
        if meta is not None and meta.size <= MAX_CHARS:
            out[step] = x.result_ref
    return out


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "yes or no"
    if isinstance(value, (int, float)):
        return "a number"
    return {str: "text", list: "a list", dict: "fields"}.get(type(value), "empty")


def _check(n: Any, step: str, old: Any, new: Any) -> None:
    from agentline.pipeline import schema

    if n.output_schema is not None:
        if errors := schema.validate(new, n.output_schema):
            raise ValidationError(f"Your edit of {step} doesn't fit: {'; '.join(errors[:3])}")
    elif _kind(old) != _kind(new):
        raise ValidationError(f"Your edit of {step} must stay {_kind(old)}.")


def apply(
    app: Any, tx: LedgerTx, run_id: str, gate: Execution, edits: dict[str, dict[str, Any]], who: str
) -> list[str]:
    """Make each `{step: {value, hash?}}` that step's output; the steps that changed. Raises before
    or while writing: the caller's transaction then keeps nothing."""
    run = tx.get_run(run_id)
    if run is None:
        raise ValidationError(f"no run {run_id}")
    store, now = app.scheduler.artifacts, app.scheduler.clock()
    may = editable(app, tx, run, gate)
    feeding = _feeding(app, tx, run, gate)
    changed = []
    for step, edit in edits.items():
        if step not in may:
            raise ValidationError(f"What {step} wrote can't be edited at this approval.")
        n, x = feeding[step]
        if edit.get("hash") not in (None, x.result_ref):
            raise ValidationError(f"{step} has a newer result. Look at it before you approve.")
        old, new = store.load(tx, x.result_ref), app.redactor.redact_value(edit.get("value"))
        if new == old:
            continue
        if len(json.dumps(new, ensure_ascii=False)) > MAX_CHARS:
            raise ValidationError(f"Your edit of {step} is too long.")
        _check(n, step, old, new)
        art = store.put_json(tx, new)
        detail = {**x.detail, EDITED: {"by": who, "at": now, "from": x.result_ref}}
        if EDITED in x.detail:  # edited at an earlier approval: the AI's own version stays named
            detail[EDITED]["from"] = x.detail[EDITED]["from"]
        if not tx.update_execution(
            x.id, expect_status="done", expect_epoch=x.lease_epoch, result_ref=art.hash,
            detail=detail,
        ):  # fmt: skip
            raise ValidationError(f"{step} changed meanwhile. Look at it before you approve.")
        name = app.graph(run.flow, run).nodes[step].out_name
        tx.add_artifact_link(
            ArtifactLink(
                run_id=run_id, execution_id=x.id, node_id=step, iteration=x.iteration, name=name,
                hash=art.hash, direction=EDITED, at=now, source_execution_id=gate.id,
            )
        )  # fmt: skip
        changed.append(step)
    return changed
