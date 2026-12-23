"""The computer sleeps in the middle of a step: awake again, the step goes on, and runs once."""

from __future__ import annotations

import asyncio
import types
from pathlib import Path
from typing import Any

import pytest

from agentline import App, SqliteLedger, worker


def test_a_step_that_was_running_is_not_run_again_after_a_sleep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    slept = 0.0

    def clock() -> float:
        return time.time() + slept

    monkeypatch.setattr(worker, "time", types.SimpleNamespace(time=clock))
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.scheduler.clock = clock
    flow = app.flow("nap")
    starts = []

    @flow.step("work")
    async def work(ctx: Any, inputs: Any) -> dict[str, bool]:
        nonlocal slept
        starts.append(1)
        # renewals are due every 0.4 s and the look for dead workers every 0.3 s: after this
        # sleep the look comes first
        await asyncio.sleep(0.45)
        slept = 3600.0
        await asyncio.sleep(1.0)
        return {"ok": True}

    sub = app.submit_sync("nap", {})
    asyncio.run(app.worker(concurrency=1, lease_ttl=1.2).run_until_idle())
    (x,) = app.executions(sub.run_id)
    assert (len(starts), x.status, x.reclaims) == (1, "done", 0)
