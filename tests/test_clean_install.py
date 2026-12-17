"""A clean install, as a new user gets it: an empty $AGENTLINE_HOME (conftest), no agentline.toml
and no CLI harness set up (only `builtin`). The starter template must work there; every other
packaged template must load too; those that need Claude Code say so as setup (phases 60, 64)."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path

import pytest

from agentline import agents, preflight
from agentline.builtins import default_registry
from agentline.cli import main
from agentline.config import Config
from agentline.dryrun import dry_run
from agentline.pipeline import build_pipeline, load_spec, validate_spec
from agentline.templates import STARTER_TEMPLATE, list_templates

ROOT = Path(__file__).resolve().parents[1]
# templates whose agents read and edit a repository: they need a coding harness
NEEDS_CLAUDE_CODE = {"feature-factory", "team", "ticket-to-eod"}
HARNESS_FIX = re.compile(
    r"^Settings → AI tools → Add Claude Code \(it runs the 'claude' program, which must be"
    r" installed on this computer\)\.$"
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
def test_every_template_loads_and_says_what_it_needs(name: str) -> None:
    """Every packaged template is valid and loads on a clean install (phase 64). The ones whose
    agents edit a repository list as needs_setup, with the plain fix for Claude Code."""
    reg = default_registry()
    spec = load_spec(_template_path(name))
    assert validate_spec(spec, reg, Config()) == []
    assert build_pipeline(spec, reg, Config()).name == spec.name
    needs = preflight.check(spec, Config(), reg)
    harness = [i for i in needs if i.kind == "harness"]
    if name not in NEEDS_CLAUDE_CODE:
        assert harness == [], harness
        return
    assert harness, f"{name} is ready without Claude Code: drop it from NEEDS_CLAUDE_CODE"
    for i in harness:
        assert i.node and i.message == f"Step '{i.node}' uses Claude Code, which isn't added."
        assert HARNESS_FIX.match(i.fix), i
    assert preflight.status(needs)["status"] == "needs_setup"


def test_the_mac_app_seeds_the_starter_template() -> None:
    swift = (ROOT / "macos/Sources/AgentlineCore/BackendLaunch.swift").read_text()
    assert f'public static let seedTemplate = "{STARTER_TEMPLATE}"' in swift
