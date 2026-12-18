"""A database made by a newer Agentline: the CLI and `serve` print one plain line, no traceback,
and exit nonzero (phase 69)."""

from __future__ import annotations

import sqlite3
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from agentline.cli import main
from agentline.ledger import SqliteLedger
from agentline.ledger.sqlite import SCHEMA_VERSION


@pytest.fixture
def newer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    monkeypatch.setenv("AGENTLINE_HOME", str(home))
    monkeypatch.delenv("AGENTLINE_DB", raising=False)
    monkeypatch.delenv("AGENTLINE_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    home.mkdir()
    db = home / "agentline.db"
    SqliteLedger(db).close()
    conn = sqlite3.connect(db)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 97}")
    conn.commit()
    conn.close()
    return db


def _expect_one_line(err: str) -> None:
    lines = [x for x in err.splitlines() if x.strip() and not x.startswith("serve: settings")]
    assert lines == [
        f"This data was made by a newer Agentline (schema {SCHEMA_VERSION + 97}); this version"
        f" understands up to {SCHEMA_VERSION}. Install the newer version or restore a backup."
        f" Nothing was changed ({lines[0].rsplit('(', 1)[1]}"
    ]
    assert "Traceback" not in err


def test_cli_prints_one_line(newer: Path, capsys: Any) -> None:
    assert main(["runs", "list"]) == 1
    _expect_one_line(capsys.readouterr().err)


def test_serve_prints_one_line(newer: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "uvicorn", types.ModuleType("uvicorn"))
    assert main(["serve", "--port", "18997"]) == 1
    _expect_one_line(capsys.readouterr().err)
