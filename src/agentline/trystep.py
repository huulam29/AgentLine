"""Try one AI step from the editor, without running the pipeline (spec 018).

`describe()` says what the step reads and fills it in from the newest run that has it, so the
first try needs no typing. `try_step()` runs the step once, as it is in the editor (unsaved
edits included), with those values. Nothing else in the pipeline runs, no run is recorded, and
nothing is written to the pipeline.

It reuses the replay of a review's probe (agentline.probe): MCP servers are off unless marked
safe for it, and the names of GitHub, Jira and chat keys aren't passed on. The step's own tools
do work, as in a run: `describe()` returns them so the editor can say so.

What can't be tried alone says why: a step in a code repository needs the run's checkout, and a
step that pairs up with another list needs the run.
"""

from __future__ import annotations

import contextlib
import json
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from agentline import probe, steptext
from agentline.errors import ValidationError
from agentline.pipeline.spec import NodeSpec, PipelineSpec, SpecError, parse_spec
from agentline.pipeline.template import each_references, references
from agentline.words import plain_error

MAX_RUNS = 100  # looked through for values
SHOWN_RUNS = 8
BUDGET_USD = 1.0  # when neither the step nor the pipeline has a budget
BUILT_IN = {"run", "node", "pipeline", "item", "item_index", "each"}


def load(files: Any, name: str, source: str, extra: dict[str, str]) -> PipelineSpec:
    path: Path = files.resolve(name)
    with steptext.overlay(path, files.root, extra) as p:
        try:
            return parse_spec(source, path=p, base_dir=p.parent)
        except SpecError as e:
            raise ValidationError(f"Fix this first: {e.issues[0].message}") from None


def step_of(spec: PipelineSpec, node: str) -> NodeSpec:
    n = spec.nodes.get(node)
    if n is None:
        raise ValidationError(f"no step {node!r}")
    return n


def why_not(n: NodeSpec) -> str | None:
    """Why this step can't be tried alone, or None."""
    if n.type != "agent":
        return "Only AI steps can be tried alone. Use Dry run to walk through the others."
    if n.workspace is not None:
        return "This step works in a code repository, so it needs a run. Start one to try it."
    if n.for_each and each_references(n.prompt or ""):
        return "This step pairs up results from another list, so it needs a run."
    return None


def needs(n: NodeSpec) -> list[str]:
    """What the step reads, in the order it says so."""
    out: list[str] = []
    text = (n.prompt or "") + json.dumps(n.params, default=str)
    names = [i.rstrip("?") for i in n.inputs] + sorted(references(text) - BUILT_IN)
    for name in names:
        if name not in out:
            out.append(name)
    if n.for_each:
        out = [x for x in out if x != n.for_each.split(".")[0]]
        out.append("item")
    return out


def _producer(spec: PipelineSpec, name: str) -> NodeSpec | None:
    return next((n for n in spec.nodes.values() if (n.out or n.id) == name or n.id == name), None)


def _blank(schema: Any) -> Any:
    """An empty value in the shape of `schema`, to type over."""
    if not isinstance(schema, dict):
        return ""
    if schema.get("enum"):
        return schema["enum"][0]
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if t == "object" or "properties" in schema:
        return {k: _blank(v) for k, v in (schema.get("properties") or {}).items()}
    return {"array": [], "integer": 0, "number": 0, "boolean": False}.get(str(t), "")


def _blank_input(spec: PipelineSpec, n: NodeSpec, name: str) -> Any:
    from agentline.pipeline.start import default_template, input_kind

    if name == "payload":
        if input_kind(spec) != "json":
            return {"text": ""}
        return spec.start.template if spec.start.template is not None else default_template(spec)
    if name == "item":
        return ""
    made_by = _producer(spec, name)
    return _blank(made_by.output_schema) if made_by else ""


def _from_run(app: Any, tx: Any, spec: PipelineSpec, n: NodeSpec, run: Any) -> dict[str, Any]:
    """The values this run has for what the step reads (missing ones are left out)."""
    from agentline.pipeline.template import MISSING, lookup

    got: dict[str, Any] = {}
    execs = [x for x in tx.list_executions(run.id) if x.status == "done" and x.result_ref]

    def value(name: str) -> Any:
        if name == "payload":
            return run.payload
        made_by = _producer(spec, name)
        mine = [x for x in execs if made_by is not None and x.node_id == made_by.id]
        if not mine:
            return MISSING
        return app.scheduler.artifacts.load(tx, max(mine, key=lambda x: x.iteration).result_ref)

    for name in needs(n):
        with contextlib.suppress(Exception):  # an old or half-kept result is just not offered
            if name != "item":
                if (v := value(name)) is not MISSING:
                    got[name] = v
                continue
            root = (n.for_each or "").split(".")[0]
            if (v := value(root)) is MISSING:
                continue
            items = lookup({root: v}, n.for_each or "")
            if isinstance(items, dict):
                items = list(items.values())
            if isinstance(items, list) and items:
                got["item"] = items[0]
    return got


def describe(
    app: Any,
    files: Any,
    name: str,
    source: str,
    extra: dict[str, str],
    node: str,
    run_id: str | None = None,
) -> dict[str, Any]:
    """`{node, problem, reads: [{name, value, found}], from_run, runs, tools, mcp_off}`."""
    spec = load(files, name, source, extra)
    n = step_of(spec, node)
    out: dict[str, Any] = {"node": node, "problem": why_not(n), "reads": [], "from_run": None,
                           "runs": [], "tools": [], "mcp_off": []}  # fmt: skip
    if out["problem"]:
        return out
    wanted = needs(n)
    best: tuple[int, Any, dict[str, Any]] | None = None
    with app.ledger.read() as tx:
        for run in (r for r in tx.list_runs(None, MAX_RUNS) if r.flow == spec.name):
            if run_id and run.id != run_id and len(out["runs"]) >= SHOWN_RUNS:
                continue
            got = _from_run(app, tx, spec, n, run)
            if wanted and not got:
                continue
            if len(out["runs"]) < SHOWN_RUNS or run.id == run_id:
                out["runs"].append(
                    {
                        "id": run.id,
                        "created_at": run.created_at,
                        "complete": len(got) == len(wanted),
                    }
                )
            if run.id == run_id:
                best = (len(wanted) + 1, run, got)
            elif best is None or len(got) > best[0]:  # newest first: ties keep the newer run
                best = (len(got), run, got)
            if best and best[0] >= len(wanted) and len(out["runs"]) >= SHOWN_RUNS and not run_id:
                break
    found = best[2] if best and wanted else {}
    if found and best:
        out["from_run"] = best[1].id
    out["reads"] = [
        {
            "name": w,
            "value": app.redactor.redact_value(found[w])
            if w in found
            else _blank_input(spec, n, w),
            "found": w in found,
        }
        for w in wanted
    ]
    known = files.config.mcp if files.config else {}
    out["mcp_off"] = [m for m in n.mcp if not getattr(known.get(m), "probe_safe", False)]
    out["tools"] = [t for t in n.allowed_tools if t != "read"]
    return out


async def try_step(
    app: Any,
    files: Any,
    name: str,
    source: str,
    extra: dict[str, str],
    node: str,
    values: dict[str, Any],
) -> dict[str, Any]:
    """Run the step once: `{output, error, schema_errors, cost_usd, seconds, notes}`."""
    spec = load(files, name, source, extra)
    n = step_of(spec, node)
    if problem := why_not(n):
        raise ValidationError(problem)
    given = {k: v for k, v in values.items() if k in needs(n)}
    context = {
        **given,
        "payload": given.get("payload", {}),
        "run": {"id": "try"},
        "node": {"id": node, "iteration": 1, "attempt": 1},
        "pipeline": {},
    }
    if n.for_each:
        context.update(item=given.get("item"), item_index=0)
    target = probe.Target(
        run_id="try", flow=spec.name, node=node, execution=SimpleNamespace(iteration=1), old=n,
        new=n, defaults=spec.defaults, inputs=given, context=context, workspace=None, baseline={},
    )  # fmt: skip
    budget = n.budget_usd or spec.budget_usd or BUDGET_USD
    started = time.monotonic()
    try:
        got = await probe.replay(files, target, budget, f"try-{uuid.uuid4().hex[:12]}")
    except probe.ProbeError as e:
        raise ValidationError(
            plain_error(str(e).removeprefix("can't prepare the node: "))
        ) from None
    except ValidationError as e:  # e.g. a key that isn't set
        raise ValidationError(plain_error(app.redactor.redact(str(e)))) from None
    error = got["error"]
    return {
        "output": app.redactor.redact_value(got["output"]),
        "error": plain_error(app.redactor.redact(error)) if error else None,
        "schema_errors": [app.redactor.redact(str(x)) for x in got["schema_errors"]],
        "cost_usd": got["cost_usd"],
        "seconds": round(time.monotonic() - started, 1),
        "notes": got["notes"],
    }
