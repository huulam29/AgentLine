"""The results of several runs as one spreadsheet (spec 037, Runs > Select > Save as table)."""

from __future__ import annotations

import contextlib
import time
from collections.abc import Sequence
from typing import Any

from agentline import runtitles, tables
from agentline.errors import ValidationError
from agentline.lists import _cell, column_words
from agentline.words import shown_name

MAX_RUNS = 500


def _is_table(v: Any) -> bool:
    """A list of rows with plain fields (an empty one too)."""
    return isinstance(v, list) and all(
        isinstance(r, dict) and r and not any(isinstance(c, dict) for c in r.values()) for r in v
    )


def _shared_table(results: Sequence[dict[str, Any]]) -> str | None:
    """The one field that is a table in every result (empty in some, not in all)."""
    names = [{k for k, v in r.items() if _is_table(v) and v} for r in results]
    found = set().union(*names)
    if len(found) != 1:
        return None
    [name] = found
    return name if all(_is_table(r.get(name)) for r in results) else None


def spreadsheet(app: Any, ids: Sequence[str]) -> dict[str, Any]:
    """`{name, csv, left_out}`: every row of the results' table when they all have the same one,
    else one row per run. `left_out`: how many runs have no finished result."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        raise ValidationError("Tick the runs first.")
    if len(wanted) > MAX_RUNS:
        raise ValidationError(f"At most {MAX_RUNS} runs at a time.")
    found: list[tuple[Any, str, dict[str, Any]]] = []
    with app.ledger.read() as tx:
        for rid in wanted:
            run = tx.get_run(rid)
            if run is None or run.status != "done":
                continue
            row = tx.run_row(rid)
            title = runtitles.row_dict(app, tx, row).get("title") if row else ""
            for x in runtitles.result_steps(app, run, tx.list_executions(rid))[:1]:
                with contextlib.suppress(Exception):  # e.g. an artifact file someone deleted
                    v = runtitles.shown_result(app, tx, run, x)
                    found.append(
                        (run, str(title or ""), v if isinstance(v, dict) else {"result": v})
                    )
    if not found:
        raise ValidationError("None of these runs has a finished result.")
    found.sort(key=lambda f: f[0].created_at)
    flows = {run.flow for run, _, _ in found}
    table = _shared_table([v for _, _, v in found])
    fields: dict[str, None] = {}
    for _, _, v in found:
        for r in v[table] if table else [v]:
            fields |= dict.fromkeys(r)
    body = []
    for run, title, v in found:
        lead = [title, time.strftime("%Y-%m-%d", time.localtime(run.created_at))]
        if len(flows) > 1:
            lead.insert(1, shown_name(app, run.flow))
        for r in v[table] if table else [v]:
            body.append([*lead, *(_cell(r.get(f)) for f in fields)])
    head = ["Run", *(["Pipeline"] if len(flows) > 1 else []), "Started", *map(column_words, fields)]
    name = shown_name(app, next(iter(flows))) if len(flows) == 1 else "Results"
    return {
        "name": name,
        "csv": tables.csv_text([head, *body]),
        "left_out": len(wanted) - len(found),
    }
