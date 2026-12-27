"""Teach a step from a person's correction (spec 036): suggested once, added only when asked."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from agentline import assistant, teach
from tests.pipeline.test_gate_edits import FIXED, World

INLINE = """\
version: 1
name: letters
nodes:
  # the writer
  write:
    type: agent
    prompt: |
      Write a letter.
      Be kind.
    out: letter
  approve: { type: gate, in: [letter], prompt: "ok?" }
edges:
  - write -> approve
"""


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    folder = tmp_path / "p" / "letters"
    folder.mkdir()
    (folder / "pipeline.yaml").write_text(INLINE, encoding="utf-8")
    yield world
    world.app.ledger.close()


def source(tmp_path: Path) -> str:
    return (tmp_path / "p" / "letters" / "pipeline.yaml").read_text(encoding="utf-8")


def ask(monkeypatch: pytest.MonkeyPatch, reply: Any) -> list[str]:
    seen: list[str] = []

    async def fake(_f: Any, _h: str, _m: Any, prompt: str, *_a: Any) -> tuple[Any, float]:
        seen.append(prompt)
        return reply, 0.02

    monkeypatch.setattr(assistant, "_ask", fake)
    return seen


def edited_run(w: World) -> str:
    run = w.run()
    assert w.approve(run, FIXED).status_code == 200
    w.drain()
    return run


def add(w: World, rule: str, **more: str) -> Any:
    return w.client.post(
        "/api/teach", json={"pipeline": "letters", "node": "write", "rule": rule, **more}
    )


def test_the_ai_sees_both_versions_and_nothing_is_written(
    w: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = ask(monkeypatch, '```json\n{"rule": "Write names\\n with their accents."}\n```')
    run = edited_run(w)
    spent = w.detail(run)["run"]["cost_usd"]
    r = w.client.post(f"/api/runs/{run}/teach", json={"node": "write"})
    assert r.json() == {"rule": "Write names with their accents.", "cost_usd": 0.02}
    assert "Hi Helen" in seen[0] and "Hi Zoë" in seen[0] and "Be kind." in seen[0]
    assert w.detail(run)["run"]["cost_usd"] == pytest.approx(spent + 0.02)
    assert source(tmp_path) == INLINE


@pytest.mark.parametrize(
    "reply", [{"rule": None}, {}, "no idea", {"rule": "Use {{x}}"}, {"rule": 3}]
)
def test_no_usable_rule_is_a_one_off(w: World, monkeypatch: pytest.MonkeyPatch, reply: Any) -> None:
    ask(monkeypatch, reply)
    r = w.client.post(f"/api/runs/{edited_run(w)}/teach", json={"node": "write"})
    assert r.status_code == 200 and r.json()["rule"] is None


def test_a_step_nobody_edited_costs_nothing(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = ask(monkeypatch, {"rule": "x"})
    r = w.client.post(f"/api/runs/{w.run()}/teach", json={"node": "write"})
    assert r.status_code == 409 and "Nobody edited" in r.json()["detail"] and not seen
    assert w.client.post("/api/runs/nope/teach", json={"node": "write"}).status_code == 404


def test_rules_go_into_the_pipeline_file(w: World, tmp_path: Path) -> None:
    assert add(w, "Write dates in full.").json()["added"] is True
    assert add(w, " - Never use\nexclamation marks. ").json()["added"] is True
    assert add(w, "Write dates in full.").json()["added"] is False
    text = source(tmp_path)
    assert text.count("Write dates in full.") == 1 and "# the writer" in text
    prompt = w.client.get("/api/pipelines/letters/pipeline").json()["model"]["nodes"][0]["fields"][
        "prompt"
    ]
    assert prompt == (
        f"Write a letter.\nBe kind.\n\n{teach.HEAD}\n"
        "- Write dates in full.\n- Never use exclamation marks.\n"
    )


def test_rules_go_into_the_text_file_the_step_names(w: World, tmp_path: Path) -> None:
    folder = tmp_path / "p" / "letters"
    (folder / "prompts").mkdir()
    (folder / "prompts" / "write.md").write_text("Write.", encoding="utf-8")
    yaml = INLINE.replace("|\n      Write a letter.\n      Be kind.", "prompts/write.md")
    (folder / "pipeline.yaml").write_text(yaml, encoding="utf-8")
    assert add(w, "Be brief.").json()["added"] is True
    assert (folder / "prompts" / "write.md").read_text(encoding="utf-8") == (
        f"Write.\n\n{teach.HEAD}\n- Be brief.\n"
    )
    assert source(tmp_path) == yaml


def test_what_cannot_be_added_says_why(w: World, tmp_path: Path) -> None:
    for more, why in (
        ({"rule": " "}, "Write the rule"),
        ({"rule": "x" * 501}, "500"),
        ({"rule": "Use {{payload.name}}"}, "{{"),
        ({"rule": "ok", "node": "approve"}, "no such AI step"),
        ({"rule": "ok", "pipeline": "gone"}, "isn't there"),
    ):
        r = add(w, **more)  # type: ignore[arg-type]
        assert r.status_code == 422 and why in r.json()["detail"], r.text
    assert source(tmp_path) == INLINE


def test_a_rule_goes_after_the_last_one_and_the_rest_stays() -> None:
    text = f"Go.\n\n{teach.HEAD}\n- One\n\nThe end.\n"
    assert teach.with_rule(text, "Two") == f"Go.\n\n{teach.HEAD}\n- One\n- Two\n\nThe end.\n"
    assert teach.with_rule(text, "One") == text


def test_the_chat_checks_the_rule(tmp_path: Path) -> None:
    live = assistant.Live(flows=["letters"])
    ok = {"type": "teach_step", "pipeline": "letters", "node": "write", "rule": "Be brief."}
    for change, bad in (
        ({}, False),
        ({"pipeline": "x"}, True),
        ({"node": ""}, True),
        ({"rule": 5}, True),
    ):
        got = assistant._check_one({**ok, **change}, tmp_path, None, live)
        assert bool(got) is bad, got
