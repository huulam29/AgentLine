# Phase 61: ledger schema versions, per-thread connections, read transactions

Approach: Direct (user asked to proceed without approval)

Architecture review items A4 (no database migrations) and A8 (one shared SQLite connection,
every transaction a write lock, `synchronous=NORMAL`). Everything is in `src/agentline/ledger/`;
the read-only callers moved to `ledger.read()`.

## What changed

### Schema versions and migrations
- **SQLite** (`ledger/sqlite.py`): the version is `PRAGMA user_version`. `MIGRATIONS` is an
  ordered tuple of `Migration(version, name, sql=..., fn=...)`; migration 1 is the schema as it
  was before this phase (`SCHEMA`, unchanged). `SqliteLedger(path)` runs `migrate()` when it
  opens:
  - fresh database: every migration, no backup;
  - `user_version = 0` with a `runs` table: a database made by the code before versions. It is
    version 1. Migration 1's script (all `IF NOT EXISTS`) runs, which leaves a version-1
    database unchanged and only adds tables an older database lacks; then `user_version = 1`.
    No backup (nothing is changed);
  - an older version: a backup copy first (see below), then the missing migrations and the new
    `user_version`, all in one `BEGIN IMMEDIATE` transaction. A failing migration rolls back:
    the database stays at its old version and the old code still opens it;
  - a newer version than the code knows: `LedgerVersionError` (in `ledger/base.py`, exported
    from `agentline.ledger`), naming the file, both versions and "upgrade agentline"; nothing
    is written.
  - The version is read again after taking the write lock, so several workers opening one
    database at once migrate it once.
- **Backups**: `backup_database()` uses the sqlite3 backup API (consistent, includes commits
  still in the WAL) and writes `<db>.v<old version>-backup-<YYYYmmdd-HHMMSS>` next to the
  database (`-2`, `-3` … if that name exists). `ledger.backup_path` has the path; a warning is
  logged. Backups are never deleted automatically.
- **Postgres** (`ledger/postgres.py`): the existing `schema_version` table (one row per applied
  version) is the counter. `MIGRATIONS` is a tuple of statement lists; migration 1 is the old
  `SCHEMA`. Opening runs the missing migrations inside one transaction under the existing
  schema advisory lock (Postgres DDL is transactional) and refuses a newer database with
  `LedgerVersionError`. A database from the older code already has row 1, so it is version 1.
  **No automatic backup**: take a `pg_dump` before upgrading a Postgres ledger.
- Both ledgers take `migrations=` (tests use it to add a version 2) and have a
  `schema_version` property.

### Connections and transactions
- **One SQLite connection per thread** (`threading.local`), each opened with the same pragmas
  (`synchronous=FULL`, `foreign_keys=ON`, the busy timeout); `journal_mode=WAL` is set once
  (it is persistent). The Python `RLock` is gone, so threads no longer queue behind each other
  in Python: writers wait in SQLite's busy handler, readers don't wait at all. A connection of
  a thread that has finished is closed the next time a thread opens one; `close()` closes all.
  `:memory:` databases can't be shared between connections, so they keep one connection behind
  a lock (as before).
- **`tx()`** is unchanged: `BEGIN IMMEDIATE`, commit on exit, rollback on an exception. A failed
  `COMMIT` now rolls back so the thread's connection stays usable.
- **`read()`** (new, on the `Ledger` protocol): returns the same `LedgerTx` type.
  SQLite: `PRAGMA query_only = ON` + deferred `BEGIN`, always rolled back — a WAL snapshot that
  takes no write lock, never waits for a writer and never blocks one; any write raises
  (`attempt to write a readonly database`). Postgres: `REPEATABLE READ, READ ONLY` and no
  advisory lock — one snapshot for the block, never a serialization failure.
- **Callers moved to `read()`**: `GET /runs`, `/runs/{id}`, `/runs/{id}/journal`, `/approvals`,
  `/artifacts/{digest}` (`artifact_payload`) in `api/runs.py`; `App.get_run`, `executions`,
  `result`, `artifact`, `artifacts`, `lineage`, `waiting_gates`, `audit_log`,
  `_prune_versions` in `app.py`; `Worker._idle`. Scheduler code, claims, fencing and
  everything that writes still use `tx()`.

### Durability: `synchronous=FULL`
With WAL + `NORMAL`, a commit is durable against a process crash but not against power loss or
an OS crash: the last commits can vanish. The effect guard (ARCHITECTURE.md §6) relies on the
`intent` row being on disk **before** the external call; losing it means a PR or deploy that
happened is not known to have happened, which is exactly the duplicate the guard exists to
stop. `FULL` fsyncs the WAL on every commit: a few ms per write transaction on an SSD. Reads
cost nothing extra. Both 50-job chaos runs stay clean (durable ~8 s, pipeline ~18 s).

## How to add a migration
1. Append to `MIGRATIONS` in **both** `ledger/sqlite.py` and `ledger/postgres.py`, with the
   next version number. Never edit an earlier entry or `SCHEMA` (databases already have it).
   SQLite: `Migration(2, "what it does", sql="ALTER TABLE ...;\nCREATE INDEX ...;")`, or
   `fn=` for data changes in Python (it gets the connection, inside the transaction).
   Postgres: a tuple of single statements (no `;` inside).
2. Update the code that reads the rows: rows are turned into dataclasses with `SELECT *` and
   `**dict(row)` (`Run`, `Execution`, `JournalEntry`, …), so **a new column needs the matching
   dataclass field** (with a default) in `ledger/base.py`, or reads fail.
3. Add a test that opens a database at the previous version (build it with the old
   `MIGRATIONS[:n]` via `migrations=`) and checks the data after the upgrade; the contract
   suite then runs against the new schema.
4. Remember older code refuses the new database: a downgrade means restoring the backup.

## Tests
- `tests/ledger/test_sqlite_schema.py`: new database at the newest version; unversioned
  database (made with `SCHEMA`) recognised as version 1 with an identical `sqlite_master` and
  no backup; a missing table added; migration with backup (backup is the old version, data
  included); backup includes commits still in the WAL; a failing migration changes nothing;
  a Python migration; newer version refused untouched; six concurrent openers migrate once;
  per-thread connections with the pragmas, finished threads' connections closed; `:memory:`.
- `tests/ledger/test_contract.py` (both backends): `read()` sees committed rows, refuses
  writes, propagates errors, is one snapshot while another ledger commits, doesn't wait for an
  open write transaction, and readers + writers on several threads and two ledger instances
  run with no `database is locked` and no lost update.
- `uv run python -m demo.chaos --target durable --jobs 50 --expect-clean` and
  `--target pipeline --jobs 50 --expect-clean`: clean.

## Windows
Nothing here is POSIX-only: backup names have no `:` (`YYYYmmdd-HHMMSS`), the backup is
written through the sqlite3 backup API (no copying of a WAL file another process has open),
and per-thread connections need no file locks of their own (SQLite's locking is used; the
engine/app locks of phase 56 are unchanged).

## Known limits
- Postgres was not run against a real server here (no server on the build machine; the
  contract tests skip without `AGENTLINE_PG_DSN`). The migration and `read()` code paths there
  are untested.
- No automatic backup for Postgres.
- SQLite migrations run inside a transaction, so they can't change `PRAGMA foreign_keys` (a
  table rebuild that needs it off must do the rebuild without FK checks some other way).
- Only version 1 exists, so no real upgrade has shipped yet; tests use a version 2 of their own.
- Readers in `read()` hold a WAL snapshot: a very long read stops checkpoints from finishing
  until it ends. All current readers are short.
- A `read()` result can be stale the moment it returns: anything that decides and then
  writes must do both inside one `tx()` (the scheduler already does).
