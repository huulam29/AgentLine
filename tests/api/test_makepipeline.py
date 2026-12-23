"""Start from scratch and Duplicate (spec 023): what is written, and what is refused."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.pipeline import load_spec
from agentline.pipeline.start import complete_payload
from agentline.pipeline.template import render
from agentline.templates import copy_template

FIELDS: dict[str, dict[str, Any]] = {
    "notes": {"label": "Your notes", "kind": "long", "required": True, "example": "a\n\nb"},
    "who": {"label": "Who reads it?"},
    "tone": {"label": "Tone", "kind": "choice", "choices": ["Friendly", "Formal"]},
    "pages": {"label": "Pages", "kind": "number", "default": 2},
    "urgent": {"label": "Is it urgent?", "kind": "yes-no"},
    "names": {"label": "Names", "kind": "list", "help": "Who was there."},
}


@pytest.fixture
def setup(tmp_path: Path) -> tuple[TestClient, Path, App]:
    root = tmp_path / "pipelines"
    root.mkdir()
    app = App(SqliteLedger(tmp_path / "l.db"))
    return TestClient(create_server(app, [], pipelines_dir=root)), root, app


def ask(**more: Any) -> dict[str, Any]:
    return {"title": "Tidy my notes", "task": "Tidy these notes. Keep it short.", **more}


def test_it_writes_a_pipeline_like_a_template(setup: tuple[TestClient, Path, App]) -> None:
    c, root, app = setup
    r = c.post("/api/pipelines", json=ask(fields=FIELDS, then={"uses": "file.save"}))
    assert r.status_code == 200, r.text
    assert r.json() == {
        "name": "tidy-my-notes/pipeline", "pipeline": "tidy-my-notes", "title": "Tidy my notes",
    }  # fmt: skip
    text = (root / "tidy-my-notes" / "pipeline.yaml").read_text()
    assert "title:" not in text.split("start:")[0]  # the name already reads that way
    assert "description: Tidy these notes\n" in text
    assert "\nedges:\n  - write -> approve -> save\n" in text
    got = c.get("/api/pipelines/tidy-my-notes/pipeline").json()["model"]
    assert got["issues"] == [] and got["start"]["fields"] == FIELDS
    assert [a.action for a in app.audit_log()] == ["pipeline.create"]
    spec = load_spec(root / "tidy-my-notes" / "pipeline.yaml")
    payload = complete_payload(spec, {"notes": "milk, eggs"})
    prompt = spec.nodes["write"].prompt or ""
    first = render(prompt, {"payload": payload})
    assert first.startswith("Tidy these notes. Keep it short.\n")
    assert "<notes>\nmilk, eggs\n</notes>" in first and "- Who reads it?" in first
    assert "What to change" not in first
    again = render(prompt, {"payload": {**payload, "feedback": "shorter"}})
    assert "## What to change this time" in again and "shorter" in again


THEN = [None, {"uses": "file.save"}, {"uses": "email.send", "to": 'me@example.com, "x" <b@c.de>'}]


@pytest.mark.parametrize(("approve", "then"), [*itertools.product([True, False], THEN)])
def test_every_combination_validates(
    setup: tuple[TestClient, Path, App], approve: bool, then: Any
) -> None:
    c, _, _ = setup
    for fields in ({}, FIELDS, *({k: f} for k, f in FIELDS.items())):
        title = f"P {len(fields)} {next(iter(fields), 'none')}"
        r = c.post(
            "/api/pipelines", json=ask(title=title, fields=fields, approve=approve, then=then)
        )
        assert r.status_code == 200, r.text
        m = c.get(f"/api/pipelines/{r.json()['name']}").json()["model"]
        assert m["issues"] == []
        assert ("approve" in [n["id"] for n in m["nodes"]]) is approve


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"title": "  "}, "Give the pipeline a name"),
        ({"title": "x" * 121}, "too long"),
        ({"task": " "}, "Say what the AI should do"),
        ({"task": "use {{payload.x}}"}, "curly braces"),
        ({"task": "log in with sk-ant-api03-" + "a" * 40}, "password or a key"),
        ({"then": {"uses": "email.send"}}, "email address"),
        ({"then": {"uses": "shell.run"}}, "can't be added"),
        ({"fields": {"tone": {"label": "Tone", "kind": "choice", "choices": ["a"]}}}, '"Tone"'),
        ({"fields": {"feedback": {"label": "Feedback"}}}, "Feedback"),
    ],
)
def test_it_refuses_in_plain_words_and_writes_nothing(
    setup: tuple[TestClient, Path, App], change: dict[str, Any], says: str
) -> None:
    c, root, _ = setup
    r = c.post("/api/pipelines", json=ask(**change))
    assert r.status_code == 422 and says in r.json()["detail"]
    assert list(root.iterdir()) == []


def test_names_in_any_language_and_names_in_use(setup: tuple[TestClient, Path, App]) -> None:
    c, root, _ = setup
    made = c.post("/api/pipelines", json=ask(title="Tóm tắt họp!")).json()
    assert made["pipeline"] == "tom-tat-hop"
    made = c.post("/api/pipelines", json=ask(title="週報")).json()
    assert made["pipeline"] == "my-pipeline"
    listed = {p["pipeline"]: p["title"] for p in c.get("/api/pipelines").json()["pipelines"]}
    assert listed == {"tom-tat-hop": "Tóm tắt họp!", "my-pipeline": "週報"}
    assert c.post("/api/pipelines", json=ask(title="月報")).json()["pipeline"] == "my-pipeline-2"
    r = c.post("/api/pipelines", json=ask(title="週報"))
    assert r.status_code == 422 and "already have" in r.json()["detail"]
    (root / "tidy-my-notes").mkdir()  # a folder that isn't a pipeline is left alone
    assert c.post("/api/pipelines", json=ask()).json()["pipeline"] == "tidy-my-notes-2"


def test_a_copy_has_its_own_files_and_starts_by_hand(
    setup: tuple[TestClient, Path, App],
) -> None:
    c, root, app = setup
    copy_template("meeting-notes", root, name="notes")
    old = root / "notes" / "pipeline.yaml"
    old.write_text(
        old.read_text().replace(
            "trigger: { type: manual }",
            'trigger: { type: schedule, schedule: "0 9 * * *", timezone: UTC }',
        )
    )
    (root / "notes" / "lessons.md").write_text("# lessons\n")
    (root / "notes" / ".secret").write_text("x")
    source = old.read_text()
    r = c.post("/api/pipelines/notes/pipeline/duplicate", json={})
    assert r.status_code == 200, r.text
    assert r.json() == {
        "name": "notes-copy/pipeline", "pipeline": "notes-copy", "title": "Notes (copy)",
        "automatic": True,
    }  # fmt: skip
    assert old.read_text() == source
    files = sorted(p.relative_to(root / "notes-copy").as_posix()
                   for p in (root / "notes-copy").rglob("*") if p.is_file())  # fmt: skip
    prompts = [f"prompts/{p.name}" for p in (root / "notes" / "prompts").iterdir()]
    assert files == sorted(["pipeline.yaml", *prompts])
    m = c.get("/api/pipelines/notes-copy/pipeline").json()["model"]
    assert m["issues"] == [] and m["trigger"] == {"type": "manual"}
    assert (m["name"], m["title"]) == ("notes-copy", "Notes (copy)")
    assert [a.action for a in app.audit_log()] == ["pipeline.duplicate"]
    second = c.post("/api/pipelines/notes/pipeline/duplicate", json={}).json()
    assert (second["pipeline"], second["title"]) == ("notes-copy-2", "Notes (copy 2)")
    named = c.post("/api/pipelines/notes/pipeline/duplicate", json={"title": "Board notes"})
    assert named.json()["pipeline"] == "board-notes"
    assert c.post("/api/pipelines/nope/duplicate", json={}).status_code == 404


def test_a_loose_file_takes_only_what_it_uses(setup: tuple[TestClient, Path, App]) -> None:
    c, root, _ = setup
    (root / "prompts").mkdir()
    (root / "prompts" / "a.md").write_text("Do it")
    (root / "prompts" / "other.md").write_text("Not mine")
    (root / "loose.yaml").write_text(
        "version: 1\nname: loose\nnodes:\n  a: { type: agent, prompt: prompts/a.md }\n"
    )
    assert c.post("/api/pipelines/loose/duplicate", json={}).status_code == 200
    got = sorted(p.name for p in (root / "loose-copy").rglob("*") if p.is_file())
    assert got == ["a.md", "pipeline.yaml"]


def test_a_broken_pipeline_is_not_copied(setup: tuple[TestClient, Path, App]) -> None:
    c, root, _ = setup
    (root / "bad.yaml").write_text("name: [\n")
    r = c.post("/api/pipelines/bad/duplicate", json={})
    assert r.status_code == 422 and "can't be read" in r.json()["detail"]
