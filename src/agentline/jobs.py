"""Background AI jobs (phase 65): one durable queue and one runner for every model call the
engine makes on its own.

Failure triage, run reviews, probes, the effect advisor and run chat replies used to call the
Chat's harness from their own loops, each with its own polling and concurrency and no shared
spending cap. Now:

- **The queue** is the ledger's `jobs` table (schema version 2). A job has a kind, a subject,
  a status (queued | running | done | failed | cancelled | skipped), attempts, times, its cost,
  an error (the plain reason a person reads) and a `dedupe_key`: the same subject is never
  queued twice.
- **The loops only enqueue** (`enqueue`): finding failures and finished runs costs no model
  call. Triage still classifies configuration failures locally, at once and for free.
- **One runner** (`JobRunner.run`) claims queued jobs and runs them: at most
  `[background] concurrency` at a time (default 1), each within `job_timeout_s`, with a lease the
  runner renews. A job whose process died is queued again (or failed after `max_attempts`) once
  its lease runs out, so nothing stays "running" after a restart.
- **Inline calls** (`JobRunner.call`): the advisor (a step waits for it) and run chat replies (a
  person waits) run through the same slots and timeout, ahead of queued work, and are recorded
  as jobs too. Clicks (Triage, Review, Probe) do the same as interactive jobs.
- **Spending**: background jobs (not interactive ones) stop for the day once their costs reach
  `[background] daily_budget_usd` (default $1; 0 turns paid background AI off). A job that
  can't run is `skipped` and its reason is written where its result would appear (the triage
  or review record, the probe, the advisor's answer).
- **Consent**: `[background] triage` (default on) and `reviews` (default off: a review runs when
  someone asks, or after negative feedback) turn the automatic loops on and off.
  `AGENTLINE_TRIAGE=off`, `AGENTLINE_REVIEW=off` and `AGENTLINE_ADVISOR=off` still win.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
import time
import tomllib
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol, TypeVar

from agentline.errors import ValidationError
from agentline.ledger.base import Job

log = logging.getLogger("agentline.jobs")

KINDS = ("triage", "review", "probe", "advisor", "runchat")
STATUSES = ("queued", "running", "done", "failed", "cancelled", "skipped")
FINAL = ("done", "failed", "cancelled", "skipped")
DEFAULTS: dict[str, Any] = {
    "daily_budget_usd": 1.0,
    "triage": True,
    "reviews": False,
    "concurrency": 1,
    "job_timeout_s": 600.0,
}
ENV_SWITCHES = {
    "triage": "AGENTLINE_TRIAGE",
    "reviews": "AGENTLINE_REVIEW",
    "advisor": "AGENTLINE_ADVISOR",
}
LEASE_TTL = 30.0
POLL = 1.0
KEEP_DAYS = 30
PROBE_TIMEOUT_FACTOR = 3  # a probe replays a whole agent node

T = TypeVar("T")


# -- settings ---------------------------------------------------------------------------------
def _raw(cfg: Any) -> dict[str, Any]:
    return dict(getattr(cfg, "raw", None) or {})


def settings(cfg: Any) -> dict[str, Any]:
    """`[background]` with the defaults filled in (bad values fall back). Without a `reviews`
    key, an explicit `[review] auto = "signals" | "all"` from before phase 65 keeps automatic
    reviews on."""
    raw = _raw(cfg)
    bg = dict(raw.get("background") or {})
    out = dict(DEFAULTS)
    v = bg.get("daily_budget_usd")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        out["daily_budget_usd"] = float(v)
    for k in ("triage", "reviews"):
        if isinstance(bg.get(k), bool):
            out[k] = bg[k]
    if "reviews" not in bg:
        old = (raw.get("review") or {}).get("auto")
        out["reviews"] = old in ("signals", "all")
    v = bg.get("concurrency")
    if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 8:
        out["concurrency"] = v
    v = bg.get("job_timeout_s")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        out["job_timeout_s"] = float(v)
    return out


def env_off(switch: str) -> bool:
    """AGENTLINE_TRIAGE / AGENTLINE_REVIEW / AGENTLINE_ADVISOR = off (tests, harnesses)."""
    name = ENV_SWITCHES[switch]
    return os.environ.get(name, "").strip().lower() in ("off", "0", "false")


def triage_on(cfg: Any) -> bool:
    return bool(settings(cfg)["triage"]) and not env_off("triage")


def reviews_on(cfg: Any) -> bool:
    return bool(settings(cfg)["reviews"]) and not env_off("reviews")


def check(values: dict[str, Any]) -> dict[str, Any]:
    b = values.get("daily_budget_usd")
    if not isinstance(b, (int, float)) or isinstance(b, bool) or b < 0 or b > 10_000:
        raise ValidationError("daily_budget_usd must be a number of dollars from 0 to 10000")
    for k in ("triage", "reviews"):
        if not isinstance(values.get(k), bool):
            raise ValidationError(f"{k} must be true or false")
    return values


def save(path: Path, changes: dict[str, Any]) -> dict[str, Any]:
    """Write `[background]` (only the keys given change; concurrency and job_timeout_s are kept
    as they are). Returns the new settings."""
    from agentline.config import Config
    from agentline.tomlwrite import set_plain_table, write_file

    text = path.read_text(encoding="utf-8") if path.exists() else ""
    raw = tomllib.loads(text) if text.strip() else {}
    table = dict(raw.get("background") or {})
    current = settings(Config.from_dict(raw, path) if raw else None)
    for k in ("daily_budget_usd", "triage", "reviews"):
        if k in changes and changes[k] is not None:
            current[k] = changes[k]
    if isinstance(current["daily_budget_usd"], int):
        current["daily_budget_usd"] = float(current["daily_budget_usd"])
    check(current)
    for k in ("daily_budget_usd", "triage", "reviews"):
        table[k] = current[k]
    new = set_plain_table(text, "background", table)
    Config.from_dict(tomllib.loads(new), path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_file(path, new)
    return settings(Config.from_dict(tomllib.loads(new), path))


def status(app: Any, cfg: Any) -> dict[str, Any]:
    """GET /api/background: the settings, today's background spending, the env switches."""
    from agentline import costs

    s = settings(cfg)
    return {
        **s,
        "spent_today_usd": round(costs.background_spent(app), 6),
        "env_off": {k: env_off(k) for k in ENV_SWITCHES},
    }


def skip_reason(app: Any, cfg: Any) -> str | None:
    """Why a background job may not spend money now, or None."""
    from agentline import costs

    budget = settings(cfg)["daily_budget_usd"]
    if budget <= 0:
        return (
            "Background AI is off ([background] daily_budget_usd = 0): turn it on in Settings →"
            " General, or start it yourself."
        )
    spent = costs.background_spent(app)
    if spent >= budget - 1e-9:
        return (
            f"Today's background AI budget is used up (${spent:.2f} of ${budget:.2f}). It"
            " starts again at midnight UTC; raise it in Settings → General, or start it"
            " yourself."
        )
    return None


def job_dict(j: Job) -> dict[str, Any]:
    """A job as the API shows it (the payload is internal)."""
    d = asdict(j)
    d.pop("payload", None)
    d["reason"] = j.error
    return d


# -- handlers ---------------------------------------------------------------------------------
@dataclass
class Deps:
    """What the jobs need, built once by `serve` (create_server) instead of each loop reading
    the web server's state. `files` follows live reloads (.config / .registry)."""

    app: Any
    files: Any
    issues: Any = None
    incidents: Any = None
    triage_store: Any = None
    review_store: Any = None
    runchat: Any = None  # the RunChatLoop the runs API shares ("thinking…")

    @property
    def config(self) -> Any:
        return getattr(self.files, "config", None)


@dataclass
class JobCtx:
    job: Job
    deps: Deps
    runner: JobRunner
    cost: float = 0.0  # what the job spent; set by the handler


class JobError(Exception):
    """An inline job that didn't produce a result: `status` is skipped, failed or cancelled."""

    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason


class Handler(Protocol):
    async def run(self, ctx: JobCtx) -> dict[str, Any]:
        """Do the work; set ctx.cost. Returns {"status"?, "error"?, ...result}."""
        ...

    def finish(self, deps: Deps, job: Job, status: str, reason: str) -> None:
        """The job ended without its handler's result (skipped, failed, cancelled,
        interrupted): write `reason` where the result would appear."""
        ...


def _status_of(rec_status: str | None) -> str:
    return rec_status if rec_status in ("failed", "skipped") else "done"


class TriageHandler:
    async def run(self, ctx: JobCtx) -> dict[str, Any]:
        from agentline import triage

        d = ctx.deps
        f = triage.Failure(**ctx.job.payload["failure"])
        store = d.triage_store or triage.TriageStore()
        rec = await triage.triage(d.app, d.files, f, store=store, issues=d.issues, force=True)
        ctx.cost = float(rec.get("cost_usd") or 0.0)
        return {
            "status": _status_of(rec.get("status")),
            "error": rec.get("error"),
            "record": rec.get("id"),
        }

    def finish(self, deps: Deps, job: Job, status: str, reason: str) -> None:
        from agentline import triage

        f = triage.Failure(**job.payload["failure"])
        store = deps.triage_store or triage.TriageStore()
        rec = store.get(f.id) or triage._record(f, False)
        rec.update(status="failed" if status == "failed" else "skipped", error=reason)
        rec.pop("queued", None)
        store.save(rec)


class ReviewHandler:
    async def run(self, ctx: JobCtx) -> dict[str, Any]:
        from agentline import review

        d = ctx.deps
        run_id = str(ctx.job.payload["run"])
        store = d.review_store or review.ReviewStore()
        rec = await review.review(
            d.app, d.files, run_id, store=store, triage_store=d.triage_store, force=True
        )
        ctx.cost = float(rec.get("cost_usd") or 0.0)
        if rec.get("status") == "done" and ctx.job.payload.get("probe", True):
            for i in review.probe_candidates(rec, d.config):
                await asyncio.to_thread(
                    ctx.runner.enqueue,
                    "probe",
                    f"{rec['id']}#{i}",
                    {"review": rec["id"], "index": i},
                    f"probe:{ctx.job.id}:{i}",
                )
        return {
            "status": _status_of(rec.get("status")),
            "error": rec.get("error"),
            "record": rec.get("id"),
        }

    def finish(self, deps: Deps, job: Job, status: str, reason: str) -> None:
        from agentline import feedback, review

        run_id = str(job.payload["run"])
        store = deps.review_store or review.ReviewStore()
        rec = store.get(review.review_id(run_id)) or review._record(
            run_id, str(job.payload.get("flow") or ""), False
        )
        rec.update(status="failed" if status == "failed" else "skipped", error=reason)
        rec.pop("queued", None)
        upto = int(job.payload.get("upto") or 0)
        if upto:
            rec["feedback_upto"] = max(upto, int(rec.get("feedback_upto") or 0))
            with contextlib.suppress(OSError):
                feedback.clear_pending(run_id, upto)
        store.save(rec)


class ProbeHandler:
    async def run(self, ctx: JobCtx) -> dict[str, Any]:
        from agentline import probe, review

        d = ctx.deps
        store = d.review_store or review.ReviewStore()
        p = await probe.probe(
            d.app, d.files, ctx.job.payload["review"], int(ctx.job.payload["index"]), store=store
        )
        ctx.cost = float(p.get("cost_usd") or 0.0)
        return {
            "status": _status_of(p.get("status")),
            "error": p.get("error"),
            "record": p.get("id"),
        }

    def finish(self, deps: Deps, job: Job, status: str, reason: str) -> None:
        from agentline import probe, review

        store = deps.review_store or review.ReviewStore()
        probe.mark(store, job.payload["review"], int(job.payload["index"]), status, reason)


class InlineOnly:
    """Advisor and run chat jobs run inline (`JobRunner.call`): there is nothing to redo from
    the queue, and nothing to write back when one is interrupted."""

    async def run(self, ctx: JobCtx) -> dict[str, Any]:
        raise JobError("failed", "this job can only run while its caller waits")

    def finish(self, deps: Deps, job: Job, status: str, reason: str) -> None:
        return None


def default_handlers() -> dict[str, Handler]:
    return {
        "triage": TriageHandler(),
        "review": ReviewHandler(),
        "probe": ProbeHandler(),
        "advisor": InlineOnly(),
        "runchat": InlineOnly(),
    }


# -- the runner -------------------------------------------------------------------------------
def new_id() -> str:
    return "j" + uuid.uuid4().hex[:12]


class JobRunner:
    """Runs queued jobs and inline calls under one concurrency limit (see the module doc)."""

    def __init__(
        self,
        deps: Deps,
        *,
        handlers: dict[str, Handler] | None = None,
        owner: str | None = None,
        lease_ttl: float = LEASE_TTL,
        poll: float = POLL,
    ) -> None:
        self.deps = deps
        self.handlers: dict[str, Handler] = {**default_handlers(), **(handlers or {})}
        self.owner = owner or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
        self.lease_ttl = lease_ttl
        self.poll = poll
        self.tasks: dict[str, asyncio.Task[Any]] = {}  # job id -> the task running it
        self._cancelled: set[str] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._cond: asyncio.Condition | None = None
        self._wake: asyncio.Event | None = None
        self._active = 0
        self._waiting = 0  # inline calls waiting for a slot (they go first)

    # -- plumbing -----------------------------------------------------------------------------
    @property
    def app(self) -> Any:
        return self.deps.app

    def settings(self) -> dict[str, Any]:
        return settings(self.deps.config)

    def _sync(self) -> asyncio.Condition:
        loop = asyncio.get_running_loop()
        if self._loop is not loop or self._cond is None:
            self._loop = loop
            self._cond = asyncio.Condition()
            self._wake = asyncio.Event()
            self._active = 0
            self._waiting = 0
        return self._cond

    def wake(self) -> None:
        """Have `run` look at the queue now (safe from any thread)."""
        loop, ev = self._loop, self._wake
        if loop is None or ev is None:
            return
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(ev.set)

    def timeout_for(self, kind: str) -> float:
        t = float(self.settings()["job_timeout_s"])
        return t * PROBE_TIMEOUT_FACTOR if kind == "probe" else t

    async def _acquire(self, priority: bool) -> None:
        cond = self._sync()
        limit = int(self.settings()["concurrency"])
        async with cond:
            if priority:
                self._waiting += 1
                try:
                    await cond.wait_for(lambda: self._active < limit)
                finally:
                    self._waiting -= 1
            else:
                await cond.wait_for(lambda: self._active < limit and self._waiting == 0)
            self._active += 1

    def _try_acquire(self) -> bool:
        """A slot for a queued job, without waiting (the claim loop)."""
        self._sync()
        if self._active < int(self.settings()["concurrency"]) and self._waiting == 0:
            self._active += 1
            return True
        return False

    async def _release(self) -> None:
        cond = self._sync()
        async with cond:
            self._active = max(0, self._active - 1)
            cond.notify_all()
        if self._wake is not None:
            self._wake.set()

    def _tx(self, fn: Callable[[Any], T]) -> T:
        with self.app.ledger.tx() as tx:
            return fn(tx)

    async def _db(self, fn: Callable[[Any], T]) -> T:
        return await asyncio.to_thread(self._tx, fn)

    def _end(
        self,
        job_id: str,
        status: str,
        *,
        cost: float = 0.0,
        error: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> bool:
        now = time.time()
        return self._tx(
            lambda tx: tx.update_job(
                job_id,
                expect_status="running",
                status=status,
                cost_usd=cost,
                error=error,
                result=result or {},
                finished_at=now,
                lease_expires=None,
            )
        )

    def _finish(self, job: Job, status: str, reason: str) -> None:
        handler = self.handlers.get(job.kind)
        if handler is None:
            return
        try:
            handler.finish(self.deps, job, status, reason)
        except Exception as e:  # the record is best effort; the job row has the reason
            log.warning("job %s (%s): couldn't record %s: %s", job.id, job.kind, status, e)

    # -- queue --------------------------------------------------------------------------------
    def enqueue(
        self,
        kind: str,
        subject: str,
        payload: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
        *,
        max_attempts: int = 2,
    ) -> Job | None:
        """Queue a job; None when one with the same dedupe key exists (never twice)."""
        if kind not in self.handlers:
            raise ValueError(f"unknown job kind {kind!r}")
        now = time.time()
        job = Job(
            id=new_id(),
            kind=kind,
            subject=subject,
            status="queued",
            dedupe_key=dedupe_key,
            payload=dict(payload or {}),
            max_attempts=max_attempts,
            created_at=now,
            updated_at=now,
        )
        if not self._tx(lambda tx: tx.insert_job(job)):
            return None
        self.wake()
        return job

    def queued(self, dedupe_key: str) -> Job | None:
        return self._tx(lambda tx: tx.get_job_by_dedupe(dedupe_key))

    def list(self, limit: int = 100, status: str | None = None) -> list[Job]:
        with self.app.ledger.read() as tx:
            return tx.list_jobs(status, limit)

    def cancel(self, job_id: str, reason: str = "Cancelled in Settings → General.") -> Job | None:
        """Cancel a queued or running job (a running one is stopped if it runs here). Returns
        the job, or None when there is none; a finished job is returned unchanged."""
        job = self._tx(lambda tx: tx.get_job(job_id))
        if job is None or job.status in FINAL:
            return job
        now = time.time()
        ok = self._tx(
            lambda tx: tx.update_job(
                job_id,
                expect_status=job.status,
                status="cancelled",
                error=reason,
                finished_at=now,
                lease_expires=None,
            )
        )
        if not ok:
            return self._tx(lambda tx: tx.get_job(job_id))
        task = self.tasks.get(job_id)
        if task is not None and not task.done():
            self._cancelled.add(job_id)
            loop = self._loop
            if loop is not None:
                loop.call_soon_threadsafe(task.cancel)
        self._finish(job, "cancelled", reason)
        return self._tx(lambda tx: tx.get_job(job_id))

    def reclaim(self, now: float | None = None) -> list[Job]:
        """Running jobs whose lease ran out (their engine stopped): queued again while they
        have attempts left, else failed. Inline jobs (their caller is gone) fail."""
        now = time.time() if now is None else now
        out = []
        for job in self._tx(lambda tx: tx.expired_jobs(now)):
            if job.id in self.tasks:
                continue  # ours, still going (the heartbeat is late)
            inline = job.interactive or job.payload.get("inline")
            if inline or job.attempts >= job.max_attempts or job.kind not in self.handlers:
                reason = (
                    "Interrupted: the engine stopped while this ran"
                    + ("" if inline else f" ({job.attempts} times)")
                    + "."
                )
                if self._end(job.id, "failed", error=reason):
                    self._finish(job, "failed", reason)
            else:
                self._tx(
                    lambda tx, j=job: tx.update_job(
                        j.id,
                        expect_status="running",
                        status="queued",
                        owner=None,
                        lease_expires=None,
                        error="interrupted (the engine stopped); queued again",
                    )
                )
            out.append(job)
        return out

    def _heartbeat(self) -> None:
        until = time.time() + self.lease_ttl
        for jid in list(self.tasks):
            self._tx(
                lambda tx, j=jid: tx.update_job(j, expect_status="running", lease_expires=until)
            )

    async def run(self, stop: asyncio.Event) -> None:
        """Claim and run queued jobs until `stop`; then stop the ones running here (they are
        queued again for the next start)."""
        self._sync()
        with contextlib.suppress(Exception):
            await self._db(lambda tx: tx.prune_jobs(time.time() - KEEP_DAYS * 86400))
        mine: set[asyncio.Task[Any]] = set()
        try:
            while not stop.is_set():
                try:
                    await asyncio.to_thread(self.reclaim)
                    await asyncio.to_thread(self._heartbeat)
                    while not stop.is_set() and self._try_acquire():
                        now = time.time()
                        job = await self._db(
                            lambda tx, n=now: tx.claim_job(self.owner, n, self.lease_ttl)
                        )
                        if job is None:
                            await self._release()
                            break
                        task = asyncio.create_task(self._execute(job))
                        self.tasks[job.id] = task
                        mine.add(task)
                        task.add_done_callback(mine.discard)
                except Exception as e:  # never let the runner take the engine down
                    log.warning("job runner: %s", e)
                assert self._wake is not None
                self._wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(_first(stop.wait(), self._wake.wait()), self.poll)
        finally:
            for task in list(mine):
                task.cancel()
            if mine:
                await asyncio.gather(*mine, return_exceptions=True)

    async def _execute(self, job: Job) -> None:
        """One queued job, in a slot taken by `run`."""
        ctx = JobCtx(job, self.deps, self)
        handler = self.handlers[job.kind]
        try:
            reason = await asyncio.to_thread(skip_reason, self.app, self.deps.config)
            if reason is not None:
                if await asyncio.to_thread(self._end, job.id, "skipped", error=reason):
                    await asyncio.to_thread(self._finish, job, "skipped", reason)
                return
            limit = self.timeout_for(job.kind)
            try:
                got = await asyncio.wait_for(handler.run(ctx), limit)
            except TimeoutError:
                reason = (
                    f"Stopped after {limit:g} s ([background] job_timeout_s): the model didn't"
                    " finish in time. Start it again yourself, or pick another model in Chat uses."
                )
                if await asyncio.to_thread(
                    self._end, job.id, "failed", cost=ctx.cost, error=reason
                ):
                    await asyncio.to_thread(self._finish, job, "failed", reason)
                return
            except asyncio.CancelledError:
                if job.id in self._cancelled:  # cancel() recorded it already
                    return
                await asyncio.to_thread(  # the engine is stopping: run it again next start
                    self._tx,
                    lambda tx: tx.update_job(
                        job.id,
                        expect_status="running",
                        status="queued",
                        owner=None,
                        lease_expires=None,
                        attempts=max(0, job.attempts - 1),
                        cost_usd=ctx.cost,
                    ),
                )
                raise
            except JobError as e:
                if await asyncio.to_thread(
                    self._end, job.id, e.status, cost=ctx.cost, error=e.reason
                ):
                    await asyncio.to_thread(self._finish, job, e.status, e.reason)
                return
            except Exception as e:
                reason = f"{type(e).__name__}: {e}"
                log.warning("job %s (%s %s) failed: %s", job.id, job.kind, job.subject, reason)
                if await asyncio.to_thread(
                    self._end, job.id, "failed", cost=ctx.cost, error=reason
                ):
                    await asyncio.to_thread(self._finish, job, "failed", reason)
                return
            got = dict(got or {})
            status = str(got.pop("status", None) or "done")
            error = got.pop("error", None)
            await asyncio.to_thread(
                self._end, job.id, status, cost=ctx.cost, error=error, result=got
            )
            log.info("job %s (%s %s): %s", job.id, job.kind, job.subject, status)
        finally:
            self.tasks.pop(job.id, None)
            self._cancelled.discard(job.id)
            await self._release()

    # -- inline -------------------------------------------------------------------------------
    async def call(
        self,
        kind: str,
        subject: str,
        fn: Callable[[JobCtx], Awaitable[T]],
        *,
        interactive: bool = True,
        payload: dict[str, Any] | None = None,
    ) -> T:
        """Run `fn(ctx)` now, as a recorded job in one of the runner's slots (ahead of queued
        work), within the job timeout. A background (not interactive) call is skipped when the
        daily budget is used up. Raises JobError when it doesn't produce a result."""
        now = time.time()
        job = Job(
            id=new_id(),
            kind=kind,
            subject=subject,
            status="running",
            payload={**(payload or {}), "inline": True},
            interactive=interactive,
            attempts=1,
            max_attempts=1,
            owner=self.owner,
            lease_expires=now + self.lease_ttl,
            created_at=now,
            started_at=now,
            updated_at=now,
        )
        await self._db(lambda tx: tx.insert_job(job))
        if not interactive:
            reason = await asyncio.to_thread(skip_reason, self.app, self.deps.config)
            if reason is not None:
                await asyncio.to_thread(self._end, job.id, "skipped", error=reason)
                raise JobError("skipped", reason)
        ctx = JobCtx(job, self.deps, self)
        await self._acquire(priority=True)
        task: asyncio.Task[T] = asyncio.ensure_future(fn(ctx))
        self.tasks[job.id] = task
        limit = self.timeout_for(kind)
        try:
            try:
                result = await asyncio.wait_for(asyncio.shield(task), limit)
            except TimeoutError:
                task.cancel()
                with contextlib.suppress(BaseException):
                    await task
                reason = f"Stopped after {limit:g} s ([background] job_timeout_s)."
                await asyncio.to_thread(self._end, job.id, "failed", cost=ctx.cost, error=reason)
                raise JobError("failed", reason) from None
            except asyncio.CancelledError:
                if job.id in self._cancelled:
                    raise JobError("cancelled", "Cancelled in Settings → General.") from None
                task.cancel()
                await asyncio.to_thread(
                    self._end,
                    job.id,
                    "cancelled",
                    cost=ctx.cost,
                    error="the caller stopped waiting",
                )
                raise
            except JobError as e:
                await asyncio.to_thread(self._end, job.id, e.status, cost=ctx.cost, error=e.reason)
                raise
            except Exception as e:
                await asyncio.to_thread(
                    self._end, job.id, "failed", cost=ctx.cost, error=f"{type(e).__name__}: {e}"
                )
                raise
            await asyncio.to_thread(self._end, job.id, "done", cost=ctx.cost)
            return result
        finally:
            self.tasks.pop(job.id, None)
            self._cancelled.discard(job.id)
            await self._release()


async def _first(*aws: Awaitable[Any]) -> None:
    """Return when the first of `aws` finishes (the others are cancelled)."""
    tasks = [asyncio.ensure_future(a) for a in aws]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
