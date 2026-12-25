"""SQLite schema versions and migrations (phase 54)."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

import pytest

from agentline.ledger import LedgerVersionError, SqliteLedger
from agentline.ledger.base import Run
from agentline.ledger.sqlite import MIGRATIONS, SCHEMA, SCHEMA_VERSION, Migration

T0 = 1_700_000_000.0


def _run(run_id: str) -> Run:
    return Run(id=run_id, flow="f", flow_hash="h", payload={"t": run_id}, status="running",
               created_at=T0, updated_at=T0)  # fmt: skip


def _row(tx: Any, run_id: str) -> tuple[Any, ...] | None:
    """A run's version 1 columns, read without today's code: that needs today's schema."""
    row = tx.c.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return tuple(row)[:11] if row else None


def _old_database(path: Path) -> None:
    """A database as the code before schema versions made it: the schema, user_version 0."""
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT INTO runs (id, flow, flow_hash, payload_json, status, created_at, updated_at)"
        " VALUES ('old', 'f', 'h', '{}', 'done', 1, 1)"
    )
    conn.commit()
    conn.close()


def _schema(path: Path) -> list[tuple[str, str]]:
    conn = sqlite3.connect(path)
    try:
        return conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"
        ).fetchall()
    finally:
        conn.close()


def _user_version(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


def _backups(path: Path) -> list[Path]:
    return sorted(path.parent.glob(f"{path.name}.v*-backup-*"))


BASE = MIGRATIONS[:1]  # version 1: the tests below add a version 2 of their own on top
V2 = Migration(2, "deliveries.note", "ALTER TABLE webhook_deliveries ADD COLUMN note TEXT;\n"
               "CREATE INDEX deliveries_note ON webhook_deliveries (note);")  # fmt: skip


def test_new_database_gets_the_newest_version(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    ledger = SqliteLedger(path)
    assert ledger.schema_version == SCHEMA_VERSION == len(MIGRATIONS)
    assert ledger.backup_path is None and _backups(path) == []
    ledger.close()
    assert _user_version(path) == SCHEMA_VERSION


def test_unversioned_database_is_version_1_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    _old_database(path)
    before = _schema(path)
    ledger = SqliteLedger(path, migrations=BASE)
    with ledger.read() as tx:
        assert _row(tx, "old") is not None
    assert ledger.schema_version == 1 and ledger.backup_path is None
    ledger.close()
    assert _schema(path) == before and _backups(path) == []


def test_unversioned_database_missing_a_table_gets_it(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    _old_database(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE run_messages")
    conn.close()
    ledger = SqliteLedger(path)
    with ledger.tx() as tx:
        tx.add_run_message("old", "user", "hi")
    ledger.close()


def test_migration_backs_up_then_applies(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    _old_database(path)
    ledger = SqliteLedger(path, migrations=(*BASE, V2))
    assert ledger.schema_version == 2
    with ledger.read() as tx:
        assert _row(tx, "old") is not None
        info = tx.c.execute("PRAGMA table_info(webhook_deliveries)")  # type: ignore[attr-defined]
        cols = [r["name"] for r in info]
    assert "note" in cols
    ledger.close()
    [backup] = _backups(path)
    assert ledger.backup_path == backup and backup.name.startswith("ledger.db.v1-backup-")
    old = SqliteLedger(
        backup, migrations=BASE
    )  # the backup is the version-1 database, data included
    assert old.schema_version == 1
    with old.read() as tx:
        assert _row(tx, "old") is not None
    old.close()
    assert "note" not in dict(_schema(backup))["webhook_deliveries"]  # untouched


def test_backup_includes_commits_still_in_the_wal(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    first = SqliteLedger(path, migrations=BASE)
    with first.tx() as tx:
        tx.insert_run(_run("in-wal"))
    # `first` stays open, so the commit may still sit in the WAL file
    second = SqliteLedger(path, migrations=(*BASE, V2))
    assert second.backup_path is not None
    conn = sqlite3.connect(second.backup_path)
    assert conn.execute("SELECT id FROM runs").fetchall() == [("in-wal",)]
    conn.close()
    first.close()
    second.close()


def test_failed_migration_changes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    SqliteLedger(path, migrations=BASE).close()
    bad = Migration(2, "broken", "ALTER TABLE runs ADD COLUMN x TEXT;\nNOT SQL AT ALL;")
    with pytest.raises(sqlite3.OperationalError):
        SqliteLedger(path, migrations=(*BASE, bad))
    assert _user_version(path) == 1
    assert "x TEXT" not in dict(_schema(path))["runs"]
    SqliteLedger(path, migrations=BASE).close()  # still opens with the old code


def test_migration_in_python(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    ledger = SqliteLedger(path, migrations=BASE)
    with ledger.tx() as tx:
        tx.claim_delivery("github", "d1", T0)
    ledger.close()

    def fill(conn: sqlite3.Connection) -> None:
        conn.execute("UPDATE webhook_deliveries SET note = 'from ' || source")

    v3 = Migration(3, "fill notes", fn=fill)
    ledger = SqliteLedger(path, migrations=(*BASE, V2, v3))
    with ledger.read() as tx:
        row = tx.c.execute("SELECT note FROM webhook_deliveries").fetchone()  # type: ignore[attr-defined]
    assert row[0] == "from github" and ledger.schema_version == 3
    ledger.close()


def test_newer_database_is_refused_untouched(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    nxt = Migration(SCHEMA_VERSION + 1, "from the future", "CREATE TABLE future_t (x TEXT);")
    SqliteLedger(path, migrations=(*MIGRATIONS, nxt)).close()
    before = _schema(path)
    with pytest.raises(LedgerVersionError) as err:
        SqliteLedger(path)
    msg = str(err.value)
    assert f"(schema {SCHEMA_VERSION + 1})" in msg and f"up to {SCHEMA_VERSION}." in msg
    assert "made by a newer Agentline" in msg and str(path) in msg and "\n" not in msg
    assert _schema(path) == before and _user_version(path) == SCHEMA_VERSION + 1
    assert _backups(path) == []


def test_migration_2_adds_the_jobs_table_to_a_version_1_database(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    v1 = SqliteLedger(path, migrations=BASE)
    with v1.tx() as tx:
        tx.insert_run(_run("kept"))
    v1.close()
    assert "jobs" not in dict(_schema(path))
    ledger = SqliteLedger(path, migrations=MIGRATIONS[:2])
    assert ledger.schema_version == 2 and ledger.backup_path is not None
    assert ledger.backup_path.name.startswith("ledger.db.v1-backup-")
    from agentline.ledger.base import Job

    with ledger.tx() as tx:
        assert _row(tx, "kept") is not None
        job = Job(id="j1", kind="triage", subject="t1", status="queued", dedupe_key="k",
                  created_at=T0, updated_at=T0)  # fmt: skip
        assert tx.insert_job(job) and not tx.insert_job(job)
    ledger.close()
    assert "jobs" not in dict(_schema(ledger.backup_path))  # the backup is version 1


def test_migration_3_adds_run_info_and_leaves_the_runs_alone(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    v2 = SqliteLedger(path, migrations=MIGRATIONS[:2])
    with v2.tx() as tx:
        tx.insert_run(_run("kept"))
        before = _row(tx, "kept")
    v2.close()
    ledger = SqliteLedger(path)
    assert ledger.schema_version == SCHEMA_VERSION and ledger.backup_path is not None
    with ledger.tx() as tx:
        assert _row(tx, "kept") == before
        assert tx.get_run_info("kept") is None and tx.stale_run_ids(10) == ["kept"]
        assert [r.id for r in tx.search_runs()] == ["kept"]
    ledger.close()
    assert "run_info" not in dict(_schema(ledger.backup_path))


def test_migration_4_adds_lists_and_leaves_the_runs_alone(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    v3 = SqliteLedger(path, migrations=MIGRATIONS[:3])
    with v3.tx() as tx:
        tx.insert_run(_run("kept"))
        tx.set_run_info("kept", title="Travel")
        before = _row(tx, "kept")
    v3.close()
    ledger = SqliteLedger(path)
    assert ledger.schema_version == SCHEMA_VERSION and ledger.backup_path is not None
    assert ledger.backup_path.name.startswith("ledger.db.v3-backup-")
    with ledger.read() as tx:
        assert _row(tx, "kept") == before
        assert [(r.title, r.list_id) for r in tx.search_runs(in_list=False)] == [("Travel", None)]
        assert tx.list_batches() == [] and tx.due_batches() == []
    ledger.close()
    assert "batches" not in dict(_schema(ledger.backup_path))


def test_many_processes_opening_at_once_migrate_once(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    _old_database(path)
    errors: list[BaseException] = []
    opened: list[SqliteLedger] = []
    start = threading.Barrier(6)

    def open_it() -> None:
        try:
            start.wait()
            opened.append(SqliteLedger(path, migrations=(*BASE, V2)))
        except BaseException as e:
            errors.append(e)

    threads = [threading.Thread(target=open_it) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not errors, errors
    assert {lg.schema_version for lg in opened} == {2}
    for lg in opened:
        lg.close()


def test_each_thread_gets_its_own_connection(tmp_path: Path) -> None:
    ledger = SqliteLedger(tmp_path / "ledger.db")
    seen: list[object] = []

    def grab() -> None:
        with ledger.read() as tx:
            seen.append(tx.c)  # type: ignore[attr-defined]

    grab()
    t = threading.Thread(target=grab)
    t.start()
    t.join()
    assert seen[0] is not seen[1]
    conn = seen[1]
    assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2  # type: ignore[attr-defined]
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1  # type: ignore[attr-defined]
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"  # type: ignore[attr-defined]
    grab()  # a finished thread's connection is closed when a new one opens
    t = threading.Thread(target=grab)
    t.start()
    t.join()
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")  # type: ignore[attr-defined]
    ledger.close()
    with pytest.raises(RuntimeError, match="closed"):
        ledger.read().__enter__()


def test_memory_database_is_shared_by_threads() -> None:
    ledger = SqliteLedger(":memory:")
    with ledger.tx() as tx:
        tx.insert_run(_run("r1"))
    found: list[bool] = []

    def look() -> None:
        with ledger.read() as tx:
            found.append(tx.get_run("r1") is not None)

    t = threading.Thread(target=look)
    t.start()
    t.join()
    assert found == [True]
    ledger.close()


def test_close_while_other_threads_are_mid_transaction(tmp_path: Path) -> None:
    """close() from one thread must not close a connection another thread is executing on
    (that crashed the interpreter with SIGSEGV); the busy one closes when its block ends."""
    ledger = SqliteLedger(tmp_path / "busy.db")
    inside = threading.Barrier(5)
    release = threading.Event()
    errors: list[BaseException] = []

    def work(i: int) -> None:
        try:
            with ledger.read() if i % 2 else ledger.tx() as tx:
                inside.wait(timeout=10)
                release.wait(timeout=10)
                tx.list_runs()
        except BaseException as e:
            errors.append(e)

    # one writer (tx) and three readers (read), all inside their block when close() runs
    threads = [threading.Thread(target=work, args=(i,)) for i in (0, 1, 3, 5)]
    for t in threads:
        t.start()
    inside.wait(timeout=10)
    ledger.close()  # while all four are inside a transaction
    release.set()
    for t in threads:
        t.join(timeout=10)
    assert not errors, errors
    with pytest.raises(RuntimeError, match="closed"), ledger.read():
        pass


def test_migration_5_keeps_every_run_undeleted(tmp_path: Path) -> None:
    path = tmp_path / "l.db"
    v4 = SqliteLedger(path, migrations=MIGRATIONS[:4])
    with v4.tx() as tx:
        tx.insert_run(_run("kept"))
        before = _row(tx, "kept")
    v4.close()
    ledger = SqliteLedger(path)
    with ledger.read() as tx:
        assert _row(tx, "kept") == before
        run = tx.get_run("kept")
        assert run is not None and run.deleted_at is None
        assert [r.id for r in tx.list_runs()] == ["kept"] and tx.forgotten_files() == {}
    ledger.close()
