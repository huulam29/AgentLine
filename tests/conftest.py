"""Every test: no automatic failure triage in `agentline serve` subprocesses (it would call
the real Chat agent, e.g. a `claude` CLI on the machine). tests/ai/test_triage.py drives
triage directly."""

import os

import pytest

os.environ.setdefault("AGENTLINE_TRIAGE", "off")
os.environ.setdefault("AGENTLINE_REVIEW", "off")  # run reviews call the Chat agent too
os.environ.setdefault("AGENTLINE_RUNCHAT", "off")  # and so do chat start nodes' answers
os.environ.setdefault("AGENTLINE_ADVISOR", "off")  # the effect advisor too
os.environ.setdefault("AGENTLINE_TELEMETRY", "off")  # never send OpenTelemetry anywhere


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
    import shutil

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
