"""The `run_info` table: what people set on a run (name, pin, archive) and what is derived from
it (automatic title, search text), plus the run list built on it (spec 013, phase 81).

One mixin serves both ledgers: the SQL is written for SQLite and `_iq` runs it (Postgres
translates the placeholders and the substring function), so the two can't drift.

Nothing here writes to `runs`: `runs.updated_at` means "something happened in this run", and a
new name or an archived row isn't that. "Archived" is `archived_at >= updated_at` on an ended
run, so a run that is retried after being archived comes back to the list by itself."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from agentline.ledger.base import RunInfo, RunRow
from agentline.states import TERMINAL_RUN, RunStatus

_ENDED = ", ".join(f"'{s}'" for s in sorted(TERMINAL_RUN))
# Runs whose result (so far) is worth reading: ended, or stopped for a person.
_SETTLED = ", ".join(
    f"'{s}'" for s in sorted(TERMINAL_RUN | {RunStatus.WAITING, RunStatus.NEEDS_REVIEW})
)
_ARCHIVED = (
    f"(i.archived_at IS NOT NULL AND i.archived_at >= r.updated_at AND r.status IN ({_ENDED}))"
)
_ROW = (
    "SELECT r.id, r.flow, r.status, r.error, r.cost_usd, r.budget_usd, r.created_at,"
    " r.updated_at, i.title, i.auto_title, i.pinned_at, i.source_at,"
    " l.id AS list_id, l.title AS list_title, b.idx AS list_row,"
    f" CASE WHEN {_ARCHIVED} THEN 1 ELSE 0 END AS archived"
    " FROM runs r LEFT JOIN run_info i ON i.run_id = r.id"
    " LEFT JOIN batch_rows b ON b.run_id = r.id LEFT JOIN batches l ON l.id = b.batch_id"
)
_STALE = f"(i.source_at IS NULL OR (i.source_at < r.updated_at AND r.status IN ({_SETTLED})))"
_NEWEST = " ORDER BY r.created_at DESC, r.id DESC"
_EDITABLE = ("title", "title_search", "pinned_at", "archived_at")


class RunInfoOps:
    def _iq(self, sql: str, params: Sequence[Any] = ()) -> Any:
        raise NotImplementedError

    # -- one run --------------------------------------------------------------------------
    def get_run_info(self, run_id: str) -> RunInfo | None:
        row = self._iq(
            "SELECT run_id, title, auto_title, pinned_at, archived_at, source_at"
            " FROM run_info WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        return RunInfo(**dict(row)) if row else None

    def set_run_info(self, run_id: str, **fields: Any) -> None:
        if unknown := set(fields) - set(_EDITABLE):
            raise ValueError(f"not editable: {sorted(unknown)}")
        self._upsert(run_id, fields)

    def put_run_index(self, run_id: str, auto_title: str, search: str, source_at: float) -> None:
        self._upsert(run_id, {"auto_title": auto_title, "search": search, "source_at": source_at})

    def _upsert(self, run_id: str, fields: dict[str, Any]) -> None:
        names = list(fields)
        marks = ", ".join("?" for _ in range(len(names) + 1))
        sets = ", ".join(f"{n} = excluded.{n}" for n in names)
        self._iq(
            f"INSERT INTO run_info ({', '.join(['run_id', *names])}) VALUES ({marks})"
            f" ON CONFLICT (run_id) DO UPDATE SET {sets}",
            (run_id, *fields.values()),
        )

    def stale_run_ids(self, limit: int, since: float | None = None) -> list[str]:
        where, params = _STALE, []
        if since is not None:
            # an uncorrelated subquery: read from the updated_at index, not the whole list
            where += " AND r.id IN (SELECT id FROM runs WHERE updated_at >= ?)"
            params.append(since)
        rows = self._iq(
            "SELECT r.id FROM runs r LEFT JOIN run_info i ON i.run_id = r.id"
            f" WHERE r.deleted_at IS NULL AND {where}{_NEWEST} LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [r["id"] for r in rows]

    # -- lists ----------------------------------------------------------------------------
    def run_flows(self) -> list[str]:
        rows = self._iq(
            "SELECT DISTINCT flow FROM runs WHERE deleted_at IS NULL ORDER BY flow"
        ).fetchall()
        return [r["flow"] for r in rows]

    def run_row(self, run_id: str) -> RunRow | None:
        rows = self._iq(f"{_ROW} WHERE r.id = ? AND r.deleted_at IS NULL", (run_id,)).fetchall()
        return next(iter(self._rows(rows)), None)

    def run_titles(self, run_ids: Sequence[str]) -> dict[str, str]:
        if not run_ids:
            return {}
        rows = self._iq(
            "SELECT run_id, COALESCE(title, auto_title) AS title FROM run_info"
            f" WHERE run_id IN ({','.join('?' * len(run_ids))})",
            tuple(run_ids),
        ).fetchall()
        return {r["run_id"]: r["title"] for r in rows if r["title"]}

    def latest_run_rows(self) -> list[RunRow]:
        rows: list[Any] = []
        for flow in self.run_flows():
            rows += self._iq(
                f"{_ROW} WHERE r.flow = ? AND r.deleted_at IS NULL{_NEWEST} LIMIT 1", (flow,)
            ).fetchall()
        return self._rows(rows)

    def search_runs(
        self,
        *,
        words: Sequence[str] = (),
        number: int | None = None,
        statuses: Sequence[str] = (),
        flow: str | None = None,
        archived: bool | None = False,
        pinned: bool | None = None,
        before: tuple[float, str] | None = None,
        limit: int = 50,
        in_list: bool | None = None,
    ) -> list[RunRow]:
        where: list[str] = ["r.deleted_at IS NULL"]
        params: list[Any] = []
        if archived is not None:
            where.append(_ARCHIVED if archived else f"NOT {_ARCHIVED}")
        if pinned is not None:
            where.append(f"i.pinned_at IS {'NOT ' if pinned else ''}NULL")
        if in_list is not None:
            where.append(f"b.run_id IS {'NOT ' if in_list else ''}NULL")
        if statuses:
            where.append(f"r.status IN ({', '.join('?' for _ in statuses)})")
            params += statuses
        if flow is not None:
            where.append("r.flow = ?")
            params.append(flow)
        if number is not None:
            ids = self._ids_numbered(number, [flow] if flow is not None else self.run_flows())
            if not ids:
                return []
            where.append(f"r.id IN ({', '.join('?' for _ in ids)})")
            params += ids
        for w in words:
            where.append(
                "(instr(COALESCE(i.title_search, ''), ?) > 0"
                " OR instr(COALESCE(i.search, ''), ?) > 0)"
            )
            params += [w, w]
        if before is not None:
            where.append("(r.created_at, r.id) < (?, ?)")
            params += before
        sql = f"{_ROW} WHERE {' AND '.join(where)}"
        return self._rows(self._iq(f"{sql}{_NEWEST} LIMIT ?", (*params, limit)).fetchall())

    def _ids_numbered(self, number: int, flows: Sequence[str]) -> list[str]:
        out = []
        for flow in flows if number > 0 else ():
            row = self._iq(
                "SELECT id FROM runs WHERE flow = ? ORDER BY created_at, id LIMIT 1 OFFSET ?",
                (flow, number - 1),
            ).fetchone()
            if row:
                out.append(row["id"])
        return out

    def _rows(self, rows: Sequence[Any]) -> list[RunRow]:
        out = []
        for r in rows:
            d = dict(r)
            d["archived"] = bool(d["archived"])
            d["indexed"] = d.pop("source_at") is not None
            out.append(RunRow(**d, number=0))
        self._number(out)
        return out

    def _number(self, rows: list[RunRow]) -> None:
        """Each run's number within its pipeline (1 = the oldest). A deleted run keeps its row
        and `created_at` never changes, so a number is stable. Counting from one listed run to
        the next reads each pipeline's index once, however many rows are listed."""
        by_flow: dict[str, list[RunRow]] = {}
        for r in rows:
            by_flow.setdefault(r.flow, []).append(r)
        for flow, own in by_flow.items():
            own.sort(key=lambda r: (r.created_at, r.id))
            n, after = 0, (float("-inf"), "")
            for r in own:
                row = self._iq(
                    "SELECT COUNT(*) AS n FROM runs WHERE flow = ?"
                    " AND (created_at, id) > (?, ?) AND (created_at, id) <= (?, ?)",
                    (flow, *after, r.created_at, r.id),
                ).fetchone()
                n += int(row["n"])
                r.number, after = n, (r.created_at, r.id)
