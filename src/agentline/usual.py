"""What a run of a pipeline usually takes (phase 126): the median working time and cost of its last
finished runs, and of each step. Time a run spends waiting (for a person, a chat answer, an event)
isn't working time. Steps that work side by side count once."""

from __future__ import annotations

import contextlib
import statistics
import time
from typing import Any

FROM_RUNS = 3  # fewer say too little
LOOK_AT = 12
KEEP_S = 60.0  # a page asks again every second while a run works
_WAITS = frozenset({"gate", "wait", "chat"})


def usual(app: Any, flow: str) -> dict[str, Any] | None:
    """`{runs, seconds, usd, steps: {step: seconds}}`, or None with fewer than `FROM_RUNS`."""
    with app.ledger.read() as tx:
        rows = tx.search_runs(flow=flow, statuses=("done",), archived=None, limit=LOOK_AT)
        if len(rows) < FROM_RUNS:
            return None
        execs, costs = [], []
        for r in rows:
            xs = tx.list_executions(r.id)
            if any(x.detail.get("kept_from") for x in xs):
                continue  # it did only a part of the work (tryagain.kept_steps)
            execs.append(xs)
            costs.append(float(run.cost_usd or 0) if (run := tx.get_run(r.id)) else 0.0)
    if len(execs) < FROM_RUNS:
        return None
    waits = _waiting_steps(app, flow)
    totals: list[float] = []
    steps: dict[str, list[float]] = {}
    for xs in execs:
        spans = []
        per_step: dict[str, float] = {}
        for x in xs:
            if x.node_id in waits or x.detail.get("kind") in _WAITS:
                continue
            if x.started_at and x.finished_at and x.finished_at >= x.started_at:
                spans.append((float(x.started_at), float(x.finished_at)))
                took = float(x.finished_at) - float(x.started_at)
                per_step[x.node_id] = max(per_step.get(x.node_id, 0.0), took)
        totals.append(_covered(spans))
        for node, took in per_step.items():
            steps.setdefault(node, []).append(took)
    return {
        "runs": len(execs),
        "seconds": round(statistics.median(totals), 1),
        "usd": round(statistics.median(costs), 6) if costs else 0.0,
        "steps": {
            n: round(statistics.median(ts), 1) for n, ts in steps.items() if len(ts) >= FROM_RUNS
        },
    }


def _waiting_steps(app: Any, flow: str) -> set[str]:
    with contextlib.suppress(Exception):  # deleted since, or written in Python
        spec = app.graph(flow).meta.get("spec")
        return {n for n, s in spec.nodes.items() if s.type in _WAITS}
    return set()


def _covered(spans: list[tuple[float, float]]) -> float:
    """Seconds in which at least one step worked."""
    total, end = 0.0, float("-inf")
    for a, b in sorted(spans):
        if b > end:
            total += b - max(a, end)
            end = b
    return total


class Usual:
    """`usual`, read at most once a minute per pipeline."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self._kept: dict[str, tuple[float, dict[str, Any] | None]] = {}

    def of(self, flow: str) -> dict[str, Any] | None:
        now = time.monotonic()
        at, value = self._kept.get(flow, (float("-inf"), None))
        if now - at > KEEP_S:
            value = usual(self.app, flow)
            self._kept[flow] = (now, value)
        return value
