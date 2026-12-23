"""Edit before approving (spec 028): later steps read the corrected output, or nothing changed."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.app import default_actor
from agentline.builtins import default_registry
from agentline.pipeline import build_pipeline, parse_spec
from agentline.registry import RunRequest, RunResult

SPEC = """\
version: 1
name: letters
nodes:
  write: { type: agent, runner: fake, prompt: go, out: letter, output_schema: SCHEMA }
  approve: { type: gate, in: [letter], prompt: "ok?", approvers: [APPROVER] }
  send: { type: agent, runner: echo, in: [letter], prompt: "SENT {{letter}}", out: sent }
edges:
  - write -> approve
  - approve -> send
"""
SCHEMA = "{ type: object, required: [to, text], properties: { to: { type: string } } }"
DRAFT = {"to": "Helen", "text": "Hi Helen", "tags": ["a"]}
FIXED = {"to": "Zoë", "text": "Hi Zoë", "tags": ["a"]}


class Fake:
    name = "fake"
    output: Any = DRAFT

    async def run(self, req: RunRequest) -> RunResult:
        return RunResult(output=self.output)


class Echo:
    name = "echo"

    async def run(self, req: RunRequest) -> RunResult:
        return RunResult(output=req.prompt)


class World:
    def __init__(self, tmp: Path) -> None:
        self.app = App(SqliteLedger(tmp / "l.db"), backoff_base=0)
        self.registry = default_registry()
        self.fake = Fake()
        self.registry.add_runner(self.fake)
        self.registry.add_runner(Echo())
        (tmp / "p").mkdir()
        self.client = TestClient(create_server(self.app, [], pipelines_dir=tmp / "p", token=""))
        self.load()

    def load(self, schema: str = SCHEMA, approver: str | None = None) -> None:
        text = SPEC.replace("APPROVER", approver or default_actor())
        text = text.replace(
            ", output_schema: SCHEMA", f", output_schema: {schema}" if schema else ""
        )
        self.app.register_pipeline(build_pipeline(parse_spec(text), self.registry))

    def drain(self) -> None:
        asyncio.run(self.app.worker(concurrency=2).run_until_idle())

    def run(self) -> str:
        sub = self.app.submit_sync("letters", {})
        self.drain()
        return str(sub.run_id)

    def detail(self, run: str) -> Any:
        return self.client.get(f"/api/runs/{run}").json()

    def approve(self, run: str, value: Any, step: str = "write", **more: Any) -> Any:
        body = {"node": "approve", "edits": {step: {"value": value, **more}}}
        return self.client.post(f"/api/runs/{run}/approve", json=body)

    def untouched(self, run: str, output: Any = None) -> bool:
        gates = self.app.waiting_gates(run)
        return len(gates) == 1 and self.app.result(run, "write") == (output or DRAFT)


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    yield world
    world.app.ledger.close()


def test_later_steps_read_the_corrected_text(w: World) -> None:
    run = w.run()
    before = w.detail(run)
    offered = before["editable"]["approve"]
    assert list(offered) == ["write"]
    assert w.approve(run, FIXED, hash=offered["write"]).status_code == 200
    w.drain()
    sent = str(w.app.result(run, "send"))
    assert "Zoë" in sent and "Helen" not in sent
    after = w.detail(run)
    assert after["run"]["status"] == "done" and after["editable"] == {}
    [entry] = [x for x in after["lineage"] if x["node_id"] == "write"]
    [written] = entry["writes"]  # one output, not two
    assert written["edited"]["by"] == default_actor()
    original = w.client.get(f"/api/artifacts/{written['edited']['from']}").json()
    assert original["value"] == DRAFT
    audit = next(a for a in w.app.audit_log(run) if a.action == "approve")
    assert audit.detail["edited"] == ["write"] and "Zoë" not in str(audit.detail)


def test_approving_without_edits_is_as_before(w: World) -> None:
    run = w.run()
    assert w.approve(run, DRAFT).status_code == 200  # opened the editor, changed nothing
    w.drain()
    [entry] = [x for x in w.detail(run)["lineage"] if x["node_id"] == "write"]
    assert "edited" not in entry["writes"][0]
    audit = next(a for a in w.app.audit_log(run) if a.action == "approve")
    assert "edited" not in audit.detail


def test_a_refused_edit_approves_nothing(w: World) -> None:
    run = w.run()
    for bad, why in (({"to": "Zoë"}, "text"), ({**FIXED, "to": 3}, "to"), ("words", "fit")):
        r = w.approve(run, bad)
        assert r.status_code == 409 and why in r.json()["detail"], r.text
        assert w.untouched(run)
    assert w.approve(run, FIXED, hash="0" * 64).status_code == 409
    assert w.approve(run, FIXED, step="send").status_code == 409
    assert w.approve(run, FIXED, step="nope").status_code == 409
    r = w.client.post(
        f"/api/runs/{run}/reject", json={"node": "approve", "edits": {"write": {"value": 1}}}
    )
    assert r.status_code == 422
    assert w.untouched(run)


def test_all_or_nothing(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    run = w.run()

    def crash(*a: Any, **k: Any) -> None:
        raise RuntimeError("killed between the edit and the approval")

    monkeypatch.setattr(w.app.scheduler, "deliver_event", crash)
    with pytest.raises(RuntimeError):
        asyncio.run(w.app.approve(run, edits={"write": {"value": FIXED}}))
    assert w.untouched(run)
    assert "edited" not in str(w.detail(run)["lineage"])


def test_only_an_approver_can_edit(w: World) -> None:
    w.load(approver="ann")
    run = w.run()
    assert w.approve(run, FIXED).status_code == 403
    assert w.untouched(run)


def test_without_a_schema_the_kind_stays(w: World) -> None:
    w.load(schema="")
    w.fake.output = "Hi Helen"
    run = w.run()
    assert w.approve(run, {"a": 1}).status_code == 409
    assert w.untouched(run, "Hi Helen")
    assert w.approve(run, "Hi Zoë").status_code == 200
    w.drain()
    assert w.app.result(run, "send") == "SENT Hi Zoë"


def test_a_very_long_output_is_not_editable(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from agentline import gateedits

    monkeypatch.setattr(gateedits, "MAX_CHARS", 10)
    run = w.run()
    assert w.detail(run)["editable"] == {"approve": {}}
    assert w.approve(run, FIXED).status_code == 409


def test_changes_asked_for_later_start_from_the_edit(w: World) -> None:
    w.load()
    run = w.run()
    w.approve(run, FIXED)
    w.drain()
    # "send" wrote the result; its text holds the correction
    new = w.client.post(f"/api/runs/{run}/changes", json={"feedback": "x"}).json()["run_id"]
    assert "Zoë" in str(w.app.get_run(new).payload["last_result"])  # type: ignore[union-attr]
