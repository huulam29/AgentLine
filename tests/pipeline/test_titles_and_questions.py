"""`title:` on pipelines and steps, and saving the start form's questions (spec 023)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agentline.builtins import default_registry
from agentline.pipeline import parse_spec
from agentline.pipeline.compile import compile_pipeline
from agentline.pipeline.roundtrip import apply_model, load_document, to_model
from agentline.pipeline.spec import SpecError
from agentline.templates import list_templates

TEXT = """\
# what it is for
version: 1
name: notes  # used by runs
description: Tidies notes
start:
  # asked every time
  fields:
    notes:
      label: Your notes  # long ones are fine
      kind: long
      required: true
      example: |-
        First line

        Last line
    # only two tones on purpose
    tone: { kind: choice, choices: [Friendly, Formal] }

    # nobody fills this in
    day: { label: Day }
budget_usd: 0.3

nodes:
  tidy:
    type: agent
    # the instructions
    prompt: "{{payload.notes}} {{payload.tone}} {{payload.day}}"
    out: result
"""


def fields_of(text: str) -> dict[str, Any]:
    return to_model(text, validate=False)["start"]["fields"]


def save(text: str, **change: Any) -> str:
    model = json.loads(json.dumps(to_model(text, validate=False)))
    out, warnings = apply_model(text, {**model, **change})
    assert warnings == []
    parse_spec(out)
    return out


def test_titles_are_read_and_change_nothing_a_run_depends_on() -> None:
    titled = TEXT.replace("name: notes", 'title: "Tidy: notes 整理"\nname: notes').replace(
        "    type: agent\n", "    type: agent\n    title: Tidy up\n"
    )
    spec = parse_spec(titled)
    assert (spec.title, spec.nodes["tidy"].title) == ("Tidy: notes 整理", "Tidy up")
    was, now = (compile_pipeline(x, default_registry()) for x in (parse_spec(TEXT), spec))
    assert was.structure_hash() == now.structure_hash()


@pytest.mark.parametrize("bad", ["[a]", '""', '"a\\nb"', "x" * 121])
def test_a_title_is_one_line_of_text(bad: str) -> None:
    with pytest.raises(SpecError, match="one line of text"):
        parse_spec(TEXT.replace("name: notes", f"title: {bad}\nname: notes"))


def test_titles_are_written_where_a_reader_looks() -> None:
    model = to_model(TEXT, validate=False)
    model["title"] = "Tidy: my notes"
    model["nodes"][0]["fields"]["title"] = "Tidy up"
    out, warnings = apply_model(TEXT, model)
    assert warnings == []
    assert "name: notes  # used by runs\ntitle: 'Tidy: my notes'\ndescription:" in out
    assert "    type: agent\n    title: Tidy up\n    # the instructions\n" in out
    model["title"] = None
    del model["nodes"][0]["fields"]["title"]
    assert apply_model(out, model)[0] == TEXT


def test_questions_are_reordered_with_their_comments() -> None:
    f = fields_of(TEXT)
    out = save(TEXT, start={"fields": {k: f[k] for k in ("tone", "day", "notes")}})
    assert list(fields_of(out)) == ["tone", "day", "notes"]
    assert fields_of(out) == f
    assert "    # nobody fills this in\n    day:" in out
    assert out.count("#") == TEXT.count("#")
    assert "        Last line\nbudget_usd: 0.3\n\nnodes:" in out.replace("\n\nbudget", "\nbudget")
    back = save(out, start={"fields": f})
    assert list(fields_of(back)) == list(f) and fields_of(back) == f


def test_questions_are_added_edited_and_removed() -> None:
    text = TEXT.replace("    # nobody fills this in\n", "")
    f = fields_of(text)
    new = {
        "who": {"label": "Who reads it?", "kind": "text", "required": True},
        "notes": {**f["notes"], "label": "Notes", "help": "Paste them."},
        "tone": {**f["tone"], "choices": ["Friendly", "Formal", "Short"], "default": "Short"},
    }
    out = save(text, start={"fields": new})
    assert fields_of(out) == new and list(fields_of(out)) == list(new)
    assert "who: {label: Who reads it?, kind: text, required: true}" in out
    line = next(x for x in out.splitlines() if "# long ones are fine" in x)
    assert line.split() == ["label:", "Notes", "#", "long", "ones", "are", "fine"]


def test_a_first_form_gets_a_section_of_its_own() -> None:
    bare = "version: 1\nname: x\n\nnodes:\n  a: { type: agent, prompt: hi }\n"
    out = save(bare, start={"fields": {"text": {"label": "Text", "kind": "long"}}})
    assert "start:\n  fields:\n    text: {label: Text, kind: long}\n\nnodes:" in out


@pytest.mark.parametrize("t", list_templates(), ids=lambda t: t.name)
def test_every_template_survives_a_questions_edit(t: Any, tmp_path: Path) -> None:
    text = (t.root / "pipeline.yaml").read_text()
    model = to_model(text, validate=False)
    fields = (model.get("start") or {}).get("fields")
    if not fields:
        pytest.skip("no form")
    order = [*reversed(fields)]
    new = {**{k: fields[k] for k in order}, "extra": {"label": "One more", "kind": "long"}}
    out, warnings = apply_model(text, {**model, "start": {**model["start"], "fields": new}})
    assert warnings == [] and list(fields_of(out)) == [*order, "extra"]
    assert fields_of(out) == new
    was, now = load_document(text), load_document(out)
    assert now["nodes"] == was["nodes"]
    same, _ = apply_model(out, {**model, "start": model["start"]})
    assert list(fields_of(same)) == list(fields)
