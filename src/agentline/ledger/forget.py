"""Deleting a run's content (agentline.runforget, spec 029, phase 100).

The `runs` row stays as a stub (`deleted_at` set, no input): run numbers, the month's costs and
dedupe keys still need it. Everything a person or a model wrote goes. One mixin serves both
ledgers, like `runinfo`."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

_FILES = "_files"  # on the stub's payload: hashes whose files are still to be removed
# What an audit row may keep: ids, names of steps and places, never free text.
_AUDIT_KEYS = {
    "gate", "execution_id", "executions", "from_status", "edited", "via", "list", "row", "rows",
    "environment", "env", "version", "effect", "status", "action", "flow", "number",
}  # fmt: skip
ROW_NOTE = "Its run was deleted."


def _load(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


class ForgetOps:
    def _iq(self, sql: str, params: Sequence[Any] = ()) -> Any:
        raise NotImplementedError

    def forget_run(self, run_id: str, at: float) -> bool:
        """Empty the run; False when there is none or it is deleted already. Outputs only this
        run had are removed; their hashes wait in `forgotten_files` until the files are gone."""
        row = self._iq("SELECT deleted_at FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None or row["deleted_at"] is not None:
            return False
        hashes = {
            r["hash"]
            for r in self._iq(
                "SELECT hash FROM artifact_links WHERE run_id = ? UNION"
                " SELECT result_ref AS hash FROM executions"
                " WHERE run_id = ? AND result_ref IS NOT NULL",
                (run_id, run_id),
            ).fetchall()
        }
        self._iq(
            "DELETE FROM events WHERE instr(correlation_key, ?) > 0"
            " OR consumed_by IN (SELECT id FROM executions WHERE run_id = ?)",
            (run_id, run_id),
        )
        for table in (
            "artifact_links", "tasks", "effects", "loop_counts", "journal", "run_messages",
            "run_info", "executions",
        ):  # fmt: skip
            self._iq(f"DELETE FROM {table} WHERE run_id = ?", (run_id,))
        self._iq(
            "UPDATE jobs SET payload_json = '{}', result_json = '{}', error = NULL"
            " WHERE instr(CAST(payload_json AS TEXT), ?) > 0",
            (run_id,),
        )
        for a in self._iq(
            "SELECT id, detail_json FROM audit_log WHERE run_id = ?", (run_id,)
        ).fetchall():
            detail = {k: v for k, v in (_load(a["detail_json"]) or {}).items() if k in _AUDIT_KEYS}
            self._iq(
                "UPDATE audit_log SET detail_json = ? WHERE id = ?", (json.dumps(detail), a["id"])
            )
        for b in self._iq(
            "SELECT batch_id, idx, cells_json FROM batch_rows WHERE run_id = ?", (run_id,)
        ).fetchall():
            self._iq(
                "UPDATE batch_rows SET run_id = NULL, state = 'left-out', note = ?,"
                " payload_json = '{}', cells_json = ? WHERE batch_id = ? AND idx = ?",
                (ROW_NOTE, json.dumps(["" for _ in _load(b["cells_json"])]), b["batch_id"],
                 b["idx"]),
            )  # fmt: skip
        files = self._drop_unused(sorted(hashes))
        self._iq(
            "UPDATE runs SET deleted_at = ?, error = NULL, payload_json = ? WHERE id = ?",
            (at, json.dumps({_FILES: files} if files else {}), run_id),
        )
        return True

    def _unused(self, hashes: Sequence[str]) -> list[str]:
        used: set[str] = set()
        for i in range(0, len(hashes), 400):
            part = hashes[i : i + 400]
            marks = ", ".join("?" for _ in part)
            for sql in (
                f"SELECT DISTINCT hash FROM artifact_links WHERE hash IN ({marks})",
                f"SELECT DISTINCT result_ref AS hash FROM executions WHERE result_ref IN ({marks})",
            ):
                used |= {r["hash"] for r in self._iq(sql, part).fetchall()}
        return [h for h in hashes if h not in used]

    def _drop_unused(self, hashes: Sequence[str]) -> list[str]:
        """Remove the outputs no run has any more, and say which. Any of them can also be a file:
        one kept in the ledger is written out when a step gets it by reference."""
        unused = self._unused(hashes)
        for h in unused:
            self._iq("DELETE FROM artifacts WHERE hash = ?", (h,))
            self._iq("DELETE FROM blobs WHERE ref = ?", (h,))
        return unused

    def forgotten_files(self) -> dict[str, list[str]]:
        """`{deleted run: hashes of files to remove}`; without those stored again since."""
        out = {}
        for r in self._iq(
            "SELECT id, payload_json FROM runs WHERE deleted_at IS NOT NULL"
            " AND CAST(payload_json AS TEXT) <> '{}'"
        ).fetchall():
            hashes = (_load(r["payload_json"]) or {}).get(_FILES) or []
            out[r["id"]] = [
                h
                for h in hashes
                if self._iq("SELECT 1 AS x FROM artifacts WHERE hash = ?", (h,)).fetchone() is None
            ]
        return out

    def forgotten_done(self, run_id: str) -> None:
        self._iq(
            "UPDATE runs SET payload_json = '{}' WHERE id = ? AND deleted_at IS NOT NULL", (run_id,)
        )
