"""Phase 72: "Ready" means ready. A pipeline that still holds a template's example values,
an empty required value, a folder that doesn't exist here, a program that isn't installed or an
environment that isn't configured needs setup, with a Fix that points at the step, and a start
is refused."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import preflight
from agentline.api.server import create_server
from agentline.app import App
from agentline.builtins import default_registry
from agentline.config import Config
from agentline.ledger import SqliteLedger
from agentline.pipeline.spec import parse_spec
from agentline.templates import PIPELINE_FILE, get_template


def issues_of(text: str, config: Config | None = None) -> list[preflight.SetupIssue]:
    return preflight.check(parse_spec(text), config, default_registry())


def shell(with_: str) -> str:
    return f"version: 1\nname: s\nnodes:\n  run:\n    type: action\n    uses: shell.run\n{with_}"


def test_change_me_values_need_setup() -> None:
    (issue,) = issues_of(shell("    with: { cmd: echo hi, env: { TOKEN: change-me } }\n"))
    assert issue.kind == "value" and issue.node == "run"
    assert "example value for env.TOKEN" in issue.message
    assert issue.action == {
        "kind": "editor",
        "node": "run",
        "label": "Change env.TOKEN",
        "field": "env.TOKEN",
    }


def test_a_folder_that_does_not_exist_here_needs_setup(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    (issue,) = issues_of(shell(f"    with: {{ cmd: echo hi, cwd: '{missing}' }}\n"))
    assert issue.kind == "value" and "doesn't exist on this computer" in issue.message
    assert issue.action and issue.action["field"] == "cwd"
    assert issues_of(shell(f"    with: {{ cmd: echo hi, cwd: '{tmp_path}' }}\n")) == []
    templated = shell("    with: { cmd: echo hi, cwd: '{{payload.dir}}' }\n")
    assert issues_of(templated) == []  # known only when the run starts


def test_an_empty_required_value_needs_setup() -> None:
    (issue,) = issues_of(shell('    with: { cmd: "" }\n'))
    assert issue.kind == "value" and "cmd" in issue.message and "empty" in issue.message


def test_a_program_that_is_not_installed_needs_setup() -> None:
    (issue,) = issues_of(shell("    with: { cmd: 'no-such-program-xyz --all' }\n"))
    assert issue.kind == "program" and "'no-such-program-xyz'" in issue.message
    assert issue.action == {
        "kind": "check",
        "label": "Install no-such-program-xyz, then check again",
    }
    assert issues_of(shell("    with: { cmd: 'echo ok && no-such-program-xyz' }\n")) == []
    assert issues_of(shell("    with: { cmd: 'FOO=1 python3 -c pass' }\n")) == []


def test_a_change_me_line_with_the_old_template_example_needs_setup(tmp_path: Path) -> None:
    text = (
        "version: 1\nname: n\nnodes:\n  report:\n    type: action\n    uses: jira.comment\n"
        "    with:\n      key: OPS-1      # change me: the issue\n      body: hi\n"
    )
    issues = [i for i in issues_of(text) if i.kind == "value"]
    assert [(i.node, i.action and i.action["field"]) for i in issues] == [("report", "key")]
    assert [i for i in issues_of(text.replace("OPS-1", "ENG-7")) if i.kind == "value"] == []


def test_an_environment_missing_from_the_settings_file_needs_setup() -> None:
    text = (
        "version: 1\nname: d\nnodes:\n  ok: { type: gate, prompt: go? }\n"
        "  deploy: { type: action, uses: env.deploy, with: { env: eod } }\n"
        "edges:\n  - ok -> deploy\n"
    )
    (issue,) = [i for i in issues_of(text, Config.from_dict({})) if i.kind == "value"]
    assert issue.node == "deploy" and "'eod'" in issue.message


def test_the_nightly_tests_template_needs_setup_until_its_values_are_filled_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        monkeypatch.setenv(k, "x")
    text = (get_template("nightly-tests").root / PIPELINE_FILE).read_text(encoding="utf-8")
    fields = sorted(
        (i.node, (i.action or {}).get("field")) for i in issues_of(text) if i.kind == "value"
    )
    assert fields == [("report_failure", "key"), ("tests", "cwd")]
    filled = text.replace("cwd: change-me", f"cwd: '{tmp_path}'").replace(
        "key: CHANGE-ME", "key: ENG-1"
    )
    assert [i for i in issues_of(filled) if i.kind == "value"] == []


def test_gallery_card_and_run_start_agree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        monkeypatch.setenv(k, "x")
    pdir = tmp_path / "pipelines"
    pdir.mkdir()
    app = App(SqliteLedger(tmp_path / "l.db"))
    with TestClient(create_server(app, [], pipelines_dir=pdir, token="")) as c:
        cards = {t["name"]: t for t in c.get("/api/templates").json()}
        nightly = cards["nightly-tests"]
        assert nightly["ready"] is False and "your own values" in nightly["missing"]
        made = c.post("/api/templates/nightly-tests/create", json={"name": "nightly"}).json()
        listed: Any = {p["name"]: p for p in c.get("/api/pipelines").json()["pipelines"]}
        assert listed[made["name"]]["setup"]["status"] == "needs_setup"
    app.ledger.close()
