"""How much room the data takes (Settings > General > Space used)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from agentline import paths, storage


def put(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def sizes(got: dict) -> dict[str, int]:  # type: ignore[type-arg]
    return {g["key"]: g["bytes"] for g in got["groups"]}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "data"
    monkeypatch.setenv("AGENTLINE_HOME", str(h))
    put(h / "agentline.db", 100)
    put(h / "agentline.db-wal", 10)
    put(h / "artifacts" / "ab" / "abc", 1000)
    put(h / "agentline.db.v2-backup-20261223", 70)
    put(h / "worktrees" / "r1" / "src" / "a.py", 5000)
    put(h / "pipelines" / "a.yaml", 3)
    put(tmp_path / "data.before-restore-20261201" / "agentline.db", 40)
    put(tmp_path / "database-of-mine", 9999)  # beside it, not ours
    return h


def test_everything_counts_once_under_its_name(home: Path, tmp_path: Path) -> None:
    (home / "link").symlink_to(tmp_path / "database-of-mine")
    (home / "loop").symlink_to(home, target_is_directory=True)
    got = storage.overview(None, home / "pipelines")
    found = sizes(got)
    links = found.pop("other", 0)  # on Windows a link has no size
    assert found == {"code": 5000, "runs": 1110, "safety": 110, "pipelines": 3}
    assert links < 1000  # a link's own size, never what it points to
    assert next(iter(found)) == "code" and got["complete"] and got["free"] > 0
    assert got["total"] == sum(found.values()) + links


def test_a_ledger_and_pipelines_kept_elsewhere_count_too(home: Path, tmp_path: Path) -> None:
    put(tmp_path / "db" / "runs.db", 200)
    put(tmp_path / "db" / "runs.db.v1-backup-x", 20)
    put(tmp_path / "db" / "holiday.mov", 9999)
    put(tmp_path / "docs" / "b.yaml", 7)
    found = sizes(storage.overview(tmp_path / "db" / "runs.db", tmp_path / "docs"))
    assert found["pipelines"] == 10 and found["safety"] == 40 + 20
    assert found["runs"] == 1000 + 200


def test_a_long_look_ends_and_says_so(home: Path) -> None:
    ticks = iter(range(0, 10_000, 3))
    got = storage.overview(None, home / "pipelines", clock=lambda: float(next(ticks)))
    assert not got["complete"]


def test_no_data_folder_yet(home: Path) -> None:
    shutil.rmtree(home)
    shutil.rmtree(home.with_name("data.before-restore-20261201"))
    got = storage.overview(None, paths.pipelines_dir())
    assert got["total"] == 0 and got["groups"] == []
