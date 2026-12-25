"""An AI program on the user's own computer (Ollama, LM Studio): slower, and it may read only a
part of a long text without saying so."""

from __future__ import annotations

import asyncio
import tomllib
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, chat_harness
from agentline import agents as ai
from agentline.api import settings as api_settings
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.errors import PermanentError
from agentline.modelerrors import explain, for_chat
from agentline.modeltimeout import is_own_server, model_timeout
from agentline.registry import Limits, RunRequest
from agentline.runners.llm import CUT, LLMRunner, was_cut

from .conftest import OPENROUTER_TOML
from .fakes import KEY, FakeLLM, fake_llm


def test_it_gets_more_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENTLINE_MODEL_TIMEOUT", raising=False)
    for url in ("http://localhost:11434/v1", "http://192.168.1.20:1234/v1", "http://mini.local/v1"):
        assert is_own_server(url) and model_timeout({"base_url": url}) == 600
    for other in ("https://openrouter.ai/api/v1", "https://8.8.8.8/v1", "http://[bad", None):
        assert not is_own_server(other) and model_timeout({"base_url": other}) == 60
    assert model_timeout({"base_url": "http://localhost/v1", "timeout": 5}) == 5


def test_a_cut_text_is_certain_or_not_reported() -> None:
    assert was_cut("word " * 5000, 4096)
    assert not was_cut("word " * 3000, 4096)
    assert not was_cut("word " * 5000, 15)  # a server that doesn't count
    assert not was_cut("word " * 5000, None)


def test_a_step_fails_when_only_a_part_was_read(monkeypatch: pytest.MonkeyPatch) -> None:
    with fake_llm(FakeLLM(["a fine summary"] * 2, require_key=None, prompt_tokens=4096)) as (
        url,
        _,
    ):
        params = {"model": "llama3.2", "base_url": url}

        def run(words: int) -> Any:
            req = RunRequest(
                prompt="word " * words, inputs={}, limits=Limits(), params=params, node_id="n"
            )
            return asyncio.run(LLMRunner().run(req))

        assert run(3000).output == "a fine summary"
        with pytest.raises(PermanentError, match="only a part of the text"):
            run(5000)
    known = explain(f"PermanentError: {CUT}")
    assert known and "too long" in known["summary"] and "ollama" in known["link"]
    assert "at the top of the Chat" in (for_chat(CUT) or "")


def test_the_chat_says_so_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    chat_harness._NO_TOOLS.clear()
    with fake_llm(FakeLLM(["hello"] * 6, prompt_tokens=1100)) as (url, _):
        cfg = Config.from_dict(tomllib.loads(OPENROUTER_TOML.format(base=url)))
        server = create_server(
            App(SqliteLedger(tmp_path / "l.db")),
            [],
            pipelines_dir=tmp_path,
            registry=default_registry(cfg),
            config=cfg,
        )
        r = TestClient(server).post(
            "/api/assistant/chat",
            json={
                "harness": "builtin",
                "model": "cheap",
                "messages": [{"role": "user", "content": "hello"}],
            },
        )
    assert r.status_code >= 400 and "too little room for the Chat" in r.json()["detail"], r.text


def test_only_models_that_write_text_are_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    ids = ["llama3.2", "nomic-embed-text", "gpt-5-mini", "tts-1", "gpt-4o-mini-tts", "whisper-1"]
    monkeypatch.setattr(
        api_settings, "_http_get", lambda *a, **k: {"data": [{"id": i} for i in ids]}
    )
    out = api_settings.list_models(ai.BUILTIN_PROVIDERS["ollama"])
    assert [m["id"] for m in out] == ["gpt-5-mini", "llama3.2"]
