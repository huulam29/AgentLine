"""A clean install, as a new user gets it: an empty $AGENTLINE_HOME (conftest), no agentline.toml
and no CLI harness set up (only `builtin`). The starter template must work there; every other
packaged template must validate too, or fail only because it needs Claude Code (phase 60)."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path

import pytest

from agentline import agents
from agentline.builtins import default_registry
from agentline.cli import main
from agentline.config import Config
from agentline.dryrun import dry_run
from agentline.pipeline import load_spec, validate_spec
from agentline.templates import STARTER_TEMPLATE, list_templates

ROOT = Path(__file__).resolve().parents[1]
# templates whose agents read and edit a repository: they need a coding harness
NEEDS_CLAUDE_CODE = {"feature-factory", "ticket-to-eod"}
HARNESS_MESSAGE = re.compile(
    r"^harness 'claude-code' isn't set up: add it under Settings > Harnesses \(it runs the"
    r" 'claude' program, which must be installed on this computer\), or pick a harness you"
    r" have set up for this step$"
)


def _template_path(name: str) -> Path:
    t = next(t for t in list_templates() if t.name == name)
    return Path(str(t.root / "pipeline.yaml"))


def test_the_install_is_clean() -> None:
    assert list(agents.harnesses(Config())) == ["builtin"]
    assert agents.FALLBACK_HARNESS == "builtin"
    assert not any(Path(os.environ["AGENTLINE_HOME"]).iterdir())


def test_starter_template_validates_and_dry_runs() -> None:
    assert STARTER_TEMPLATE == "summarize-and-approve"
    spec = load_spec(_template_path(STARTER_TEMPLATE))
    assert validate_spec(spec, default_registry(), Config()) == []
    assert spec.start.input == "text"
    assert all(n.harness is None for n in spec.nodes.values())  # the default (builtin) harness
    r = asyncio.run(
        dry_run(spec, default_registry(), Config(), payload={"text": "Lunch moved to 1pm."})
    )
    assert r["status"] in ("done", "needs-review"), r


def test_new_starter_into_an_empty_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the Mac app runs on first launch: `agentline new <starter> <empty folder>`, with no
    agentline.toml anywhere."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AGENTLINE_CONFIG", raising=False)
    dest = tmp_path / "pipelines"
    code = main(["new", STARTER_TEMPLATE, str(dest)])
    out = capsys.readouterr().out
    assert code == 0 and f"ok ({STARTER_TEMPLATE}, 2 nodes)" in out, out
    assert main(["validate", str(dest / STARTER_TEMPLATE / "pipeline.yaml")]) == 0
    assert not (tmp_path / "agentline.toml").exists()
    # the one-time harness migration (phase 44) leaves a new install's pipelines alone
    assert "harness:" not in (dest / STARTER_TEMPLATE / "pipeline.yaml").read_text()


@pytest.mark.parametrize("name", [t.name for t in list_templates()])
def test_every_template_validates_or_says_it_needs_claude_code(name: str) -> None:
    issues = validate_spec(load_spec(_template_path(name)), default_registry(), Config())
    if name not in NEEDS_CLAUDE_CODE:
        assert issues == []
        return
    assert issues, f"{name} validated without Claude Code: drop it from NEEDS_CLAUDE_CODE"
    for i in issues:
        assert HARNESS_MESSAGE.match(i.message), i
        assert i.hint is None  # the message already says where to go; no second hint


def test_the_mac_app_seeds_the_starter_template() -> None:
    swift = (ROOT / "macos/Sources/AgentlineCore/BackendLaunch.swift").read_text()
    assert f'public static let seedTemplate = "{STARTER_TEMPLATE}"' in swift
