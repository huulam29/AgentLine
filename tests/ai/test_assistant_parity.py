"""Chat parity: every GUI action has a Chat action, checked against config + LIVE STATE."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.editor import PipelineFiles
from agentline.api.server import create_server
from agentline.assistant import ACTION_TYPES, Live, check_actions, live_text, title
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.registry import RunRequest, RunResult
from agentline.runners.function import FunctionRunner

pytestmark = pytest.mark.cli_harnesses  # claude-code set up and the Chat's harness

CFG = Config.from_dict(
    {
        "providers": {"or": {"type": "openai-compatible", "base_url": "http://x/v1"}},
        "models": {"cheap": {"provider": "or", "model": "a/b"}},
        "agents": {"helper": {"kind": "llm", "model": "cheap"}},  # old names still read
        "mcp": {"gh": {"command": "npx"}},
    }
)
LIVE = Live(
    flows=["dev-cycle", "helpdesk"],
    starts={"dev-cycle": "json: key", "helpdesk": "chat"},
    runs=[{"id": "r1", "flow": "dev-cycle", "status": "waiting"}],
    gates=[{"run_id": "r1", "node_id": "approve", "prompt": "Ship?"}],
    issues=[{"number": 3, "status": "open", "title": "boom"}],
    incidents=["inc-1"],
    lists=[
        {
            "id": "l1",
            "flow": "dev-cycle",
            "title": "June",
            "state": "active",
            "note": None,
            "counts": {"total": 3, "done": 1, "needs_you": 2, "failed": 0},
        }
    ],
    deleted=[{"id": "20261201T080000-0badcafe", "pipeline": "letters", "title": "Briefe"}],
    budget=20.0,
    chat={"telegram": {"linked": False, "keys_set": True}, "notify": {"gates": True}},
    history={"dev": [{"commit": "abcdef1234567890", "message": "edit"}]},
    detected=[
        {
            "id": "claude-code:github",
            "name": "github",
            "source": "Claude Code",
            "transport": "stdio",
            "status": "new",
            "secrets": [{"key": "GH", "from": "env GH"}],
        },
        {
            "id": "codex:old",
            "name": "old",
            "source": "Codex",
            "transport": "stdio",
            "status": "configured",
            "secrets": [],
        },
    ],
    own_skills=["our-review"],
    triage=[
        {
            "id": "t0123456789ab",
            "run": "r1",
            "node": "build",
            "verdict": "infrastructure",
            "status": "done",
            "summary": "lost result",
            "github": False,
        },
    ],
    reviews=[
        {
            "id": "v0123456789ab",
            "run": "r1",
            "flow": "dev-cycle",
            "status": "done",
            "summary": "two review loops",
            "proposals": [{"index": 0, "type": "pipeline", "title": "update", "probe": None}],
        }
    ],
    conversations=[
        {"id": "c-active1", "title": "Build a pipeline", "updated_at": 0, "archived": False},
        {"id": "c-old0001", "title": "Old chat", "updated_at": 0, "archived": True},
    ],
    me={"kind": "local", "name": "huu", "admin": True},
    people=[{"name": "bob", "admin": False}],
)

# (action, expected issue substring or "" for valid)
CASES: list[tuple[dict[str, Any], str]] = [
    ({"type": "delete_setting", "section": "harnesses", "name": "helper"}, ""),
    ({"type": "delete_setting", "section": "agents", "name": "helper"}, ""),  # old section name
    ({"type": "delete_setting", "section": "models", "name": "cheap"}, "default of harnesses"),
    ({"type": "delete_setting", "section": "providers", "name": "or"}, "used by models"),
    (
        {"type": "delete_setting", "section": "providers", "name": "or", "with_models": True},
        "defaults of harnesses",
    ),
    ({"type": "delete_setting", "section": "providers", "name": "openai"}, ""),  # built in
    ({"type": "delete_setting", "section": "providers", "name": "ghost"}, "no model source"),
    ({"type": "claude_logout", "provider": "claude"}, ""),
    ({"type": "claude_logout", "provider": "or"}, "isn't a Claude subscription"),
    ({"type": "delete_setting", "section": "harnesses", "name": "claude-code"}, "built-ins"),
    ({"type": "delete_setting", "section": "mcp", "name": "gh"}, ""),
    (
        {
            "type": "setting",
            "section": "mcp",
            "name": "gh",
            "body": {"command": "npx", "enabled": False},
        },
        "",
    ),
    ({"type": "source_models", "provider": "or", "models": ["a/b", "c/d"]}, ""),
    ({"type": "source_models", "provider": "ghost", "models": []}, "unknown model source"),
    ({"type": "model_visibility", "model": "cheap", "hidden": True}, ""),
    ({"type": "model_visibility", "model": "ghost", "hidden": True}, "unknown model"),
    ({"type": "model_visibility", "model": "cheap", "hidden": "yes"}, "true or false"),
    ({"type": "delete_key", "name": "OPENROUTER_API_KEY"}, ""),
    ({"type": "delete_key", "name": "bad name"}, "bad key name"),
    ({"type": "chat_uses", "harness": "helper"}, ""),
    ({"type": "chat_uses", "agent": "helper"}, ""),  # the old field name
    ({"type": "chat_uses", "harness": "llm"}, ""),  # the old name of `builtin`
    ({"type": "chat_instructions", "text": "- Be brief."}, ""),
    (
        {"type": "teach_step", "pipeline": "dev-cycle", "node": "plan", "rule": "Be brief."},
        "",
    ),
    ({"type": "teach_step", "pipeline": "gone", "node": "plan", "rule": "x"}, "no loaded"),
    ({"type": "teach_step", "pipeline": "dev-cycle", "node": "plan"}, "Write the rule"),
    ({"type": "about_you", "text": "I run a bakery."}, ""),
    ({"type": "about_you", "text": ""}, ""),
    ({"type": "about_you"}, "missing"),
    ({"type": "about_you", "text": "x" * 5000}, "longer than"),
    ({"type": "chat_uses", "harness": "claude-code", "model": "cheap"}, "Anthropic"),
    ({"type": "chat_uses", "harness": "ghost"}, "unknown harness"),
    ({"type": "delete_skill", "name": "our-review"}, ""),
    ({"type": "delete_skill", "name": "code-review"}, "installed skills"),
    ({"type": "install_skills", "source": "docker/skills"}, ""),
    ({"type": "install_skills", "source": "npx skills add docker/skills", "names": ["a-b"]}, ""),
    ({"type": "install_skills", "source": "docker"}, "owner/repo"),
    ({"type": "install_skills", "source": "docker/skills", "names": []}, "names must"),
    ({"type": "mcp_import", "items": [{"id": "claude-code:github", "name": "gh2"}]}, ""),
    ({"type": "mcp_import", "items": [{"id": "codex:old"}]}, "not a detected new"),
    ({"type": "mcp_import", "items": []}, "items must"),
    ({"type": "chat_app", "platform": "telegram", "op": "pair"}, ""),
    ({"type": "chat_app", "platform": "icq", "op": "pair"}, "unknown chat app"),
    ({"type": "chat_app", "platform": "slack", "op": "nuke"}, "op must"),
    ({"type": "chat_notify", "gates": False, "done": True}, ""),
    ({"type": "chat_notify", "gates": "yes"}, "true or false"),
    ({"type": "engine", "op": "restart"}, ""),
    ({"type": "engine", "op": "format-disk"}, "op must"),
    ({"type": "engine", "op": "choose_folder", "path": "/srv/pipelines"}, ""),
    ({"type": "engine", "op": "choose_folder", "path": "  "}, "path must"),
    ({"type": "engine", "op": "reveal", "target": "pipelines"}, ""),
    ({"type": "engine", "op": "reveal", "target": "/etc"}, "target must"),
    ({"type": "engine", "op": "export_reports"}, ""),
    ({"type": "export", "pipeline": "dev"}, ""),
    ({"type": "export", "pipeline": "../etc/passwd"}, "bad pipeline name"),
    ({"type": "export", "pipeline": "ghost"}, "no pipeline file"),
    ({"type": "import", "folder": "imported", "overwrite": False}, ""),
    ({"type": "import", "folder": "../x"}, "bad folder"),
    (
        {"type": "dry_run", "pipeline": "dev.yaml", "payload": {"k": 1}, "routes": {"r": ["a"]}},
        "",
    ),
    ({"type": "dry_run", "pipeline": "dev", "routes": ["a"]}, "routes must"),
    ({"type": "try_step", "pipeline": "dev", "node": "plan", "inputs": {"payload.text": "x"}}, ""),
    ({"type": "try_step", "pipeline": "dev"}, "node must be"),
    ({"type": "try_step", "pipeline": "dev", "node": "plan", "inputs": ["x"]}, "inputs must map"),
    ({"type": "restore", "pipeline": "dev", "commit": "abcdef12"}, ""),
    ({"type": "restore", "pipeline": "dev", "commit": "1234567"}, "isn't in the history"),
    ({"type": "restore", "pipeline": "dev", "commit": "HEAD~1"}, "bad commit"),
    ({"type": "delete_pipeline", "pipeline": "dev"}, ""),
    ({"type": "chat_vision", "choice": "@auto"}, ""),
    ({"type": "chat_vision", "choice": "auto"}, ""),  # the built-in model named "auto"
    ({"type": "chat_vision", "choice": "nope"}, "choice must be"),
    ({"type": "delete_pipeline", "pipeline": "nope"}, "nope"),
    ({"type": "duplicate_pipeline", "pipeline": "dev"}, ""),
    ({"type": "duplicate_pipeline", "pipeline": "dev", "title": "Dev 2"}, ""),
    ({"type": "duplicate_pipeline", "pipeline": "nope"}, "nope"),
    ({"type": "rename_pipeline", "pipeline": "dev", "title": "週報"}, ""),
    ({"type": "rename_pipeline", "pipeline": "dev"}, "title must be"),
    ({"type": "rename_pipeline", "pipeline": "dev", "title": "x" * 121}, "title must be"),
    ({"type": "schedule", "pipeline": "dev", "op": "set", "cron": "0 8 * * 1-5"}, ""),
    ({"type": "deleted_pipeline", "op": "restore", "id": "20261223T000000-00000000"}, "no deleted"),
    ({"type": "deleted_pipeline", "op": "restore", "id": "20261201T080000-0badcafe"}, ""),
    ({"type": "deleted_pipeline", "op": "drop", "id": "x"}, "op must be"),
    ({"type": "schedule", "pipeline": "dev", "op": "pause"}, ""),
    ({"type": "watch_folder", "pipeline": "dev", "op": "pause"}, ""),
    ({"type": "watch_folder", "pipeline": "dev", "op": "stop"}, "op must be"),
    ({"type": "watch_folder", "pipeline": "dev", "op": "set", "folder": "Offers"}, "full path"),
    ({"type": "watch_folder", "pipeline": "dev", "op": "set", "folder": "~"}, "inside this one"),
    ({"type": "schedule", "pipeline": "nope", "op": "pause"}, "nope"),
    ({"type": "schedule", "pipeline": "dev", "op": "stop"}, "op must be"),
    ({"type": "schedule", "pipeline": "dev", "op": "set"}, "cron"),
    ({"type": "schedule", "pipeline": "dev", "op": "set", "cron": "at 8"}, "cron"),
    (
        {
            "type": "schedule",
            "pipeline": "dev",
            "op": "set",
            "cron": "@daily",
            "timezone": "Mars/X",
        },
        "unknown timezone",
    ),
    (
        {"type": "schedule", "pipeline": "dev", "op": "set", "cron": "@daily", "catchup": "some"},
        "catchup must be",
    ),
    (
        {
            "type": "schedule",
            "pipeline": "dev",
            "op": "set",
            "cron": "@daily",
            "input": {"password": "hunter2"},
        },
        "looks like a password",
    ),
    ({"type": "use_template", "template": "meeting-notes", "example": True}, ""),
    ({"type": "use_template", "template": "nope"}, "no template 'nope'"),
    ({"type": "use_template", "template": "meeting-notes", "name": "a b"}, "name must be"),
    ({"type": "start_run", "pipeline": "dev-cycle", "payload": {"key": "T-1"}}, ""),
    ({"type": "start_run", "pipeline": "dev"}, "no loaded pipeline"),
    ({"type": "start_run", "pipeline": "helpdesk", "text": "fix login"}, ""),
    ({"type": "start_run", "pipeline": "helpdesk", "payload": {}}, "starts from chat: give 'text'"),
    ({"type": "start_run", "pipeline": "helpdesk", "files": True}, ""),
    ({"type": "start_run", "pipeline": "dev-cycle", "files": "a.pdf"}, "files is true"),
    ({"type": "run_message", "run": "r1", "text": "retry qa"}, ""),
    ({"type": "run_message", "run": "r1", "text": " "}, "what's the message?"),
    ({"type": "retry", "run": "r1", "node": "plan"}, ""),
    ({"type": "ask_changes", "run": "r1", "feedback": "shorter"}, ""),
    (
        {
            "type": "gate",
            "run": "r1",
            "node": "approve",
            "decision": "approve",
            "edits": {"write": "x"},
        },
        "",
    ),
    (
        {
            "type": "gate",
            "run": "r1",
            "node": "approve",
            "decision": "reject",
            "edits": {"write": "x"},
        },
        "edits go with",
    ),
    ({"type": "ask_changes", "run": "r1", "feedback": " "}, "what should change"),
    ({"type": "ask_changes", "run": "bad id!", "feedback": "x"}, "bad run id"),
    ({"type": "try_again", "run": "r1", "feedback": "shorter"}, ""),
    ({"type": "try_again", "run": "bad id!"}, "bad run id"),
    ({"type": "try_again", "run": "r1", "feedback": 3}, "feedback must be text"),
    ({"type": "run_edit", "runs": ["r9"], "title": "Travel budget", "pinned": True}, ""),
    ({"type": "run_edit", "runs": ["r9", "r8"], "archived": True}, ""),
    ({"type": "run_delete", "runs": ["r9", "r8"]}, ""),
    ({"type": "run_delete", "runs": ["r1"]}, "only ended runs"),
    ({"type": "run_delete", "runs": []}, "list of run ids"),
    ({"type": "run_edit", "runs": ["r1"], "archived": True}, "only ended runs"),
    ({"type": "run_edit", "runs": ["r9", "r8"], "title": "x"}, "for one run"),
    ({"type": "run_edit", "runs": ["r9"]}, "give a title"),
    ({"type": "run_edit", "runs": ["r9"], "pinned": "yes"}, "true or false"),
    ({"type": "run_edit", "runs": "r9"}, "list of run ids"),
    ({"type": "compare_runs", "runs": ["r1", "r2"]}, ""),
    ({"type": "compare_runs", "runs": ["r1"]}, "two runs"),
    ({"type": "compare_runs", "runs": ["r1", "r 2"]}, "bad run id"),
    ({"type": "find_runs", "search": "travel"}, ""),
    ({"type": "find_runs", "show": "archived"}, ""),
    ({"type": "find_runs", "search": "x", "show": "old"}, "show must be"),
    ({"type": "find_runs"}, "what should the list show?"),
    ({"type": "gate", "run": "r1", "node": "approve", "decision": "approve"}, ""),
    ({"type": "gate", "run": "r1", "node": "approve", "decision": "maybe"}, "approve or reject"),
    ({"type": "gate", "run": "r2", "node": "approve", "decision": "reject"}, "no gate"),
    ({"type": "issue", "number": 3, "status": "in_progress", "note": "on it"}, ""),
    ({"type": "issue", "number": 3, "note": "just a note"}, ""),
    ({"type": "issue", "number": 3, "status": "done"}, "status must"),
    ({"type": "issue", "number": 9, "status": "fixed"}, "no issue #9"),
    ({"type": "issue", "number": 3, "status": "fixed", "same": True}, ""),
    ({"type": "issue", "number": 3, "note": "x", "same": True}, "same goes with a status"),
    ({"type": "issue", "number": 3}, "status, add a note"),
    ({"type": "incident", "op": "delete", "id": "inc-1"}, ""),
    ({"type": "incident", "op": "delete", "id": "inc-9"}, "no crash report"),
    ({"type": "incident", "op": "clear"}, ""),
    ({"type": "incident", "op": "seen", "id": "inc-1"}, ""),
    ({"type": "incident", "op": "seen", "id": "inc-9"}, "no crash report"),
    ({"type": "incident", "op": "burn", "id": "inc-1"}, "op must"),
    ({"type": "budget", "monthly_usd": 50}, ""),
    ({"type": "budget", "monthly_usd": None}, ""),
    ({"type": "budget", "monthly_usd": -5}, "number of dollars"),
    ({"type": "triage", "run": "r1", "node": "build"}, ""),
    ({"type": "triage", "run": "r 1"}, "bad run id"),
    ({"type": "lesson", "text": "Give planners a schema."}, ""),
    ({"type": "lesson", "text": "x" * 400}, "one line"),
    ({"type": "report_issue", "triage": "t0123456789ab"}, ""),
    ({"type": "report_issue", "triage": "t0123456789ff"}, "no triage"),
    ({"type": "github", "repo": "git@github.com:o/r.git"}, ""),
    ({"type": "github", "op": "save", "auto": True}, ""),
    ({"type": "github", "op": "save"}, "give the repo"),
    ({"type": "github", "repo": "nope"}, "owner/name"),
    ({"type": "github", "op": "login"}, ""),
    ({"type": "github", "op": "test"}, ""),
    ({"type": "github", "op": "push"}, "op must be"),
    ({"type": "conversation", "op": "archive", "id": "c-active1"}, ""),
    ({"type": "conversation", "op": "unarchive", "id": "c-old0001"}, ""),
    ({"type": "conversation", "op": "archive", "id": "c-old0001"}, "already archived"),
    ({"type": "conversation", "op": "archive", "id": "c-ghost01"}, "no conversation"),
    ({"type": "conversation", "op": "delete", "id": "c-active1"}, "op must be"),
    ({"type": "person", "op": "add", "name": "carol", "admin": True}, ""),
    ({"type": "person", "op": "add", "name": "BOB"}, "already a person"),
    ({"type": "person", "op": "add", "name": "shared-token"}, "reserved"),
    ({"type": "person", "op": "add", "name": "a b"}, "no spaces"),
    ({"type": "person", "op": "token", "name": "bob"}, ""),
    ({"type": "person", "op": "revoke", "name": "ghost"}, "no person"),
    ({"type": "person", "op": "admin", "name": "bob", "admin": True}, ""),
    ({"type": "person", "op": "admin", "name": "bob"}, "true or false"),
    ({"type": "person", "op": "rename", "name": "bob"}, "op must be"),
    ({"type": "run_list", "pipeline": "dev-cycle", "rows": [{"key": "A"}, {"key": "B"}]}, ""),
    ({"type": "run_list", "pipeline": "dev-cycle"}, ""),
    ({"type": "run_list", "pipeline": "ghost"}, "no loaded pipeline"),
    ({"type": "run_list", "pipeline": "dev-cycle", "files": True}, ""),
    ({"type": "run_list", "pipeline": "dev-cycle", "files": True, "rows": [{"key": "A"}]}, "both"),
    ({"type": "run_list", "pipeline": "helpdesk"}, "conversation"),
    ({"type": "run_list", "pipeline": "dev-cycle", "rows": ["A"]}, "every row"),
    ({"type": "run_list", "pipeline": "dev-cycle", "rows": [{"key": "A"}] * 201}, "at most 200"),
    ({"type": "list", "list": "l1", "op": "pause"}, ""),
    ({"type": "list", "list": "l1", "op": "use"}, ""),
    ({"type": "list", "list": "l1", "op": "again"}, ""),
    ({"type": "list", "list": "l2", "op": "pause"}, "no list"),
    ({"type": "list", "list": "l1", "op": "delete"}, "op must be"),
    ({"type": "review", "run": "r1"}, ""),
    ({"type": "review", "run": "r 1"}, "bad run id"),
    ({"type": "probe", "review": "v0123456789ab", "index": 0}, ""),
    ({"type": "probe", "review": "v0123456789ab", "index": 3}, "isn't a pipeline edit"),
    ({"type": "probe", "review": "v0123456789ff", "index": 0}, "no review"),
    (
        {
            "type": "pipeline_lesson",
            "pipeline": "dev",
            "node": "plan",
            "cue": "when x",
            "lesson": "do y",
            "confidence": "low",
        },
        "",
    ),
    ({"type": "pipeline_lesson", "pipeline": "dev", "node": "plan", "cue": ""}, "needs a cue"),
    (
        {"type": "pipeline_lesson", "pipeline": "ghost", "node": "p", "cue": "c", "lesson": "l"},
        "no pipeline file",
    ),
    ({"type": "feedback", "run": "r1", "rating": "down", "comment": "skipped tests"}, ""),
    ({"type": "feedback", "run": "r1", "rating": "up", "node": "plan"}, ""),
    ({"type": "feedback", "run": "r1", "rating": "meh"}, "rating must be"),
    ({"type": "feedback", "run": "r 1", "rating": "up"}, "bad run id"),
    ({"type": "feedback", "run": "r1", "rating": "up", "comment": "x" * 2001}, "at most"),
    ({"type": "run_report", "run": "r1"}, ""),
    ({"type": "run_report", "run": "r1", "format": "pdf"}, "format must be"),
    ({"type": "telemetry", "enabled": True, "endpoint": "http://localhost:4318"}, ""),
    ({"type": "telemetry", "op": "test"}, ""),
    ({"type": "telemetry", "enabled": True}, "address before"),
    ({"type": "telemetry", "endpoint": "ftp://x"}, "http://"),
    ({"type": "telemetry", "headers_secret": "bad name"}, "not a secret name"),
    ({"type": "telemetry"}, "give enabled"),
    ({"type": "background", "daily_budget_usd": 2.5, "reviews": True}, ""),
    ({"type": "background", "daily_budget_usd": -1}, "daily_budget_usd must be"),
    ({"type": "background", "triage": "yes"}, "triage must be"),
    ({"type": "background"}, "give daily_budget_usd"),
    ({"type": "background_job", "op": "cancel", "id": "j0123456789ab"}, ""),
    ({"type": "background_job", "op": "cancel", "id": "x"}, "bad job id"),
    ({"type": "background_job", "op": "retry", "id": "j0123456789ab"}, "op must be cancel"),
    ({"type": "auto_backup", "on": True, "folder": "/Volumes/Disk/Backups"}, ""),
    ({"type": "auto_backup", "on": False}, ""),
    ({"type": "auto_backup"}, "on must be"),
    ({"type": "auto_backup", "on": True, "folder": ""}, "folder must be"),
    ({"type": "backup"}, ""),
    ({"type": "restore_backup"}, ""),
    ({"type": "setup_fix", "pipeline": "dev-cycle", "name": "JIRA_BASE_URL"}, "doesn't need"),
    ({"type": "setup_fix", "pipeline": "dev-cycle", "name": "bad name"}, "bad name"),
]


@pytest.mark.parametrize("action,expect", CASES, ids=[f"{a['type']}-{i}" for i, (a, _) in
                                                     enumerate(CASES)])  # fmt: skip
def test_each_action_is_checked(tmp_path: Path, action: dict[str, Any], expect: str) -> None:
    (tmp_path / "dev.yaml").write_text("version: 1\nname: dev-cycle\nnodes: {}\n")
    [out] = check_actions([dict(action)], tmp_path, None, CFG, LIVE)
    if expect:
        assert out["issues"] and expect in out["issues"][0], out["issues"]
    else:
        assert out["issues"] == [], out["issues"]


def test_every_type_has_a_case_and_a_title() -> None:
    covered = {a["type"] for a, _ in CASES} | {"key", "fetch_skills", "skill", "pipeline"}
    assert covered == set(ACTION_TYPES)
    for t in ACTION_TYPES:
        assert title({"type": t}) != t or t == "import", t


def test_key_actions_never_carry_a_value(tmp_path: Path) -> None:
    for t in ("key", "delete_key"):
        [out] = check_actions([{"type": t, "name": "K", "value": "sk-x"}], tmp_path, None, CFG)
        assert "value" not in out


def test_setup_fix_fills_only_what_the_pipeline_needs(tmp_path: Path) -> None:
    from agentline import preflight

    live = Live(
        flows=["jira-sync"],
        setup={"jira-sync": ["Step 'read' talks to Jira ... Fix: Connect Jira"]},
        setup_fields={
            "jira-sync": [preflight.field("JIRA_BASE_URL"), preflight.field("JIRA_API_TOKEN")]
        },
    )
    assert "jira-sync fill (setup_fix): JIRA_BASE_URL (Jira site address)" in live_text(live)
    site = {"type": "setup_fix", "pipeline": "jira-sync", "name": "JIRA_BASE_URL",
            "value": "https://example.atlassian.net"}  # fmt: skip
    token = {"type": "setup_fix", "pipeline": "jira-sync", "name": "JIRA_API_TOKEN",
             "value": "made-up"}  # fmt: skip
    other = {"type": "setup_fix", "pipeline": "jira-sync", "name": "GITHUB_TOKEN"}
    a, b, c = check_actions([site, token, other], tmp_path, None, CFG, live)
    assert a["issues"] == [] and a["value"] == "https://example.atlassian.net"
    assert a["label"] == "Jira site address" and a["secret"] is False
    assert b["issues"] == [] and b["secret"] is True and "value" not in b  # typed on the card
    assert c["issues"] and "doesn't ask for GITHUB_TOKEN" in c["issues"][0]


def test_unknown_live_state_isnt_checked(tmp_path: Path) -> None:
    """Without an engine behind the call (Live() all unknown), only the shape is checked."""
    [out] = check_actions(
        [{"type": "gate", "run": "r9", "node": "g", "decision": "approve"}], tmp_path, None, CFG
    )
    assert out["issues"] == []


def test_live_text_names_everything_the_agent_proposes_against() -> None:
    text = live_text(LIVE)
    for part in (
        "LOADED pipelines (start_run, with their start input): dev-cycle (json: key), helpdesk"
        " (chat)",
        "r1: dev-cycle waiting",
        "run r1 node approve: Ship?",
        "#3 [open] boom",
        "Crash reports: inc-1",
        "Monthly budget: $20",
        "telegram: not linked",
        "HISTORY of dev",
        "abcdef1234",
        "claude-code:github: github (Claude Code, stdio, keys GH come with it)",
        "Your own and installed skills: our-review",
        "t0123456789ab: run r1 node build: infrastructure lost result",
    ):
        assert part in text, part
    assert "codex:old" not in text  # already configured


def test_chat_api_sends_live_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))  # Path.home() on Windows
    pipelines = tmp_path / "pipelines"
    pipelines.mkdir()
    (pipelines / "dev.yaml").write_text("version: 1\nname: dev-cycle\nnodes: {}\n")
    seen: list[RunRequest] = []
    replies: list[Any] = [
        {
            "message": "ok",
            "actions": [{"type": "gate", "run": "r9", "node": "g", "decision": "approve"}],
        },
        {"message": "there's no such gate", "actions": []},
    ]

    async def fake(req: RunRequest) -> RunResult:
        seen.append(req)
        return RunResult(output=replies.pop(0), cost_usd=0.0)

    cfg = Config()
    reg = default_registry(cfg)
    reg.add_runner(FunctionRunner("claude-code", fake))
    app = App(SqliteLedger(tmp_path / "l.db"))
    c = TestClient(create_server(app, [], pipelines_dir=pipelines, registry=reg, config=cfg))
    assert c.put("/api/budget", json={"monthly_usd": 12}).status_code == 200
    r = c.post(
        "/api/assistant/chat",
        json={"messages": [{"role": "user", "content": "approve it"}], "pipeline": "dev"},
    )
    assert r.status_code == 200, r.text
    prompt = seen[0].prompt
    assert "## LIVE STATE" in prompt and "Monthly budget: $12" in prompt
    assert "Gates waiting for a decision:\n  none" in prompt
    # a gate that isn't waiting gets one repair round; the agent's answer without it stands
    assert len(seen) == 2 and "no gate 'g' waiting in run r9" in seen[1].prompt
    assert r.json()["actions"][0]["issues"]


def test_people_actions_need_an_admin(tmp_path: Path) -> None:
    """A non-admin chatting can't propose people changes, and doesn't see PEOPLE."""
    from dataclasses import replace

    live = replace(LIVE, me={"kind": "person", "name": "kim", "admin": False}, people=None)
    [out] = check_actions([{"type": "person", "op": "add", "name": "x"}], tmp_path, None, CFG, live)
    assert "only an admin" in out["issues"][0]
    text = live_text(live)
    assert "You are talking with kim (not an admin" in text and "PEOPLE" not in text
    assert "PEOPLE (Settings > People" in live_text(LIVE) and "bob" in live_text(LIVE)


def test_schedule_actions_follow_live_state(tmp_path: Path) -> None:
    """A schedule replaces a webhook only with a yes; pause needs a schedule."""
    from agentline.assistant import _schedules_live

    head = "version: 1\nname: {n}\ntrigger: {t}\nnodes: {{}}\n"
    hook = "{ type: webhook, source: github, event: push }"
    cron = '{ type: schedule, schedule: "0 8 * * 1-5", enabled: false }'
    (tmp_path / "hook.yaml").write_text(head.format(n="hook", t=hook))
    (tmp_path / "daily.yaml").write_text(head.format(n="daily", t=cron))
    live = Live(schedules=_schedules_live(PipelineFiles(tmp_path)))
    assert "  daily: Every weekday at 8:00 AM, UTC (paused)" in live_text(live)
    put = {"type": "schedule", "op": "set", "pipeline": "hook", "cron": "@daily"}

    def issues(a: dict[str, Any]) -> list[str]:
        [out] = check_actions([a], tmp_path, None, CFG, live)
        return out["issues"]

    assert "ask the user" in issues(put)[0]
    assert issues({**put, "replace": True}) == []
    assert issues({"type": "schedule", "op": "pause", "pipeline": "hook"}) == [
        "hook has no schedule"
    ]
    assert issues({"type": "schedule", "op": "resume", "pipeline": "daily"}) == []
    [bad] = check_actions(
        [{**put, "pipeline": "daily", "input": {"api_key": "s3cretvalue"}}],
        tmp_path, None, CFG, live,
    )  # fmt: skip
    assert "s3cretvalue" not in str(bad)
