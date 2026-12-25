"""Phase 64: whether a pipeline is valid doesn't depend on this computer's settings. A pipeline
that only needs setup loads, lists as needs_setup with plain fixes, dry-runs, and refuses to
start (no run); triggers create no run and record one Problem per pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import preflight
from agentline.api.server import create_server
from agentline.app import App
from agentline.assistant import Live, _check_one
from agentline.builtins import default_registry
from agentline.cli import main
from agentline.issues import IssueStore
from agentline.ledger import SqliteLedger
from agentline.live import LivePipelines, current
from agentline.pipeline import SpecError, load_pipeline
from agentline.schedules import ScheduleLoop, scheduled

CODER = """\
version: 1
name: coder
trigger: {{ type: {trigger} }}
nodes:
  implement: {{ type: agent, harness: claude-code, prompt: "do it" }}
"""
JIRA_TRIGGER = "webhook, source: jira, event: issue_assigned"
TICKET = """\
version: 1
name: ticket
nodes:
  read: { type: action, uses: jira.get_ticket, with: { key: X-1 } }
"""
BROKEN = """\
version: 1
name: broken
nodes:
  a: { type: gate, prompt: "go?" }
edges:
  - a -> ghost
"""
SECRET = "s3cret"


def runs(app: App) -> list[Any]:
    with app.ledger.read() as tx:
        return tx.list_runs(None, 100)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    pdir = tmp_path / "pipelines"
    for name, text in {
        "coder": CODER.format(trigger=JIRA_TRIGGER),
        "ticket": TICKET,
        "broken": BROKEN,
    }.items():
        (pdir / name).mkdir(parents=True)
        (pdir / name / "pipeline.yaml").write_text(text, encoding="utf-8")
    app = App(SqliteLedger(tmp_path / "l.db"))
    live = LivePipelines(app, pdir, None)
    server = create_server(app, live, pipelines_dir=pdir, token="", jira_secret=SECRET)
    with TestClient(server) as c:
        yield app, live, c, pdir
    app.ledger.close()


def test_a_coding_pipeline_loads_lists_dry_runs_and_refuses_to_start(world: Any) -> None:
    app, live, c, _ = world
    assert sorted(p.name for p in current(live)) == ["coder", "ticket"]  # broken isn't loaded
    assert "broken/pipeline.yaml" in live.last["problems"]
    listed = {p["name"]: p for p in c.get("/api/pipelines").json()["pipelines"]}
    coder = listed["coder/pipeline"]
    assert coder["issues"] == 0 and coder["setup"]["status"] == "needs_setup"
    (issue,) = coder["setup"]["issues"]
    assert issue == {
        "node": "implement",
        "kind": "harness",
        "message": "Step 'implement' uses Claude Code, which isn't added.",
        "fix": "Settings → AI tools → Add Claude Code (it runs the 'claude' program, which"
        " must be installed on this computer).",
        "action": issue["action"],
    }
    assert issue["action"]["kind"] in ("ai_tool", "install")
    assert issue["action"]["harness"] == "claude-code"
    assert listed["broken/pipeline"]["issues"] > 0  # still shown, with its error
    detail = c.get("/api/pipelines/coder/pipeline").json()
    assert detail["setup"] == coder["setup"] == detail["model"]["setup"]
    pre = c.get("/api/pipelines/coder/pipeline/preflight").json()
    assert pre["status"] == "needs_setup" and pre["valid"] and pre["issues"] == [issue]
    assert c.get("/api/pipelines/broken/pipeline/preflight").json()["valid"] is False
    info = c.get("/api/runs/start-info", params={"pipeline": "coder"}).json()
    assert info["setup"] == {"status": "needs_setup", "issues": [issue]}
    dry = c.post("/api/dryrun", json={"name": "coder/pipeline", "payload": {}})
    assert dry.status_code == 200, dry.text
    r = c.post("/api/runs", json={"pipeline": "coder", "payload": {}})
    assert r.status_code == 409
    body = r.json()["detail"]
    assert body["setup"]["issues"] == [issue]
    assert body["message"].startswith("coder needs setup before it can run")
    assert any("Add Claude Code" in x for x in body["issues"])
    assert runs(app) == []


def test_jira_pipeline_without_settings_names_them(world: Any) -> None:
    app, _, c, _ = world
    r = c.post("/api/runs", json={"pipeline": "ticket", "payload": {}})
    assert r.status_code == 409
    (issue,) = r.json()["detail"]["setup"]["issues"]
    assert issue["node"] == "read" and issue["kind"] == "integration"
    # plain labels as the main text; the variable names only in the Fix form's fields
    assert "JIRA_BASE_URL" not in issue["message"] and "JIRA_BASE_URL" not in issue["fix"]
    assert "isn't connected" in issue["message"] and "Jira site address" in issue["fix"]
    action = issue["action"]
    assert action["kind"] == "secret" and action["test"] == "jira"
    assert [f["name"] for f in action["fields"]] == [
        "JIRA_BASE_URL",
        "JIRA_EMAIL",
        "JIRA_API_TOKEN",
    ]
    url, _email, token = action["fields"]
    assert url["label"] == "Jira site address" and not url["secret"]
    assert url["placeholder"] == "https://yourteam.atlassian.net"
    assert token["secret"] and token["link"].startswith("https://")
    assert runs(app) == []


def test_set_up_pipelines_start(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, c, _ = world
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        monkeypatch.setenv(k, "x")
    assert preflight.for_flow(app, "ticket") == []
    r = c.post("/api/runs", json={"pipeline": "ticket", "payload": {}})
    assert r.status_code == 200, r.text
    assert len(runs(app)) == 1


def jira_event(changelog: str) -> dict[str, Any]:
    return {
        "webhookEvent": "jira:issue_updated",
        "issue": {"key": "P-1", "fields": {"assignee": {"accountId": "a"}}},
        "changelog": {"id": changelog, "items": [{"field": "assignee", "to": "a"}]},
    }


def test_a_webhook_creates_no_run_and_one_problem(world: Any) -> None:
    app, _, c, _ = world
    for n in ("1", "2", "3"):
        r = c.post("/webhooks/jira", json=jira_event(n), headers={"X-Agentline-Secret": SECRET})
        assert r.status_code == 200 and r.json() == {
            "status": "needs_setup",
            "pipelines": ["coder"],
        }
    assert runs(app) == []
    (problem,) = IssueStore().list()
    assert problem["source"] == {"kind": "setup", "ref": "coder"}
    assert problem["occurrences"] == 3 and problem["status"] == "open"
    assert "Add Claude Code" in problem["detail"]
    shown = c.get("/api/issues").json()["issues"]
    assert [i["number"] for i in shown] == [problem["number"]]
    assert c.get(f"/api/issues/{problem['number']}/fix").json()["pipeline"] == "coder/pipeline"


def test_a_schedule_creates_no_run_and_one_problem(tmp_path: Path) -> None:
    p = tmp_path / "nightly.yaml"
    p.write_text(
        CODER.format(trigger='schedule, schedule: "* * * * *"').replace("coder", "nightly")
    )
    pipe = load_pipeline(p, default_registry())
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.register_pipeline(pipe)
    now = [datetime(2026, 1, 1, 2, 0, 30, tzinfo=UTC)]
    loop = ScheduleLoop(app, scheduled([pipe]), lambda: now[0])
    for minute in range(3):
        now[0] = datetime(2026, 1, 1, 2, minute, 30, tzinfo=UTC)
        loop.tick()
    assert runs(app) == [] and loop.submitted == []
    (problem,) = IssueStore().list()
    assert problem["source"] == {"kind": "setup", "ref": "nightly"}
    app.ledger.close()


def test_a_structurally_invalid_pipeline_is_still_rejected(tmp_path: Path) -> None:
    p = tmp_path / "broken.yaml"
    p.write_text(BROKEN)
    with pytest.raises(SpecError, match="ghost"):
        load_pipeline(p, default_registry())


def test_cli_run_refuses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = tmp_path / "coder.yaml"
    p.write_text(CODER.format(trigger="manual"))
    db = tmp_path / "l.db"
    code = main(["--db", str(db), "run", str(p)])
    err = capsys.readouterr().err
    assert code == 1 and "coder needs setup" in err and "Add Claude Code" in err
    with SqliteLedger(db).read() as tx:
        assert tx.list_runs(None, 10) == []


def test_the_chat_sees_setup_and_its_start_run_is_refused(world: Any) -> None:
    app, _, _, pdir = world
    from agentline.api.editor import PipelineFiles
    from agentline.assistant import gather_live, live_text

    got = gather_live(PipelineFiles(pdir), app)
    assert "coder" in got.setup and "ticket" in got.setup
    assert "NEEDS SETUP" in live_text(got)
    assert [f["name"] for f in got.setup_fields["ticket"]] == list(preflight.JIRA_ENV)
    fix = {"type": "setup_fix", "pipeline": "ticket", "name": "JIRA_API_TOKEN", "value": "x"}
    assert _check_one(fix, pdir, None, got) == [] and "value" not in fix
    errs = _check_one({"type": "start_run", "pipeline": "coder", "payload": {}}, pdir, None, got)
    assert errs and "coder needs setup" in errs[0] and "Add Claude Code" in errs[0]
    ready = Live(flows=["coder"])
    assert _check_one({"type": "start_run", "pipeline": "coder"}, pdir, None, ready) == []


def test_kafka_consumes_nothing_until_set_up(tmp_path: Path) -> None:
    import json

    from agentline.sources import FakeBroker, KafkaSource

    p = tmp_path / "coder.yaml"
    p.write_text(CODER.format(trigger="manual"))
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.register_pipeline(load_pipeline(p, default_registry()))
    broker = FakeBroker(tmp_path / "broker.db")
    broker.create_topic("t", 1)
    for i in range(3):
        broker.produce("t", json.dumps({"n": i}), partition=0)
    clock = [0.0]
    src = KafkaSource(
        app, broker.consumer("g"), pipeline="coder", topics=["t"], poll_timeout=0,
        commit_interval=0, refresh_interval=0, clock=lambda: clock[0],
    )  # fmt: skip
    for _ in range(5):
        assert src.poll_once() is None
        clock[0] += 10
    assert runs(app) == [] and src.counters["messages"] == 0
    (problem,) = IssueStore().list()
    assert problem["source"] == {"kind": "setup", "ref": "coder"} and problem["occurrences"] == 1
    broker.close()
    app.ledger.close()


def test_claude_bin_env_names_the_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`$AGENTLINE_CLAUDE_BIN` (what the claude-code runner runs) counts as Claude Code being
    installed, so the real-run kit's stand-in passes the setup check."""
    stand_in = tmp_path / "fake-claude"
    stand_in.write_text("#!/bin/sh\n", encoding="utf-8")
    stand_in.chmod(0o755)
    import shutil

    real_which = shutil.which
    monkeypatch.setattr(
        shutil, "which", lambda cmd, *a, **k: None if cmd == "claude" else real_which(cmd, *a, **k)
    )
    from agentline import agents as ai

    profile = ai.harnesses(None).get("claude-code")
    assert ai.program_of(profile, ai.KINDS["claude-code"]) == "claude"
    monkeypatch.setenv("AGENTLINE_CLAUDE_BIN", str(stand_in))
    assert ai.program_of(profile, ai.KINDS["claude-code"]) == str(stand_in)
    assert ai.program_of(profile, ai.KINDS["codex"]) == "codex"


def test_a_code_checkout_needs_a_configured_repository(tmp_path: Path) -> None:
    from agentline.config import Config
    from agentline.pipeline.spec import load_spec

    team = load_spec(Path(__file__).parents[1] / "src/agentline/templates/team/pipeline.yaml")
    bare = tmp_path / "bare.toml"
    bare.write_text('[harnesses.claude-code]\nkind = "claude-code"\n', encoding="utf-8")
    issues = [i for i in preflight.check(team, Config.load(bare)) if i.kind == "repository"]
    assert [(i.node, i.message) for i in issues] == [
        ("plan", "Step plan works on a copy of a code repository, and none is set up.")
    ]
    with_repo = tmp_path / "repo.toml"
    with_repo.write_text(
        bare.read_text(encoding="utf-8") + '[repos.app]\nremote = "/tmp/app.git"\n',
        encoding="utf-8",
    )
    assert not [i for i in preflight.check(team, Config.load(with_repo)) if i.kind == "repository"]


def test_a_newcomer_is_asked_for_any_provider_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agentline import preflight, readiness
    from agentline.pipeline import parse_spec
    from agentline.secrets import set_secret

    monkeypatch.setattr(readiness, "server_up", lambda url: False)
    monkeypatch.setattr(
        readiness, "claude_login", lambda cfg=None: {"cli": None, "logged_in": False}
    )
    for key in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    text = """\
version: 1
name: two
nodes:
  a: {{ type: agent, prompt: "Write"{own} }}
  b: {{ type: agent, prompt: "Check" }}
edges: [{{ from: a, to: b }}]
"""
    [one] = preflight.check(parse_spec(text.format(own="")))
    assert one.action == {"kind": "connect", "label": "Connect an AI provider"}
    assert "none is connected yet" in one.message and "openrouter" not in one.message.lower()

    both = preflight.check(parse_spec(text.format(own=", model: gpt")))
    assert {i.node for i in both} == {None, "a"}  # a step's own model is still named

    set_secret("ANTHROPIC_API_KEY", "x")  # connected, but nothing says to use it
    [choose] = preflight.check(parse_spec(text.format(own="")))
    assert choose.action == {"kind": "connect", "label": "Choose the AI"}
