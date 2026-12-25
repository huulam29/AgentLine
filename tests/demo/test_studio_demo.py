"""The demo studio's seeded data (demo/studio): real runs in every state, spread over time."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest

from agentline.pipeline import load_spec
from agentline.pipeline.schema import validate
from agentline.pipeline.template import render
from agentline.templates import list_templates
from demo.studio import __main__ as studio
from demo.studio import fake_ai
from demo.studio.examples import EXAMPLES, answer_for


def test_every_everyday_template_has_an_answer_that_fits() -> None:
    """Each step of each everyday template, with its own example, gets a canned answer that
    passes the step's schema; so "Try it with an example" shows a believable result."""
    seen = set()
    for t in list_templates():
        if t.gallery().get("group") != "everyday":
            continue
        spec = load_spec(Path(str(t.root / "pipeline.yaml")))
        mine = [e for e in EXAMPLES if e.pipeline == t.name]
        assert any(e.payload is None for e in mine), t.name
        for e in mine:
            payload = e.payload or {f.name: f.example for f in spec.start.fields.values()}
            outputs: dict[str, Any] = {"pages": {"text": "A page"}}
            for n in spec.nodes.values():
                if n.type != "agent":
                    continue
                prompt = render(n.prompt or "", {"payload": payload, **outputs})
                out = answer_for(prompt)
                assert out is not None, (t.name, n.id)
                assert validate(out, n.output_schema or {}) == [], (t.name, n.id)
                outputs[n.out or n.id] = out
        seen.add(t.name)
    assert len(seen) == 11


def test_seeds_runs_in_every_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = dict(os.environ)
    ai = fake_ai.start()
    try:
        studio._env(tmp_path)
        (tmp_path / "pipelines").mkdir()
        studio._config(tmp_path, ai.server_port)
        studio._pipelines(tmp_path / "pipelines")
        asyncio.run(studio._seed(tmp_path, 12))
    finally:
        ai.shutdown()
        os.environ.clear()
        os.environ.update(saved)
    con = sqlite3.connect(tmp_path / "agentline.db")
    counts = dict(con.execute("SELECT status, count(*) FROM runs GROUP BY status"))
    assert counts["waiting"] == 2 and counts["dead"] == 2, counts
    assert counts["done"] >= 5 and counts["rejected"] >= 1, counts
    oldest = con.execute("SELECT min(created_at) FROM runs").fetchone()[0]
    con.close()
    assert time.time() - oldest > 10 * 86400


def test_the_demos_chat_says_that_it_is_a_demo() -> None:
    import json
    import urllib.request

    server = fake_ai.start()
    try:
        body = {"messages": [], "tools": [{"function": {"name": "reply"}}]}
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.server_address[1]}/chat/completions",
            data=json.dumps(body).encode(),
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            [call] = json.load(r)["choices"][0]["message"]["tool_calls"]
    finally:
        server.shutdown()
    assert json.loads(call["function"]["arguments"])["message"].startswith("This is a demo")
