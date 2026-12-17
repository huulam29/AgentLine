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


# -- restore from the GUI (phase 71): stage, then apply at the next engine start -------------
def _backup_of(home: Path, tmp_path: Path) -> Path:
    _ledger_with_a_row(home / "agentline.db").close()
    out = tmp_path / "gui.zip"
    backup.create(out, config=home / "agentline.toml", pipelines=home / "pipelines")
    return out


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_stage_keeps_the_zip_and_startup_restores_it(home: Path, tmp_path: Path) -> None:
    out = _backup_of(home, tmp_path)
    (home / "people.json").write_text('{"changed": 1}', encoding="utf-8")

    summary = backup.stage(out)
    assert summary["created"] and summary["secrets"] is False
    assert (home / "restore-pending" / "backup.zip").is_file()
    assert backup.pending()["created"] == summary["created"]
    assert json.loads((home / "people.json").read_text(encoding="utf-8")) == {"changed": 1}

    result = backup.apply_pending()
    assert result is not None and result["ok"], result
    assert json.loads((home / "people.json").read_text(encoding="utf-8")) == {}
    assert "sk-very-secret" in (home / "secrets.env").read_text(encoding="utf-8")
    previous = Path(result["previous"])
    assert previous.name.startswith("data.before-restore-")
    assert json.loads((previous / "people.json").read_text(encoding="utf-8")) == {"changed": 1}
    assert not (previous / "restore-pending").exists()  # the safety copy, without the zip
    assert backup.pending() is None and backup.last_result() == result
    assert backup.apply_pending() is None  # nothing staged: nothing happens
    backup.clear_result()
    assert backup.last_result() is None


def test_a_malicious_zip_is_refused_and_nothing_is_staged(home: Path, tmp_path: Path) -> None:
    for name in ("home/../../evil.txt", "/etc/evil", "home/a\\..\\..\\b", "C:/x"):
        bad = tmp_path / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("manifest.json", json.dumps({"format": 1}))
            z.writestr("home/people.json", "{}")
            z.writestr(name, "x")
        with pytest.raises(backup.BackupError, match="unsafe path"):
            backup.stage(bad)
        assert backup.pending() is None
    for text in (b"not a zip", b""):
        junk = tmp_path / "junk.zip"
        junk.write_bytes(text)
        with pytest.raises(backup.BackupError):
            backup.stage(junk)
    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": 1}))
    with pytest.raises(backup.BackupError, match="no data folder"):
        backup.stage(empty)
    assert not (home / "restore-pending" / "backup.zip").exists()


def test_a_failed_restore_leaves_the_data_untouched(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _backup_of(home, tmp_path)
    backup.stage(out)
    before = {k: v for k, v in _snapshot(home).items() if not k.startswith("restore-pending/")}
    real_replace = os.replace

    def fail_on_swap(src: object, dst: object) -> None:
        if ".restoring-" in str(src):  # the moment the restored folder goes in
            raise OSError("disk full")
        real_replace(src, dst)  # type: ignore[arg-type]

    monkeypatch.setattr(backup.os, "replace", fail_on_swap)
    result = backup.apply_pending()
    monkeypatch.setattr(backup.os, "replace", real_replace)

    assert result is not None and not result["ok"] and "disk full" in result["error"]
    after = _snapshot(home)
    after.pop("engine.lock", None)  # the lock file the restore took (a process file)
    assert json.loads(after.pop("restore-result.json")) == result
    assert after == before  # every file as it was, and the staged zip dropped
    assert backup.pending() is None
    assert [p for p in tmp_path.iterdir() if ".restoring-" in p.name or ".before-" in p.name] == []


def test_a_staged_restore_waits_while_an_engine_runs(home: Path, tmp_path: Path) -> None:
    backup.stage(_backup_of(home, tmp_path))
    lock = EngineLock(paths.home())
    lock.acquire("http://127.0.0.1:8080")
    try:
        if lock._file is None:
            pytest.skip("file locks not supported here")
        assert backup.apply_pending(wait=0) is None
        assert backup.pending() is not None  # kept for the next start
    finally:
        lock.release()


def test_serve_applies_a_staged_restore_before_opening_the_ledger(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agentline.cli import commands

    out = _backup_of(home, tmp_path)
    backup.stage(out)
    (home / "people.json").write_text('{"changed": 1}', encoding="utf-8")
    seen: list[str] = []

    def no_server(env: object) -> None:
        seen.append((home / "people.json").read_text(encoding="utf-8"))
        raise SystemExit(0)

    monkeypatch.setattr(commands, "_report_crashes", no_server)  # the step after the restore
    with pytest.raises(SystemExit):
        main(["serve", "--port", "0"])
    assert seen == ["{}"]
    assert backup.last_result()["ok"] is True


def test_api_restore_stages_checks_and_is_local_only(home: Path, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from agentline import App
    from agentline.api import create_server

    out = _backup_of(home, tmp_path)
    ledger = SqliteLedger(tmp_path / "engine.db")
    app = App(ledger, artifact_root=home / "artifacts")
    try:
        server = create_server(app, [], pipelines_dir=home / "pipelines")
        with TestClient(server, client=("127.0.0.1", 5000)) as c:
            assert c.get("/api/app/restore").json() == {"pending": None, "last": None}
            bad = io.BytesIO()
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("manifest.json", json.dumps({"format": 1}))
                z.writestr("home/../../evil.txt", "x")
            r = c.post("/api/app/restore", content=bad.getvalue())
            assert r.status_code == 400 and "Nothing was changed" in r.json()["detail"]
            assert c.post("/api/app/restore", content=b"").status_code == 400
            junk = c.post("/api/app/restore", content=b"not a zip").json()["detail"]
            assert junk.startswith("This file can't be restored: it is not an agentline backup")
            assert "upload" not in junk
            assert c.get("/api/app/restore").json()["pending"] is None

            r = c.post("/api/app/restore", content=out.read_bytes())
            assert r.status_code == 200, r.text
            assert r.json()["restart"] == "manual"  # no `serve` here: restored at the next start
            assert c.get("/api/app/restore").json()["pending"]["created"]
            assert c.delete("/api/app/restore").json() == {"cancelled": True}
            assert c.get("/api/app/restore").json()["pending"] is None
            far = c.post(
                "/api/app/restore",
                content=out.read_bytes(),
                headers={"X-Forwarded-For": "203.0.113.9"},
            )
            assert far.status_code == 403
        with TestClient(server, client=("192.168.1.5", 5000)) as c:
            assert c.post("/api/app/restore", content=out.read_bytes()).status_code == 403
        assert backup.pending() is None
    finally:
        ledger.close()


# -- restore hardening (phase 73): no chained restores, zip-bomb guard -----------------------
def _crafted(tmp_path: Path, name: str, entries: dict[str, bytes]) -> Path:
    out = tmp_path / name
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"format": 1, "created": "now"}))
        for entry, data in entries.items():
            z.writestr(entry, data)
    return out


def test_a_backup_cannot_stage_a_second_restore(home: Path, tmp_path: Path) -> None:
    inner = _backup_of(home, tmp_path)
    crafted = _crafted(
        tmp_path,
        "chain.zip",
        {
            "home/people.json": b'{"from": "crafted"}',
            "home/restore-pending/backup.zip": inner.read_bytes(),
            "home/restore-result.json": b'{"ok": true, "finished": "forged"}',
            "home/engine.lock": b"pid 1",
            "home/mirrors/x.git/HEAD": b"ref",
        },
    )
    backup.stage(crafted)
    result = backup.apply_pending()
    assert result is not None and result["ok"], result
    assert json.loads((home / "people.json").read_text(encoding="utf-8")) == {"from": "crafted"}
    assert backup.pending() is None  # nothing waits for the next start
    assert not (home / "restore-pending").exists()
    assert backup.last_result() == result  # ours, not the forged one
    assert not (home / "mirrors").exists()
    assert any("Skipped 4 file(s)" in n for n in result["notes"])
    assert backup.apply_pending() is None


def test_two_restores_in_the_same_second_keep_both_safety_copies(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _backup_of(home, tmp_path)
    monkeypatch.setattr(backup.time, "strftime", lambda fmt, t=None: "20261216-120000")
    first = backup.restore(out)
    second = backup.restore(out)
    assert first["previous"] != second["previous"]
    assert Path(first["previous"]).is_dir() and Path(second["previous"]).is_dir()


def test_too_many_entries_are_refused(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backup, "MAX_ENTRIES", 5)
    crafted = _crafted(tmp_path, "many.zip", {f"home/f{i}.txt": b"x" for i in range(10)})
    with pytest.raises(backup.BackupError, match="too many files"):
        backup.stage(crafted)
    with pytest.raises(backup.BackupError, match="too many files"):
        backup.restore(crafted)
    assert backup.pending() is None


def test_a_zip_bomb_is_refused_by_its_declared_sizes(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backup, "MAX_FILE_BYTES", 64 * 1024)
    monkeypatch.setattr(backup, "MAX_TOTAL_BYTES", 128 * 1024)
    big = _crafted(tmp_path, "big.zip", {"home/people.json": b"0" * (100 * 1024)})
    assert big.stat().st_size < 4096  # compresses to almost nothing
    with pytest.raises(backup.BackupError, match="too large"):
        backup.stage(big)
    spread = _crafted(
        tmp_path, "spread.zip", {f"home/f{i}.bin": b"0" * (60 * 1024) for i in range(3)}
    )
    with pytest.raises(backup.BackupError, match="too large unpacked"):
        backup.stage(spread)
    before = _snapshot(home)
    with pytest.raises(backup.BackupError, match="too large"):
        backup.restore(spread)
    after = _snapshot(home)
    after.pop("engine.lock", None)  # the lock file the restore took (a process file)
    assert after == before
    assert [p for p in tmp_path.iterdir() if ".restoring-" in p.name] == []


def test_bytes_written_are_counted_whatever_the_zip_declares(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(backup, "_CHUNK", 1024)
    monkeypatch.setattr(backup, "MAX_FILE_BYTES", 10 * 1024)
    monkeypatch.setattr(backup, "MAX_TOTAL_BYTES", 15 * 1024)
    budget = backup._Budget()
    budget.copy(io.BytesIO(b"0" * 8 * 1024), io.BytesIO(), "a")
    with pytest.raises(backup.BackupError, match="too large unpacked"):
        budget.copy(io.BytesIO(b"0" * 8 * 1024), io.BytesIO(), "b")  # total over 15 KiB
    with pytest.raises(backup.BackupError, match="too large unpacked: 'c'"):
        backup._Budget().copy(io.BytesIO(b"0" * 11 * 1024), io.BytesIO(), "c")
