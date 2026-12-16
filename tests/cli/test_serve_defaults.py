"""`agentline serve` with no --config / --pipelines keeps its settings and pipelines in the data
folder, never the folder it was started from, unless that folder has an agentline.toml
(a developer's checkout). Phase 69."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

import pytest

from agentline.cli import build_parser, main
from agentline.cli.env import CliEnv


@pytest.fixture
def where(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    home, cwd = tmp_path / "home", tmp_path / "somewhere"
    cwd.mkdir()
    monkeypatch.setenv("AGENTLINE_HOME", str(home))
    monkeypatch.delenv("AGENTLINE_CONFIG", raising=False)
    monkeypatch.delenv("AGENTLINE_DB", raising=False)
    monkeypatch.chdir(cwd)
    return home, cwd


def _env(*argv: str) -> CliEnv:
    return CliEnv(build_parser().parse_args([*argv, "serve"]))


def _fake_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    class Config:
        def __init__(self, app: Any, **kw: Any) -> None:
            self.app = app

    class Server:
        def __init__(self, config: Config) -> None:
            self.should_exit = False

        async def serve(self) -> None:
            return None

    fake = types.ModuleType("uvicorn")
    fake.Config, fake.Server = Config, Server  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uvicorn", fake)


def test_serve_uses_the_data_folder(where: tuple[Path, Path]) -> None:
    home, cwd = where
    env = _env()
    try:
        line = env.use_data_folder()
        assert env.config_path == home / "agentline.toml"
        assert env.pipelines_dir == home / "pipelines" and env.pipelines_dir.is_dir()
        assert str(home / "agentline.toml") in line and "current folder" not in line
    finally:
        env.close()
    assert list(cwd.iterdir()) == []


def test_serve_end_to_end_writes_nothing_where_it_was_started(
    where: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    home, cwd = where
    _fake_uvicorn(monkeypatch)
    assert main(["serve", "--port", "18998"]) == 0
    err = capsys.readouterr().err
    assert f"settings: {(home / 'agentline.toml').resolve()}" in err
    assert list(cwd.iterdir()) == []
    assert (home / "pipelines").is_dir()


def test_a_developer_checkout_keeps_its_own_files(where: tuple[Path, Path]) -> None:
    _, cwd = where
    (cwd / "agentline.toml").write_text("# dev\n", encoding="utf-8")
    env = _env()
    try:
        line = env.use_data_folder()
        assert env.config_path.resolve() == (cwd / "agentline.toml").resolve()
        assert env.pipelines_dir == Path("pipelines")
        assert "(found in the current folder)" in line
    finally:
        env.close()


def test_explicit_paths_win(where: tuple[Path, Path], tmp_path: Path) -> None:
    cfg, pipes = tmp_path / "my.toml", tmp_path / "mine"
    cfg.write_text("", encoding="utf-8")
    env = _env("--config", str(cfg), "--pipelines", str(pipes))
    try:
        env.use_data_folder()
        assert env.config_path == cfg and env.pipelines_dir == pipes
    finally:
        env.close()


def test_other_commands_keep_the_current_folder(where: tuple[Path, Path]) -> None:
    env = CliEnv(build_parser().parse_args(["runs", "list"]))
    try:
        assert env.config_path == Path("agentline.toml")
        assert env.pipelines_dir == Path("pipelines")
    finally:
        env.close()
