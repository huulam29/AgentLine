"""Preflight: is this computer set up to run a pipeline? (phase 64)

Whether a pipeline is *valid* depends only on its files (the structure the validator checks).
Whether it can *run here* depends on this machine's settings, and that is checked here:

- each agent step's harness is set up (Settings > AI tools) and its program is installed;
- its model exists and the model's source is ready (`readiness.provider_ready`: a key set, the
  Claude login signed in, a local server answering);
- LLM routers' models, the same way;
- the MCP servers a step names exist, and their `${KEY}`s are set;
- the integrations a step's action or wait reads (Jira, GitHub) have their settings;
- the pipeline's own values are filled in (phase 72, kind `value`): no example values left from
  a template (`change-me`, or a `# change me` line still holding the template's example), no
  required `with:` value left empty, a shell step's folder (`cwd`) exists on this computer, the
  program a shell step runs is installed (kind `program`), and the environment an `env.deploy`
  / `env.test` step names is in agentline.toml.

A pipeline that fails only here loads, lists, opens in the editor and dry-runs; it carries a
`setup` status (`ready` or `needs_setup` with issues `{node, kind, message, fix, action}`,
sentences for someone who isn't a developer). `action` is the machine-readable fix the web's
"Needs setup" list turns into a Fix button (phase 71):

- `{kind: "secret", title, fields: [{name, label, secret, placeholder?, help?, link?}], test?}`:
  values saved to the secrets file (`PUT /api/secrets/{name}`); `test` is `jira` | `github`
  | `email`
  (`POST /api/connections/{test}/test`). Only the fields still unset are listed.
- `{kind: "connect", label}`: the Connect an AI provider window; any provider will do.
- `{kind: "ai_tool", harness, label}`: the Add an AI tool dialog, on that preset.
- `{kind: "sign_in", provider, label, command}`: the Claude login (a Terminal command), then
  check again.
- `{kind: "install", harness, label}`: the program's install command, then check again.
- `{kind: "settings", tab, label}`: a Settings page (`#/settings?tab=...`).
- `{kind: "editor", node, label, field?}`: pick or type something for the step in the editor
  (`field`: the `with:` value to change).
- `{kind: "check", label}`: start something on this computer, then check again.

Starting a run checks first: interactive starts (API, CLI, chat apps, the Chat) are refused
with the issues and create no run; automatic triggers (webhooks, Jira polling, schedules,
Kafka) create no run and record one Problem per pipeline (`record_problem`, deduplicated by
`issues.IssueStore.ensure`).
"""

from __future__ import annotations

import logging
import os
import re
import shlex
import shutil
import time
from dataclasses import dataclass
from dataclasses import field as field_
from pathlib import Path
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
MAIL_ENV = ("SMTP_USER", "SMTP_PASSWORD")

# What the Fix form shows for a value it asks for: a plain label first, the variable's name only
# as secondary text. `secret` values are typed into a password field and never shown again.
FIELDS: dict[str, dict[str, Any]] = {
    "JIRA_BASE_URL": {
        "label": "Jira site address",
        "secret": False,
        "placeholder": "https://yourteam.atlassian.net",
        "help": "The address you open Jira at.",
    },
    "JIRA_EMAIL": {
        "label": "Jira account email",
        "secret": False,
        "placeholder": "you@example.com",
        "help": "The email you sign in to Jira with.",
    },
    "JIRA_API_TOKEN": {
        "label": "Jira API token",
        "secret": True,
        "help": "Create one in your Atlassian account under Security, API tokens.",
        "link": "https://id.atlassian.com/manage-profile/security/api-tokens",
    },
    "GITHUB_TOKEN": {
        "label": "GitHub token",
        "secret": True,
        "help": "A personal access token that can read and write the repositories you use.",
        "link": "https://github.com/settings/tokens",
    },
    "SMTP_USER": {
        "label": "Your email address",
        "secret": False,
        "placeholder": "you@example.com",
        "help": "The account the emails are sent from.",
    },
    "SMTP_PASSWORD": {
        "label": "App password",
        "secret": True,
        "help": "Gmail, iCloud, Yahoo and others give you one in the account's security settings. "
        "It isn't the password you sign in with.",
        "link": "https://support.google.com/accounts/answer/185833",
    },
    "SMTP_HOST": {
        "label": "Mail server",
        "secret": False,
        "placeholder": "smtp.example.com",
        "help": "Your mail provider lists it as the outgoing or SMTP server.",
    },
    "ANTHROPIC_API_KEY": {
        "label": "Anthropic API key",
        "secret": True,
        "link": "https://platform.claude.com/keys/api-keys",
    },
    "OPENROUTER_API_KEY": {
        "label": "OpenRouter API key",
        "secret": True,
        "link": "https://openrouter.ai/settings/keys",
    },
    "OPENAI_API_KEY": {
        "label": "OpenAI API key",
        "secret": True,
        "link": "https://platform.openai.com/api-keys",
    },
}


def field(name: str, label: str | None = None) -> dict[str, Any]:
    """One value a Fix form asks for: `{name, label, secret, placeholder?, help?, link?}`."""
    info = FIELDS.get(name)
    if info:
        return {"name": name, **info}
    return {"name": name, "label": label or "Key", "secret": True}


def secret_action(
    title: str, fields: list[dict[str, Any]], test: str | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": "secret", "title": title, "fields": fields}
    if test:
        out["test"] = test
    return out


def _plain_list(labels: list[str]) -> str:
    if len(labels) <= 1:
        return "".join(labels)
    return ", ".join(labels[:-1]) + " and " + labels[-1]


@dataclass(frozen=True)
class SetupIssue:
    """One thing to set up. `node` is the step (None: the pipeline's defaults); `kind` is
    harness | program | model | key | mcp | integration | repository; `message` and `fix` are plain
    sentences; `detail` is the technical text (the validator's message, logs); `action` the
    machine-readable fix (module docstring)."""

    node: str | None
    kind: str
    message: str
    fix: str
    detail: str = ""
    action: dict[str, Any] | None = field_(default=None, compare=False, hash=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node": self.node,
            "kind": self.kind,
            "message": self.message,
            "fix": self.fix,
            "action": self.action,
        }

    def sentence(self) -> str:
        return f"{self.message} Fix: {self.fix}"


def _who(node: str | None) -> str:
    return f"Step '{node}'" if node else "The pipeline's defaults"


def _key_set(name: str) -> bool:
    from agentline.secrets import read_secrets

    return bool(os.environ.get(name) or read_secrets().get(name))


def _value(name: str) -> str:
    from agentline.secrets import read_secrets

    return os.environ.get(name) or read_secrets().get(name) or ""


def _source_label(name: str) -> str:
    return SOURCE_LABELS.get(name, f"the model source '{name}'")


def _harness_label(name: str, kind: str | None) -> str:
    label = KIND_LABELS.get(ai.kind_name(kind or name))
    if label and name in ai.HARNESS_PRESETS | ai.BUILTIN_HARNESSES:
        return label
    return f"the AI tool '{name}'"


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
                "Install Claude Code (Settings → AI tools shows how), then sign"
                " in under Settings → Models → Claude.",
                why,
                {"kind": "install", "harness": "claude-code", "label": "Claude Code"},
            )
        return SetupIssue(
            node,
            "model",
            f"{who} uses {model} through {src}, which is signed out.",
            "Sign in to Claude Code (run `claude auth login` in Terminal), then check again.",
            why,
            {
                "kind": "sign_in",
                "provider": p.name,
                "label": "Claude",
                "command": "claude auth login",
            },
        )
    if p.api_key_env:
        f = field(p.api_key_env, f"{SOURCE_LABELS.get(p.name, p.name)} API key")
        return SetupIssue(
            node,
            "key",
            f"{who} uses {model} from {src}, and its API key isn't set.",
            f"Add the {f['label']} (Settings → Models → {src}), or pick a model whose"
            " source is connected.",
            why,
            secret_action(f"Connect {SOURCE_LABELS.get(p.name, p.name)}", [f]),
        )
    return SetupIssue(
        node,
        "model",
        f"{who} uses {model} from {src}, which isn't running.",
        f"Start {src} on this computer, or pick another model.",
        why,
        {"kind": "check", "label": f"Start {src}, then check again"},
    )


def _editor_action(node: str | None, label: str) -> dict[str, Any]:
    return {"kind": "editor", "node": node, "label": label}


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
    name, model_ref = ai.effective(harness_ref, model_ref, config, profiles)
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
            installed = bool(program and shutil.which(program))
            action: dict[str, Any] = (
                {"kind": "ai_tool", "harness": name, "label": label}
                if installed
                else {"kind": "install", "harness": name, "label": label}
            )
            return [
                SetupIssue(
                    node,
                    "harness",
                    f"{who} uses {label}, which isn't added.",
                    f"Settings → AI tools → Add {label} (it runs the '{program}'"
                    " program, which must be installed on this computer).",
                    detail,
                    action,
                )
            ]
        known = ", ".join(sorted(profiles))
        return [
            SetupIssue(
                node,
                "harness",
                f"{who} uses the AI tool '{name}', which isn't set up on this computer.",
                f"Settings → AI tools: add an AI tool named"
                f" '{name}', or pick another AI tool for this step in the editor.",
                f"unknown harness {name!r} (known: {known})",
                _editor_action(node, "Pick another AI tool"),
            )
        ]
    try:
        res = ai.resolve(name, model_ref, config)
    except ValidationError as e:
        msg = str(e)
        if "needs a model" in msg:
            fix = "Pick a model for this step (or in the pipeline's defaults) in the editor."
        elif "can't use model" in msg or "subscription" in msg:
            fix = "Pick a model this AI tool can use for this step in the editor."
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
                _editor_action(node, "Pick a model"),
            )
        ]
    out: list[SetupIssue] = []
    label = _harness_label(name, profiles[name].kind)
    if registry is not None and res.runner not in getattr(registry, "runners", {}):
        out.append(
            SetupIssue(
                node,
                "harness",
                f"{who} uses {label}, which this version of agentline can't run.",
                "Update agentline, or pick another AI tool for this step.",
                f"harness {name!r} needs runner {res.runner!r}, which isn't registered",
                _editor_action(node, "Pick another AI tool"),
            )
        )
    binary = ai.program_of(res.harness, res.kind)
    if binary and not shutil.which(binary):
        out.append(
            SetupIssue(
                node,
                "program",
                f"{who} uses {label}, which runs the"
                f" '{binary}' program, but it isn't installed on this computer.",
                f"Install {label} (Settings → AI tools shows how), or pick"
                " another AI tool for this step.",
                f"{binary!r} isn't installed or not on PATH",
                {"kind": "install", "harness": name, "label": label},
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
                {"kind": "settings", "tab": "mcp", "label": "Open MCP settings"},
            )
        )
    if res.kind.name not in MCP_KINDS:
        label = _harness_label(res.harness.name, res.harness.kind)
        out.append(
            SetupIssue(
                node,
                "mcp",
                f"{who} uses MCP servers, which {label} can't use.",
                f"Pick an AI tool that can ({', '.join(MCP_KINDS)}) for this step.",
                f"harness kind {res.kind.name!r} can't use MCP servers",
                _editor_action(node, "Pick another AI tool"),
            )
        )
    for m in names:  # a disabled server is left out of the run on purpose (phase 25)
        server = known.get(m)
        if server is None or not server.enabled:
            continue
        unset = [k for k in server.key_names() if not _key_set(k)]
        if unset:
            fields = [field(k, f"Key for the {m} MCP server") for k in unset]
            out.append(
                SetupIssue(
                    node,
                    "key",
                    f"{who} uses the MCP server '{m}', and"
                    f" {'a key it needs isn' if len(unset) == 1 else 'keys it needs aren'}'t set.",
                    f"Settings → MCP → {m}: fill in {', '.join(unset)}.",
                    f"MCP server {m!r} needs {', '.join(unset)}",
                    secret_action(f"Keys for {m}", fields),
                )
            )
    return out


def _uses_real_client(obj: Any, factory: Any) -> bool:
    return obj is not None and getattr(obj, "client", None) == factory


def _integration_issues(n: Any, registry: Any) -> list[SetupIssue]:
    from agentline.integrations.email import MailAccount, host_for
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
            fields = [field(k) for k in unset]
            missing = _plain_list([f["label"] for f in fields])
            return [
                SetupIssue(
                    n.id,
                    "integration",
                    f"{who} ({what}) talks to Jira, which isn't connected on this computer.",
                    f"Connect Jira: give the {missing}.",
                    f"{', '.join(unset)} not set",
                    secret_action("Connect Jira", fields, test="jira"),
                )
            ]
    if getattr(obj, "account", None) == MailAccount.from_env:
        unset = [] if _key_set("SMTP_HOST") else [k for k in MAIL_ENV if not _key_set(k)]
        user = _value("SMTP_USER")
        if user and not host_for(user) and not _key_set("SMTP_HOST"):
            unset.append("SMTP_HOST")  # not a provider whose server is known
        if unset:
            fields = [field(k) for k in unset]
            missing = _plain_list([f["label"].lower() for f in fields])
            return [
                SetupIssue(
                    n.id,
                    "integration",
                    f"{who} sends an email, and no mail account is connected on this computer.",
                    f"Connect your email: give {missing}.",
                    f"{', '.join(unset)} not set",
                    secret_action("Connect your email", fields, test="email"),
                )
            ]
    if _uses_real_client(obj, GitHubClient.from_env) and not _key_set("GITHUB_TOKEN"):
        return [
            SetupIssue(
                n.id,
                "integration",
                f"{who} ({what}) talks to GitHub, but no GitHub token is set.",
                "Connect GitHub: paste a GitHub token.",
                "GITHUB_TOKEN not set",
                secret_action("Connect GitHub", [field("GITHUB_TOKEN")], test="github"),
            )
        ]
    return []


# -- the pipeline's own values (phase 72) ------------------------------------------------------
PLACEHOLDER = re.compile(r"\bchange[-_ ]?me\b", re.I)
# Example values older packaged templates shipped on a `# change me` line (nightly-tests had
# `key: OPS-1`): still the example while that note is there.
TEMPLATE_EXAMPLES = frozenset({"OPS-1", "/srv/checkouts/app"})
_CHANGE_ME_LINE = re.compile(r"^\s*-?\s*([\w.-]+):\s*(.*?)\s+#\s*change[-_ ]?me\b", re.I)
# `with:` values an action can't do without, when the step writes them empty.
REQUIRED_WITH = {
    "shell.run": ("cmd",),
    "jira.comment": ("key", "body"),
    "jira.get_ticket": ("key",),
    "env.deploy": ("env",),
    "env.test": ("env",),
    "web.read": ("url",),
    "file.save": ("content", "name"),
    "email.send": ("to", "subject", "text"),
    "chat.send": ("text",),
}
SHELL_BUILTINS = frozenset(
    [
        "echo",
        "printf",
        "cd",
        "test",
        "true",
        "false",
        "exit",
        "export",
        "set",
        "unset",
        "read",
        "eval",
        "exec",
        "source",
        ".",
        ":",
        "[",
        "[[",
        "if",
        "for",
        "while",
        "case",
        "until",
        "do",
        "then",
        "else",
        "fi",
        "done",
        "esac",
        "time",
        "command",
        "type",
        "wait",
        "trap",
        "shift",
        "return",
        "break",
        "continue",
        "local",
        "cmd",
        "call",
        "start",
        "ver",
        "dir",
        "copy",
        "del",
    ]
)


def _value_issue(node: str, param: str, message: str, fix: str, detail: str) -> SetupIssue:
    return SetupIssue(
        node,
        "value",
        message,
        fix,
        detail,
        {"kind": "editor", "node": node, "label": f"Change {param}", "field": param},
    )


def _placeholders(value: Any, path: str = "") -> list[tuple[str, str]]:
    """(param path, value) for every string still holding a `change-me` placeholder."""
    if isinstance(value, str):
        return [(path, value)] if PLACEHOLDER.search(value) else []
    if isinstance(value, dict):
        return [
            hit
            for k, v in value.items()
            for hit in _placeholders(v, f"{path}.{k}" if path else str(k))
        ]
    if isinstance(value, list):
        return [hit for i, v in enumerate(value) for hit in _placeholders(v, f"{path}[{i}]")]
    return []


def _command(n: Any) -> Any:
    if n.type == "action" and n.uses == "shell.run":
        return n.params.get("cmd")
    if n.type == "agent" and n.runner == "shell":
        return n.params.get("cmd")
    return None


def _program(cmd: Any) -> str | None:
    """The program a shell command starts, when it can be told without running anything:
    None for templated, built-in, path or unparseable commands."""
    if isinstance(cmd, list):
        words = [str(c) for c in cmd]
    elif isinstance(cmd, str):
        try:
            words = shlex.split(cmd)
        except ValueError:
            return None
    else:
        return None
    words = [w for w in words if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w)]
    if not words:
        return None
    word = words[0]
    if "{{" in word or "$" in word or "/" in word or "\\" in word or word in SHELL_BUILTINS:
        return None
    if not re.match(r"^[A-Za-z0-9_.+-]+$", word):
        return None
    return word


def _values_issues(n: Any, config: Config | None) -> list[SetupIssue]:
    who = _who(n.id)
    out: list[SetupIssue] = []
    for param, value in _placeholders(n.params):
        out.append(
            _value_issue(
                n.id,
                param,
                f"{who} still has an example value for {param} ({value!r}).",
                f"Open the step in the editor and put in your own {param}.",
                f"placeholder in with.{param}",
            )
        )
    for param in REQUIRED_WITH.get(n.uses or "", ()) if n.type == "action" else ():
        if param in n.params and (n.params[param] is None or str(n.params[param]).strip() == ""):
            out.append(
                _value_issue(
                    n.id,
                    param,
                    f"{who} needs a value for {param}, and it's empty.",
                    f"Open the step in the editor and fill in {param}.",
                    f"with.{param} is empty",
                )
            )
    shell = (n.type == "action" and n.uses == "shell.run") or (
        n.type == "agent" and n.runner == "shell"
    )
    cwd = n.params.get("cwd") if shell else None
    if isinstance(cwd, str) and cwd.strip() and "{{" not in cwd and not PLACEHOLDER.search(cwd):
        folder = Path(os.path.expandvars(os.path.expanduser(cwd.strip())))
        if folder.is_absolute() and not folder.is_dir():
            out.append(
                _value_issue(
                    n.id,
                    "cwd",
                    f"{who} runs in the folder {cwd}, which doesn't exist on this computer.",
                    "Open the step in the editor and set its folder (cwd) to one on this"
                    " computer, such as your copy of the project.",
                    f"cwd {cwd!r} is not a directory",
                )
            )
    program = _program(_command(n))
    if program and not shutil.which(program):
        out.append(
            SetupIssue(
                n.id,
                "program",
                f"{who} runs the '{program}' program, which isn't installed on this computer.",
                f"Install {program}, then check again. Or change the step's command.",
                f"{program!r} isn't installed or not on PATH",
                {"kind": "check", "label": f"Install {program}, then check again"},
            )
        )
    deploys = n.type == "action" and n.uses in ("env.deploy", "env.test")
    env = n.params.get("env") if deploys else None
    if config is not None and isinstance(env, str) and env.strip() and "{{" not in env:
        try:
            config.environment(env)
        except ValidationError as e:
            out.append(
                SetupIssue(
                    n.id,
                    "value",
                    f"{who} uses the environment '{env}', which isn't in the settings file.",
                    f"Add an [environments.{env}] table with its deploy command to"
                    " agentline.toml, then check again.",
                    str(e),
                    {"kind": "check", "label": f"Add the {env} environment, then check again"},
                )
            )
    return out


def _example_lines(spec: Any) -> list[SetupIssue]:
    """`# change me` lines that still hold the template's example value."""
    source = getattr(spec, "source", "") or ""
    if "change" not in source.lower():
        return []
    starts = sorted(
        ((n.line, n.id) for n in spec.nodes.values() if n.line is not None), key=lambda t: t[0]
    )
    out: list[SetupIssue] = []
    for no, text in enumerate(source.splitlines(), start=1):
        m = _CHANGE_ME_LINE.match(text)
        if not m:
            continue
        value = m.group(2).strip().strip("'\"")
        if value not in TEMPLATE_EXAMPLES:
            continue
        owner = [nid for line, nid in starts if line <= no]
        if not owner:
            continue
        node, param = owner[-1], m.group(1)
        out.append(
            _value_issue(
                node,
                param,
                f"{_who(node)} still has the template's example {param} ({value}).",
                f"Open the step in the editor and put in your own {param}.",
                f"line {no}: example value {value!r} marked 'change me'",
            )
        )
    return out


def _unready(config: Config | None) -> set[str]:
    """The reasons `_source_issue` gives for a source without a key or that isn't running (not
    for a Claude login, which has steps of its own)."""
    from agentline.readiness import ready_sources

    subscription = {n for n, p in ai.providers(config).items() if p.auth == "subscription"}
    return {
        why for n, (ok, why) in ready_sources(config).items() if not ok and n not in subscription
    }


def _any_provider_issue(config: Config | None) -> SetupIssue:
    """For steps that name no AI tool and no model: any provider does, so none is singled out."""
    from agentline.readiness import ready_sources

    action = {"kind": "connect", "label": "Connect an AI provider"}
    if any(ok for ok, _ in ready_sources(config).values()):
        action["label"] = "Choose the AI"
        return SetupIssue(
            None,
            "key",
            "This pipeline doesn't know which AI to use yet.",
            "Choose one of the providers you connected, or connect another.",
            "no usable setup choice",
            action,
        )
    return SetupIssue(
        None,
        "key",
        "This pipeline needs an AI to do its work, and none is connected yet.",
        "Connect a provider. It takes a few minutes, and one is enough for all your pipelines.",
        "no model source is ready",
        action,
    )


def check(spec: Any, config: Config | None = None, registry: Any = None) -> list[SetupIssue]:
    """Everything this computer still needs before `spec` can run (empty: ready)."""
    out: list[SetupIssue] = []
    d = spec.defaults
    any_provider = False
    for n in spec.nodes.values():
        if (n.type == "agent" and not n.runner) or n.type == "chat":
            h, m = ai.choose(n.harness, n.model, d.harness, d.model)
            found = _agent_issues(n.id, h, m, config, registry, n.mcp)
            if found and h is None and m is None:
                unready = _unready(config)
                rest = [i for i in found if i.detail not in unready]
                any_provider = any_provider or len(rest) < len(found)
                found = rest
            out += found
        elif n.type == "router" and n.router_mode == "llm" and (n.model or d.model):
            out += _agent_issues(n.id, "builtin", n.model or d.model, config, registry)
        else:
            out += _integration_issues(n, registry)
        out += _values_issues(n, config)
    if any_provider:
        out.insert(0, _any_provider_issue(config))
    out += _repo_issues(spec, config)
    seen_values = {(i.node, (i.action or {}).get("field")) for i in out if i.kind == "value"}
    out += [
        i
        for i in _example_lines(spec)
        if (i.node, (i.action or {}).get("field")) not in seen_values
    ]
    if d.harness is not None or d.model is not None:
        seen = {i.detail for i in out}
        out += [
            i
            for i in _agent_issues(None, d.harness, d.model, config, None)
            if i.detail not in seen and i.kind in ("harness", "model")
        ]
    return out


def _repo_issues(spec: Any, config: Config | None) -> list[SetupIssue]:
    """A step with a code checkout needs a repository in agentline.toml: a run never checks
    out one that isn't configured (`workspaces.base.select_repo`)."""
    if config is None or config.repos:
        return []
    steps = [n.id for n in spec.nodes.values() if getattr(n, "workspace", None) is not None]
    if not steps:
        return []
    return [
        SetupIssue(
            steps[0],
            "repository",
            f"Step {steps[0]} works on a copy of a code repository, and none is set up.",
            "add the repository to agentline.toml: a [repos.<name>] section with"
            ' remote = "<git URL or folder>" and default_branch = "main", then restart.',
            "no [repos.*] in agentline.toml",
        )
    ]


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


def _payload(app: Any, flow: str, payload: Any) -> Any:
    """The payload with the form fields nobody answered filled in (pipeline.start)."""
    from agentline.pipeline.start import complete_payload

    try:
        spec = app.graph(flow).meta.get("spec")
    except Exception:  # an unknown flow: submit says so
        return payload
    return payload if spec is None else complete_payload(spec, payload)


def submit_sync(
    app: Any, flow: str, payload: Any, dedupe_key: str | None = None, *, reuse: Any = None
) -> Any:
    """An interactive start (API, CLI): raises SetupNeeded instead of creating the run."""
    require_ready(app, flow)
    return app.submit_sync(flow, _payload(app, flow, payload), dedupe_key, reuse=reuse)


async def submit(app: Any, flow: str, payload: Any, dedupe_key: str | None = None) -> Any:
    """An interactive start from async code (chat apps)."""
    require_ready(app, flow)
    return await app.submit(flow, _payload(app, flow, payload), dedupe_key=dedupe_key)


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
    return await app.submit(flow, _payload(app, flow, payload), dedupe_key=dedupe_key)


def submit_automatic_sync(
    app: Any, flow: str, payload: Any, dedupe_key: str | None, *, trigger: str
) -> Any:
    if not gate_automatic(app, flow, trigger):
        return None
    return app.submit_sync(flow, _payload(app, flow, payload), dedupe_key)
