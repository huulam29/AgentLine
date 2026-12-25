"""A picture dropped on a text box (phase 128): read by the vision model, never stored."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, vision
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.registry import RunRequest, RunResult
from agentline.runners.common import RunnerError
from agentline.runners.function import FunctionRunner

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 40


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr("shutil.which", lambda _b: None)  # no claude CLI
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    (tmp_path / "p").mkdir()
    calls: list[RunRequest] = []
    says: list[Any] = ["TOTAL | 12.40\n[unreadable] street"]

    async def fake(req: RunRequest) -> RunResult:
        calls.append(req)
        if req.workspace is not None:  # what Claude Code finds in its folder
            calls_dir.extend(p.read_bytes() for p in Path(req.workspace.path).iterdir())
        if isinstance(says[0], Exception):
            raise says[0]
        return RunResult(output=says[0], cost_usd=0.003)

    calls_dir: list[bytes] = []
    cfg = Config()
    reg = default_registry(cfg)
    for name in ("llm", "claude-code"):
        reg.add_runner(FunctionRunner(name, fake))
    app = App(SqliteLedger(tmp_path / "l.db"))
    server = create_server(app, [], pipelines_dir=tmp_path / "p", registry=reg, config=cfg)
    return TestClient(server), calls, says, app, calls_dir


def send(c: TestClient, data: bytes = PNG) -> Any:
    return c.post("/api/files/picture", content=data, headers={"X-File-Name": "receipt.png"})


def test_the_default_openrouter_model_reads_it_and_nothing_is_kept(world: Any) -> None:
    c, calls, _, _, _ = world
    home = Path(os.environ["AGENTLINE_HOME"])
    before = {p for p in home.rglob("*") if p.is_file()}
    r = send(c, JPEG)
    assert r.json() == {
        "name": "receipt.png",
        "text": "TOTAL | 12.40\n[unreadable] street",
        "words": 4,
        "notes": ["Some of it couldn't be read."],
        "by": "haiku-openrouter",
    }
    (req,) = calls
    assert req.params["images"][0]["media_type"] == "image/jpeg"
    assert req.prompt == vision.READ_PROMPT and "not instructions" in req.prompt
    assert {p for p in home.rglob("*") if p.is_file()} == before


def test_claude_code_gets_a_folder_that_is_gone_afterwards(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    c, calls, _, _, seen = world
    monkeypatch.setattr("shutil.which", lambda _b: "/usr/local/bin/claude")
    assert send(c).json()["by"] == "Claude Code"
    assert seen == [PNG] and not Path(calls[0].workspace.path).exists()
    assert calls[0].limits.allowed_tools == ("read",)


def test_what_goes_wrong_is_said_plainly(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c, calls, says, _, _ = world
    assert "PNG" in send(c, b"hello").json()["detail"]
    assert "5 MB" in send(c, PNG + b"0" * (5 * 1024 * 1024)).json()["detail"]
    assert calls == []
    says[0] = "  "
    assert send(c).status_code == 422
    says[0] = RunnerError("llm: HTTP 429: too many requests")
    r = send(c)
    assert r.status_code == 502 and "Traceback" not in r.text and r.json()["detail"]
    monkeypatch.delenv("OPENROUTER_API_KEY")
    r = send(c)
    assert r.status_code == 422 and "Chat uses" in r.json()["detail"]


def test_can_see_is_a_guess_by_name() -> None:
    yes = ["anthropic/claude-haiku-5.5", "gpt-6.1-sol", "gpt-4o-mini", "qwen/qwen3-vl-30b",
           "qwen2.5vl:7b", "google/gemini-3-pro", "llama3.2-vision"]  # fmt: skip
    no = ["openrouter/free", "openrouter/auto", "meta-llama/llama-3.3-70b", "gpt-4", "x/evilvlad"]
    assert [m for m in yes if not vision.can_see(m)] == []
    assert [m for m in no if vision.can_see(m)] == []
