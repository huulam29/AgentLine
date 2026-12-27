"""The data folder is worked out in one place (`agentline.paths`), from the env at call time."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from agentline import paths

SRC = Path(__file__).resolve().parents[1] / "src" / "agentline"


def _reads_home(tree: ast.AST) -> list[int]:
    """Line numbers of any use of the exact string "AGENTLINE_HOME" in code (an env read, or a
    constant naming it). Docstrings and help texts mentioning `$AGENTLINE_HOME/...` don't count."""
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == "AGENTLINE_HOME"
    ]


def test_only_paths_reads_agentline_home() -> None:
    offenders = []
    for f in sorted(SRC.rglob("*.py")):
        if f == SRC / "paths.py":
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        offenders += [f"{f.relative_to(SRC)}:{n}" for n in _reads_home(tree)]
    assert offenders == [], "use agentline.paths instead of reading AGENTLINE_HOME: " + ", ".join(
        offenders
    )


def test_paths_itself_reads_it() -> None:
    tree = ast.parse((SRC / "paths.py").read_text(encoding="utf-8"))
    assert _reads_home(tree)


def test_home_is_read_at_call_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTLINE_HOME", str(tmp_path / "a"))
    assert paths.home() == tmp_path / "a"
    monkeypatch.setenv("AGENTLINE_HOME", str(tmp_path / "b"))
    assert paths.secrets_file() == tmp_path / "b" / "secrets.env"


def test_default_and_tilde(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENTLINE_HOME", raising=False)
    assert paths.home() == Path.home() / ".agentline"
    monkeypatch.setenv("AGENTLINE_HOME", "")
    assert paths.home() == Path.home() / ".agentline"
    monkeypatch.setenv("AGENTLINE_HOME", "~/x-agentline")
    assert paths.home() == Path.home() / "x-agentline"


def test_existing_locations_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every module still finds its files where older versions put them."""
    from agentline import (
        aboutyou,
        artifacts,
        chat_instructions,
        conversations,
        costs,
        feedback,
        harness_migration,
        incidents,
        issues,
        people,
        probe,
        review,
        secrets,
        setup,
        skills,
        telemetry,
        triage,
        vision,
    )
    from agentline.assistant import attachments_dir
    from agentline.chatlink import state as chatlink_state
    from agentline.cli.env import agentline_home
    from agentline.sources import jira_poll
    from agentline.workspaces import git

    monkeypatch.setenv("AGENTLINE_HOME", str(tmp_path))
    h = tmp_path
    expected = [
        (artifacts.default_root(), h / "artifacts"),
        (chat_instructions.path(), h / "chat-instructions.md"),
        (aboutyou.path(), h / "about-you.md"),
        (conversations.conversations_dir(), h / "assistant" / "conversations"),
        (attachments_dir(), h / "assistant" / "attachments"),
        (vision.cache_dir(), h / "assistant" / "transcripts"),
        (costs.budget_path(), h / "budget.json"),
        (feedback.pending_path(), h / "reviews" / "feedback-pending.json"),
        (harness_migration.marker_path(), h / "state" / "harnesses-v44.done"),
        (incidents.incidents_dir(), h / "incidents"),
        (issues.issues_dir(), h / "issues"),
        (people.people_path(), h / "people.json"),
        (probe.probes_dir(), h / "probes"),
        (review.reviews_dir(), h / "reviews"),
        (secrets.secrets_path(), h / "secrets.env"),
        (setup.setup_path(), h / "setup.json"),
        (skills.skills_root(), h / "skills"),
        (telemetry.state_path(), h / "telemetry" / "state.json"),
        (triage.triage_dir(), h / "triage"),
        (chatlink_state.state_path(), h / "chatlink.json"),
        (chatlink_state.state_path("slack"), h / "chatlink-slack.json"),
        (jira_poll.state_path(), h / "state" / "jira_poll.json"),
        (agentline_home(), h),
        (git.agentline_home(), h),
        (paths.ledger_file(), h / "agentline.db"),
        (paths.engine_lock_file(), h / "engine.lock"),
        (paths.run_marker_file(), h / "engine.run.json"),
    ]
    for got, want in expected:
        assert got == want
