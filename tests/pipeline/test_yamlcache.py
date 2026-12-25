"""Parsed YAML remembered by its text: the same document as a fresh parse, and never shared."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from agentline.pipeline import yamlcache

ROOT = Path(__file__).parents[2]
FILES = sorted(
    [*ROOT.glob("src/agentline/templates/**/pipeline.yaml"), *ROOT.glob("examples/**/*.yaml")]
)
ODD = """\
# top
name: "quoted"   # why
base: &b { a: 1, b: 'two' }
nodes:
  # before x
  x:
    <<: *b
    text: |
      two
      lines
  y: *b
list: [1, 2.50, 0x1F, 2026-12-23, yes, ~]
folded: >-
  one
  two
# the end
"""


def fresh(text: str) -> tuple[YAML, Any]:
    y = YAML(typ="rt")
    y.preserve_quotes = True
    y.width = 4096
    return y, y.load(text)


def dumped(y: YAML, doc: Any) -> str:
    out = io.StringIO()
    y.dump(doc, out)
    return out.getvalue()


def places(doc: Any) -> list[Any]:
    if isinstance(doc, dict):
        own = [(k, doc.lc.data.get(k) if doc.lc.data else None) for k in doc]
        return [own, *(places(v) for v in doc.values())]
    if isinstance(doc, list):
        return [doc.lc.data, *(places(v) for v in doc)]
    return [type(doc).__name__, doc]


@pytest.mark.parametrize("text", [*(f.read_text(encoding="utf-8") for f in FILES), ODD])
def test_the_same_as_a_fresh_parse(text: str) -> None:
    y, want = fresh(text)
    for _ in range(2):  # parsed, then remembered
        got = yamlcache.load(text, quotes=True)
        assert got == want
        assert places(got) == places(want)
        assert dumped(y, got) == dumped(y, want)


def test_each_caller_has_its_own() -> None:
    one = yamlcache.load(ODD)
    one["nodes"]["x"]["text"] = "changed"
    del one["name"]
    two = yamlcache.load(ODD)
    assert two["name"] == "quoted" and two["nodes"]["x"]["text"] == "two\nlines\n"


def test_quotes_are_kept_only_when_asked() -> None:
    assert type(yamlcache.load(ODD)["name"]) is str
    assert type(yamlcache.load(ODD, quotes=True)["name"]) is not str


def test_broken_yaml_fails_every_time() -> None:
    for _ in range(2):
        with pytest.raises(YAMLError) as e:
            yamlcache.load("a: [1\nb: 2")
        assert e.value.problem_mark is not None


def test_what_cant_be_kept_is_still_read(monkeypatch: pytest.MonkeyPatch) -> None:
    def no(*a: object) -> bytes:
        raise TypeError("no")

    monkeypatch.setattr(yamlcache.pickle, "dumps", no)
    assert yamlcache.load("only: here")["only"] == "here"
