"""A write that must not get lost when the task that makes it is cancelled."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, TypeVar

T = TypeVar("T")


async def written(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """`fn` in a thread, as `asyncio.to_thread`, but it always runs. A cancelled `to_thread` goes
    on only when a thread had started it: while it waits for a free one, cancelling drops it, and
    a finished job or an action that was done stays unrecorded. The caller still sees the
    cancellation, after the write."""
    write = asyncio.ensure_future(asyncio.to_thread(fn, *args, **kwargs))
    try:
        return await asyncio.shield(write)
    except asyncio.CancelledError:
        await asyncio.wait({write})
        if not write.cancelled():
            write.exception()  # seen: the cancellation is what the caller hears about
        raise


__all__ = ["written"]
