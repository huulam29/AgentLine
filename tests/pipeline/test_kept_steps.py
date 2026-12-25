"""Ask for changes keeps the results of the steps before the one that wrote it (spec 035)."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from agentline import App, SqliteLedger, tryagain
from agentline.app import default_actor
from agentline.builtins import default_registry
from agentline.pipeline import build_pipeline, load_spec
from agentline.registry import RunRequest, RunResult
from agentline.usual import usual

FACTS = '  facts: { type: agent, runner: count, prompt: "On {{payload.topic}}", out: facts }\n'
WRITE = '  write: { type: agent, runner: count, prompt: "Do {{facts}}", in: [facts], out: post }\n'


class Count:
    name = "count"

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.word = "no."

    async def run(self, req: RunRequest) -> RunResult:
        self.calls.append(req.node_id)
        return RunResult(output=f"{req.node_id} {self.word} {len(self.calls)}", cost_usd=0.5)


class World:
    def __init__(self, tmp: Path) -> None:
        self.ai = Count()
        self.registry = default_registry()
        self.registry.add_runner(self.ai)
        self.app = App(SqliteLedger(tmp / "l.db"), backoff_base=0)
        self.file = tmp / "pipeline.yaml"

    def load(self, nodes: str, edges: str = "[facts -> write]") -> None:
        text = f"version: 1\nname: posts\nnodes:\n{nodes}edges: {edges}\n"
        self.file.write_text(text, encoding="utf-8")
        long_ago = time.time() - 3600
        os.utime(self.file, (long_ago, long_ago))
        self.app.register_pipeline(build_pipeline(load_spec(self.file), self.registry))

    def drain(self) -> None:
        asyncio.run(self.app.worker(concurrency=2).run_until_idle())

    def run(self) -> str:
        sub = self.app.submit_sync("posts", {"topic": "bees"})
        self.drain()
        return str(sub.run_id)

    def ask(self, run: str, **more: Any) -> str:
        self.ai.calls.clear()
        out = asyncio.run(tryagain.ask(self.app, run, "Shorter", actor=default_actor(), **more))
        self.drain()
        return str(out["run_id"])

    def kept(self, run: str) -> list[str]:
        with self.app.ledger.read() as tx:
            return list(tryagain.kept_steps(self.app, tx, tx.get_run(run)))

    def execs(self, run: str) -> dict[str, Any]:
        with self.app.ledger.read() as tx:
            return {x.node_id: x for x in tx.list_executions(run)}


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    yield world
    world.app.ledger.close()


def test_the_step_before_keeps_its_result_and_costs_nothing(w: World) -> None:
    w.load(FACTS + WRITE)
    first = w.run()
    new = w.ask(first)
    assert w.ai.calls == ["write"]
    assert w.app.result(new, "facts") == w.app.result(first, "facts")
    x = w.execs(new)["facts"]
    assert x.status == "done" and x.detail["kept_from"] == first and x.cost_usd == 0
    run = w.app.get_run(new)
    assert run is not None and run.status == "done" and run.cost_usd == 0.5
    with w.app.ledger.read() as tx:
        said = [j.message for j in tx.list_journal(new) if j.node_id == "facts"]
    assert said == ["created (ready)", "ready -> running", "running -> done"]
    # once more, from the run that kept it; and everything again when asked
    third = w.ask(new)
    assert w.ai.calls == ["write"] and w.app.result(third, "facts") == w.app.result(first, "facts")
    w.ask(first, fresh=True)
    assert w.ai.calls == ["facts", "write"]


@pytest.mark.parametrize("damage", ["missing", "broken"])
def test_a_result_whose_file_is_gone_is_made_again(
    w: World, damage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    w.load(FACTS + WRITE)
    first = w.run()
    lost = w.execs(first)["facts"].result_ref
    store = w.app.scheduler.artifacts
    real = store.read_bytes

    def read(tx: Any, digest: str) -> bytes | None:
        if digest != lost:
            return real(tx, digest)
        if damage == "broken":
            raise FileNotFoundError(digest)
        return None

    monkeypatch.setattr(store, "read_bytes", read)
    w.ai.word = "again no."  # another text: the same one would be the lost file again
    new = w.ask(first)
    assert w.ai.calls == ["facts", "write"] and w.app.get_run(new).status == "done"  # type: ignore[union-attr]


def test_nothing_is_kept_after_a_change_to_the_pipeline(w: World) -> None:
    w.load(FACTS + WRITE)
    first = w.run()
    assert w.kept(first) == ["facts"]
    os.utime(w.file, (time.time() + 5, time.time() + 5))  # saved again since
    assert w.kept(first) == []
    w.file.unlink()
    assert w.kept(first) == []


def test_a_step_that_reads_the_words_runs_again_and_all_after_it(w: World) -> None:
    said = "{{#payload.feedback?}}x{{/payload.feedback?}}"
    reads = FACTS.replace("{{payload.topic}}", "{{payload.topic}} " + said)
    w.load(reads + WRITE)
    assert w.kept(w.run()) == []
    w.load(FACTS.replace("{{payload.topic}}", "{{payload}}") + WRITE)
    assert w.kept(w.run()) == []


def test_approvals_and_steps_that_act_are_never_kept(w: World) -> None:
    me = default_actor()
    gate = f'  ok: {{ type: gate, in: [facts], prompt: "ok?", approvers: [{me}] }}\n'
    more = '  more: { type: agent, runner: count, prompt: "More", out: more }\n'
    w.load(FACTS + gate + more + WRITE, "[facts -> ok, ok -> more, more -> write]")
    first = w.run()
    asyncio.run(w.app.approve(first, actor=me))
    w.drain()
    assert w.kept(first) == ["facts"]  # `more` comes after an approval that is asked for again
    new = w.ask(first)
    assert w.ai.calls == [] and w.execs(new)["ok"].status == "waiting"

    act = '  act: { type: action, uses: shell.run, with: { cmd: "true" } }\n'
    w.load(FACTS + act + WRITE, "[facts -> act, act -> write]")
    assert w.kept(w.run()) == ["facts"]


def test_a_kept_router_keeps_its_way(w: World) -> None:
    router = "  pick: { type: router, switch: payload.topic }\n"
    other = WRITE.replace("write:", "other:").replace("out: post", "out: other")
    w.load(
        FACTS + router + WRITE + other,
        '[facts -> pick, {from: pick, to: write, when: bees}, {from: pick, to: other, when: "*"}]',
    )
    first = w.run()
    assert w.kept(first) == ["facts", "pick"]
    new = w.ask(first)
    xs = w.execs(new)
    assert w.ai.calls == ["write"] and xs["other"].status == "skipped"
    assert xs["write"].status == "done"


def test_a_run_deleted_in_between_is_simply_done_again(w: World) -> None:
    w.load(FACTS + WRITE)
    first = w.run()
    with w.app.ledger.read() as tx:
        keep = tryagain.kept_steps(w.app, tx, tx.get_run(first))
    from agentline import runforget

    runforget.forget(w.app, [first], actor="me")
    w.ai.calls.clear()
    sub = w.app.submit_sync("posts", {"topic": "bees"}, reuse=keep)
    w.drain()
    assert w.ai.calls == ["facts", "write"]
    assert w.app.get_run(sub.run_id).status == "done"  # type: ignore[union-attr]


def test_a_kept_result_outlives_the_run_it_came_from(w: World) -> None:
    from agentline import runforget

    w.load(FACTS + WRITE)
    first = w.run()
    facts = w.app.result(first, "facts")
    new = w.ask(first)
    runforget.forget(w.app, [first], actor="me")
    assert w.app.result(new, "facts") == facts


def test_a_failure_while_keeping_creates_no_run(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    w.load(FACTS + WRITE)
    first = w.run()

    def broken(*_a: Any, **_k: Any) -> Any:
        raise OSError("disk full")

    with monkeypatch.context() as mp:
        mp.setattr(w.app.scheduler, "_store_result", broken)
        with w.app.ledger.read() as tx:
            keep = {n: x for n, x in w.execs(first).items() if n == "facts"}
            before = len(tx.list_runs(None, 100))
        with pytest.raises(OSError, match="disk full"):
            w.app.submit_sync("posts", {"topic": "bees"}, reuse=keep)
    with w.app.ledger.read() as tx:
        assert len(tx.list_runs(None, 100)) == before


def test_the_usual_cost_is_that_of_whole_runs(w: World) -> None:
    w.load(FACTS + WRITE)
    first = w.run()
    for _ in range(5):
        w.ask(first)
    assert usual(w.app, "posts") is None  # one whole run says too little
    w.run()
    w.run()
    got = usual(w.app, "posts")
    assert got is not None and got["runs"] == 3 and got["usd"] == 1.0
