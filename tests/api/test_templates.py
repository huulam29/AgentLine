"""Template gallery API: list the packaged templates and create a pipeline from one."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.templates import STARTER_TEMPLATE


def client(tmp: Path) -> tuple[TestClient, Path]:
    pipelines = tmp / "pipelines"
    pipelines.mkdir()
    app = App(SqliteLedger(tmp / "l.db"))
    return TestClient(create_server(app, [], pipelines_dir=pipelines)), pipelines


def test_list_puts_the_starter_first_and_says_what_each_needs(tmp_path: Path) -> None:
    c, _ = client(tmp_path)
    r = c.get("/api/templates")
    assert r.status_code == 200
    items = {t["name"]: t for t in r.json()}
    assert r.json()[0]["name"] == STARTER_TEMPLATE and r.json()[0]["starter"] is True
    assert items[STARTER_TEMPLATE]["needs"] == []
    assert items[STARTER_TEMPLATE]["description"]
    assert "Claude Code" in items["ticket-to-eod"]["needs"]
    assert "Jira" in items["ticket-to-eod"]["needs"]
    assert items["pr-review"]["needs"] == ["GitHub"]
    assert not items["pr-review"]["starter"]


def test_create_writes_the_pipeline_and_returns_its_editor_name(tmp_path: Path) -> None:
    c, pipelines = client(tmp_path)
    r = c.post(f"/api/templates/{STARTER_TEMPLATE}/create", json={"name": "my-notes"})
    assert r.status_code == 200, r.text
    assert r.json() == {"name": "my-notes/pipeline", "path": "my-notes/pipeline.yaml"}
    text = (pipelines / "my-notes" / "pipeline.yaml").read_text()
    assert "name: my-notes" in text
    assert (pipelines / "my-notes" / "prompts" / "summarize.md").is_file()
    listed = [p["name"] for p in c.get("/api/pipelines").json()["pipelines"]]
    assert listed == ["my-notes/pipeline"]
    again = c.post(f"/api/templates/{STARTER_TEMPLATE}/create", json={"name": "my-notes"})
    assert again.status_code == 409


def test_create_refuses_bad_names_and_unknown_templates(tmp_path: Path) -> None:
    c, pipelines = client(tmp_path)
    bad = c.post(f"/api/templates/{STARTER_TEMPLATE}/create", json={"name": "../up"})
    assert bad.status_code == 422
    assert c.post("/api/templates/nope/create", json={"name": "x"}).status_code == 404
    assert list(pipelines.iterdir()) == []
