"""The demo studio's seeded data (demo/studio): real runs in every state, spread over time."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from pathlib import Path

import pytest

from demo.studio import __main__ as studio
from demo.studio import fake_ai


def test_seeds_runs_in_every_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = dict(os.environ)
    ai = fake_ai.start()
    try:
        studio._env(tmp_path)
        (tmp_path / "pipelines").mkdir()
        studio._config(tmp_path, ai.server_port)
        studio._pipelines(tmp_path / "pipelines")
        asyncio.run(studio._seed(tmp_path, 12))
    finally:
        ai.shutdown()
        os.environ.clear()
        os.environ.update(saved)
    con = sqlite3.connect(tmp_path / "agentline.db")
    counts = dict(con.execute("SELECT status, count(*) FROM runs GROUP BY status"))
    assert counts["waiting"] == 2 and counts["dead"] == 2, counts
    assert counts["done"] >= 5 and counts["rejected"] >= 1, counts
    oldest = con.execute("SELECT min(created_at) FROM runs").fetchone()[0]
    con.close()
    assert time.time() - oldest > 10 * 86400
