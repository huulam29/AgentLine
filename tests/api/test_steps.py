"""Writing a step's instructions and trying it alone (spec 018)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, history, steptext
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.errors import ValidationError
from agentline.pipeline import build_pipeline, parse_spec
from agentline.registry import RunRequest, RunResult
from agentline.runners.common import RunnerError
from agentline.runners.function import FunctionRunner

SPEC = """\
version: 1
name: p
start: { input: text }
nodes:
  summarize:
    type: agent
    runner: fake
    prompt: prompts/summarize.md
    out: summary
    output_schema:
      type: object
      required: [title]
      properties: { title: { type: string }, points: { type: array, items: { type: string } } }
  reply:
    type: agent
    runner: fake
    in: [summary]
    prompt: "Answer {{summary.title}}"
  code: { type: agent, runner: fake, workspace: { type: local, repo: r }, prompt: Fix it }
  ok: { type: gate, prompt: "OK?" }
edges:
  - summarize -> reply -> ok
"""
PROMPT = "Summarize this: {{payload.text}}\n"


class World:
    def __init__(self, tmp: Path) -> None:
        self.calls: list[RunRequest] = []
        self.reply: Any = {"title": "Hello"}
        cfg = Config()
        reg = default_registry(cfg)

        async def agent(req: RunRequest) -> RunResult:
            self.calls.append(req)
            if isinstance(self.reply, Exception):
                raise self.reply
            return RunResult(output=self.reply, cost_usd=0.02)

        reg.add_runner(FunctionRunner("fake", agent))
        self.app = App(SqliteLedger(tmp / "l.db"), backoff_base=0.0)
        self.root = tmp / "pipelines"
        (self.root / "p" / "prompts").mkdir(parents=True)
        self.yaml = self.root / "p" / "pipeline.yaml"
        self.prompt = self.root / "p" / "prompts" / "summarize.md"
        self.yaml.write_text(SPEC, newline="\n")
        self.prompt.write_text(PROMPT, newline="\n")
        spec = SPEC.replace("  code: { type: agent", "  code: { type: agent")
        pipe = build_pipeline(parse_spec(_without_code(spec), path=self.yaml), reg, cfg)
        self.app.register_pipeline(pipe)
        self.client = TestClient(
            create_server(self.app, [pipe], pipelines_dir=self.root, registry=reg, config=cfg)
        )

    def post(self, path: str, node: str, source: str = SPEC, **body: Any) -> Any:
        return self.client.post(
            f"/api/{path}", json={"pipeline": "p/pipeline", "source": source, "node": node, **body}
        )

    def run(self, text: str) -> str:
        sub = self.app.submit_sync("p", {"text": text})
        asyncio.run(self.app.worker(concurrency=1).run_until_idle())
        self.calls.clear()
        return sub.run_id


def _without_code(spec: str) -> str:
    return "".join(ln for ln in spec.splitlines(True) if not ln.startswith("  code:"))


@pytest.fixture
def w(tmp_path: Path) -> World:
    return World(tmp_path)


# -- instructions in files ------------------------------------------------------------------
def test_read_and_save_a_steps_instructions(w: World) -> None:
    got = w.client.get("/api/step-text?pipeline=p/pipeline&path=prompts/summarize.md").json()
    assert got["text"] == PROMPT
    p = w.client.get("/api/pipelines/p/pipeline").json()
    body = {
        "model": p["model"],
        "base_source": p["source"],
        "files": {"prompts/summarize.md": "Shorter: {{payload.text}}\n", "prompts/new.md": "Hi"},
        "base_files": {"prompts/summarize.md": PROMPT, "prompts/new.md": None},
    }
    assert w.client.put("/api/pipelines/p/pipeline/model", json=body).status_code == 200
    assert w.prompt.read_text() == "Shorter: {{payload.text}}\n"
    assert (w.root / "p" / "prompts" / "new.md").read_text() == "Hi"
    # saved again from the old text: someone else's change isn't overwritten
    r = w.client.put("/api/pipelines/p/pipeline/model", json=body)
    assert r.status_code == 409 and "changed on disk" in r.json()["detail"]


@pytest.mark.parametrize(
    "path",
    ["../other.md", "/etc/hosts.txt", "prompts/../../x.md", ".env.txt", "pipeline.yaml", "a\\b.md",
     "C:/x.md", "prompts/.hidden/x.md", ""],
)  # fmt: skip
def test_only_text_files_next_to_the_pipeline(w: World, path: str) -> None:
    r = w.client.get("/api/step-text", params={"pipeline": "p/pipeline", "path": path})
    assert r.status_code == 422
    p = w.client.get("/api/pipelines/p/pipeline").json()
    body = {"model": p["model"], "base_source": p["source"], "files": {path: "x"}}
    assert w.client.put("/api/pipelines/p/pipeline/model", json=body).status_code == 422
    assert w.post("try-step", "summarize", files={path: "x"}).status_code == 422


def test_a_link_out_of_the_folder_is_refused(w: World, tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("s")
    try:
        (w.root / "p" / "link.txt").symlink_to(secret)
    except OSError:
        pytest.skip("no symlinks here")
    with pytest.raises(ValidationError, match="outside"):
        steptext.read(w.yaml, "link.txt")


def test_checks_see_unsaved_instructions(w: World) -> None:
    body = {"source": SPEC, "name": "p/pipeline"}
    text = {"prompts/summarize.md": "Use {{nothing.here}}"}
    before = w.client.post("/api/validate", json=body).json()["issues"]
    after = w.client.post("/api/validate", json={**body, "files": text}).json()["issues"]
    assert len(after) == len(before) + 1 and "nothing" in str(after)
    assert w.prompt.read_text() == PROMPT


@pytest.mark.skipif(not history.available(), reason="needs git")
def test_history_covers_the_instructions(w: World) -> None:
    p = w.client.get("/api/pipelines/p/pipeline").json()
    body = {
        "model": p["model"],
        "base_source": p["source"],
        "files": {"prompts/summarize.md": "New"},
        "base_files": {"prompts/summarize.md": PROMPT},
    }
    w.client.put("/api/pipelines/p/pipeline/model", json=body)
    commits = w.client.get("/api/history?name=p/pipeline").json()["commits"]
    assert [c["message"] for c in commits] == ["edit p/pipeline", "before edit"]
    old = commits[1]["commit"]
    shown = w.client.get(f"/api/history/show?name=p/pipeline&commit={old}").json()
    assert shown["files"] == {"prompts/summarize.md": {"then": PROMPT, "now": "New"}}
    r = w.client.post("/api/history/restore", json={"name": "p/pipeline", "commit": old})
    assert r.status_code == 200 and w.prompt.read_text() == PROMPT


# -- trying a step --------------------------------------------------------------------------
def test_inputs_come_from_the_newest_run_that_has_them(w: World) -> None:
    blank = w.post("try-step/inputs", "summarize").json()
    assert blank["reads"] == [{"name": "payload", "value": {"text": ""}, "found": False}]
    assert blank["from_run"] is None and blank["problem"] is None
    first, second = w.run("one"), w.run("two")
    got = w.post("try-step/inputs", "summarize").json()
    assert got["reads"] == [{"name": "payload", "value": {"text": "two"}, "found": True}]
    assert got["from_run"] == second and [r["id"] for r in got["runs"]] == [second, first]
    old = w.post("try-step/inputs", "summarize", run=first).json()
    assert old["reads"][0]["value"] == {"text": "one"} and old["from_run"] == first
    reply = w.post("try-step/inputs", "reply").json()
    assert reply["reads"] == [{"name": "summary", "value": {"title": "Hello"}, "found": True}]


def test_a_new_step_gets_what_earlier_steps_made(w: World) -> None:
    w.run("one")
    source = SPEC.replace("edges:", "  extra: { type: agent, runner: fake, in: [summary], "
                          'prompt: "{{summary.title}}" }\nedges:')  # fmt: skip
    got = w.post("try-step/inputs", "extra", source).json()
    assert got["reads"][0]["value"] == {"title": "Hello"}


def test_try_runs_the_unsaved_step_and_records_no_run(w: World) -> None:
    r = w.post(
        "try-step",
        "summarize",
        files={"prompts/summarize.md": "Short: {{payload.text}}"},
        inputs={"payload": {"text": "abc"}, "other": "ignored"},
    )
    got = r.json()
    assert got["output"] == {"title": "Hello"} and got["cost_usd"] == 0.02 and not got["error"]
    assert w.calls[0].prompt == "Short: abc" and w.calls[0].inputs == {"payload": {"text": "abc"}}
    assert w.client.get("/api/runs").json()["runs"] == []
    assert w.prompt.read_text() == PROMPT
    job = w.client.get("/api/jobs").json()["jobs"][0]
    assert (job["kind"], job["status"], job["cost_usd"]) == ("trystep", "done", 0.02)


def test_try_shows_wrong_fields_and_errors(w: World) -> None:
    w.reply = {"name": "x"}
    got = w.post("try-step", "summarize", inputs={"payload": {"text": "a"}}).json()
    assert got["output"] == {"name": "x"} and "title" in str(got["schema_errors"])
    w.reply = RunnerError("the model said no", cost_usd=0.01)
    got = w.post("try-step", "summarize", inputs={"payload": {"text": "a"}}).json()
    assert got["error"] == "The model said no." and got["cost_usd"] == 0.01


def test_steps_that_need_a_run_say_why(w: World) -> None:
    assert "code repository" in w.post("try-step/inputs", "code").json()["problem"]
    assert "Only AI steps" in w.post("try-step/inputs", "ok").json()["problem"]
    r = w.post("try-step", "code")
    assert r.status_code == 422 and "code repository" in r.json()["detail"]
    assert w.post("try-step", "nope").status_code == 422
    r = w.post("try-step", "summarize", inputs={"payload": {}})
    assert r.status_code == 422 and "payload.text" in r.json()["detail"]
    assert w.calls == []


def test_try_a_step_that_works_through_a_list(w: World) -> None:
    source = SPEC.replace("edges:", "  each: { type: agent, runner: fake, in: [summary], "
                          'for_each: summary.points, prompt: "Say {{item}}" }\nedges:')  # fmt: skip
    w.reply = {"title": "Hello", "points": ["a", "b"]}
    w.run("one")
    got = w.post("try-step/inputs", "each", source).json()
    assert got["reads"] == [{"name": "item", "value": "a", "found": True}]
    w.post("try-step", "each", source, inputs={"item": "a"})
    assert w.calls[0].prompt == "Say a"
