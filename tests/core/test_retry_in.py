"""Tries after a provider's trouble are spaced so that they can work."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest

from agentline import App, SqliteLedger
from agentline.runners.common import RunnerError, retry_in


@pytest.mark.parametrize(
    ("status", "asked", "wait"),
    [(429, None, 15), (429, "40", 40), (429, "9999", 120), (429, "soon", 15), (500, "40", 5)],
)
def test_what_an_http_error_asks_for(status: int, asked: str | None, wait: float) -> None:
    assert retry_in(status, {"Retry-After": asked} if asked else {}) == wait


def first_wait(tmp_path: Path, error: Exception, attempt: int = 1, **app: Any) -> float:
    a = App(SqliteLedger(tmp_path / f"{time.monotonic_ns()}.db"), **app)
    flow = a.flow("f")

    @flow.step("work")
    async def work(ctx: Any, inputs: Any) -> None:
        raise error

    sub = a.submit_sync("f", {})
    with a.ledger.tx() as tx:
        (x,) = tx.list_executions(sub.run_id)
        tx.update_execution(x.id, expect_status="ready", attempt=attempt)
    asyncio.run(a.worker(concurrency=1).tick())
    (x,) = a.executions(sub.run_id)
    assert x.status == "failed" and x.next_attempt_at is not None
    return x.next_attempt_at - time.time()


def test_the_wait_grows_and_other_errors_keep_the_short_one(tmp_path: Path) -> None:
    busy = RunnerError("model API 429", retry_in=15)
    assert 13 < first_wait(tmp_path, busy) <= 15
    assert 43 < first_wait(tmp_path, busy, attempt=2) <= 45
    assert first_wait(tmp_path, RuntimeError("no")) < 2
    assert first_wait(tmp_path, busy, backoff_base=0) <= 0


def test_the_run_page_gets_the_reason(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    from agentline.api.runs import retry_reason

    a = App(SqliteLedger(tmp_path / "l.db"))
    flow = a.flow("f")

    @flow.step("work")
    async def work(ctx: Any, inputs: Any) -> None:
        raise RunnerError("model API 429 at https://openrouter.ai/api/v1: slow", retry_in=15)

    sub = a.submit_sync("f", {})
    assert retry_reason(a.executions(sub.run_id)) is None
    asyncio.run(a.worker(concurrency=1).tick())
    assert "too many requests" in (retry_reason(a.executions(sub.run_id)) or "")
