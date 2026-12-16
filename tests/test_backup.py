"""`agentline backup|restore` and POST /api/app/backup (agentline.backup)."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest

from agentline import backup, paths
from agentline.cli import main
from agentline.enginelock import EngineLock
from agentline.ledger import SqliteLedger


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "data"
    monkeypatch.setenv("AGENTLINE_HOME", str(h))
    monkeypatch.delenv("AGENTLINE_DB", raising=False)
    monkeypatch.setenv("AGENTLINE_CONFIG", str(h / "agentline.toml"))
    monkeypatch.chdir(tmp_path)
    h.mkdir()
    (h / "agentline.toml").write_text('pipelines_dir = "pipelines"\n', encoding="utf-8")
    (h / "secrets.env").write_text("OPENAI_API_KEY=sk-very-secret\n", encoding="utf-8")
    (h / "people.json").write_text("{}", encoding="utf-8")
    (h / "setup.json").write_text('{"dismissed": true}', encoding="utf-8")
    (h / "chatlink.json").write_text("{}", encoding="utf-8")
    conv = h / "assistant" / "conversations"
    conv.mkdir(parents=True)
    (conv / "c1.json").write_text('{"id": "c1"}', encoding="utf-8")
    (h / "artifacts" / "ab").mkdir(parents=True)
    (h / "artifacts" / "ab" / "x.json").write_text("1", encoding="utf-8")
    (h / "mirrors" / "repo.git").mkdir(parents=True)
    (h / "mirrors" / "repo.git" / "HEAD").write_text("ref", encoding="utf-8")
    pipes = h / "pipelines" / "p"
    pipes.mkdir(parents=True)
    (pipes / "pipeline.yaml").write_text("version: 1\n", encoding="utf-8")
    (pipes / "lessons.md").write_text("# lessons\n", encoding="utf-8")
    return h


def _ledger_with_a_row(path: Path) -> SqliteLedger:
    ledger = SqliteLedger(path)
    with ledger.tx() as tx:
        tx.c.execute("CREATE TABLE IF NOT EXISTS marker (v TEXT)")  # type: ignore[attr-defined]
        tx.c.execute("INSERT INTO marker VALUES ('kept')")  # type: ignore[attr-defined]
    return ledger


def _names(zip_path: Path) -> set[str]:
    with zipfile.ZipFile(zip_path) as z:
        return set(z.namelist())


def test_backup_takes_the_data_folder_but_not_secrets(home: Path, tmp_path: Path) -> None:
    ledger = _ledger_with_a_row(home / "agentline.db")  # open: the engine is "running"
    try:
        out = tmp_path / "b.zip"
        assert main(["backup", "--to", str(out)]) == 0
    finally:
        ledger.close()
    names = _names(out)
    for want in (
        "manifest.json",
        "home/agentline.db",
        "home/agentline.toml",
        "home/people.json",
        "home/setup.json",
        "home/chatlink.json",
        "home/assistant/conversations/c1.json",
        "home/artifacts/ab/x.json",
        "home/pipelines/p/lessons.md",
    ):
        assert want in names
    assert "home/secrets.env" not in names
    assert not any(n.startswith("home/mirrors/") for n in names)
    with zipfile.ZipFile(out) as z:
        assert b"sk-very-secret" not in b"".join(z.read(n) for n in z.namelist())
        manifest = json.loads(z.read("manifest.json"))
        db = tmp_path / "copy.db"
        db.write_bytes(z.read("home/agentline.db"))
    assert manifest["secrets"] is False and manifest["ledger"]["kind"] == "sqlite"
    con = sqlite3.connect(db)
    assert con.execute("SELECT v FROM marker").fetchall() == [("kept",)]
    con.close()


def test_secrets_only_when_asked(home: Path, tmp_path: Path) -> None:
    out = tmp_path / "s.zip"
    assert main(["backup", "--to", str(out), "--include-secrets"]) == 0
    assert "home/secrets.env" in _names(out)


def test_outside_parts_go_under_external(home: Path, tmp_path: Path) -> None:
    other = tmp_path / "elsewhere"
    (other / "pipes" / "q").mkdir(parents=True)
    (other / "pipes" / "q" / "pipeline.yaml").write_text("version: 1\n", encoding="utf-8")
    (other / "q.toml").write_text("", encoding="utf-8")
    _ledger_with_a_row(other / "l.db").close()
    out = tmp_path / "e.zip"
    result = backup.create(
        out, ledger=other / "l.db", config=other / "q.toml", pipelines=other / "pipes"
    )
    names = _names(out)
    assert {
        "external/ledger/l.db",
        "external/config/q.toml",
        "external/pipelines/q/pipeline.yaml",
    } <= names
    assert result["ledger"]["entry"] == "external/ledger/l.db"


def test_postgres_ledger_says_pg_dump(home: Path, tmp_path: Path) -> None:
    result = backup.create(tmp_path / "p.zip", ledger="postgresql://u:pw@db/x")
    assert backup.PG_NOTE in result["notes"]
    assert result["ledger"] == {"kind": "postgres"}


def test_backup_inside_the_data_folder_is_refused(home: Path) -> None:
    with pytest.raises(backup.BackupError):
        backup.create(home / "b.zip")


def test_restore_keeps_the_old_folder_and_the_keys(home: Path, tmp_path: Path) -> None:
    _ledger_with_a_row(home / "agentline.db").close()
    out = tmp_path / "r.zip"
    backup.create(out, config=home / "agentline.toml", pipelines=home / "pipelines")
    (home / "people.json").write_text('{"changed": 1}', encoding="utf-8")
    (home / "new-after-backup.txt").write_text("x", encoding="utf-8")

    assert main(["restore", str(out)]) == 0

    assert json.loads((home / "people.json").read_text(encoding="utf-8")) == {}
    assert not (home / "new-after-backup.txt").exists()
    assert "sk-very-secret" in (home / "secrets.env").read_text(encoding="utf-8")
    old = [p for p in tmp_path.iterdir() if p.name.startswith("data.before-restore-")]
    assert len(old) == 1 and (old[0] / "new-after-backup.txt").exists()
    con = sqlite3.connect(home / "agentline.db")
    assert con.execute("SELECT v FROM marker").fetchall() == [("kept",)]
    con.close()
    if os.name == "posix":
        assert (home / "secrets.env").stat().st_mode & 0o077 == 0


def test_restore_refuses_while_the_engine_runs(home: Path, tmp_path: Path) -> None:
    out = tmp_path / "r.zip"
    backup.create(out)
    lock = EngineLock(paths.home())
    lock.acquire("http://127.0.0.1:8080")
    try:
        if not lock.path.exists() or lock._file is None:  # no locking on this filesystem
            pytest.skip("file locks not supported here")
        assert main(["restore", str(out)]) == 1
        assert not any(p.name.startswith("data.before-restore-") for p in tmp_path.iterdir())
    finally:
        lock.release()


def test_restore_refuses_a_zip_with_unsafe_paths(home: Path, tmp_path: Path) -> None:
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": 1}))
        z.writestr("home/../../evil.txt", "x")
    with pytest.raises(backup.BackupError):
        backup.restore(bad)
    assert not (tmp_path.parent / "evil.txt").exists()
    with pytest.raises(backup.BackupError):
        backup.restore(tmp_path / "missing.zip")


def test_api_backup_is_local_only_and_never_has_secrets(home: Path, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from agentline import App
    from agentline.api import create_server

    ledger = _ledger_with_a_row(home / "agentline.db")
    app = App(ledger, artifact_root=home / "artifacts")
    try:
        server = create_server(app, [], pipelines_dir=home / "pipelines")
        with TestClient(server, client=("127.0.0.1", 5000)) as c:
            r = c.post("/api/app/backup")
            assert r.status_code == 200, r.text
            assert r.headers["content-type"] == "application/zip"
            assert "agentline-backup-" in r.headers["content-disposition"]
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                names = set(z.namelist())
            assert "home/agentline.db" in names and "home/people.json" in names
            assert "home/secrets.env" not in names
            far = c.post("/api/app/backup", headers={"X-Forwarded-For": "203.0.113.9"})
            assert far.status_code == 403
        with TestClient(server, client=("192.168.1.5", 5000)) as c:
            assert c.post("/api/app/backup").status_code == 403
    finally:
        ledger.close()
