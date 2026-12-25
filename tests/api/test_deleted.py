"""Recently deleted (spec 026): a deleted pipeline comes back as it was."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, paths, trash
from agentline.api.server import create_server
from agentline.folders import FolderLoop, FolderState, Watch
from agentline.schedules import ScheduleState, utc_now

ONE = """\
version: 1
name: letters   # mine
title: Briefe
nodes:
  a: { type: action, uses: shell.run, with: { cmd: ls } }
"""


@pytest.fixture
def c(tmp_path: Path) -> tuple[TestClient, Path, App]:
    root = tmp_path / "pipelines"
    (root / "letters" / "prompts").mkdir(parents=True)
    (root / "letters" / "pipeline.yaml").write_text(ONE)
    (root / "letters" / "prompts" / "a.md").write_text("Write it.")
    (root / "loose.yaml").write_text(ONE.replace("letters", "loose").replace("Briefe", "Loose"))
    app = App(SqliteLedger(tmp_path / "l.db"))
    return TestClient(create_server(app, [], pipelines_dir=root)), root, app


def test_delete_and_restore(c: tuple[TestClient, Path, App]) -> None:
    client, root, app = c
    assert client.get("/api/deleted-pipelines").json() == {"pipelines": []}
    client.delete("/api/pipelines/letters/pipeline")
    client.delete("/api/pipelines/loose")
    assert list(root.glob("*.yaml")) == [] and not (root / "letters").exists()
    rows = {r["pipeline"]: r for r in client.get("/api/deleted-pipelines").json()["pipelines"]}
    assert rows["letters"]["title"] == "Briefe" and set(rows) == {"letters", "loose"}
    for r in rows.values():
        assert client.post(f"/api/deleted-pipelines/{r['id']}/restore").status_code == 200
        assert client.post(f"/api/deleted-pipelines/{r['id']}/restore").status_code == 404
    assert (root / "letters" / "pipeline.yaml").read_text() == ONE
    assert (root / "letters" / "prompts" / "a.md").read_text() == "Write it."
    assert (root / "loose.yaml").exists()
    assert client.get("/api/deleted-pipelines").json() == {"pipelines": []}
    acts = [a.action for a in app.audit_log() if a.action.startswith("pipeline.")]
    assert sorted(acts) == ["pipeline.delete"] * 2 + ["pipeline.restore"] * 2


def test_a_taken_place_or_name_changes_nothing(c: tuple[TestClient, Path, App]) -> None:
    client, root, _ = c
    gone = client.delete("/api/pipelines/letters/pipeline").json()["id"]
    (root / "letters").mkdir()
    (root / "letters" / "pipeline.yaml").write_text(ONE.replace("ls", "pwd"))
    r = client.post(f"/api/deleted-pipelines/{gone}/restore")
    assert r.status_code == 409 and "another pipeline" in r.json()["detail"]
    assert "pwd" in (root / "letters" / "pipeline.yaml").read_text()
    (root / "letters").rename(root / "elsewhere")
    assert client.post(f"/api/deleted-pipelines/{gone}/restore").status_code == 409
    assert not (root / "letters").exists()
    assert len(client.get("/api/deleted-pipelines").json()["pipelines"]) == 1


def test_delete_for_good_and_odd_ids(c: tuple[TestClient, Path, App]) -> None:
    client, _, app = c
    gone = client.delete("/api/pipelines/loose").json()["id"]
    for bad in ("..", "nope", "20260101T000000-00000000", "..%2F..%2Fpipelines"):
        assert client.delete(f"/api/deleted-pipelines/{bad}").status_code in (404, 405)
    assert client.delete(f"/api/deleted-pipelines/{gone}").status_code == 200
    assert list(paths.deleted_dir().iterdir()) == []
    assert "pipeline.purge" in [a.action for a in app.audit_log()]


def test_nothing_is_deleted_when_it_cant_be_kept(
    c: tuple[TestClient, Path, App], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, root, _ = c

    def full(*a: object, **k: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(trash.os, "rename", full)
    monkeypatch.setattr(shutil, "copytree", full)
    r = client.delete("/api/pipelines/letters/pipeline")
    assert r.status_code == 500 and "wasn't deleted" in r.json()["detail"]
    assert (root / "letters" / "pipeline.yaml").read_text() == ONE
    assert client.get("/api/deleted-pipelines").json() == {"pipelines": []}


def test_what_came_while_it_was_deleted_starts_nothing(
    c: tuple[TestClient, Path, App], tmp_path: Path
) -> None:
    client, _, app = c
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    watch = Watch("letters", str(inbox), "text")
    FolderLoop(app, [watch]).tick()  # the folder is watched
    assert FolderState().read()["letters"]["active"]
    gone = client.delete("/api/pipelines/letters/pipeline").json()["id"]
    (inbox / "late.txt").write_text("came while it was deleted")
    assert client.post(f"/api/deleted-pipelines/{gone}/restore").status_code == 200
    loop = FolderLoop(app, [watch])
    assert [loop.tick() for _ in range(3)] == [0, 0, 0]
    entry = FolderState().read()["letters"]
    assert entry["active"] and entry["files"]["late.txt"][2] is True  # known, not new


def test_a_restored_schedule_counts_from_the_restore(c: tuple[TestClient, Path, App]) -> None:
    client, _, _ = c
    state = ScheduleState()
    state._write({"letters": {"key": "0 9 * * * UTC", "active": True, "since": None}})
    gone = client.delete("/api/pipelines/letters/pipeline").json()["id"]
    state._write({"letters": {"key": "0 9 * * * UTC", "active": True, "since": None}})
    assert client.post(f"/api/deleted-pipelines/{gone}/restore").status_code == 200
    assert (state._read() or {})["letters"]["active"] is False
    before = utc_now()
    data = state._read() or {}
    ScheduleState._apply(data, "letters", "0 9 * * * UTC", before, False)
    assert data["letters"]["since"] is not None


def test_a_folder_on_another_disk_is_copied(
    c: tuple[TestClient, Path, App], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, root, _ = c

    def other_disk(*a: object) -> None:
        raise OSError(18, "Cross-device link")

    monkeypatch.setattr(trash.os, "rename", other_disk)
    for name in ("letters/pipeline", "loose"):
        gone = client.delete(f"/api/pipelines/{name}").json()["id"]
        assert not (root / f"{name}.yaml").exists()
        assert client.post(f"/api/deleted-pipelines/{gone}/restore").status_code == 200
        assert (root / f"{name}.yaml").exists()
    assert (root / "letters" / "prompts" / "a.md").read_text() == "Write it."
    assert list(paths.deleted_dir().iterdir()) == []


def test_a_copy_is_never_thrown_away_when_the_original_is_half_gone(
    c: tuple[TestClient, Path, App], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, root, _ = c
    real = trash.fsutil.rmtree

    def other_disk(*a: object) -> None:
        raise OSError(18, "Cross-device link")

    def half(path: Path, ignore_errors: bool = False) -> None:
        if Path(path) == root / "letters":
            (root / "letters" / "prompts" / "a.md").unlink()  # some files go, then one won't
            raise OSError(13, "Permission denied")
        real(path, ignore_errors)

    monkeypatch.setattr(trash.os, "rename", other_disk)
    monkeypatch.setattr(trash.fsutil, "rmtree", half)
    r = client.delete("/api/pipelines/letters/pipeline")
    assert r.status_code == 500 and "Recently deleted" in r.json()["detail"]
    [kept] = client.get("/api/deleted-pipelines").json()["pipelines"]
    files = paths.deleted_dir() / kept["id"] / "files"
    assert (files / "prompts" / "a.md").read_text() == "Write it."
    assert (files / "pipeline.yaml").is_file()
