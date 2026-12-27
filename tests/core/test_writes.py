"""A finished piece of work is recorded even when its task is cancelled in that moment (the
engine stops, or a step's time runs out) and no thread is free to write yet."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from agentline import jobs
from agentline.app import App
from agentline.context import StepContext
from agentline.ledger.sqlite import SqliteLedger
from agentline.writes import written
from tests.ai.test_jobs import World


def one_thread(go: Callable[[], Awaitable[Any]]) -> Any:
    async def main() -> Any:
        pool = ThreadPoolExecutor(1)
        asyncio.get_running_loop().set_default_executor(pool)
        return await go()

    return asyncio.run(main())


def busy(seconds: float = 0.2) -> None:
    """Take the only thread, so the next write waits for it."""
    asyncio.get_running_loop().run_in_executor(None, time.sleep, seconds)


def test_a_cancelled_write_still_happens_and_the_caller_hears_of_it() -> None:
    wrote: list[int] = []

    async def go() -> None:
        busy()
        task = asyncio.create_task(written(wrote.append, 1))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert wrote == [1]

    one_thread(go)


def test_a_job_that_finished_as_the_engine_stops_keeps_its_result(tmp_path: Path) -> None:
    w = World(tmp_path)
    w.runner.poll = 5
    job = w.runner.enqueue("triage", "a", {}, None)
    assert job is not None
    stop = asyncio.Event()

    async def finish(ctx: jobs.JobCtx) -> dict[str, Any]:
        await asyncio.sleep(0.2)  # the runner is waiting by now
        busy()
        stop.set()
        return {"record": "x"}

    w.fake.run = finish  # type: ignore[method-assign]
    one_thread(lambda: w.runner.run(stop))
    got = w.job(job.id)
    assert (got.status, got.result) == ("done", {"record": "x"})


def test_an_action_that_was_done_is_recorded_when_the_steps_time_is_up(tmp_path: Path) -> None:
    app = App(SqliteLedger(tmp_path / "l.db"))
    flow = app.flow("f")
    did: list[int] = []

    @flow.step("act", timeout=0.3, max_attempts=2)
    async def act(ctx: StepContext, inputs: dict[str, Any]) -> str:
        async def do() -> int:
            await asyncio.sleep(0.1 if not did else 0)
            did.append(1)
            if len(did) == 1:
                busy(0.6)
            return len(did)

        await ctx.effect("send", do, check=lookup)
        return "sent"

    async def lookup() -> None:
        return None  # the provider doesn't show it yet

    async def go() -> str:
        run = (await app.submit("f", {})).run_id
        await app.worker(poll_interval=0.02).run_until_idle()
        return run

    run = one_thread(go)
    assert did == [1]
    assert app.get_run(run).status == "done"
