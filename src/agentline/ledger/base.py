"""Storage interface. The engine's scheduling logic runs in Python inside `Ledger.tx()`, using
the small set of row operations below, so a new backend (Postgres) only implements these."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Run:
    id: str
    flow: str
    flow_hash: str
    payload: Any
    status: str
    dedupe_key: str | None = None
    budget_usd: float | None = None
    cost_usd: float = 0.0
    error: str | None = None
    created_at: float = 0.0
    updated_at: float = 0.0
    deleted_at: float | None = None  # its content is gone (ledger.forget); only a stub is left


@dataclass
class Execution:
    id: str
    run_id: str
    node_id: str
    iteration: int
    status: str
    tokens_needed: int = 1
    tokens_live: int = 0
    tokens_skip: int = 0
    attempt: int = 1
    reclaims: int = 0
    lease_owner: str | None = None
    lease_expires: float | None = None
    lease_epoch: int = 0
    next_attempt_at: float = 0.0
    correlation_key: str | None = None
    reason: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    result_ref: str | None = None
    cost_usd: float = 0.0
    created_at: float = 0.0
    started_at: float | None = None
    finished_at: float | None = None

    @property
    def key(self) -> str:
        return f"{self.node_id}#{self.iteration}"


@dataclass
class Effect:
    run_id: str
    node_id: str
    iteration: int
    name: str
    status: str  # intent | committed | failed (the call raised) | redo
    idempotency_key: str | None = None
    result: Any = None
    advice: dict[str, Any] | None = None
    updated_at: float = 0.0


@dataclass
class Event:
    id: int
    correlation_key: str
    payload: Any
    received_at: float
    consumed_by: str | None = None


@dataclass
class Artifact:
    hash: str  # sha256 of the canonical JSON (kind json) or of the bytes (kind file)
    kind: str  # json | file
    media_type: str
    size: int
    summary: str
    storage: str  # inline (in blobs, keyed by hash) | file (at `path`)
    path: str | None = None
    created_at: float = 0.0


@dataclass
class ArtifactLink:
    """Lineage: an execution read or wrote the artifact `hash` under `name`."""

    run_id: str
    execution_id: str
    node_id: str
    iteration: int
    name: str
    hash: str
    direction: str  # read | wrote
    at: float = 0.0
    source_execution_id: str | None = None  # for reads: the execution that wrote it


@dataclass
class AuditEntry:
    """Who did what to which run (approve, reject, resolve, cancel, retry, deploy, ...)."""

    id: int
    at: float
    actor: str
    action: str
    run_id: str | None = None
    node_id: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class JournalEntry:
    """One line of a run's history: a node's status change, a task starting / finishing /
    failing, a retry. Append-only; `task` is the for_each item index (None for the node)."""

    id: int
    at: float
    run_id: str
    execution_id: str | None
    node_id: str | None
    iteration: int
    task: int | None
    kind: str  # status | task | retry | note
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunMessage:
    """One message of a run's conversation with its chat start node (agentline.runchat).
    `role`: user | agent | system. `detail`: run-action cards (`actions`), what applied them."""

    id: int
    run_id: str
    at: float
    role: str
    text: str
    via: str | None = None  # app | telegram:@user | slack:... | the node id for agent lines
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskRecord:
    """One item of a `for_each` node's execution. `result` is kept so a retry of the node only
    runs the tasks that didn't finish."""

    execution_id: str
    idx: int
    run_id: str
    node_id: str
    iteration: int
    status: str  # pending | running | done | failed
    attempts: int = 0
    item: Any = None
    result: Any = None
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None


@dataclass
class Job:
    """A background AI job (agentline.jobs): failure triage, a run review, a probe, an effect
    advisor call, a run chat reply. `dedupe_key` (unique when set) keeps one subject from being
    queued twice. `interactive` jobs are ones a person waits for (a click, a run chat reply):
    they go ahead of queued work and don't count against the daily background budget.
    status: queued | running | done | failed | cancelled | skipped."""

    id: str
    kind: str
    subject: str
    status: str
    dedupe_key: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    interactive: bool = False
    attempts: int = 0
    max_attempts: int = 2
    owner: str | None = None
    lease_expires: float | None = None
    cost_usd: float = 0.0
    error: str | None = None
    result: dict[str, Any] = field(default_factory=dict)
    created_at: float = 0.0
    started_at: float | None = None
    finished_at: float | None = None
    updated_at: float = 0.0


@dataclass
class RunInfo:
    """What people set on a run and what is derived from it (`run_info`; agentline.runtitles).
    Kept apart from `runs`, whose `updated_at` means that something happened in the run."""

    run_id: str
    title: str | None = None  # the name a person gave it
    auto_title: str | None = None  # from its result or input; "" when they have none
    pinned_at: float | None = None
    archived_at: float | None = None  # see RunRow.archived for whether it still counts
    source_at: float | None = None  # the run's updated_at when the derived part was filled


@dataclass
class RunRow:
    """One line of the run list: the run without its payload, its info and its number."""

    id: str
    flow: str
    status: str
    error: str | None
    cost_usd: float
    budget_usd: float | None
    created_at: float
    updated_at: float
    title: str | None
    auto_title: str | None
    pinned_at: float | None
    archived: bool  # archived, and nothing has happened in the run since
    indexed: bool  # title and search text were filled at least once
    number: int  # 1 for the pipeline's oldest run
    list_id: str | None = None  # the list (Batch) that started it, and its row there
    list_title: str | None = None
    list_row: int | None = None


@dataclass
class Batch:
    """A list (agentline.lists): one pipeline started once per row. `state`: active | paused |
    stopped (nothing more starts; the rows left are left out). Whether it is done follows from
    its rows' runs and is never stored."""

    id: str
    flow: str
    title: str
    state: str
    at_once: int
    created_by: str
    columns: list[str] = field(default_factory=list)  # the input's column names
    shared: dict[str, Any] = field(default_factory=dict)  # answers every row gets
    request_key: str | None = None  # unique: a repeated Start finds the first list
    paused_because: str | None = None  # person | budget | setup | failing
    note: str | None = None  # why it paused itself, in a sentence
    active_since: float = 0.0  # failures before a start, resume or retry don't pause it again
    created_at: float = 0.0
    updated_at: float = 0.0


@dataclass
class BatchRow:
    """A row of a list. `state`: queued (its run starts, or is retried when it has one, as soon
    as there is room) | started | left-out (`note` says why). The run_* fields are read from its
    run."""

    batch_id: str
    idx: int  # 1 for the first row
    state: str
    cells: list[str] = field(default_factory=list)  # as given, in the order of Batch.columns
    payload: dict[str, Any] = field(default_factory=dict)  # this row's own answers
    note: str | None = None
    run_id: str | None = None
    queued_by: str | None = None  # who asked for this start or retry
    run_status: str | None = None
    run_error: str | None = None
    run_title: str | None = None
    run_cost: float | None = None
    run_updated_at: float | None = None


class LedgerTx(Protocol):
    # runs
    def insert_run(self, run: Run) -> None: ...
    def get_run(self, run_id: str) -> Run | None: ...
    def get_run_by_dedupe(self, dedupe_key: str) -> Run | None: ...
    def update_run(self, run_id: str, **fields: Any) -> None: ...
    def list_runs(
        self, status: str | None = None, limit: int = 100, *, deleted: bool = False
    ) -> list[Run]:
        """Newest first. A deleted run is no run (`get_run` is None too) except with
        `deleted=True`, for totals that must still count it, and in `get_run_by_dedupe`."""
        ...

    def forget_run(self, run_id: str, at: float) -> bool: ...
    def forgotten_files(self) -> dict[str, list[str]]: ...
    def forgotten_done(self, run_id: str) -> None: ...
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
        """Record a cost; `touch=False` leaves the run's updated_at alone (a cost after the
        run ended, such as failure triage, isn't new activity); `on_execution=False` keeps it
        out of the execution's own cost (a run review isn't that step's spending), while it
        still counts for the run and its budget."""
        ...

    def list_costs(self, run_id: str) -> list[dict[str, Any]]: ...

    # run names, pins, archive and the run list (agentline.runtitles; schema version 3). None
    # of these changes a `runs` row.
    def get_run_info(self, run_id: str) -> RunInfo | None: ...
    def set_run_info(self, run_id: str, **fields: Any) -> None:
        """Set `title` (+ `title_search`), `pinned_at` or `archived_at`; the rest stays."""
        ...

    def put_run_index(self, run_id: str, auto_title: str, search: str, source_at: float) -> None:
        """Store the derived title and search text, read when `updated_at` was `source_at`."""
        ...

    def stale_run_ids(self, limit: int, since: float | None = None) -> list[str]:
        """Runs without derived text, or that ended or stopped for a person after it was
        filled; newest first. `since`: only runs updated at or after it."""
        ...

    def run_flows(self) -> list[str]:
        """The names of the pipelines that have runs, sorted."""
        ...

    def run_titles(self, run_ids: Sequence[str]) -> dict[str, str]:
        """What these runs are called, those that have a title by now."""
        ...

    def run_row(self, run_id: str) -> RunRow | None: ...
    def latest_run_rows(self) -> list[RunRow]:
        """The newest run of each pipeline."""
        ...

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
        """Newest first. `words` (folded, see runtitles.fold): each must be in the title or
        search text; `number`: the pipeline's nth run; `archived` / `pinned`: None for both;
        `before`: only runs older than this (created_at, id), for paging; `in_list`: False
        leaves out the runs a list started, True keeps only those."""
        ...

    # executions
    def insert_execution(self, ex: Execution) -> None: ...
    def get_execution(self, exec_id: str) -> Execution | None: ...
    def update_execution(
        self,
        exec_id: str,
        *,
        expect_status: str | None = None,
        expect_epoch: int | None = None,
        **fields: Any,
    ) -> bool: ...
    def list_executions(self, run_id: str) -> list[Execution]: ...
    def open_execution(self, run_id: str, node_id: str) -> Execution | None: ...
    def max_iteration(self, run_id: str, node_id: str) -> int: ...
    def claim_next(self, owner: str, now: float, lease_ttl: float) -> Execution | None: ...
    def expired_leases(self, now: float) -> list[Execution]: ...
    def waiting_by_key(self, correlation_key: str) -> list[Execution]: ...
    def count_active(self) -> int:
        """Executions that are ready, running, or failed awaiting a retry."""
        ...

    # loops
    def loop_count(self, run_id: str, edge_id: str) -> int: ...
    def inc_loop_count(self, run_id: str, edge_id: str) -> int: ...

    # effects
    def get_effect(self, run_id: str, node_id: str, iteration: int, name: str) -> Effect | None: ...
    def put_effect(self, effect: Effect) -> None: ...
    def list_effects(self, run_id: str) -> list[Effect]: ...

    # blobs (content-addressed results)
    def put_blob(self, data: bytes) -> str: ...
    def get_blob(self, ref: str) -> bytes | None: ...

    # artifacts (metadata; content is a blob or a file) and lineage
    def put_artifact(self, artifact: Artifact) -> None:
        """Insert if absent (content-addressed, so an existing row is identical)."""
        ...

    def get_artifact(self, hash: str) -> Artifact | None: ...
    def add_artifact_link(self, link: ArtifactLink) -> None:
        """Insert if absent: one row per (execution, name, direction, hash)."""
        ...

    def list_artifact_links(self, run_id: str) -> list[ArtifactLink]: ...

    # events (gate approvals, webhooks)
    def insert_event(self, correlation_key: str, payload: Any, now: float) -> int: ...
    def unconsumed_event(self, correlation_key: str, since: float = 0.0) -> Event | None: ...
    def consume_event(self, event_id: int, consumer: str) -> None: ...

    # seen webhook delivery ids / event ids (replay rejection, webhook/poller dedupe)
    def claim_delivery(self, source: str, delivery_id: str, now: float) -> bool:
        """Record `(source, delivery_id)`; False if it was recorded before."""
        ...

    # audit log (append-only)
    def add_audit(
        self,
        actor: str,
        action: str,
        run_id: str | None = None,
        node_id: str | None = None,
        detail: dict[str, Any] | None = None,
        at: float | None = None,
    ) -> int: ...
    def list_audit(self, run_id: str | None = None, limit: int = 1000) -> list[AuditEntry]:
        """Oldest first: a run's entries, or the latest `limit` entries overall."""
        ...

    # journal (append-only history per run / node / task)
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
    ) -> int: ...
    def list_journal(
        self, run_id: str, node_id: str | None = None, limit: int = 5000
    ) -> list[JournalEntry]:
        """Oldest first."""
        ...

    # run conversation (chat start node)
    def add_run_message(
        self,
        run_id: str,
        role: str,
        text: str,
        *,
        via: str | None = None,
        detail: dict[str, Any] | None = None,
        at: float | None = None,
    ) -> int: ...
    def list_run_messages(self, run_id: str, after: int = 0, limit: int = 1000) -> list[RunMessage]:
        """Oldest first, ids greater than `after`."""
        ...

    def update_run_message(self, message_id: int, detail: dict[str, Any]) -> None: ...

    # tasks (for_each items of an execution)
    def put_task(self, task: TaskRecord) -> None:
        """Insert or replace (execution_id, idx)."""
        ...

    def list_tasks(self, run_id: str, execution_id: str | None = None) -> list[TaskRecord]:
        """Ordered by execution, then idx."""
        ...

    # background AI jobs (agentline.jobs; schema version 2)
    def insert_job(self, job: Job) -> bool:
        """Insert; False (nothing written) when a job with the same dedupe_key exists."""
        ...

    def get_job(self, job_id: str) -> Job | None: ...
    def get_job_by_dedupe(self, dedupe_key: str) -> Job | None: ...
    def update_job(self, job_id: str, *, expect_status: str | None = None, **fields: Any) -> bool:
        """Set fields (and updated_at); with `expect_status`, only while the job has it."""
        ...

    def list_jobs(
        self, status: str | None = None, limit: int = 100, kind: str | None = None
    ) -> list[Job]:
        """Newest first."""
        ...

    def claim_job(self, owner: str, now: float, lease_ttl: float) -> Job | None:
        """The next queued job (oldest first, interactive ones before others), now running
        under `owner` with a lease and one more attempt."""
        ...

    def expired_jobs(self, now: float) -> list[Job]:
        """Running jobs whose lease has run out (their process stopped)."""
        ...

    def job_cost_since(self, since: float, interactive: bool = False) -> float:
        """What jobs that finished (or started) since `since` cost."""
        ...

    def prune_jobs(self, before: float) -> int:
        """Delete finished jobs older than `before`; returns how many."""
        ...

    # lists: a pipeline started once per row (agentline.lists; schema version 4)
    def insert_batch(self, batch: Batch, rows: Sequence[BatchRow]) -> bool:
        """Insert with its rows; False (nothing written) when its request_key exists."""
        ...

    def get_batch(self, batch_id: str) -> Batch | None: ...
    def get_batch_by_key(self, request_key: str) -> Batch | None: ...
    def list_batches(self, limit: int = 50) -> list[Batch]:
        """Newest first."""
        ...

    def update_batch(
        self, batch_id: str, *, expect_state: str | None = None, **fields: Any
    ) -> bool:
        """Set fields (and updated_at); with `expect_state`, only while the list has it."""
        ...

    def due_batches(self) -> list[Batch]:
        """Active lists with a queued row, oldest first."""
        ...

    def next_batch_row(self, batch_id: str) -> BatchRow | None:
        """The first queued row, with its payload and its run's fields."""
        ...

    def update_batch_row(
        self, batch_id: str, idx: int, *, expect_state: str | None = None, **fields: Any
    ) -> bool: ...
    def list_batch_rows(self, batch_id: str, *, payloads: bool = False) -> list[BatchRow]:
        """In order, with their runs' fields; `payloads`: also what each row answered."""
        ...

    def batch_counts(
        self, batch_ids: Sequence[str]
    ) -> list[tuple[str, str, str | None, int, float]]:
        """(list, row state, run status, how many, what their runs cost), grouped."""
        ...

    def batch_waiting(self, batch_id: str) -> list[tuple[int, Execution]]:
        """(row, waiting step) of the list's runs, in row order."""
        ...

    def flow_costs(self, flow: str, limit: int) -> list[float]:
        """What the pipeline's newest done runs that cost something cost."""
        ...

    def cost_since(self, since: float) -> float:
        """What all runs cost since then."""
        ...


class LedgerVersionError(RuntimeError):
    """The database's schema is newer than this agentline knows (it was opened by a newer
    version). Nothing was changed; upgrade agentline or point it at another database. The
    message is one plain line the CLI and `serve` print as is (phase 69)."""

    def __init__(self, where: str, found: int, known: int) -> None:
        self.where, self.found, self.known = where, found, known
        super().__init__(
            f"This data was made by a newer Agentline (schema {found}); this version"
            f" understands up to {known}. Install the newer version or restore a backup."
            f" Nothing was changed ({where})."
        )


class Ledger(Protocol):
    def tx(self) -> AbstractContextManager[LedgerTx]:
        """One transaction: commits when the block exits normally, rolls back (and re-raises)
        on any exception. Transactions on one ledger behave as if run one at a time, except
        that a transaction whose first operation is `claim_next` may run concurrently with
        others (it only moves one ready/failed execution to running)."""
        ...

    def read(self) -> AbstractContextManager[LedgerTx]:
        """A read-only transaction: the same row operations, but only the reading ones may be
        called (a write raises). It sees one consistent snapshot of committed data, takes no
        write lock and runs alongside `tx()` transactions and other readers. Use it for
        anything that only looks (UI and API GETs, status checks); never read in `read()` and
        then write in a separate `tx()` based on what was read (decide inside `tx()`)."""
        ...

    def close(self) -> None: ...
