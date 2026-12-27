"""The `batches` and `batch_rows` tables: lists (agentline.lists, spec 021, phase 89).

One mixin serves both ledgers, like `runinfo`: the SQL is written for SQLite and `_iq` runs it,
and the JSON columns are TEXT on both, so the two can't drift."""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import fields
from typing import Any

from agentline.ledger.base import Batch, BatchRow, Execution

_BATCH_JSON = {"columns": "columns_json", "shared": "shared_json"}
_BATCH = [f.name for f in fields(Batch)]
_ROW_JSON = {"cells": "cells_json", "payload": "payload_json"}
_STORED = ("batch_id", "idx", "state", "note", "run_id", "queued_by", "cells", "payload")
_WITH_RUN = (
    "b.batch_id, b.idx, b.state, b.note, b.run_id, b.queued_by, b.cells_json,"
    " r.status AS run_status, r.error AS run_error, r.cost_usd AS run_cost,"
    " r.updated_at AS run_updated_at, COALESCE(i.title, i.auto_title) AS run_title"
)
_FROM = (
    " FROM batch_rows b LEFT JOIN runs r ON r.id = b.run_id"
    " LEFT JOIN run_info i ON i.run_id = b.run_id"
)


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _sets(changes: dict[str, Any], as_json: dict[str, str], allowed: Sequence[str]) -> Any:
    if unknown := set(changes) - set(allowed):
        raise ValueError(f"no such fields: {sorted(unknown)}")
    names = ", ".join(f"{as_json.get(k, k)} = ?" for k in changes)
    return names, [_dumps(v) if k in as_json else v for k, v in changes.items()]


def _batch(row: Any) -> Batch | None:
    if row is None:
        return None
    d = dict(row)
    return Batch(**{k: json.loads(d.pop(c)) for k, c in _BATCH_JSON.items()}, **d)


def _row(row: Any) -> BatchRow:
    d = dict(row)
    own = {k: json.loads(d.pop(c)) for k, c in _ROW_JSON.items() if c in d}
    return BatchRow(**own, **d)


class BatchOps:
    def _iq(self, sql: str, params: Sequence[Any] = ()) -> Any:
        raise NotImplementedError

    def get_execution(self, exec_id: str) -> Execution | None:
        raise NotImplementedError

    # -- lists ----------------------------------------------------------------------------
    def insert_batch(self, batch: Batch, rows: Sequence[BatchRow]) -> bool:
        names = ", ".join(_BATCH_JSON.get(n, n) for n in _BATCH)
        values = [getattr(batch, n) for n in _BATCH]
        cur = self._iq(
            f"INSERT INTO batches ({names}) VALUES ({', '.join('?' for _ in _BATCH)})"
            " ON CONFLICT DO NOTHING",
            [_dumps(v) if n in _BATCH_JSON else v for n, v in zip(_BATCH, values, strict=True)],
        )
        if cur.rowcount != 1:
            return False
        names = ", ".join(_ROW_JSON.get(n, n) for n in _STORED)
        marks = ", ".join("?" for _ in _STORED)
        for r in rows:
            self._iq(
                f"INSERT INTO batch_rows ({names}) VALUES ({marks})",
                [_dumps(getattr(r, n)) if n in _ROW_JSON else getattr(r, n) for n in _STORED],
            )
        return True

    def get_batch(self, batch_id: str) -> Batch | None:
        return _batch(self._iq("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone())

    def get_batch_by_key(self, request_key: str) -> Batch | None:
        row = self._iq("SELECT * FROM batches WHERE request_key = ?", (request_key,)).fetchone()
        return _batch(row)

    def list_batches(self, limit: int = 50) -> list[Batch]:
        rows = self._iq(
            "SELECT * FROM batches ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [b for b in map(_batch, rows) if b is not None]

    def update_batch(
        self, batch_id: str, *, expect_state: str | None = None, **changes: Any
    ) -> bool:
        changes.setdefault("updated_at", time.time())
        names, params = _sets(changes, _BATCH_JSON, _BATCH)
        where = "id = ?" + (" AND state = ?" if expect_state is not None else "")
        params += [batch_id, *([expect_state] if expect_state is not None else [])]
        return bool(self._iq(f"UPDATE batches SET {names} WHERE {where}", params).rowcount == 1)

    def due_batches(self) -> list[Batch]:
        rows = self._iq(
            "SELECT * FROM batches WHERE state = 'active' AND id IN"
            " (SELECT batch_id FROM batch_rows WHERE state = 'queued') ORDER BY created_at, id"
        ).fetchall()
        return [b for b in map(_batch, rows) if b is not None]

    # -- rows -----------------------------------------------------------------------------
    def next_batch_row(self, batch_id: str) -> BatchRow | None:
        row = self._iq(
            f"SELECT {_WITH_RUN}, b.payload_json{_FROM}"
            " WHERE b.batch_id = ? AND b.state = 'queued' ORDER BY b.idx LIMIT 1",
            (batch_id,),
        ).fetchone()
        return None if row is None else _row(row)

    def update_batch_row(
        self, batch_id: str, idx: int, *, expect_state: str | None = None, **changes: Any
    ) -> bool:
        names, params = _sets(changes, _ROW_JSON, _STORED)
        where = "batch_id = ? AND idx = ?" + (" AND state = ?" if expect_state is not None else "")
        params += [batch_id, idx, *([expect_state] if expect_state is not None else [])]
        return bool(self._iq(f"UPDATE batch_rows SET {names} WHERE {where}", params).rowcount == 1)

    def list_batch_rows(self, batch_id: str, *, payloads: bool = False) -> list[BatchRow]:
        more = ", b.payload_json" if payloads else ""
        rows = self._iq(
            f"SELECT {_WITH_RUN}{more}{_FROM} WHERE b.batch_id = ? ORDER BY b.idx", (batch_id,)
        ).fetchall()
        return [_row(r) for r in rows]

    def batch_counts(
        self, batch_ids: Sequence[str]
    ) -> list[tuple[str, str, str | None, int, float]]:
        if not batch_ids:
            return []
        rows = self._iq(
            "SELECT b.batch_id, b.state, r.status, COUNT(*) AS n,"
            " COALESCE(SUM(r.cost_usd), 0) AS usd"
            " FROM batch_rows b LEFT JOIN runs r ON r.id = b.run_id"
            f" WHERE b.batch_id IN ({', '.join('?' for _ in batch_ids)})"
            " GROUP BY b.batch_id, b.state, r.status",
            list(batch_ids),
        ).fetchall()
        return [
            (r["batch_id"], r["state"], r["status"], int(r["n"]), float(r["usd"])) for r in rows
        ]

    def batch_waiting(self, batch_id: str) -> list[tuple[int, Execution]]:
        rows = self._iq(
            "SELECT b.idx, e.id FROM batch_rows b JOIN runs r ON r.id = b.run_id"
            " JOIN executions e ON e.run_id = b.run_id"
            " WHERE b.batch_id = ? AND r.status = 'waiting' AND e.status = 'waiting'"
            " ORDER BY b.idx, e.id",
            (batch_id,),
        ).fetchall()
        found = [(int(r["idx"]), self.get_execution(r["id"])) for r in rows]
        return [(idx, x) for idx, x in found if x is not None]

    # -- money ----------------------------------------------------------------------------
    def flow_costs(self, flow: str, limit: int) -> list[float]:
        rows = self._iq(
            "SELECT cost_usd FROM runs WHERE flow = ? AND status = 'done' AND cost_usd > 0"
            " ORDER BY created_at DESC, id DESC LIMIT ?",
            (flow, limit),
        ).fetchall()
        return [float(r["cost_usd"]) for r in rows]

    def cost_since(self, since: float) -> float:
        row = self._iq("SELECT COALESCE(SUM(usd), 0) AS s FROM costs WHERE at >= ?", (since,))
        return float(row.fetchone()["s"])
