"""SQLite ledger (default).

- **Connections**: one per thread (opened lazily, all with the same pragmas), so threads never
  share a connection or wait on a Python lock. A `:memory:` database can't be shared that way
  and keeps one connection behind a lock.
- **Transactions**: `tx()` is `BEGIN IMMEDIATE` (takes the write lock up front), so claims and
  commits from several threads and worker processes on one host serialize cleanly. `read()`
  is a deferred `BEGIN` with `query_only` on: a consistent WAL snapshot that never waits for
  or blocks writers.
- **Durability**: WAL with `synchronous=FULL`, so a commit is on disk (the WAL is fsynced)
  before `tx()` returns. With NORMAL a power loss can drop the last commits, including an
  effect's `intent` row written before the external call: the guard (ARCHITECTURE.md §6)
  would then not know the call happened. FULL costs one fsync per commit.
- **Schema**: versioned by `PRAGMA user_version` and the ordered `MIGRATIONS` list
  (docs/phase-61.md). Migrations run when the ledger is opened, after a backup copy of the
  database is written next to it.
"""

from __future__ import annotations

import itertools
import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from agentline.ids import content_hash
from agentline.ledger.base import (
    Artifact,
    ArtifactLink,
    AuditEntry,
    Effect,
    Event,
    Execution,
    Job,
    JournalEntry,
    LedgerVersionError,
    Run,
    RunMessage,
    TaskRecord,
)
from agentline.ledger.batches import BatchOps
from agentline.ledger.forget import ForgetOps
from agentline.ledger.runinfo import RunInfoOps

log = logging.getLogger(__name__)

# The schema as of version 1 (the first versioned release). Never edit it: change the schema
# with a new entry in MIGRATIONS.
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    flow TEXT NOT NULL,
    flow_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL,
    dedupe_key TEXT UNIQUE,
    budget_usd REAL,
    cost_usd REAL NOT NULL DEFAULT 0,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_status ON runs (status, created_at);

CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs (id),
    node_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    status TEXT NOT NULL,
    tokens_needed INTEGER NOT NULL DEFAULT 1,
    tokens_live INTEGER NOT NULL DEFAULT 0,
    tokens_skip INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 1,
    reclaims INTEGER NOT NULL DEFAULT 0,
    lease_owner TEXT,
    lease_expires REAL,
    lease_epoch INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL NOT NULL DEFAULT 0,
    correlation_key TEXT,
    reason TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}',
    error TEXT,
    result_ref TEXT,
    cost_usd REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    UNIQUE (run_id, node_id, iteration)
);
CREATE INDEX IF NOT EXISTS executions_claim ON executions (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS executions_run ON executions (run_id);
CREATE INDEX IF NOT EXISTS executions_corr ON executions (correlation_key);

CREATE TABLE IF NOT EXISTS loop_counts (
    run_id TEXT NOT NULL,
    edge_id TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (run_id, edge_id)
);

CREATE TABLE IF NOT EXISTS effects (
    run_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT,
    result_json TEXT,
    advice_json TEXT,
    updated_at REAL NOT NULL,
    PRIMARY KEY (run_id, node_id, iteration, name)
);

CREATE TABLE IF NOT EXISTS costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    usd REAL NOT NULL,
    note TEXT NOT NULL,
    at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS blobs (
    ref TEXT PRIMARY KEY,
    data BLOB NOT NULL,
    size INTEGER NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    summary TEXT NOT NULL,
    storage TEXT NOT NULL,
    path TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS artifact_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    name TEXT NOT NULL,
    hash TEXT NOT NULL,
    direction TEXT NOT NULL,
    at REAL NOT NULL,
    source_execution_id TEXT,
    UNIQUE (execution_id, name, direction, hash)
);
CREATE INDEX IF NOT EXISTS artifact_links_run ON artifact_links (run_id, id);
CREATE INDEX IF NOT EXISTS artifact_links_hash ON artifact_links (hash);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_key TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    received_at REAL NOT NULL,
    consumed_by TEXT
);
CREATE INDEX IF NOT EXISTS events_key ON events (correlation_key, consumed_by);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    run_id TEXT,
    node_id TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS audit_log_run ON audit_log (run_id, id);

CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    run_id TEXT NOT NULL,
    execution_id TEXT,
    node_id TEXT,
    iteration INTEGER NOT NULL DEFAULT 1,
    task INTEGER,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS journal_run ON journal (run_id, node_id, id);

CREATE TABLE IF NOT EXISTS run_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    at REAL NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    via TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS run_messages_run ON run_messages (run_id, id);

CREATE TABLE IF NOT EXISTS tasks (
    execution_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    item_json TEXT,
    result_json TEXT,
    error TEXT,
    started_at REAL,
    finished_at REAL,
    PRIMARY KEY (execution_id, idx)
);
CREATE INDEX IF NOT EXISTS tasks_run ON tasks (run_id, execution_id, idx);

CREATE TABLE IF NOT EXISTS webhook_deliveries (
    source TEXT NOT NULL,
    delivery_id TEXT NOT NULL,
    received_at REAL NOT NULL,
    PRIMARY KEY (source, delivery_id)
);
"""


@dataclass(frozen=True)
class Migration:
    """One schema step. `sql` (statements separated by `;`) or `fn(conn)`, run inside the
    migration transaction; `version` is the schema version after it."""

    version: int
    name: str
    sql: str = ""
    fn: Callable[[sqlite3.Connection], None] | None = None

    def apply(self, conn: sqlite3.Connection) -> None:
        for stmt in _statements(self.sql):
            conn.execute(stmt)
        if self.fn is not None:
            self.fn(conn)


# Version 2 (phase 65): the background AI job queue (agentline.jobs).
JOBS_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL,
    dedupe_key TEXT UNIQUE,
    payload_json TEXT NOT NULL DEFAULT '{}',
    interactive INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 2,
    owner TEXT,
    lease_expires REAL,
    cost_usd REAL NOT NULL DEFAULT 0,
    error TEXT,
    result_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs (status, interactive, created_at);
CREATE INDEX IF NOT EXISTS jobs_created ON jobs (created_at);
"""

# Version 3 (phase 81): names, pins, archive, titles and search text (ledger.runinfo). `search`
# is last: reading the columns before it doesn't touch the pages a long text overflows to.
RUN_INFO_SQL = """
CREATE TABLE IF NOT EXISTS run_info (
    run_id TEXT PRIMARY KEY REFERENCES runs (id),
    title TEXT,
    title_search TEXT,
    auto_title TEXT,
    pinned_at REAL,
    archived_at REAL,
    source_at REAL,
    search TEXT
);
CREATE INDEX IF NOT EXISTS run_info_pinned ON run_info (pinned_at) WHERE pinned_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS runs_created ON runs (created_at, id);
CREATE INDEX IF NOT EXISTS runs_flow ON runs (flow, created_at, id);
CREATE INDEX IF NOT EXISTS runs_updated ON runs (updated_at);
"""

# Version 4 (phase 89): lists, a pipeline started once per row (ledger.batches).
BATCHES_SQL = """
CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY,
    flow TEXT NOT NULL,
    title TEXT NOT NULL,
    state TEXT NOT NULL,
    at_once INTEGER NOT NULL,
    created_by TEXT NOT NULL,
    columns_json TEXT NOT NULL,
    shared_json TEXT NOT NULL,
    request_key TEXT UNIQUE,
    paused_because TEXT,
    note TEXT,
    active_since REAL NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS batches_created ON batches (created_at, id);
CREATE TABLE IF NOT EXISTS batch_rows (
    batch_id TEXT NOT NULL REFERENCES batches (id),
    idx INTEGER NOT NULL,
    state TEXT NOT NULL,
    note TEXT,
    run_id TEXT UNIQUE REFERENCES runs (id),
    queued_by TEXT,
    cells_json TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (batch_id, idx)
);
CREATE INDEX IF NOT EXISTS batch_rows_queued ON batch_rows (batch_id, idx) WHERE state = 'queued';
"""

# Version 5 (phase 100): deleted runs, of which only this row is left (ledger.forget).
DELETED_SQL = "ALTER TABLE runs ADD COLUMN deleted_at REAL;"

# Ordered; MIGRATIONS[i].version == i + 1. Append only (see docs/phase-61.md).
MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "initial schema", SCHEMA),
    Migration(2, "background AI jobs", JOBS_SQL),
    Migration(3, "run titles, search, pins and archive", RUN_INFO_SQL),
    Migration(4, "lists: a pipeline started once per row", BATCHES_SQL),
    Migration(5, "deleted runs", DELETED_SQL),
)
SCHEMA_VERSION = len(MIGRATIONS)


def _statements(script: str) -> list[str]:
    """Split a script into statements (executescript would COMMIT the open transaction)."""
    out: list[str] = []
    buf = ""
    for line in script.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        raise ValueError(f"incomplete SQL statement in migration: {buf.strip()[:80]!r}")
    return out


def _user_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _has_ledger_tables(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'runs'")
    return row.fetchone() is not None


def _too_new(path: str, found: int, known: int) -> LedgerVersionError:
    return LedgerVersionError(str(path), found, known)


def _query_only(conn: sqlite3.Connection) -> bool:
    return bool(conn.execute("PRAGMA query_only").fetchone()[0])


_savepoints = itertools.count(1)


@contextmanager
def _savepoint(conn: sqlite3.Connection) -> Iterator[None]:
    name = f"agentline_sp{next(_savepoints)}"
    conn.execute(f"SAVEPOINT {name}")
    try:
        yield
    except BaseException:
        conn.execute(f"ROLLBACK TO {name}")
        conn.execute(f"RELEASE {name}")
        raise
    conn.execute(f"RELEASE {name}")


def backup_database(conn: sqlite3.Connection, path: str, version: int) -> Path:
    """Copy the database (consistent, WAL included) to `<path>.v<version>-backup-<time>`."""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    target = Path(f"{path}.v{version}-backup-{stamp}")
    n = 1
    while target.exists():
        n += 1
        target = Path(f"{path}.v{version}-backup-{stamp}-{n}")
    dst = sqlite3.connect(str(target))
    try:
        conn.backup(dst)
    finally:
        dst.close()
    return target


_EXEC_COLUMNS = [f.name for f in fields(Execution)]
_JSON_EXEC = {"detail": "detail_json"}


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


class _JournalTasks:
    """journal + tasks (shared by SqliteTx through inheritance)."""

    c: sqlite3.Connection

    def add_journal(
        self,
        run_id: str,
        kind: str,
        message: str,
        *,
        execution_id: str | None = None,
        node_id: str | None = None,
        iteration: int = 1,
        task: int | None = None,
        detail: dict[str, Any] | None = None,
        at: float | None = None,
    ) -> int:
        cur = self.c.execute(
            "INSERT INTO journal (at, run_id, execution_id, node_id, iteration, task, kind,"
            " message, detail_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                time.time() if at is None else at,
                run_id,
                execution_id,
                node_id,
                iteration,
                task,
                kind,
                message,
                _dumps(detail or {}),
            ),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid

    def list_journal(
        self, run_id: str, node_id: str | None = None, limit: int = 5000
    ) -> list[JournalEntry]:
        if node_id is None:
            rows = self.c.execute(
                "SELECT * FROM journal WHERE run_id = ? ORDER BY id LIMIT ?", (run_id, limit)
            ).fetchall()
        else:
            rows = self.c.execute(
                "SELECT * FROM journal WHERE run_id = ? AND node_id = ? ORDER BY id LIMIT ?",
                (run_id, node_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["detail"] = json.loads(d.pop("detail_json"))
            out.append(JournalEntry(**d))
        return out

    def add_run_message(
        self,
        run_id: str,
        role: str,
        text: str,
        *,
        via: str | None = None,
        detail: dict[str, Any] | None = None,
        at: float | None = None,
    ) -> int:
        cur = self.c.execute(
            "INSERT INTO run_messages (run_id, at, role, text, via, detail_json)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, time.time() if at is None else at, role, text, via, _dumps(detail or {})),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid

    def list_run_messages(self, run_id: str, after: int = 0, limit: int = 1000) -> list[RunMessage]:
        rows = self.c.execute(
            "SELECT * FROM run_messages WHERE run_id = ? AND id > ? ORDER BY id LIMIT ?",
            (run_id, after, limit),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["detail"] = json.loads(d.pop("detail_json"))
            out.append(RunMessage(**d))
        return out

    def update_run_message(self, message_id: int, detail: dict[str, Any]) -> None:
        self.c.execute(
            "UPDATE run_messages SET detail_json = ? WHERE id = ?", (_dumps(detail), message_id)
        )

    def put_task(self, task: TaskRecord) -> None:
        self.c.execute(
            "INSERT OR REPLACE INTO tasks (execution_id, idx, run_id, node_id, iteration, status,"
            " attempts, item_json, result_json, error, started_at, finished_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                task.execution_id,
                task.idx,
                task.run_id,
                task.node_id,
                task.iteration,
                task.status,
                task.attempts,
                _dumps(task.item),
                _dumps(task.result),
                task.error,
                task.started_at,
                task.finished_at,
            ),
        )

    def list_tasks(self, run_id: str, execution_id: str | None = None) -> list[TaskRecord]:
        if execution_id is None:
            rows = self.c.execute(
                "SELECT * FROM tasks WHERE run_id = ? ORDER BY execution_id, idx", (run_id,)
            ).fetchall()
        else:
            rows = self.c.execute(
                "SELECT * FROM tasks WHERE run_id = ? AND execution_id = ? ORDER BY idx",
                (run_id, execution_id),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["item"] = json.loads(d.pop("item_json") or "null")
            d["result"] = json.loads(d.pop("result_json") or "null")
            out.append(TaskRecord(**d))
        return out


_JOB_JSON = {"payload": "payload_json", "result": "result_json"}


def _job(row: sqlite3.Row | None) -> Job | None:
    if row is None:
        return None
    d = dict(row)
    for k, col in _JOB_JSON.items():
        d[k] = json.loads(d.pop(col) or "{}")
    d["interactive"] = bool(d["interactive"])
    return Job(**d)


class _Jobs:
    """The jobs table (shared by SqliteTx through inheritance)."""

    c: sqlite3.Connection

    def insert_job(self, job: Job) -> bool:
        cols = [f.name for f in fields(Job)]
        values = []
        for name in cols:
            v = getattr(job, name)
            values.append(
                _dumps(v) if name in _JOB_JSON else int(v) if name == "interactive" else v
            )
        names = ", ".join(_JOB_JSON.get(n, n) for n in cols)
        marks = ", ".join("?" for _ in cols)
        cur = self.c.execute(f"INSERT OR IGNORE INTO jobs ({names}) VALUES ({marks})", values)
        return cur.rowcount == 1

    def get_job(self, job_id: str) -> Job | None:
        return _job(self.c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())

    def get_job_by_dedupe(self, dedupe_key: str) -> Job | None:
        row = self.c.execute("SELECT * FROM jobs WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
        return _job(row)

    def update_job(self, job_id: str, *, expect_status: str | None = None, **fields_: Any) -> bool:
        fields_.setdefault("updated_at", time.time())
        sets, params = [], []
        for k, v in fields_.items():
            sets.append(f"{_JOB_JSON.get(k, k)} = ?")
            params.append(_dumps(v) if k in _JOB_JSON else int(v) if k == "interactive" else v)
        where = "id = ?"
        params.append(job_id)
        if expect_status is not None:
            where += " AND status = ?"
            params.append(expect_status)
        cur = self.c.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE {where}", params)
        return cur.rowcount == 1

    def list_jobs(
        self, status: str | None = None, limit: int = 100, kind: str | None = None
    ) -> list[Job]:
        where, params = [], []
        if status is not None:
            where.append("status = ?")
            params.append(status)
        if kind is not None:
            where.append("kind = ?")
            params.append(kind)
        sql = "SELECT * FROM jobs" + (f" WHERE {' AND '.join(where)}" if where else "")
        rows = self.c.execute(sql + " ORDER BY created_at DESC, id LIMIT ?", (*params, limit))
        return [j for j in map(_job, rows.fetchall()) if j is not None]

    def claim_job(self, owner: str, now: float, lease_ttl: float) -> Job | None:
        row = self.c.execute(
            "SELECT id FROM jobs WHERE status = 'queued'"
            " ORDER BY interactive DESC, created_at, id LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        self.c.execute(
            "UPDATE jobs SET status = 'running', owner = ?, lease_expires = ?,"
            " attempts = attempts + 1, started_at = ?, updated_at = ? WHERE id = ?",
            (owner, now + lease_ttl, now, now, row[0]),
        )
        return self.get_job(row[0])

    def expired_jobs(self, now: float) -> list[Job]:
        rows = self.c.execute(
            "SELECT * FROM jobs WHERE status = 'running' AND lease_expires < ? ORDER BY id",
            (now,),
        )
        return [j for j in map(_job, rows.fetchall()) if j is not None]

    def job_cost_since(self, since: float, interactive: bool = False) -> float:
        row = self.c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM jobs WHERE interactive = ?"
            " AND COALESCE(finished_at, started_at, created_at) >= ?",
            (int(interactive), since),
        ).fetchone()
        return float(row[0])

    def prune_jobs(self, before: float) -> int:
        cur = self.c.execute(
            "DELETE FROM jobs WHERE status NOT IN ('queued', 'running') AND created_at < ?",
            (before,),
        )
        return cur.rowcount


class SqliteTx(_JournalTasks, _Jobs, RunInfoOps, BatchOps, ForgetOps):
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.c = conn

    def _iq(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        return self.c.execute(sql, params)

    def forget_run(self, run_id: str, at: float) -> bool:
        self.c.execute("PRAGMA secure_delete = ON")  # zero what is freed, not only unlink it
        try:
            return super().forget_run(run_id, at)
        finally:
            self.c.execute("PRAGMA secure_delete = OFF")

    # -- runs -----------------------------------------------------------------------------
    def _run(self, row: sqlite3.Row | None) -> Run | None:
        if row is None:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json"))
        return Run(**d)

    def insert_run(self, run: Run) -> None:
        self.c.execute(
            "INSERT INTO runs (id, flow, flow_hash, payload_json, status, dedupe_key, budget_usd,"
            " cost_usd, error, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                run.id,
                run.flow,
                run.flow_hash,
                _dumps(run.payload),
                run.status,
                run.dedupe_key,
                run.budget_usd,
                run.cost_usd,
                run.error,
                run.created_at,
                run.updated_at,
            ),
        )

    def get_run(self, run_id: str) -> Run | None:
        sql = "SELECT * FROM runs WHERE id = ? AND deleted_at IS NULL"
        return self._run(self.c.execute(sql, (run_id,)).fetchone())

    def get_run_by_dedupe(self, dedupe_key: str) -> Run | None:
        row = self.c.execute("SELECT * FROM runs WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
        return self._run(row)

    def update_run(self, run_id: str, **fields_: Any) -> None:
        fields_.setdefault("updated_at", time.time())
        if "payload" in fields_:
            fields_["payload_json"] = _dumps(fields_.pop("payload"))
        cols = ", ".join(f"{k} = ?" for k in fields_)
        self.c.execute(f"UPDATE runs SET {cols} WHERE id = ?", (*fields_.values(), run_id))

    def list_runs(
        self, status: str | None = None, limit: int = 100, *, deleted: bool = False
    ) -> list[Run]:
        where = [] if deleted else ["deleted_at IS NULL"]
        where += ["status = ?"] if status else []
        rows = self.c.execute(
            f"SELECT * FROM runs{' WHERE ' if where else ''}{' AND '.join(where)}"
            " ORDER BY created_at DESC LIMIT ?",
            (*([status] if status else []), limit),
        )
        return [r for r in (self._run(x) for x in rows.fetchall()) if r]

    def add_cost(
        self,
        run_id: str,
        execution_id: str,
        attempt: int,
        usd: float,
        note: str,
        *,
        touch: bool = True,
        on_execution: bool = True,
    ) -> float:
        self.c.execute(
            "INSERT INTO costs (run_id, execution_id, attempt, usd, note, at) VALUES (?,?,?,?,?,?)",
            (run_id, execution_id, attempt, usd, note, time.time()),
        )
        if on_execution:
            self.c.execute(
                "UPDATE executions SET cost_usd = cost_usd + ? WHERE id = ?", (usd, execution_id)
            )
        if touch:
            self.c.execute(
                "UPDATE runs SET cost_usd = cost_usd + ?, updated_at = ? WHERE id = ?",
                (usd, time.time(), run_id),
            )
        else:
            self.c.execute("UPDATE runs SET cost_usd = cost_usd + ? WHERE id = ?", (usd, run_id))
        row = self.c.execute("SELECT cost_usd FROM runs WHERE id = ?", (run_id,)).fetchone()
        return float(row[0])

    def list_costs(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.c.execute("SELECT * FROM costs WHERE run_id = ? ORDER BY id", (run_id,))
        return [dict(r) for r in rows.fetchall()]

    # -- executions -----------------------------------------------------------------------
    def _exec(self, row: sqlite3.Row | None) -> Execution | None:
        if row is None:
            return None
        d = dict(row)
        d["detail"] = json.loads(d.pop("detail_json") or "{}")
        return Execution(**d)

    def insert_execution(self, ex: Execution) -> None:
        values = {k: getattr(ex, k) for k in _EXEC_COLUMNS}
        values["detail_json"] = _dumps(values.pop("detail"))
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        self.c.execute(f"INSERT INTO executions ({cols}) VALUES ({marks})", tuple(values.values()))

    def get_execution(self, exec_id: str) -> Execution | None:
        row = self.c.execute("SELECT * FROM executions WHERE id = ?", (exec_id,)).fetchone()
        return self._exec(row)

    def update_execution(
        self,
        exec_id: str,
        *,
        expect_status: str | None = None,
        expect_epoch: int | None = None,
        **fields_: Any,
    ) -> bool:
        if "detail" in fields_:
            fields_["detail_json"] = _dumps(fields_.pop("detail"))
        cols = ", ".join(f"{k} = ?" for k in fields_)
        where = "id = ?"
        params: list[Any] = [*fields_.values(), exec_id]
        if expect_status is not None:
            where += " AND status = ?"
            params.append(expect_status)
        if expect_epoch is not None:
            where += " AND lease_epoch = ?"
            params.append(expect_epoch)
        cur = self.c.execute(f"UPDATE executions SET {cols} WHERE {where}", params)
        return cur.rowcount == 1

    def list_executions(self, run_id: str) -> list[Execution]:
        rows = self.c.execute(
            "SELECT * FROM executions WHERE run_id = ? ORDER BY created_at, iteration", (run_id,)
        )
        return [e for e in (self._exec(r) for r in rows.fetchall()) if e]

    def open_execution(self, run_id: str, node_id: str) -> Execution | None:
        row = self.c.execute(
            "SELECT * FROM executions WHERE run_id = ? AND node_id = ? AND status = 'pending'"
            " ORDER BY iteration DESC LIMIT 1",
            (run_id, node_id),
        ).fetchone()
        return self._exec(row)

    def max_iteration(self, run_id: str, node_id: str) -> int:
        row = self.c.execute(
            "SELECT MAX(iteration) FROM executions WHERE run_id = ? AND node_id = ?",
            (run_id, node_id),
        ).fetchone()
        return int(row[0] or 0)

    def claim_next(self, owner: str, now: float, lease_ttl: float) -> Execution | None:
        row = self.c.execute(
            "SELECT id FROM executions WHERE status IN ('ready', 'failed') AND next_attempt_at <= ?"
            " ORDER BY next_attempt_at, created_at LIMIT 1",
            (now,),
        ).fetchone()
        if row is None:
            return None
        self.c.execute(
            "UPDATE executions SET status = 'running', lease_owner = ?, lease_expires = ?,"
            " lease_epoch = lease_epoch + 1, started_at = ? WHERE id = ?",
            (owner, now + lease_ttl, now, row[0]),
        )
        return self.get_execution(row[0])

    def expired_leases(self, now: float) -> list[Execution]:
        rows = self.c.execute(
            "SELECT * FROM executions WHERE status = 'running' AND lease_expires < ?", (now,)
        )
        return [e for e in (self._exec(r) for r in rows.fetchall()) if e]

    def waiting_by_key(self, correlation_key: str) -> list[Execution]:
        rows = self.c.execute(
            "SELECT * FROM executions WHERE status = 'waiting' AND correlation_key = ?",
            (correlation_key,),
        )
        return [e for e in (self._exec(r) for r in rows.fetchall()) if e]

    def count_active(self) -> int:
        row = self.c.execute(
            "SELECT COUNT(*) FROM executions WHERE status IN ('ready', 'running', 'failed')"
        ).fetchone()
        return int(row[0])

    # -- loops ----------------------------------------------------------------------------
    def loop_count(self, run_id: str, edge_id: str) -> int:
        row = self.c.execute(
            "SELECT count FROM loop_counts WHERE run_id = ? AND edge_id = ?", (run_id, edge_id)
        ).fetchone()
        return int(row[0]) if row else 0

    def inc_loop_count(self, run_id: str, edge_id: str) -> int:
        self.c.execute(
            "INSERT INTO loop_counts (run_id, edge_id, count) VALUES (?, ?, 1)"
            " ON CONFLICT (run_id, edge_id) DO UPDATE SET count = count + 1",
            (run_id, edge_id),
        )
        return self.loop_count(run_id, edge_id)

    # -- effects --------------------------------------------------------------------------
    def _effect(self, row: sqlite3.Row | None) -> Effect | None:
        if row is None:
            return None
        d = dict(row)
        result = d.pop("result_json")
        d["result"] = json.loads(result) if result is not None else None
        advice = d.pop("advice_json")
        d["advice"] = json.loads(advice) if advice else None
        return Effect(**d)

    def get_effect(self, run_id: str, node_id: str, iteration: int, name: str) -> Effect | None:
        row = self.c.execute(
            "SELECT * FROM effects WHERE run_id = ? AND node_id = ? AND iteration = ? AND name = ?",
            (run_id, node_id, iteration, name),
        ).fetchone()
        return self._effect(row)

    def put_effect(self, effect: Effect) -> None:
        self.c.execute(
            "INSERT INTO effects (run_id, node_id, iteration, name, status, idempotency_key,"
            " result_json, advice_json, updated_at) VALUES (?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT (run_id, node_id, iteration, name) DO UPDATE SET"
            " status = excluded.status, idempotency_key = excluded.idempotency_key,"
            " result_json = excluded.result_json,"
            " advice_json = excluded.advice_json, updated_at = excluded.updated_at",
            (
                effect.run_id,
                effect.node_id,
                effect.iteration,
                effect.name,
                effect.status,
                effect.idempotency_key,
                None if effect.result is None else _dumps(effect.result),
                None if effect.advice is None else _dumps(effect.advice),
                effect.updated_at or time.time(),
            ),
        )

    def list_effects(self, run_id: str) -> list[Effect]:
        rows = self.c.execute(
            "SELECT * FROM effects WHERE run_id = ? ORDER BY updated_at", (run_id,)
        ).fetchall()
        return [e for e in (self._effect(r) for r in rows) if e]

    # -- blobs ----------------------------------------------------------------------------
    def put_blob(self, data: bytes) -> str:
        ref = content_hash(data)
        self.c.execute(
            "INSERT OR IGNORE INTO blobs (ref, data, size, created_at) VALUES (?, ?, ?, ?)",
            (ref, data, len(data), time.time()),
        )
        return ref

    def get_blob(self, ref: str) -> bytes | None:
        row = self.c.execute("SELECT data FROM blobs WHERE ref = ?", (ref,)).fetchone()
        return bytes(row[0]) if row else None

    # -- artifacts ------------------------------------------------------------------------
    def put_artifact(self, artifact: Artifact) -> None:
        a = artifact
        self.c.execute(
            "INSERT OR IGNORE INTO artifacts (hash, kind, media_type, size, summary, storage,"
            " path, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                a.hash,
                a.kind,
                a.media_type,
                a.size,
                a.summary,
                a.storage,
                a.path,
                a.created_at or time.time(),
            ),
        )

    def get_artifact(self, hash: str) -> Artifact | None:
        row = self.c.execute("SELECT * FROM artifacts WHERE hash = ?", (hash,)).fetchone()
        return Artifact(**dict(row)) if row else None

    def add_artifact_link(self, link: ArtifactLink) -> None:
        k = link
        self.c.execute(
            "INSERT OR IGNORE INTO artifact_links (run_id, execution_id, node_id, iteration,"
            " name, hash, direction, at, source_execution_id) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                k.run_id,
                k.execution_id,
                k.node_id,
                k.iteration,
                k.name,
                k.hash,
                k.direction,
                k.at or time.time(),
                k.source_execution_id,
            ),
        )

    def list_artifact_links(self, run_id: str) -> list[ArtifactLink]:
        rows = self.c.execute(
            "SELECT run_id, execution_id, node_id, iteration, name, hash, direction, at,"
            " source_execution_id FROM artifact_links WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
        return [ArtifactLink(**dict(r)) for r in rows]

    # -- events ---------------------------------------------------------------------------
    def insert_event(self, correlation_key: str, payload: Any, now: float) -> int:
        cur = self.c.execute(
            "INSERT INTO events (correlation_key, payload_json, received_at) VALUES (?, ?, ?)",
            (correlation_key, _dumps(payload), now),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid

    def unconsumed_event(self, correlation_key: str, since: float = 0.0) -> Event | None:
        row = self.c.execute(
            "SELECT * FROM events WHERE correlation_key = ? AND consumed_by IS NULL"
            " AND received_at >= ? ORDER BY id LIMIT 1",
            (correlation_key, since),
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json"))
        return Event(**d)

    def consume_event(self, event_id: int, consumer: str) -> None:
        self.c.execute("UPDATE events SET consumed_by = ? WHERE id = ?", (consumer, event_id))

    # -- deliveries -----------------------------------------------------------------------
    def claim_delivery(self, source: str, delivery_id: str, now: float) -> bool:
        cur = self.c.execute(
            "INSERT OR IGNORE INTO webhook_deliveries (source, delivery_id, received_at)"
            " VALUES (?, ?, ?)",
            (source, delivery_id, now),
        )
        return cur.rowcount == 1

    # -- audit ----------------------------------------------------------------------------
    def add_audit(
        self,
        actor: str,
        action: str,
        run_id: str | None = None,
        node_id: str | None = None,
        detail: dict[str, Any] | None = None,
        at: float | None = None,
    ) -> int:
        cur = self.c.execute(
            "INSERT INTO audit_log (at, actor, action, run_id, node_id, detail_json)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                time.time() if at is None else at,
                actor,
                action,
                run_id,
                node_id,
                _dumps(detail or {}),
            ),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid

    def list_audit(self, run_id: str | None = None, limit: int = 1000) -> list[AuditEntry]:
        if run_id is None:
            rows = self.c.execute(
                "SELECT * FROM (SELECT * FROM audit_log ORDER BY id DESC LIMIT ?) ORDER BY id",
                (limit,),
            ).fetchall()
        else:
            rows = self.c.execute(
                "SELECT * FROM audit_log WHERE run_id = ? ORDER BY id LIMIT ?", (run_id, limit)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["detail"] = json.loads(d.pop("detail_json"))
            out.append(AuditEntry(**d))
        return out


class SqliteLedger:
    """`SqliteLedger(path)`. Opening it brings the schema up to date (see `migrate`)."""

    def __init__(
        self,
        path: str | Path,
        timeout: float = 30.0,
        *,
        migrations: Sequence[Migration] = MIGRATIONS,
    ) -> None:
        self.path = str(path)
        self.timeout = timeout
        self.migrations = tuple(migrations)
        self.backup_path: Path | None = None  # set when opening migrated an existing database
        self._memory = self.path in ("", ":memory:") or "mode=memory" in self.path
        self._local = threading.local()
        self._conns: dict[threading.Thread, sqlite3.Connection] = {}
        self._conns_lock = threading.Lock()
        self._busy: dict[int, int] = {}  # id(conn) -> blocks using it now
        self._shared_lock = threading.RLock()  # only for :memory:
        self._closed = False
        conn = self._conn()
        conn.execute("PRAGMA journal_mode=WAL")  # persistent: once per database is enough
        try:
            self.migrate(conn)
        except BaseException:
            self.close()
            raise

    # -- connections ----------------------------------------------------------------------
    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.path, check_same_thread=False, isolation_level=None, timeout=self.timeout
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _conn(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError(f"SqliteLedger({self.path!r}) is closed")
        if self._memory:
            with self._conns_lock:
                if not self._conns:
                    self._conns[threading.main_thread()] = self._open()
                return next(iter(self._conns.values()))
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._open()
            self._local.conn = conn
            with self._conns_lock:
                for thread in [
                    t
                    for t in self._conns
                    if not t.is_alive() and id(self._conns[t]) not in self._busy
                ]:
                    with suppress(Exception):  # a finished thread's connection
                        self._conns.pop(thread).close()
                self._conns[threading.current_thread()] = conn
        return conn

    @contextmanager
    def _maybe_shared(self) -> Iterator[None]:
        if self._memory:
            with self._shared_lock:
                yield
        else:
            yield

    # -- schema ---------------------------------------------------------------------------
    def migrate(self, conn: sqlite3.Connection | None = None) -> int:
        """Bring the schema up to the newest version; returns it. A database written by
        agentline before schema versions (user_version 0 with tables) is version 1. Before
        changing an existing database, a backup copy is written next to it
        (`self.backup_path`). Refuses (LedgerVersionError) a database newer than the code."""
        conn = conn or self._conn()
        known = len(self.migrations)
        version = _user_version(conn)
        if version > known:
            raise _too_new(self.path, version, known)
        if version == known:
            return version
        existing = version if version else (1 if _has_ledger_tables(conn) else 0)
        if 0 < existing < known and not self._memory:
            self.backup_path = backup_database(conn, self.path, existing)
            log.warning(
                "upgrading ledger %s from schema version %d to %d; backup: %s",
                self.path,
                existing,
                known,
                self.backup_path,
            )
        conn.execute("BEGIN IMMEDIATE")
        try:
            version = _user_version(conn)  # another process may have migrated meanwhile
            if version > known:
                raise _too_new(self.path, version, known)
            if version == 0 and _has_ledger_tables(conn):
                # Unversioned = made by the version-1 code. Its script only adds what is
                # missing (IF NOT EXISTS), so a version-1 database is left as it is.
                self.migrations[0].apply(conn)
                version = 1
            for m in self.migrations[version:]:
                m.apply(conn)
            conn.execute(f"PRAGMA user_version = {known:d}")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
        return known

    @property
    def schema_version(self) -> int:
        return _user_version(self._conn())

    # -- protocol -------------------------------------------------------------------------
    @contextmanager
    def _using(self) -> Iterator[sqlite3.Connection]:
        """This thread's connection, marked busy while the block runs: `close()` from another
        thread then leaves it open, and it is closed here when the block ends. Closing a
        connection that another thread is executing on crashes the interpreter (SIGSEGV)."""
        with self._maybe_shared():
            with self._conns_lock:
                if self._closed:
                    raise RuntimeError(f"SqliteLedger({self.path!r}) is closed")
            conn = self._conn()
            with self._conns_lock:
                if self._closed:
                    raise RuntimeError(f"SqliteLedger({self.path!r}) is closed")
                self._busy[id(conn)] = self._busy.get(id(conn), 0) + 1
            try:
                yield conn
            finally:
                with self._conns_lock:
                    n = self._busy.pop(id(conn), 1) - 1
                    if n:
                        self._busy[id(conn)] = n
                    close_now = self._closed and not n
                if close_now:
                    with suppress(Exception):
                        conn.close()

    @contextmanager
    def tx(self) -> Iterator[SqliteTx]:
        """A write transaction. Inside another `tx()` on the same thread it is a savepoint of
        it (its changes commit with the outer one; an error rolls back only its own). Inside a
        `read()` it is refused: a read is query-only."""
        with self._using() as conn:
            if conn.in_transaction:
                if _query_only(conn):
                    raise RuntimeError("can't write inside ledger.read(); use ledger.tx()")
                with _savepoint(conn):
                    yield SqliteTx(conn)
                return
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield SqliteTx(conn)
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            try:
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:  # leave the thread's connection usable
                    conn.execute("ROLLBACK")
                raise

    @contextmanager
    def read(self) -> Iterator[SqliteTx]:
        """A query-only snapshot. Inside a `tx()` or `read()` on the same thread it reuses
        that transaction (and sees its uncommitted writes) instead of starting another."""
        with self._using() as conn:
            if conn.in_transaction:
                yield SqliteTx(conn)
                return
            conn.execute("PRAGMA query_only = ON")
            try:
                conn.execute("BEGIN")
                try:
                    yield SqliteTx(conn)
                finally:
                    conn.execute("ROLLBACK")  # nothing to keep; ends the snapshot
            finally:
                conn.execute("PRAGMA query_only = OFF")

    def compact(self) -> None:
        """Move the write-ahead log into the database and empty it: until then it still holds
        the pages as they were before a deletion. Does what it can while others read."""
        with self._using() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def close(self) -> None:
        """Closes idle connections now; one in use by another thread closes when its
        transaction ends (see `_using`)."""
        with self._conns_lock:
            self._closed = True
            conns = [c for c in self._conns.values() if id(c) not in self._busy]
            self._conns = {}
        for conn in conns:
            with suppress(Exception):  # best effort
                conn.close()
