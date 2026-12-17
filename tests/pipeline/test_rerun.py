"""`rerun:` on a for_each node: a rework loop reruns only the tasks named, the rest are kept."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from agentline import App, SqliteLedger
from agentline.pipeline import build_pipeline, parse_spec
from agentline.pipeline.validate import validate_spec
from agentline.registry import ActionCall, Registry, RunRequest, RunResult
from agentline.runners.function import FunctionRunner

SPEC = """\
name: team
nodes:
  plan: { type: action, uses: make.plan, out: plan }
  build:
    type: agent
    runner: fn
    prompt: "build {{item.id}}"
    in: [plan, review?]
    out: built
    for_each: plan.steps
    rerun: review.redo
  qa:
    type: agent
    runner: fn
    prompt: "qa {{item.id}}"
    in: [plan, built, review?]
    out: checked
    for_each: plan.steps
    rerun: review.redo
  gather: { type: action, uses: judge, in: [checked], out: review }
  check: { type: router, switch: review.result }
  finished: { type: action, uses: notify, in: [review] }
edges:
  - plan -> build -> qa -> gather -> check
  - { from: check, to: build, when: CHANGES, max_loops: 2 }
  - { from: check, to: finished, when: PASS }
"""

IDS = ("a", "b", "c", "d", "e")


def make(tmp_path: Path, verdicts: list[dict[str, Any]], spec: str = SPEC) -> tuple[App, dict]:
    seen: dict[str, Any] = {"calls": [], "judged": []}
    reg = Registry()
    plan = {"steps": [{"id": i, "title": f"task {i}"} for i in IDS]}

    @reg.action("make.plan")
    async def make_plan(ctx: Any, call: ActionCall) -> dict[str, Any]:
        return plan

    @reg.action("judge")
    async def judge(ctx: Any, call: ActionCall) -> dict[str, Any]:
        seen["judged"].append([c["of"] for c in call.inputs["checked"]])
        return verdicts[len(seen["judged"]) - 1]

    @reg.action("notify")
    async def notify(ctx: Any, call: ActionCall) -> dict[str, Any]:
        return {}

    async def agent(req: RunRequest) -> RunResult:
        seen["calls"].append(req.prompt)
        kind, tid = req.prompt.split()[:2]
        round_ = sum(1 for c in seen["calls"] if c.split()[:2] == [kind, tid])
        return RunResult(output={"of": f"{kind} {tid} r{round_}"})

    reg.add_runner(FunctionRunner("fn", agent))
    app = App(SqliteLedger(tmp_path / "l.db"), backoff_base=0.0)
    app.register_pipeline(build_pipeline(parse_spec(spec, base_dir=tmp_path), reg))
    seen["plan"] = plan
    return app, seen


def drain(app: App) -> None:
    asyncio.run(app.worker(concurrency=2).run_until_idle())


CHANGES = {"result": "CHANGES", "redo": {"b": ["fix it"], "d": ["fix it"]}}
PASS = {"result": "PASS", "redo": {}}


def test_rework_reruns_only_the_tasks_sent_back(tmp_path: Path) -> None:
    app, seen = make(tmp_path, [CHANGES, PASS])
    sub = app.submit_sync("team", {})
    drain(app)
    assert app.get_run(sub.run_id).status == "done"  # type: ignore[union-attr]
    second = seen["calls"][10:]
    assert sorted(second) == ["build b", "build d", "qa b", "qa d"]  # 2 build + 2 QA calls
    assert seen["judged"][1] == ["qa a r1", "qa b r2", "qa c r1", "qa d r2", "qa e r1"]
    with app.ledger.tx() as tx:
        journal = tx.list_journal(sub.run_id, node_id="build")
        kept = [j.message for j in journal if "kept" in j.message]
        tasks = [t for t in tx.list_tasks(sub.run_id) if t.node_id == "build" and t.iteration == 2]
    assert sorted(kept) == [f"task {i} kept from iteration 1" for i in (0, 2, 4)]
    assert {t.idx: t.attempts for t in tasks} == {0: 0, 1: 1, 2: 0, 3: 1, 4: 0}


def test_empty_rerun_keeps_everything(tmp_path: Path) -> None:
    app, seen = make(tmp_path, [{"result": "CHANGES", "redo": {}}, PASS])
    sub = app.submit_sync("team", {})
    drain(app)
    assert app.get_run(sub.run_id).status == "done"  # type: ignore[union-attr]
    assert len(seen["calls"]) == 10  # round 2 ran nothing


def test_rerun_by_position(tmp_path: Path) -> None:
    app, seen = make(tmp_path, [{"result": "CHANGES", "redo": [0, 9]}, PASS])
    sub = app.submit_sync("team", {})
    drain(app)
    assert app.get_run(sub.run_id).status == "done"  # type: ignore[union-attr]
    assert sorted(seen["calls"][10:]) == ["build a", "qa a"]  # 9 matches no task: ignored


def test_without_rerun_every_task_runs_again(tmp_path: Path) -> None:
    spec = SPEC.replace("    rerun: review.redo\n", "")
    app, seen = make(tmp_path, [CHANGES, PASS], spec)
    app.submit_sync("team", {})
    drain(app)
    assert len(seen["calls"]) == 20  # today's behaviour, unchanged


def test_validation() -> None:
    msgs = [i.message for i in validate_spec(parse_spec(SPEC))]
    assert not [m for m in msgs if "rerun" in m]
    bad = SPEC.replace("    in: [plan, review?]\n", "    in: [plan]\n")
    msgs = [i.message for i in validate_spec(parse_spec(bad))]
    assert any("rerun reads 'review', which isn't a declared input" in m for m in msgs)
    bad = SPEC.replace("    for_each: plan.steps\n    rerun", "    rerun", 1)
    msgs = [i.message for i in validate_spec(parse_spec(bad))]
    assert any("rerun needs for_each" in m for m in msgs)


QA_EACH = SPEC.replace(
    'prompt: "qa {{item.id}}"', 'prompt: "qa {{item.id}} sees {{each.built.of}}"'
)


def test_each_gives_a_task_its_own_entry(tmp_path: Path) -> None:
    app, seen = make(tmp_path, [PASS], QA_EACH)
    sub = app.submit_sync("team", {})
    drain(app)
    assert app.get_run(sub.run_id).status == "done"  # type: ignore[union-attr]
    qa = sorted(c for c in seen["calls"] if c.startswith("qa"))
    assert qa == [f"qa {i} sees build {i} r1" for i in IDS]


def test_each_validation() -> None:
    assert not [i for i in validate_spec(parse_spec(QA_EACH)) if "each" in i.message]
    bad = QA_EACH.replace("{{each.built.of}}", "{{each.nothing}}")
    msgs = [i.message for i in validate_spec(parse_spec(bad))]
    assert any("each.nothing reads 'nothing', which isn't a declared input" in m for m in msgs)
    bad = SPEC.replace(
        "  gather: { type: action, uses: judge, in: [checked], out: review }",
        "  gather: { type: action, uses: judge, in: [checked], out: review,"
        ' with: { note: "{{each.checked}}" } }',
    )
    msgs = [i.message for i in validate_spec(parse_spec(bad))]
    assert any("each.<input> only works in a step with for_each" in m for m in msgs)
