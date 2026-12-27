"""The background AI job queue (agentline.jobs): dedupe, one concurrency limit, timeouts, the
daily budget, cancelling, restarts, inline calls and the API. Handlers are fakes: no models."""

from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, jobs
from agentline.advisor import make_advisor
from agentline.config import Config
from agentline.context import AdviceRequest
from agentline.ledger.base import Job


class Fake:
    """A handler that waits `delay` seconds, costs `cost` and remembers what happened."""

    def __init__(self, delay: float = 0.0, cost: float = 0.0) -> None:
        self.delay = delay
        self.cost = cost
        self.running = 0
        self.most = 0
        self.ran: list[str] = []
        self.finished: list[tuple[str, str, str]] = []

    async def run(self, ctx: jobs.JobCtx) -> dict[str, Any]:
        self.running += 1
        self.most = max(self.most, self.running)
        try:
            await asyncio.sleep(self.delay)
            ctx.cost = self.cost
            self.ran.append(ctx.job.subject)
            return {"record": ctx.job.subject}
        finally:
            self.running -= 1

    def finish(self, deps: jobs.Deps, job: Job, status: str, reason: str) -> None:
        self.finished.append((job.subject, status, reason))


class World:
    def __init__(self, tmp_path: Path, background: dict[str, Any] | None = None) -> None:
        self.app = App(SqliteLedger(tmp_path / "l.db"))
        self.files = SimpleNamespace(config=Config.from_dict({"background": background or {}}))
        self.fake = Fake()
        self.runner = jobs.JobRunner(
            jobs.Deps(self.app, self.files), handlers={"triage": self.fake}, poll=0.02
        )

    def job(self, job_id: str) -> Job:
        with self.app.ledger.read() as tx:
            j = tx.get_job(job_id)
        assert j is not None
        return j

    def drain(self, until: Any, timeout: float = 20.0) -> None:
        """Run the runner until `until()` is true."""

        async def go() -> None:
            stop = asyncio.Event()
            task = asyncio.create_task(self.runner.run(stop))
            deadline = time.monotonic() + timeout
            while not until() and time.monotonic() < deadline:
                await asyncio.sleep(0.02)
            stop.set()
            await task

        asyncio.run(go())

    def all_final(self, *ids: str) -> bool:
        return all(self.job(i).status in jobs.FINAL for i in ids)


def test_the_same_subject_is_never_queued_twice(tmp_path: Path) -> None:
    w = World(tmp_path)
    first = w.runner.enqueue("triage", "t1", {}, "triage:x#0")
    assert first is not None
    assert w.runner.enqueue("triage", "t1", {}, "triage:x#0") is None
    w.drain(lambda: w.all_final(first.id))
    assert w.runner.enqueue("triage", "t1", {}, "triage:x#0") is None  # not even once done
    assert w.fake.ran == ["t1"] and w.job(first.id).status == "done"
    assert w.job(first.id).result == {"record": "t1"}


@pytest.mark.parametrize("limit", [1, 2])
def test_one_concurrency_limit(tmp_path: Path, limit: int) -> None:
    w = World(tmp_path, {"concurrency": limit})
    w.fake.delay = 0.1
    ids = [w.runner.enqueue("triage", f"t{i}", {}, None).id for i in range(4)]  # type: ignore[union-attr]
    w.drain(lambda: w.all_final(*ids))
    assert w.fake.most == limit and sorted(w.fake.ran) == ["t0", "t1", "t2", "t3"]


def test_a_timeout_fails_the_job_with_a_reason(tmp_path: Path) -> None:
    w = World(tmp_path, {"job_timeout_s": 0.1})
    w.fake.delay = 5.0
    job = w.runner.enqueue("triage", "slow", {}, None)
    assert job is not None
    w.drain(lambda: w.all_final(job.id))
    got = w.job(job.id)
    assert got.status == "failed" and "Stopped after 0.1 s" in (got.error or "")
    assert w.fake.finished == [("slow", "failed", got.error)]  # written where the result goes


def test_a_stop_right_after_a_job_ended_still_writes_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = World(tmp_path, {"job_timeout_s": 0.1})
    w.fake.delay = 5.0
    real, ended = w.runner._end, threading.Event()

    def end(*a: Any, **kw: Any) -> bool:
        out = real(*a, **kw)
        ended.set()
        time.sleep(0.3)  # the engine is told to stop here
        return out

    monkeypatch.setattr(w.runner, "_end", end)
    job = w.runner.enqueue("triage", "slow", {}, None)
    assert job is not None
    w.drain(ended.is_set)
    assert w.job(job.id).status == "failed"
    assert [f[:2] for f in w.fake.finished] == [("slow", "failed")]


def test_budget_reached_skips_with_a_plain_reason(tmp_path: Path) -> None:
    w = World(tmp_path, {"daily_budget_usd": 0.5})
    w.fake.cost = 0.3
    a = w.runner.enqueue("triage", "a", {}, None)
    b = w.runner.enqueue("triage", "b", {}, None)
    w.drain(lambda: w.all_final(a.id))  # type: ignore[union-attr]
    w.drain(lambda: w.all_final(b.id))  # type: ignore[union-attr]
    assert w.job(a.id).status == "done" and w.job(a.id).cost_usd == 0.3  # type: ignore[union-attr]
    assert w.job(b.id).status == "done"  # type: ignore[union-attr]  # 0.3 < 0.5 when it started
    c = w.runner.enqueue("triage", "c", {}, None)
    w.drain(lambda: w.all_final(c.id))  # type: ignore[union-attr]
    got = w.job(c.id)  # type: ignore[union-attr]
    assert got.status == "skipped" and "budget is used up ($0.60 of $0.50)" in (got.error or "")
    assert w.fake.ran == ["a", "b"] and w.fake.finished[-1][:2] == ("c", "skipped")
    status = jobs.status(w.app, w.files.config)
    assert status["spent_today_usd"] == pytest.approx(0.6)


def test_a_zero_budget_turns_paid_background_ai_off(tmp_path: Path) -> None:
    w = World(tmp_path, {"daily_budget_usd": 0})
    job = w.runner.enqueue("triage", "a", {}, None)
    w.drain(lambda: w.all_final(job.id))  # type: ignore[union-attr]
    got = w.job(job.id)  # type: ignore[union-attr]
    assert got.status == "skipped" and "Background AI is off" in (got.error or "")
    assert w.fake.ran == []


def test_a_crash_mid_job_is_queued_again_then_failed(tmp_path: Path) -> None:
    w = World(tmp_path)
    now = time.time()

    def running(job_id: str, attempts: int) -> None:
        job = Job(id=job_id, kind="triage", subject=job_id, status="running", attempts=attempts,
                  owner="host:999:dead", lease_expires=now - 1, created_at=now, started_at=now,
                  updated_at=now)  # fmt: skip
        with w.app.ledger.tx() as tx:
            tx.insert_job(job)

    running("again", 1)  # one attempt left: run again
    running("spent", 2)  # out of attempts: failed, with the reason written back
    w.drain(lambda: w.all_final("again", "spent"))
    assert w.job("again").status == "done" and w.job("again").attempts == 2
    spent = w.job("spent")
    assert spent.status == "failed" and "Interrupted" in (spent.error or "")
    assert w.fake.ran == ["again"]
    assert ("spent", "failed", spent.error) in w.fake.finished


def test_a_stop_mid_job_queues_it_again_for_the_next_start(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.fake.delay = 5.0
    job = w.runner.enqueue("triage", "long", {}, None)
    assert job is not None
    w.drain(lambda: w.job(job.id).status == "running" and w.fake.running == 1)
    got = w.job(job.id)
    assert got.status == "queued" and got.attempts == 0  # never stuck "running"
    w.fake.delay = 0.0
    w.drain(lambda: w.all_final(job.id))
    assert w.job(job.id).status == "done"


def test_cancel_queued_and_running(tmp_path: Path) -> None:
    w = World(tmp_path)
    queued = w.runner.enqueue("triage", "q", {}, None)
    assert queued is not None
    got = w.runner.cancel(queued.id)
    assert got is not None and got.status == "cancelled"
    assert w.fake.finished == [("q", "cancelled", "Cancelled in Settings → General.")]
    assert w.runner.cancel("jnope00000000") is None

    w.fake.delay = 5.0
    long = w.runner.enqueue("triage", "long", {}, None)
    assert long is not None

    async def go() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(w.runner.run(stop))
        while w.fake.running == 0:
            await asyncio.sleep(0.02)
        await asyncio.to_thread(w.runner.cancel, long.id)
        while w.fake.running:
            await asyncio.sleep(0.02)
        stop.set()
        await task

    asyncio.run(asyncio.wait_for(go(), 10))
    assert w.job(long.id).status == "cancelled" and w.fake.ran == []


def test_inline_calls_go_first_and_are_recorded(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.fake.delay = 0.2
    order: list[str] = []

    async def go() -> None:
        stop = asyncio.Event()
        for i in range(3):
            w.runner.enqueue("triage", f"bg{i}", {}, None)
        task = asyncio.create_task(w.runner.run(stop))
        while w.fake.running == 0:
            await asyncio.sleep(0.01)

        async def reply(ctx: jobs.JobCtx) -> str:
            order.append(f"inline after {len(w.fake.ran)}")
            ctx.cost = 0.05
            return "hi"

        assert await w.runner.call("runchat", "r1", reply) == "hi"
        while len(w.fake.ran) < 3:
            await asyncio.sleep(0.02)
        stop.set()
        await task

    asyncio.run(asyncio.wait_for(go(), 10))
    assert order == ["inline after 1"]  # after the job already running, before the queued ones
    with w.app.ledger.read() as tx:
        [inline] = tx.list_jobs(kind="runchat")
        assert tx.job_cost_since(0) == 0.0 and tx.job_cost_since(0, interactive=True) == 0.05
    assert (inline.status, inline.interactive, inline.cost_usd) == ("done", True, 0.05)


def test_a_slow_first_write_does_not_lose_an_inline_calls_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = World(tmp_path)
    w.fake.delay = 0.1
    ran: list[int] = []
    real = w.runner._db

    async def slow(fn: Any) -> Any:
        if w.fake.running:  # the call's own row, written while the first job runs
            await asyncio.sleep(0.3)
        return await real(fn)

    async def go() -> None:
        stop = asyncio.Event()
        for i in range(3):
            w.runner.enqueue("triage", f"bg{i}", {}, None)
        task = asyncio.create_task(w.runner.run(stop))
        while w.fake.running == 0:
            await asyncio.sleep(0.005)

        async def reply(ctx: jobs.JobCtx) -> None:
            ran.append(len(w.fake.ran))

        monkeypatch.setattr(w.runner, "_db", slow)
        await w.runner.call("runchat", "r1", reply)
        while len(w.fake.ran) < 3:  # and the queued ones still get their turn
            await asyncio.sleep(0.02)
        stop.set()
        await task

    asyncio.run(asyncio.wait_for(go(), 10))
    assert ran == [1]


def test_inline_timeout_and_failure(tmp_path: Path) -> None:
    w = World(tmp_path, {"job_timeout_s": 0.05})

    async def slow(ctx: jobs.JobCtx) -> None:
        await asyncio.sleep(5)

    async def boom(ctx: jobs.JobCtx) -> None:
        raise RuntimeError("no")

    with pytest.raises(jobs.JobError) as err:
        asyncio.run(w.runner.call("runchat", "r1", slow))
    assert err.value.status == "failed" and "Stopped after" in err.value.reason
    with pytest.raises(RuntimeError):
        asyncio.run(w.runner.call("runchat", "r2", boom))
    with w.app.ledger.read() as tx:
        got = {j.subject: (j.status, j.error) for j in tx.list_jobs()}
    assert got["r1"][0] == "failed" and got["r2"] == ("failed", "RuntimeError: no")


def test_advisor_runs_through_the_runner_and_is_skipped_by_the_budget(tmp_path: Path) -> None:
    w = World(tmp_path, {"daily_budget_usd": 0})
    advise = make_advisor(w.files, w.runner)
    req = AdviceRequest(run_id="r1", node_id="n", iteration=1, effect="post", description="",
                        has_check=False, has_key=False, outcome="failed", error="500")  # fmt: skip
    advice = asyncio.run(advise(req))
    assert advice.decision == "human" and "Background AI is off" in advice.reason
    with w.app.ledger.read() as tx:
        [job] = tx.list_jobs(kind="advisor")
    assert job.status == "skipped" and not job.interactive


def test_settings_defaults_old_keys_and_save(tmp_path: Path) -> None:
    s = jobs.settings(None)
    want = (1.0, False, False, 1, 180.0)  # paid background AI is opt-in (phase 69)
    got = (s["daily_budget_usd"], s["triage"], s["reviews"], s["concurrency"], s["job_timeout_s"])
    assert got == want
    assert (
        jobs.settings(Config.from_dict({"background": {"daily_budget_usd": 3}}))["triage"] is False
    )
    assert (
        jobs.settings(Config.from_dict({"background": {"job_timeout_s": 60}}))["job_timeout_s"]
        == 60
    )
    assert jobs.settings(Config.from_dict({"review": {"auto": "signals"}}))["reviews"] is True
    both = {"review": {"auto": "all"}, "background": {"reviews": False}}
    assert jobs.settings(Config.from_dict(both))["reviews"] is False  # the new key wins
    path = tmp_path / "agentline.toml"
    path.write_text('# mine\n[report]\nrepo = "o/r"\n', encoding="utf-8")
    got = jobs.save(path, {"daily_budget_usd": 2, "reviews": True})
    assert (got["daily_budget_usd"], got["triage"], got["reviews"]) == (2.0, False, True)
    text = path.read_text(encoding="utf-8")
    assert "# mine" in text and "[background]" in text and "daily_budget_usd = 2.0" in text
    with pytest.raises(Exception, match="daily_budget_usd"):
        jobs.save(path, {"daily_budget_usd": -1})


def test_env_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTLINE_TRIAGE", "off")
    monkeypatch.setenv("AGENTLINE_REVIEW", "on")
    on = Config.from_dict({"background": {"triage": True, "reviews": True}})
    assert not jobs.triage_on(on) and jobs.reviews_on(on)
    monkeypatch.setenv("AGENTLINE_REVIEW", "OFF")
    assert not jobs.reviews_on(on) and jobs.settings(on)["reviews"]  # the setting is kept


def test_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from agentline.api.server import create_server

    cfg_path = tmp_path / "agentline.toml"
    cfg_path.write_text("", encoding="utf-8")
    monkeypatch.setenv("AGENTLINE_CONFIG", str(cfg_path))
    app = App(SqliteLedger(tmp_path / "l.db"))
    pipes = tmp_path / "pipelines"
    pipes.mkdir()
    server = create_server(app, [], pipelines_dir=pipes, config=Config.load(cfg_path))
    runner = server.state.jobs
    job = runner.enqueue("triage", "t1", {"failure": {}}, "triage:t1")
    client = TestClient(server)
    got = client.get("/api/jobs").json()
    assert [j["id"] for j in got["jobs"]] == [job.id] and got["jobs"][0]["status"] == "queued"
    assert "payload" not in got["jobs"][0] and got["background"]["daily_budget_usd"] == 1.0
    assert client.get("/api/jobs?status=nope").status_code == 422
    r = client.post(f"/api/jobs/{job.id}/cancel")
    assert r.status_code == 200 and r.json()["job"]["status"] == "cancelled"
    assert r.json()["job"]["reason"] == "Cancelled in Settings → General."
    assert client.post("/api/jobs/jnope00000000/cancel").status_code == 404
    r = client.put("/api/background", json={"daily_budget_usd": 0, "triage": False})
    assert r.status_code == 200 and r.json()["daily_budget_usd"] == 0 and not r.json()["triage"]
    assert "[background]" in cfg_path.read_text(encoding="utf-8")
    assert client.get("/api/background").json()["triage"] is False
    assert client.put("/api/background", json={"daily_budget_usd": -2}).status_code == 400


# -- honest spending (phase 69) -------------------------------------------------------------
class Caller(Fake):
    """A handler that makes one "model call": it starts (estimate), maybe reports a cost, then
    waits `delay` and maybe raises."""

    def __init__(self, estimate: float, cost: float | None, delay: float, error: bool) -> None:
        super().__init__(delay=delay)
        self.estimate, self.reported, self.error = estimate, cost, error

    async def run(self, ctx: jobs.JobCtx) -> dict[str, Any]:
        handle = jobs.call_started(self.estimate)
        assert handle is not None  # the runner meters this task
        if self.reported is not None:
            jobs.call_ended(handle, self.reported)
            handle = jobs.call_started(0.0) if self.delay else None  # a second, free call
        await asyncio.sleep(self.delay)
        if self.error:
            raise RuntimeError("model said no")
        return {}


def _one(tmp_path: Path, handler: Fake, background: dict[str, Any]) -> Job:
    w = World(tmp_path, background)
    w.runner.handlers["triage"] = handler
    job = w.runner.enqueue("triage", "t", {}, None)
    assert job is not None
    w.drain(lambda: w.all_final(job.id))
    return w.job(job.id)


def test_a_timed_out_job_records_an_estimate(tmp_path: Path) -> None:
    from agentline import costs

    got = _one(tmp_path, Caller(0.25, None, 5.0, False), {"job_timeout_s": 0.1})
    assert got.status == "failed" and "Stopped after 0.1 s" in (got.error or "")
    assert got.cost_usd == 0.25 and got.result == {"cost_estimated": True}
    assert jobs.job_dict(got)["cost_estimated"] is True
    app = App(SqliteLedger(tmp_path / "l.db"))
    assert costs.background_spent(app) == pytest.approx(0.25)  # the budget sees it


def test_a_failed_job_records_what_its_calls_reported(tmp_path: Path) -> None:
    got = _one(tmp_path, Caller(0.25, 0.07, 0.0, True), {})
    assert got.status == "failed" and got.error == "RuntimeError: model said no"
    assert got.cost_usd == pytest.approx(0.07) and not got.result.get("cost_estimated")


def test_a_job_that_finishes_records_its_own_cost(tmp_path: Path) -> None:
    got = _one(tmp_path, Caller(0.25, 0.04, 0.0, False), {})
    assert got.status == "done" and got.cost_usd == pytest.approx(0.04)
    assert not got.result.get("cost_estimated")


def test_open_calls_count_against_the_budget(tmp_path: Path) -> None:
    w = World(tmp_path, {"daily_budget_usd": 0.5, "concurrency": 2})
    slow = Caller(0.6, None, 0.5, False)
    w.runner.handlers["triage"] = slow
    a = w.runner.enqueue("triage", "a", {}, None)
    assert a is not None

    async def go() -> Job:
        stop = asyncio.Event()
        task = asyncio.create_task(w.runner.run(stop))
        while not w.runner.in_flight():
            await asyncio.sleep(0.01)
        b = w.runner.enqueue("triage", "b", {}, None)
        assert b is not None
        while not w.all_final(a.id, b.id):
            await asyncio.sleep(0.02)
        stop.set()
        await task
        return w.job(b.id)

    b = asyncio.run(go())
    assert b.status == "skipped" and "budget is used up ($0.60 of $0.50)" in (b.error or "")


def test_estimates() -> None:
    priced = {"model": "m", "input_usd_per_mtok": 3.0, "output_usd_per_mtok": 15.0}
    one = jobs.estimate_call_usd(30_000, priced, {})
    assert one == pytest.approx((10_000 * 3 + jobs.ESTIMATE_OUTPUT_TOKENS * 15) / 1e6)
    assert jobs.estimate_call_usd(30_000, priced, {}, turns=4) == pytest.approx(4 * one)
    table = {"m2": {"input": 1.0, "output": 2.0}}
    assert jobs.estimate_call_usd(0, {"model": "m2"}, table) > 0
    assert jobs.estimate_call_usd(10, {"model": "x"}, {}) == jobs.FALLBACK_CALL_USD
    assert jobs.estimate_call_usd(10, {"model": "x:free"}, {}) == 0.0
    assert jobs.call_started(1.0) is None  # outside a job nothing is metered


def test_assistant_calls_are_metered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """assistant._ask (triage, reviews, the advisor) reports to the job running it: a call that
    never returns stays estimated, a call that returns counts what it reported."""
    from agentline import assistant
    from agentline.registry import RunResult

    class Slow:
        name = "slow"

        def __init__(self, delay: float, cost: float) -> None:
            self.delay, self.cost = delay, cost
            self.pricing: dict[str, Any] = {}

        async def run(self, request: Any) -> RunResult:
            await asyncio.sleep(self.delay)
            return RunResult(output="ok", cost_usd=self.cost)

    w = World(tmp_path, {"job_timeout_s": 0.2})
    res = SimpleNamespace(runner="slow", params={"model": "x"}, kind=None)

    def files_for(runner: Slow) -> Any:
        reg = SimpleNamespace(get_runner=lambda name: runner)
        return SimpleNamespace(config=None, registry=reg)

    monkeypatch.setattr(assistant.ai, "resolve", lambda *a, **k: res)

    async def ask(runner: Slow) -> Any:
        return await assistant._ask(files_for(runner), "h", None, "prompt")

    async def fast(ctx: jobs.JobCtx) -> Any:
        return await ask(Slow(0.0, 0.03))

    async def stuck(ctx: jobs.JobCtx) -> Any:
        return await ask(Slow(5.0, 0.03))

    asyncio.run(w.runner.call("advisor", "a1", fast, interactive=False))
    with pytest.raises(jobs.JobError):
        asyncio.run(w.runner.call("advisor", "a2", stuck, interactive=False))
    with w.app.ledger.read() as tx:
        got = {j.subject: j for j in tx.list_jobs()}
    assert got["a1"].cost_usd == pytest.approx(0.03) and not got["a1"].result
    assert got["a2"].cost_usd == pytest.approx(jobs.FALLBACK_CALL_USD)  # no price known
    assert got["a2"].result == {"cost_estimated": True}


def test_a_job_picked_up_as_the_engine_stops_is_queued_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = World(tmp_path)
    job = w.runner.enqueue("triage", "a", {}, None)
    checking = threading.Event()

    def slow_check(*_: Any) -> None:
        checking.set()
        time.sleep(0.2)

    async def stop_while_checking() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(w.runner.run(stop))
        assert await asyncio.to_thread(checking.wait, 10)
        stop.set()
        await task

    with monkeypatch.context() as mp:
        mp.setattr(jobs, "skip_reason", slow_check)
        asyncio.run(stop_while_checking())
    got = w.job(job.id)  # type: ignore[union-attr]
    assert (got.status, got.attempts, got.owner) == ("queued", 0, None) and w.fake.ran == []
    w.drain(lambda: w.all_final(job.id))  # type: ignore[union-attr]
    assert w.job(job.id).status == "done" and w.fake.ran == ["a"]  # type: ignore[union-attr]
