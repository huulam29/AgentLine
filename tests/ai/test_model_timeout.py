"""Direct model calls give up after the request timeout (modeltimeout.py) with a clear message,
and a timeout is the user's problem: no App report. A fake server that never answers, with a
0.5 s timeout."""

from __future__ import annotations

import asyncio
import socketserver
import threading
import time
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, chat_harness
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.incidents import IncidentStore
from agentline.modeltimeout import is_timeout, model_timeout, timeout_message
from agentline.registry import Limits, RunRequest
from agentline.runners.anthropic import AnthropicRunner
from agentline.runners.common import ModelTimeout
from agentline.runners.llm import LLMRunner

from .conftest import OPENROUTER_TOML
from .fakes import KEY


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:  # skip socket.getfqdn() (slow on macOS)
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name, self.server_port = str(host), int(port)


@contextmanager
def silent_model() -> Iterator[str]:
    """Accepts every request and never answers (until the test ends)."""
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers.get("content-length") or 0))
            done.wait(10)

        do_GET = do_POST

    srv = _Server(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        done.set()
        srv.shutdown()
        srv.server_close()


@pytest.fixture(autouse=True)
def short_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTLINE_MODEL_TIMEOUT", "0.5")


def test_timeout_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENTLINE_MODEL_TIMEOUT")
    assert model_timeout() == 60.0
    monkeypatch.setenv("AGENTLINE_MODEL_TIMEOUT", "90")
    assert model_timeout() == 90.0 and model_timeout({"timeout": 5}) == 5.0
    monkeypatch.setenv("AGENTLINE_MODEL_TIMEOUT", "soon")
    assert model_timeout() == 60.0
    assert timeout_message(60) == (
        "The model didn't answer within 60 s. Try again or pick another model in Chat uses."
    )
    try:
        try:
            raise TimeoutError("read timed out")
        except TimeoutError as inner:
            raise RuntimeError("wrapped") from inner
    except RuntimeError as e:
        assert is_timeout(e)
    assert not is_timeout(ValueError("x"))


def test_chat_on_the_builtin_harness_gives_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    chat_harness._NO_TOOLS.clear()
    with silent_model() as base:
        cfg = Config.from_dict(tomllib.loads(OPENROUTER_TOML.format(base=base)))
        app = App(SqliteLedger(tmp_path / "l.db"))
        server = create_server(
            app, [], pipelines_dir=tmp_path, registry=default_registry(cfg), config=cfg
        )
        c = TestClient(server)
        started = time.monotonic()
        r = c.post(
            "/api/assistant/chat",
            json={
                "harness": "builtin",
                "model": "cheap",
                "messages": [{"role": "user", "content": "hello"}],
            },
        )
        took = time.monotonic() - started
    assert took < 20, took  # the default is 60 s; a busy machine needs a few of its own
    assert r.status_code == 504, r.text
    assert r.json()["detail"] == (
        "The model didn't answer within 0.5 s. Try again or pick another model in Chat uses."
    )
    kinds = [i.get("kind") for i in IncidentStore().list(100)]
    assert "chat-harness" not in kinds  # a timeout is not an App report


def _request(params: dict[str, Any]) -> RunRequest:
    return RunRequest(prompt="hi", inputs={}, limits=Limits(), params=params, node_id="n")


def test_llm_runner_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    with silent_model() as base:
        params = {
            "provider_type": "openai-compatible",
            "base_url": base,
            "api_key_env": "OPENROUTER_API_KEY",
            "model": "m",
        }
        started = time.monotonic()
        with pytest.raises(ModelTimeout, match=r"didn't answer within 0\.5 s"):
            asyncio.run(LLMRunner().run(_request(params)))
        assert time.monotonic() - started < 5


def test_anthropic_runner_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    with silent_model() as base:
        started = time.monotonic()
        with pytest.raises(ModelTimeout, match=r"didn't answer within 0\.5 s"):
            asyncio.run(AnthropicRunner().run(_request({"base_url": base, "model": "m"})))
        assert time.monotonic() - started < 5
