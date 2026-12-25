"""Phase 72: after a Reject, "Try again with this feedback" starts a NEW run with the same input
plus `feedback`, which the AI step's prompt reads when present. The engine retry (ask the same
step again, unchanged) stays as it was."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.errors import ValidationError
from agentline.pipeline import build_pipeline, parse_spec
from agentline.pipeline.start import payload_fields
from agentline.templates import PIPELINE_FILE, get_template
from agentline.tryagain import payload_with_feedback, try_again

FEEDBACK = "{{#payload.feedback?}} FEEDBACK={{payload.feedback}}{{/payload.feedback?}}"
SUMMARY = """\
version: 1
name: summ
start: { input: text }
nodes:
  write:
    type: agent
    runner: shell
    prompt: "TEXT={{payload.text}}FEEDBACK_BLOCK"
    with: { cmd: cat }
    out: summary
  approve: { type: gate, in: [summary], prompt: "ok?" }
edges:
  - write -> approve
""".replace("FEEDBACK_BLOCK", FEEDBACK)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    ledger = SqliteLedger(tmp_path / "l.db")
    app = App(ledger, backoff_base=0)
    app.register_pipeline(build_pipeline(parse_spec(SUMMARY), default_registry()))
    yield app
    ledger.close()


def drain(app: App) -> None:
    asyncio.run(app.worker(concurrency=2).run_until_idle())


def rejected(app: App, comment: str) -> str:
    sub = app.submit_sync("summ", {"text": "hello"})
    drain(app)
    asyncio.run(app.reject(sub.run_id, actor="ann", comment=comment))
    assert app.get_run(sub.run_id).status == "rejected"
    return sub.run_id


def prompt_seen(app: App, run_id: str) -> Any:
    return app.result(run_id, "write")


def test_try_again_starts_a_new_run_whose_ai_step_reads_the_reason(app: App) -> None:
    first = rejected(app, "Mention the dollar figures")
    out = try_again(app, first)
    assert out["previous_run"] == first and out["run_id"] != first
    new = app.get_run(out["run_id"])
    assert set(new.payload.pop("last_result")) == {"write"}  # spec 027
    assert new.payload == {"text": "hello", "feedback": "Mention the dollar figures"}
    drain(app)
    assert "FEEDBACK=Mention the dollar figures" in str(prompt_seen(app, new.id))
    assert "FEEDBACK" not in str(prompt_seen(app, first))  # a first run renders nothing
    assert app.get_run(first).status == "rejected"  # the old run is left as it was


def test_typed_feedback_wins_and_earlier_feedback_is_kept(app: App) -> None:
    first = rejected(app, "too long")
    second = try_again(app, first, "Shorter, please")["run_id"]
    drain(app)
    asyncio.run(app.reject(second, actor="ann", comment="still too long"))
    third = app.get_run(try_again(app, second)["run_id"])
    assert third.payload["feedback"] == "Shorter, please\n\nThen: still too long"


def test_only_rejected_runs_and_object_inputs() -> None:
    with pytest.raises(ValidationError):
        payload_with_feedback("plain", "x")
    assert payload_with_feedback({}, "")["feedback"] == ""


def test_not_rejected_is_refused(app: App) -> None:
    sub = app.submit_sync("summ", {"text": "x"})
    with pytest.raises(ValidationError, match="not rejected"):
        try_again(app, sub.run_id)


def test_api_and_start_form(app: App, tmp_path: Path) -> None:
    first = rejected(app, "")
    (tmp_path / "p").mkdir()
    with TestClient(create_server(app, [], pipelines_dir=tmp_path / "p", token="")) as c:
        r = c.post(f"/api/runs/{first}/try-again", json={})
        assert r.status_code == 200, r.text
        assert "without a reason" in app.get_run(r.json()["run_id"]).payload["feedback"]
        assert c.post("/api/runs/nope/try-again", json={}).status_code == 404
        assert c.post(f"/api/runs/{r.json()['run_id']}/try-again", json={}).status_code == 409


def test_gate_templates_read_feedback_and_never_ask_for_it() -> None:
    for name in ("summarize-and-approve", "helpdesk", "feature-factory"):
        t = get_template(name)
        prompts = "".join(
            f.read_text(encoding="utf-8") for rel, f in t.files() if rel.startswith("prompts/")
        )
        assert "{{#payload.feedback?}}" in prompts, name
        text = (t.root / PIPELINE_FILE).read_text(encoding="utf-8")
        assert "feedback" not in payload_fields(parse_spec(text, base_dir=Path(str(t.root)))), name


def test_compare_with_suggests_the_original_else_the_run_before(app: App, tmp_path: Path) -> None:
    first = rejected(app, "too long")
    other = app.submit_sync("summ", {"text": "something else"}).run_id
    second = try_again(app, first, "Shorter")["run_id"]
    drain(app)
    asyncio.run(app.reject(second, actor="ann", comment="still too long"))
    third = try_again(app, second)["run_id"]
    (tmp_path / "p").mkdir()
    with TestClient(create_server(app, [], pipelines_dir=tmp_path / "p", token="")) as c:

        def suggested(run_id: str) -> Any:
            return c.get(f"/api/runs/{run_id}/compare-with").json()["suggested"]

        assert suggested(first) is None
        assert (suggested(other)["id"], suggested(other)["why"]) == (first, "previous")
        assert (suggested(second)["id"], suggested(second)["why"]) == (first, "tried-again")
        assert (suggested(third)["id"], suggested(third)["why"]) == (second, "tried-again")
        assert "payload" not in suggested(third)
        own = app.submit_sync("summ", {"text": "new", "feedback": "typed by hand"}).run_id
        assert (suggested(own)["id"], suggested(own)["why"]) == (third, "previous")
        assert c.get("/api/runs/nope/compare-with").status_code == 404
