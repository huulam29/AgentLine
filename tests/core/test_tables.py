"""Rows for a list: reading, matching and converting (agentline.tables)."""

from __future__ import annotations

import csv
import io

import pytest

from agentline import tables
from agentline.textfiles import FileProblem

QS = [
    {"name": "message", "label": "Their message", "kind": "long", "required": True},
    {"name": "tone", "label": "Tone", "kind": "choice", "choices": ["Friendly", "Formal"]},
    {"name": "stars", "kind": "number", "required": False},
]


@pytest.mark.parametrize(
    "text, how, rows, header",
    [
        ("Name\tStars\nAnn\t5\nBo\t3", "table", 3, True),
        ("Hi, thanks for this!\nBad, slow.\nOK, fine.", "lines", 3, False),
        ("Hi there.\nIt broke.\n\nThanks!\nAnn", "blocks", 2, False),
        ("name,stars\nAnn,5\nBo,3", "table", 3, True),
        ("one", "lines", 1, False),
        ('Message\tStars\n"It broke.\nTwice."\t1\nOK\t2', "table", 3, True),
    ],
)
def test_pasted_text(text: str, how: str, rows: int, header: bool) -> None:
    t = tables.rows_of_text(text)
    assert (t.how, len(t.rows), t.header) == (how, rows, header)


def test_the_guess_can_be_overruled() -> None:
    assert len(tables.rows_of_text("a\nb\n\nc", "lines").rows) == 3
    assert len(tables.rows_of_text("a\nb\n\nc", "blocks").rows) == 2


def test_csv_file() -> None:
    data = '\ufeffKunde;Text\r\nAnn;"Hallo; Welt\r\nzwei"\r\n;\r\nBo;Ja\r\n'.encode()
    t = tables.read_rows("x.CSV", data)
    assert t.rows == [["Kunde", "Text"], ["Ann", "Hallo; Welt\nzwei"], ["Bo", "Ja"]]
    assert t.header


@pytest.mark.parametrize(
    "name, data",
    [
        ("a.csv", b""),
        ("a.csv", b'a,b\n"never closed,1\n2,3'),
        ("a.csv", b"a," + b"x" * 200_000),
        ("a.csv", b"a\x00\x01\x02b"),
        ("a.csv", b"x" * (10 * 1024 * 1024 + 1)),
        ("a.xlsx", b"PK\x03\x04 not really"),
        ("a.pdf", b"%PDF-1.4"),
        ("a.csv", b",,,\n,,,"),
    ],
    # without names the 10 MB of data is the test's name, which hangs pytest on Windows
    ids=["empty", "open-quote", "long-cell", "binary", "too-big", "not-xlsx", "pdf", "no-values"],
)
def test_files_that_cant_be_read_say_so(name: str, data: bytes) -> None:
    with pytest.raises(FileProblem) as e:
        tables.read_rows(name, data)
    assert str(e.value).endswith(".")


def test_a_long_file_is_cut_with_a_note() -> None:
    t = tables.read_rows("a.csv", b"n,m\n" + b"1,2\n" * 5000)
    assert len(t.rows) == tables.READ_ROWS and "first 1,000 rows" in t.notes[0]


def test_columns_are_named_and_different() -> None:
    rows = [["Name", "Name", ""], ["a", "b", "c"]]
    assert tables.columns_of(rows, True) == ["Name", "Name (2)", "Column 3"]
    assert tables.columns_of(rows, False) == ["Column 1", "Column 2", "Column 3"]


def test_match() -> None:
    assert tables.match(QS, ["Stars", "TONE", "their message"]) == {
        "message": 2,
        "tone": 1,
        "stars": 0,
    }
    assert tables.match(QS, ["Customer message"]) == {"message": 0}
    assert tables.match(QS, ["Column 1"]) == {"message": 0}
    assert tables.match(QS, ["Column 1", "Column 2"]) == {}
    assert tables.match(QS, ["File", "Text"])["message"] == 1  # a list made from files


@pytest.mark.parametrize(
    "kind, cell, value",
    [
        ("number", "$1,234.50", 1234.5),
        ("number", "12 %", 12),
        ("number", "-3", -3),
        ("yes-no", "YES", True),
        ("yes-no", "0", False),
        ("list", "a, b", ["a", "b"]),
        ("list", "a, b\nc", ["a, b", "c"]),
        ("choice", " formal", "Formal"),
        ("long", " x\ny ", "x\ny"),
        ("number", " ", None),
    ],
)
def test_convert(kind: str, cell: str, value: object) -> None:
    q = {"name": "q", "kind": kind, "choices": ["Friendly", "Formal"]}
    assert tables.convert(q, cell) == (value, None)


@pytest.mark.parametrize(
    "kind, cell",
    [("number", "1.234,5"), ("number", "12 apples"), ("yes-no", "maybe"), ("choice", "Rude")],
)
def test_convert_says_why_not(kind: str, cell: str) -> None:
    v, why = tables.convert({"name": "q", "kind": kind, "choices": ["Formal"]}, cell)
    assert v is None and why and cell in why


def test_csv_text_is_safe_in_a_spreadsheet() -> None:
    text = tables.csv_text([["=1+1", "-5", "+1.5%", "@x", "a,b", "l1\nl2"]])
    assert text.startswith("\ufeff")
    row = next(csv.reader(io.StringIO(text[1:], newline="")))
    assert row == ["'=1+1", "-5", "+1.5%", "'@x", "a,b", "l1\nl2"]
