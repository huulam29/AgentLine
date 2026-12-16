"""Preflight: is this computer set up to run a pipeline? (phase 64)

Whether a pipeline is *valid* depends only on its files (the structure the validator checks).
Whether it can *run here* depends on this machine's settings, and that is checked here:

- each agent step's harness is set up (Settings > Harnesses) and its program is installed;
- its model exists and the model's source is ready (`readiness.provider_ready`: a key set, the
  Claude login signed in, a local server answering);
- LLM routers' models, the same way;
- the MCP servers a step names exist, and their `${KEY}`s are set;
- the integrations a step's action or wait reads (Jira, GitHub) have their settings.

A pipeline that fails only here loads, lists, opens in the editor and dry-runs; it carries a
`setup` status (`ready` or `needs_setup` with issues `{node, kind, message, fix}`, sentences for
someone who isn't a developer). Starting a run checks first: interactive starts (API, CLI, chat
apps, the Chat) are refused with the issues and create no run; automatic triggers (webhooks,
Jira polling, schedules, Kafka) create no run and record one Problem per pipeline
(`record_problem`, deduplicated by `issues.IssueStore.ensure`).
"""

from __future__ import annotations

import logging
import os
import shutil
import time
from dataclasses import dataclass
from typing import Any

from agentline import agents as ai
from agentline.config import Config
from agentline.errors import ValidationError

log = logging.getLogger("agentline.preflight")

PROBLEM_KIND = "setup"  # IssueStore source kind of a "needs setup" Problem (ref: the pipeline)

KIND_LABELS = {
    "claude-code": "Claude Code",
    "codex": "Codex",
    "aider": "Aider",
    "opencode": "OpenCode",
    "hermes": "Hermes Agent",
    "builtin": "the built-in harness",
}
SOURCE_LABELS = {
    "claude": "your Claude login",
    "anthropic": "Anthropic",
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "ollama": "Ollama",
}
# Integration settings an action / waiter reads when it uses the real client (`from_env`).
JIRA_ENV = ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")
GITHUB_ENV = ("GITHUB_TOKEN",)


@dataclass(frozen=True)
class SetupIssue:
    """One thing to set up. `node` is the step (None: the pipeline's defaults); `kind` is
    harness | program | model | key | mcp | integration; `message` and `fix` are plain
    sentences; `detail` is the technical text (the validator's message, logs)."""

    node: str | None
    kind: str
    message: str
    fix: str
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"node": self.node, "kind": self.kind, "message": self.message, "fix": self.fix}

    def sentence(self) -> str:
        return f"{self.message} Fix: {self.fix}"


def _who(node: str | None) -> str:
    return f"Step '{node}'" if node else "The pipeline's defaults"


def _key_set(name: str) -> bool:
    from agentline.secrets import read_secrets

    return bool(os.environ.get(name) or read_secrets().get(name))


def _source_label(name: str) -> str:
    return SOURCE_LABELS.get(name, f"the model source '{name}'")


def _harness_label(name: str, kind: str | None) -> str:
    label = KIND_LABELS.get(ai.kind_name(kind or name))
    if label and name in ai.HARNESS_PRESETS | ai.BUILTIN_HARNESSES:
        return label
    return f"the harness '{name}'"


# -- checks ---------------------------------------------------------------------------------
def _source_issue(node: str | None, res: ai.Resolution, config: Config | None) -> SetupIssue | None:
    """The model's source is usable right now (readiness.provider_ready)."""
    from agentline.readiness import provider_ready

    if res.provider is None:
        return None
    ok, why = provider_ready(res.provider, config)
    if ok:
        return None
    p = res.provider
    src = _source_label(p.name)
    model = f"the model '{res.model.name}'" if res.model else "its model"
    who = _who(node)
    if p.auth == "subscription":
        if "installed" in why:
            return SetupIssue(
                node,
                "program",
                f"{who} uses {model} through {src}, but Claude"
                " Code isn't installed on this computer.",
                "Install Claude Code (Settings → Harnesses shows how), then sign"
                " in under Settings → Models → Claude.",
                why,
            )
        return SetupIssue(
            node,
            "model",
            f"{who} uses {model} through {src}, which is signed out.",
            "Settings → Models → Claude: sign in.",
            why,
        )
    if p.api_key_env:
        return SetupIssue(
            node,
            "key",
            f"{who} uses {model} from {src}, and its key {p.api_key_env} isn't set.",
            f"Settings → Models → {src}: add the key ({p.api_key_env}), or pick a model whose"
            " source is connected.",
            why,
        )
    return SetupIssue(
        node,
        "model",
        f"{who} uses {model} from {src}, which isn't running.",
        f"Start {src} on this computer, or pick another model.",
        why,
    )


def _agent_issues(
    node: str | None,
    harness_ref: str | None,
    model_ref: str | None,
    config: Config | None,
    registry: Any,
    mcp: tuple[str, ...] | list[str] = (),
) -> list[SetupIssue]:
    who = _who(node)
    profiles = ai.harnesses(config)
    name = ai.harness_name(harness_ref, config) or ("builtin" if model_ref else ai.FALLBACK_HARNESS)
    if name not in profiles:
        if name in ai.HARNESS_PRESETS:
            preset = ai.HARNESS_PRESETS[name]
            label = _harness_label(name, preset.kind)
            program = ai.KINDS[ai.kind_name(preset.kind)].default_bin
            detail = f"harness {name!r} isn't set up"
            try:
                ai.resolve(name, model_ref, config)
            except ValidationError as e:
                detail = str(e)
            return [
                SetupIssue(
                    node,
                    "harness",
                    f"{who} uses {label}, which isn't added.",
                    f"Settings → Harnesses → Add {label} (it runs the '{program}'"
                    " program, which must be installed on this computer).",
                    detail,
                )
            ]
        known = ", ".join(sorted(profiles))
        return [
            SetupIssue(
                node,
                "harness",
                f"{who} uses the harness '{name}', which isn't set up on this computer.",
                f"Settings → Harnesses: add a harness named"
                f" '{name}', or pick another harness for this step in the editor.",
                f"unknown harness {name!r} (known: {known})",
            )
        ]
    try:
        res = ai.resolve(name, model_ref, config)
    except ValidationError as e:
        msg = str(e)
        if "needs a model" in msg:
            fix = "Pick a model for this step (or in the pipeline's defaults) in the editor."
        elif "can't use model" in msg or "subscription" in msg:
            fix = "Pick a model this harness can use for this step in the editor."
        else:
            fix = "Settings → Models: add the model, or pick another model for this step."
        model = f"the model '{model_ref}'" if model_ref else "a model"
        return [
            SetupIssue(
                node,
                "model",
                f"{who} can't use {model} with {_harness_label(name, profiles[name].kind)}.",
                fix,
                msg,
            )
        ]
    out: list[SetupIssue] = []
    label = _harness_label(name, profiles[name].kind)
    if registry is not None and res.runner not in getattr(registry, "runners", {}):
        out.append(
            SetupIssue(
                node,
                "harness",
                f"{who} uses {label}, whose runner '{res.runner}' isn't available in this engine.",
                "Update agentline, or pick another harness for this step.",
                f"harness {name!r} needs runner {res.runner!r}, which isn't registered",
            )
        )
    binary = res.harness.bin or res.kind.default_bin
    if binary and not shutil.which(binary):
        out.append(
            SetupIssue(
                node,
                "program",
                f"{who} uses {label}, which runs the"
                f" '{binary}' program, but it isn't installed on this computer.",
                f"Install {label} (Settings → Harnesses shows how), or pick"
                " another harness for this step.",
                f"{binary!r} isn't installed or not on PATH",
            )
        )
    issue = _source_issue(node, res, config)
    if issue and not (issue.kind == "program" and any(i.kind == "program" for i in out)):
        out.append(issue)  # (Claude Code missing is said once, not for the harness and login)
    if mcp:
        out += _mcp_issues(node, list(mcp), res, config)
    return out


def _mcp_issues(
    node: str | None, names: list[str], res: ai.Resolution, config: Config | None
) -> list[SetupIssue]:
    from agentline.mcp import MCP_KINDS

    who = _who(node)
    known = config.mcp if config else {}
    out: list[SetupIssue] = []
    missing = [m for m in names if m not in known]
    if missing:
        listed = ", ".join(f"'{m}'" for m in missing)
        out.append(
            SetupIssue(
                node,
                "mcp",
                f"{who} uses the MCP server(s) {listed}, which aren't added.",
                f"Settings → MCP: add {listed}, or remove them from this step.",
                f"unknown MCP server(s) {', '.join(missing)}",
            )
        )
    if res.kind.name not in MCP_KINDS:
        label = _harness_label(res.harness.name, res.harness.kind)
        out.append(
            SetupIssue(
                node,
                "mcp",
                f"{who} uses MCP servers, which {label} can't use.",
                f"Pick a harness that can ({', '.join(MCP_KINDS)}) for this step.",
                f"harness kind {res.kind.name!r} can't use MCP servers",
            )
        )
    for m in names:  # a disabled server is left out of the run on purpose (phase 25)
        server = known.get(m)
        if server is None or not server.enabled:
            continue
        unset = [k for k in server.key_names() if not _key_set(k)]
        if unset:
            out.append(
                SetupIssue(
                    node,
                    "key",
                    f"{who} uses the MCP server '{m}', and its key {', '.join(unset)} isn't set.",
                    f"Settings → MCP → {m}: fill in {', '.join(unset)}.",
                    f"MCP server {m!r} needs {', '.join(unset)}",
                )
            )
    return out


def _uses_real_client(obj: Any, factory: Any) -> bool:
    return obj is not None and getattr(obj, "client", None) == factory


def _integration_issues(n: Any, registry: Any) -> list[SetupIssue]:
    from agentline.integrations.github import GitHubClient
    from agentline.integrations.jira import JiraClient

    if registry is None:
        return []
    if n.type == "action":
        obj, what = getattr(registry, "actions", {}).get(n.uses or ""), n.uses
    elif n.type == "wait":
        obj, what = getattr(registry, "waiters", {}).get(n.wait_for or ""), n.wait_for
    else:
        return []
    who = _who(n.id)
    if _uses_real_client(obj, JiraClient.from_env):
        unset = [k for k in JIRA_ENV if not _key_set(k)]
        if unset:
            names = ", ".join(unset)
            return [
                SetupIssue(
                    n.id,
                    "integration",
                    f"{who} ({what}) talks to Jira, but"
                    f" {names} {'is' if len(unset) == 1 else 'are'} not set.",
                    f"Settings → General → Other keys: set {names} (your Jira"
                    " address, like https://you.atlassian.net, your Jira email and"
                    " an API token).",
                    f"{names} not set",
                )
            ]
    if _uses_real_client(obj, GitHubClient.from_env) and not _key_set("GITHUB_TOKEN"):
        return [
            SetupIssue(
                n.id,
                "integration",
                f"{who} ({what}) talks to GitHub, but GITHUB_TOKEN isn't set.",
                "Settings → General → GitHub: sign in, or set GITHUB_TOKEN under Other keys.",
                "GITHUB_TOKEN not set",
            )
        ]
    return []


def check(spec: Any, config: Config | None = None, registry: Any = None) -> list[SetupIssue]:
    """Everything this computer still needs before `spec` can run (empty: ready)."""
    out: list[SetupIssue] = []
    d = spec.defaults
    for n in spec.nodes.values():
        if (n.type == "agent" and not n.runner) or n.type == "chat":
            h, m = ai.choose(n.harness, n.model, d.harness, d.model)
            out += _agent_issues(n.id, h, m, config, registry, n.mcp)
        elif n.type == "router" and n.router_mode == "llm" and (n.model or d.model):
            out += _agent_issues(n.id, "builtin", n.model or d.model, config, registry)
        else:
            out += _integration_issues(n, registry)
    if d.harness is not None or d.model is not None:
        seen = {i.detail for i in out}
        out += [
            i
            for i in _agent_issues(None, d.harness, d.model, config, None)
            if i.detail not in seen and i.kind in ("harness", "model")
        ]
    return out


def status(issues: list[SetupIssue]) -> dict[str, Any]:
    """The `setup` field of the pipeline APIs."""
    return {
        "status": "needs_setup" if issues else "ready",
        "issues": [i.to_dict() for i in issues],
    }


def summary_text(pipeline: str, issues: list[SetupIssue]) -> str:
    n = len(issues)
    return (
        f"{pipeline} needs setup before it can run: {n} thing{'s' if n != 1 else ''} to set up"
        " on this computer."
    )


# -- starting runs ----------------------------------------------------------------------------
class SetupNeeded(ValidationError):
    """A run was not started because this computer isn't set up for the pipeline."""

    def __init__(self, pipeline: str, issues: list[SetupIssue]) -> None:
        self.pipeline = pipeline
        self.issues = issues
        lines = [summary_text(pipeline, issues), *(f"- {i.sentence()}" for i in issues)]
        super().__init__("\n".join(lines))

    def body(self) -> dict[str, Any]:
        """The 409 detail: `message` (the web shows it), sentences, and the setup status."""
        return {
            "message": summary_text(self.pipeline, self.issues),
            "pipeline": self.pipeline,
            "issues": [i.sentence() for i in self.issues],
            "setup": status(self.issues),
        }


def for_flow(app: Any, flow: str) -> list[SetupIssue]:
    """Preflight of a loaded pipeline, with the config and registry it was compiled with
    (graph meta). A flow from the Python API (no spec) needs nothing."""
    try:
        g = app.graph(flow)
    except Exception:
        return []
    spec = g.meta.get("spec")
    if spec is None:
        return []
    return check(spec, g.meta.get("config"), g.meta.get("registry"))


def require_ready(app: Any, flow: str) -> None:
    if issues := for_flow(app, flow):
        raise SetupNeeded(flow, issues)


def submit_sync(app: Any, flow: str, payload: Any, dedupe_key: str | None = None) -> Any:
    """An interactive start (API, CLI): raises SetupNeeded instead of creating the run."""
    require_ready(app, flow)
    return app.submit_sync(flow, payload, dedupe_key)


async def submit(app: Any, flow: str, payload: Any, dedupe_key: str | None = None) -> Any:
    """An interactive start from async code (chat apps)."""
    require_ready(app, flow)
    return await app.submit(flow, payload, dedupe_key=dedupe_key)


def record_problem(
    flow: str, issues: list[SetupIssue], trigger: str, store: Any = None
) -> dict[str, Any] | None:
    """One Problem per pipeline (not per event): created once, counted after, reopened if it was
    marked fixed and happens again."""
    from agentline.issues import IssueStore

    try:
        store = store if store is not None else IssueStore()
        rec, what = store.ensure(
            PROBLEM_KIND,
            flow,
            title=f"{flow} needs setup before it can run",
            seen_at=time.time(),
            detail=f"A {trigger} wanted to start {flow}; no run was created.\n"
            + "\n".join(f"- {i.sentence()}" for i in issues),
        )
    except Exception:
        log.exception("preflight: couldn't record the setup problem for %s", flow)
        return None
    if what in ("created", "reopened"):
        log.warning("%s: %s; no run created", trigger, summary_text(flow, issues))
    return rec


def gate_automatic(app: Any, flow: str, trigger: str) -> bool:
    """For automatic triggers: True when the pipeline can run; else records the Problem."""
    issues = for_flow(app, flow)
    if issues:
        record_problem(flow, issues, trigger)
        return False
    return True


async def submit_automatic(
    app: Any, flow: str, payload: Any, dedupe_key: str | None, *, trigger: str
) -> Any:
    """A start by a trigger: the submission, or None (no run; one Problem recorded)."""
    if not gate_automatic(app, flow, trigger):
        return None
    return await app.submit(flow, payload, dedupe_key=dedupe_key)


def submit_automatic_sync(
    app: Any, flow: str, payload: Any, dedupe_key: str | None, *, trigger: str
) -> Any:
    if not gate_automatic(app, flow, trigger):
        return None
    return app.submit_sync(flow, payload, dedupe_key)
