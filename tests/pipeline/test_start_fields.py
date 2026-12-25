"""`start.fields`: the Start a run form in the pipeline file (phase 83)."""

from __future__ import annotations

from typing import Any

import pytest

from agentline.builtins import default_registry
from agentline.config import Config
from agentline.pipeline import parse_spec
from agentline.pipeline.roundtrip import apply_model, to_model
from agentline.pipeline.spec import SpecError
from agentline.pipeline.start import complete_payload, form_words, start_info
from agentline.pipeline.validate import validate_spec

BASE = """\
version: 1
name: x
start:
{start}
nodes:
  a:
    type: agent
    prompt: "{prompt}"
    out: r
"""
FORM = """\
  fields:
    notes: { label: Your notes, help: Paste them., kind: long, required: true, example: "Hi" }
    tone: { label: Tone, choices: [Friendly, Formal], default: Formal }
    count: { kind: number }
    urgent: { kind: yes-no }
    names: { kind: list, example: [Ana] }"""


def spec_of(start: str, prompt: str = "do {{payload.notes}} {{payload.extra}}") -> Any:
    return parse_spec(BASE.replace("{start}", start).replace("{prompt}", prompt))


def issues(start: str) -> list[str]:
    try:
        spec = spec_of(start, "do it")
    except SpecError as e:
        return [str(i) for i in e.issues]
    return [str(i) for i in validate_spec(spec, default_registry(), Config())]


def test_the_form_reaches_start_info() -> None:
    info = start_info(spec_of(FORM))
    assert info["fields"] == ["notes", "tone", "count", "urgent", "names", "extra"]
    assert info["template"] == {
        "extra": "", "notes": "", "tone": "Formal", "count": None, "urgent": False, "names": [],
    }  # fmt: skip
    assert info["form"][0] == {
        "name": "notes", "kind": "long", "required": True, "label": "Your notes",
        "help": "Paste them.", "example": "Hi",
    }  # fmt: skip
    assert info["form"][1]["kind"] == "choice"  # `choices` alone means a choice
    assert info["form"][1]["choices"] == ["Friendly", "Formal"]


def test_no_fields_no_form() -> None:
    assert "form" not in start_info(spec_of('  template: { notes: "" }'))


def test_template_and_fields_together() -> None:
    info = start_info(spec_of("  template: { notes: Hello, more: 1 }\n" + FORM))
    assert info["template"]["notes"] == "Hello" and info["template"]["tone"] == "Formal"
    assert info["template"]["more"] == 1


def test_unanswered_fields_get_their_default() -> None:
    spec = spec_of(FORM)
    blank = {"tone": "Formal", "count": None, "urgent": False, "names": []}
    assert complete_payload(spec, {"notes": "n"}) == {"notes": "n", **blank}
    assert complete_payload(spec, {"text": "words"}) == {"notes": "words", **blank}
    kept = complete_payload(spec, {"notes": "n", "tone": "Friendly", "text": "t", "feedback": "f"})
    assert kept["tone"] == "Friendly" and kept["text"] == "t" and kept["feedback"] == "f"
    assert complete_payload(spec_of("  input: json"), {"a": 1}) == {"a": 1}
    text = spec_of("  input: text\n  fields: { text: { label: Words } }")
    assert complete_payload(text, {"text": "t"}) == {"text": "t"}


def test_words_for_the_chat() -> None:
    assert form_words(spec_of(FORM)) == (
        "notes (required), tone (one of: Friendly, Formal), count (number), urgent (yes-no),"
        " names (list)"
    )


@pytest.mark.parametrize(
    ("start", "said"),
    [
        ("  fields: {}", "start.fields: fields must be a mapping"),
        ("  fields: { a-b: {} }", "start.fields.a-b: can't be a field name"),
        ("  fields: { feedback: {} }", "start.fields.feedback: can't be a field name"),
        ("  fields: { a: text }", "start.fields.a: must be a mapping"),
        ("  fields: { a: { lable: x } }", "start.fields.a.lable: unknown field"),
        ("  fields: { a: { kind: file } }", "start.fields.a.kind: unknown kind 'file'"),
        ("  fields: { a: { kind: choice } }", "start.fields.a.choices: a choice needs two"),
        ("  fields: { a: { kind: text, choices: [x, y] } }", "only a field of kind choice"),
        ("  fields: { a: { choices: [x, y], default: z } }", "must be one of: x, y"),
        ("  fields: { a: { kind: number, example: x } }", "a.example: must be a number"),
        ("  fields: { a: { kind: yes-no, default: x } }", "a.default: must be true or false"),
        ("  fields: { a: { kind: list, example: x } }", "must be a list of texts"),
        ("  fields: { a: { required: maybe } }", "a.required: must be true or false"),
        ("  input: text\n  fields: { a: {} }", "text input has one field, named text"),
    ],
)
def test_mistakes_are_named_with_their_place(start: str, said: str) -> None:
    found = issues(start)
    assert any(said in i for i in found), found
    assert ":4:" in found[0] or ":3:" in found[0] or ":5:" in found[0]


def test_the_editor_keeps_the_form() -> None:
    text = BASE.replace("{start}", FORM).replace("{prompt}", "do {{payload.notes}}")
    model = to_model(text)
    assert list(model["start"]["fields"]) == ["notes", "tone", "count", "urgent", "names"]
    model["description"] = "changed"
    out = apply_model(text, model)
    assert FORM in (out.text if hasattr(out, "text") else out[0])
