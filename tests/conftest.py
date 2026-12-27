"""Every test: no automatic failure triage in `agentline serve` subprocesses (it would call
the real Chat agent, e.g. a `claude` CLI on the machine). tests/ai/test_triage.py drives
triage directly."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("AGENTLINE_TRIAGE", "off")
os.environ.setdefault("AGENTLINE_REVIEW", "off")  # run reviews call the Chat agent too
os.environ.setdefault("AGENTLINE_RUNCHAT", "off")  # and so do chat start nodes' answers
os.environ.setdefault("AGENTLINE_ADVISOR", "off")  # the effect advisor too
os.environ.setdefault("AGENTLINE_TELEMETRY", "off")  # never send OpenTelemetry anywhere


def _hide_real_ai_programs() -> None:
    """Never run an AI program installed on this computer: it would use the person's own login
    and cost money (a test did so until phase 88). Each one found is covered by a stand-in that
    fails, which is what CI, where none is installed, sees too. Smoke tests want the real ones."""
    found = [p for p in ("claude", "codex", "aider", "opencode", "hermes") if shutil.which(p)]
    if not found or sys.platform == "win32" or os.environ.get("AGENTLINE_SMOKE"):
        return
    folder = Path(tempfile.gettempdir()) / f"agentline-no-ai-programs-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    for name in found:
        stub = folder / name
        text = f"#!/bin/sh\necho 'tests never run the real {name}' >&2\nexit 97\n"
        if not stub.exists() or stub.read_text(encoding="utf-8") != text:
            stub.write_text(text, encoding="utf-8")
            stub.chmod(0o700)
    os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"


_hide_real_ai_programs()


@pytest.fixture(autouse=True)
def _never_the_real_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every test gets a throwaway $AGENTLINE_HOME, so nothing (the secrets file, setup.json,
    incidents) can land in the real ~/.agentline. Fixtures that set their own still win."""
    monkeypatch.setenv("AGENTLINE_HOME", str(tmp_path_factory.mktemp("agentline-home")))


@pytest.fixture(autouse=True)
def _cli_harnesses_set_up(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests see the real product: only the `builtin` harness is built in (phase 44), a node
    with no harness uses it, and so does the Chat until the user picks another.

    `@pytest.mark.cli_harnesses` is an install that added the CLI harnesses (claude-code, codex,
    aider, opencode, hermes-agent; what the one-time migration gave older installs) and whose
    "Chat uses" is claude-code (`cli_harnesses(chat=False)`: nothing chosen for the Chat).
    Nodes that name no harness still get `builtin`."""
    marker = request.node.get_closest_marker("cli_harnesses")
    if marker is None:
        return
    from agentline import agents, setup

    monkeypatch.setattr(
        agents, "BUILTIN_HARNESSES", {**agents.BUILTIN_HARNESSES, **agents.HARNESS_PRESETS}
    )
    if not marker.kwargs.get("chat", True):
        return
    saved = setup.read_state  # "Chat uses" claude-code unless the test saves its own choice
    monkeypatch.setattr(
        setup, "read_state", lambda: {"assistant": {"harness": "claude-code"}, **saved()}
    )


@pytest.fixture
def claude_signed_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """Claude Code installed and signed in, whatever this machine has: tests must not pass only
    on a computer that happens to have the `claude` CLI (CI has none)."""
    from agentline import readiness

    real_which = shutil.which
    fake = "/opt/fake/bin/claude"

    def which(cmd: str, *args: object, **kwargs: object) -> str | None:
        return fake if cmd == "claude" else real_which(cmd, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(shutil, "which", which)
    monkeypatch.setattr(
        readiness,
        "claude_login",
        lambda cfg=None, fresh=False: {"cli": fake, "logged_in": True, "method": "claude.ai"},
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """pytest puts a test's name into the environment, where Windows takes 32,767 characters: a
    test named after 10 MB of data hung there without a word. Give such cases `ids=`."""
    long = [i.nodeid[:100] for i in items if len(i.nodeid) > 10_000]
    if long:
        raise pytest.UsageError(f"these tests need ids=, their names are too long: {long}")
