"""A backup every day (spec 041)."""

from __future__ import annotations

import asyncio
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from agentline import autobackup, paths
from agentline.app import App
from agentline.errors import ValidationError
from agentline.ledger.sqlite import SqliteLedger

NOW = 1_800_000_000.0
DAY = 86_400.0


@pytest.fixture
def world(tmp_path: Path) -> Any:
    paths.home().mkdir(parents=True, exist_ok=True)
    (paths.home() / "secrets.env").write_text("K=never-in-a-backup\n")
    pipelines = tmp_path / "pipelines"
    pipelines.mkdir()
    (pipelines / "a.yaml").write_text("name: a\n")
    db = tmp_path / "l.db"
    SqliteLedger(db)
    folder = tmp_path / "cloud"

    def make(now: float) -> dict[str, Any]:
        return autobackup.make(ledger=db, config=None, pipelines=pipelines, now=now)

    return SimpleNamespace(folder=folder, make=make, pipelines=pipelines, db=db)


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_off_until_someone_turns_it_on(world: Any) -> None:
    assert autobackup.status() == {
        "on": False, "folder": None, "keep": 7, "last": None, "error": None, "late": False,
    }  # fmt: skip
    assert not autobackup.due(NOW)
    with pytest.raises(ValidationError, match="Choose a folder"):
        autobackup.change(True)


def test_one_a_day_the_newest_seven_and_nothing_else_removed(world: Any) -> None:
    autobackup.change(True, str(world.folder), now=NOW)
    mine = world.folder / "agentline-backup-mine.zip"
    mine.write_text("x")
    (world.folder / "agentline-daily-notes.zip").write_text("x")
    (world.folder / ".agentline-daily-20200101-000000.zip.part").write_text("half")
    for day in range(9):
        now = NOW + day * DAY
        assert autobackup.due(now) and world.make(now)["error"] is None
        assert not autobackup.due(now + 3600)
    made = [n for n in names(world.folder) if autobackup._OURS.fullmatch(n)]
    assert len(made) == 7 and names(world.folder) == sorted(
        [*made, mine.name, "agentline-daily-notes.zip"]
    )
    last = Path(autobackup.status()["last"]["path"])
    assert last.name == made[-1]
    with zipfile.ZipFile(last) as z:
        assert (
            "external/pipelines/a.yaml" in z.namelist() and "home/secrets.env" not in z.namelist()
        )
        assert all(b"never-in-a-backup" not in z.read(n) for n in z.namelist())


def test_a_folder_that_is_away_is_said_and_tried_again(world: Any) -> None:
    autobackup.change(True, str(world.folder), now=NOW)
    world.make(NOW)
    first = names(world.folder)
    world.folder.rename(world.folder.with_name("away"))
    got = world.make(NOW + DAY)
    assert "isn't there" in got["error"] and got["last"]["at"] == NOW and not got["late"]
    assert not autobackup.due(NOW + DAY + 60) and autobackup.due(NOW + DAY + 3601)
    assert autobackup.status(NOW + 2.1 * DAY)["late"]
    assert not world.folder.exists()
    world.folder.with_name("away").rename(world.folder)
    got = world.make(NOW + 2.2 * DAY)
    assert got["error"] is None and not got["late"] and names(world.folder)[0] == first[0]


def test_folders_that_make_no_sense(world: Any) -> None:
    for folder in ("backups", str(paths.home()), str(paths.home() / "x")):
        with pytest.raises(ValidationError):
            autobackup.change(True, folder)
    assert not autobackup.status()["on"]


def test_off_keeps_the_folder_and_a_new_folder_starts_at_once(world: Any, tmp_path: Path) -> None:
    autobackup.change(True, str(world.folder), now=NOW)
    world.make(NOW)
    assert autobackup.change(False)["folder"] == str(world.folder.resolve())
    assert not autobackup.due(NOW + 5 * DAY)
    assert autobackup.change(True)["on"] and autobackup.due(NOW + 60)
    world.make(NOW + 60)
    autobackup.change(True, str(tmp_path / "other"), now=NOW + 120)
    assert autobackup.due(NOW + 121)


def test_a_clock_set_back_does_not_stop_it(world: Any) -> None:
    autobackup.change(True, str(world.folder), now=NOW)
    world.make(NOW)
    assert autobackup.due(NOW - 10 * DAY)


def test_the_loop_makes_the_first_one(world: Any) -> None:
    autobackup.change(True, str(world.folder), now=NOW)
    live = SimpleNamespace(config_path=None, dir=world.pipelines)

    async def go() -> None:
        stop = asyncio.Event()
        app = App(SqliteLedger(world.db))
        task = asyncio.create_task(
            autobackup.run_autobackup(app, live, stop, every=0.02, clock=lambda: NOW)
        )
        for _ in range(500):
            if autobackup.status()["last"]:
                break
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.1)
        stop.set()
        await task

    asyncio.run(go())
    assert len(names(world.folder)) == 1
