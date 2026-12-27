"""Watched folders API (spec 025)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.folders import FolderState

FORM = """\
version: 1
name: offers   # keep me
start:
  fields:
    offer: { kind: long }
    tone: { kind: text }
nodes:
  a: { type: action, uses: shell.run, with: { cmd: "true" } }
edges: []
"""
HOOK = FORM.replace("name: offers", "name: hook").replace(
    "nodes:", "trigger: { type: webhook, source: github, event: pull_request }\nnodes:"
)
CRON = FORM.replace("name: offers", "name: cron").replace(
    "nodes:", "trigger: { type: schedule, schedule: '0 8 * * *' }\nnodes:"
)
NONE = "version: 1\nname: none\nnodes:\n  a: { type: action, uses: shell.run, with: { cmd: ls } }\n"


@pytest.fixture
def c(tmp_path: Path) -> tuple[TestClient, Path, App, Path]:
    root, inbox = tmp_path / "pipelines", tmp_path / "Inbox"
    root.mkdir()
    inbox.mkdir()
    (inbox / "old.txt").write_text("x")
    for name, text in (("offers", FORM), ("hook", HOOK), ("cron", CRON), ("none", NONE)):
        (root / f"{name}.yaml").write_text(text)
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.redactor.add("MY_TOKEN", "correct-horse-battery")
    return TestClient(create_server(app, [], pipelines_dir=root)), root, app, inbox


def test_set_pause_resume_and_turn_off(c: tuple[TestClient, Path, App, Path]) -> None:
    client, root, app, inbox = c
    assert client.get("/api/watches").json() == {"watches": []}
    one = client.get("/api/watches/offers").json()
    assert one["watch"] is None and one["fields"] == ["offer", "tone"] and one["problem"] is None
    body = {"folder": str(inbox), "into": "offer", "input": {"tone": "Kind", "offer": "no"}}
    r = client.put("/api/watches/offers", json=body)
    assert r.status_code == 200, r.text
    w = r.json()["watch"]
    assert w["input"] == {"tone": "Kind"} and w["enabled"] and w["stopped"] is None
    assert "# keep me" in (root / "offers.yaml").read_text()
    state = FolderState().read()["offers"]
    assert state["active"] and list(state["files"]) == ["old.txt"]
    assert [x["name"] for x in client.get("/api/watches").json()["watches"]] == ["offers"]
    assert client.post("/api/watches/offers/pause").json()["watch"]["enabled"] is False
    assert FolderState().read()["offers"]["active"] is False
    (inbox / "paused.txt").write_text("x")
    assert client.post("/api/watches/offers/resume").json()["watch"]["enabled"] is True
    assert "paused.txt" in FolderState().read()["offers"]["files"]
    assert client.delete("/api/watches/offers").json()["watch"] is None
    assert (root / "offers.yaml").read_text() == FORM
    rows = [a for a in app.audit_log() if a.action.startswith("folder.")]
    assert {a.action for a in rows} == {"folder.set", "folder.pause", "folder.resume", "folder.off"}
    assert "Kind" not in json.dumps([a.detail for a in rows])


def test_what_is_refused(c: tuple[TestClient, Path, App, Path]) -> None:
    client, root, _, inbox = c
    put = lambda name, **b: client.put(f"/api/watches/{name}", json={"folder": str(inbox), **b})  # noqa: E731
    r = put("hook")
    assert r.status_code == 409 and "when GitHub sends an event" in r.json()["detail"]
    r = put("cron")
    assert r.status_code == 409 and "on a schedule" in r.json()["detail"]
    assert put("cron", replace=True).status_code == 200
    r = client.put("/api/schedules/cron", json={"cron": "0 9 * * *"})
    assert r.status_code == 409 and "when a file arrives in" in r.json()["detail"]
    assert put("offers", into="nope").status_code == 422
    r = put("offers", input={"tone": "correct-horse-battery"})
    assert r.status_code == 422 and "password or a key" in r.json()["detail"]
    r = client.put("/api/watches/offers", json={"folder": "Inbox"})
    assert r.status_code == 422 and "full path" in r.json()["detail"]
    assert put("none").status_code == 422
    assert "nowhere to go" in client.get("/api/watches/none").json()["problem"]
    assert client.post("/api/watches/offers/pause").status_code == 409
    assert put("missing").status_code == 404
    assert (root / "offers.yaml").read_text() == FORM


def test_a_pipeline_cant_feed_itself(c: tuple[TestClient, Path, App, Path]) -> None:
    client, root, _, inbox = c
    into = f'with: {{ name: x.md, content: hi, folder: "{inbox.as_posix()}" }}'
    save = f"{{ type: action, uses: file.save, {into} }}"
    old = '{ type: action, uses: shell.run, with: { cmd: "true" } }'
    (root / "offers.yaml").write_text(FORM.replace(old, save))
    r = client.put("/api/watches/offers", json={"folder": f"{inbox}/"})
    assert r.status_code == 422 and "each result would start" in r.json()["detail"]
    text = FORM.replace(old, save).replace(
        "nodes:", f'trigger: {{ type: folder, folder: "{inbox.as_posix()}" }}\nnodes:'
    )
    (root / "offers.yaml").write_text(text)
    issues = client.get("/api/pipelines/offers").json()["model"]["issues"]
    assert any("saves into the folder" in i["message"] for i in issues)


def test_an_imported_pipeline_starts_paused(c: tuple[TestClient, Path, App, Path]) -> None:
    client, root, _, inbox = c
    (root / "mine").mkdir()
    (root / "mine" / "pipeline.yaml").write_text(FORM.replace("name: offers", "name: mine"))
    assert client.put("/api/watches/mine/pipeline", json={"folder": str(inbox)}).status_code == 200
    z = client.get("/api/export/mine/pipeline")
    assert z.status_code == 200, z.text
    r = client.post("/api/import?folder=theirs", content=z.content)
    assert r.status_code == 200, r.text
    assert "enabled: false" in (root / "theirs" / "pipeline.yaml").read_text()
    assert "enabled" not in (root / "mine" / "pipeline.yaml").read_text()


def test_a_link_or_other_capitals_are_the_same_folder(
    c: tuple[TestClient, Path, App, Path], tmp_path: Path
) -> None:
    client, root, _, inbox = c
    link = tmp_path / "shortcut"
    link.symlink_to(inbox, target_is_directory=True)
    old = '{ type: action, uses: shell.run, with: { cmd: "true" } }'
    for into in (str(link), str(inbox).swapcase(), str(inbox / ".." / inbox.name)):
        if into == str(inbox).swapcase() and not Path(into).exists():
            continue  # another folder on this disk, or none
        given = f'{{ name: x.md, content: hi, folder: "{into}" }}'
        save = f"{{ type: action, uses: file.save, with: {given} }}"
        (root / "offers.yaml").write_text(FORM.replace(old, save))
        r = client.put("/api/watches/offers", json={"folder": str(inbox)})
        assert r.status_code == 422, into
