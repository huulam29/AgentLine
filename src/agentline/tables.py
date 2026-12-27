"""Rows for a list (agentline.lists): files and pasted text to rows, and rows to a pipeline's
answers. Pure functions, standard library only; the input is untrusted and bounded.

`read_rows(name, data)` / `rows_of_text(text, how)` -> `Table(rows, header, notes, how)`. `rows`
holds everything that was read, a header row too; `header` is a guess the person can change.
`match(questions, columns)` pairs columns with questions, `convert(question, cell)` makes a cell
the kind of value its question takes, or says in a sentence why it can't.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from agentline import textfiles
from agentline.runtitles import fold
from agentline.textfiles import FileProblem

MAX_ROWS = 200  # runs one list starts
READ_ROWS = 1_000  # rows read, so that "this has 730 rows" can be said
MAX_COLS = 50
MAX_CELL = 50_000
MAX_CHARS = 2_000_000
HOWS = ("table", "lines", "blocks")

_DELIMITERS = ",;\t|"
_SENTENCE = re.compile(r"[.!?]\s|[.!?]$")
_NUMBER = re.compile(r"^[+-]?(\d{1,3}(,\d{3})+|\d+)?(\.\d+)?$")
_YES = {"yes", "y", "true", "1", "x", "on", "co", "oui", "si", "ja"}
_NO = {"no", "n", "false", "0", "off", "khong", "non", "nein", "-"}


@dataclass
class Table:
    rows: list[list[str]]
    header: bool
    how: str = "table"  # table | lines | blocks
    notes: list[str] = field(default_factory=list)


# -- reading ----------------------------------------------------------------------------------
def read_rows(name: str, data: bytes) -> Table:
    """The rows of a .csv, .tsv, .xlsx, .ods or text file; FileProblem says what to do instead."""
    if len(data) > textfiles.MAX_BYTES:
        raise FileProblem(
            f"This file is too big: the limit is {textfiles.MAX_BYTES // 1024 // 1024} MB."
        )
    kind = textfiles.kind_of(name, data)
    if kind == "xlsx":
        rows, notes = textfiles.sheet_rows(data, READ_ROWS + 1, MAX_CHARS)
        return _finish(rows, "table", notes)
    if kind == "ods":
        from agentline.officetext import ods_sheets

        sheets, _ = ods_sheets(data, READ_ROWS + 1, MAX_CHARS, "\n")
        if not sheets:
            raise FileProblem("No rows were found.")
        only = [f"Only the sheet {sheets[0].name} was read."] if len(sheets) > 1 else []
        return _finish(sheets[0].rows, "table", only)
    if kind in ("csv", "tsv"):
        if not data.strip():
            raise FileProblem("This file is empty.")
        text = textfiles.decode(data)
        return _finish(_split(text, "\t" if kind == "tsv" else _delimiter(text)), "table", [])
    if kind in ("txt", "md", ""):
        return rows_of_text(textfiles.decode(data))
    raise FileProblem(
        "A list needs a table: use an Excel (.xlsx) or CSV file, or copy the rows and paste them."
    )


def rows_of_text(text: str, how: str | None = None) -> Table:
    """Pasted text: cells copied from a spreadsheet, texts with an empty line between them, or
    one per line. `how` says which when the guess was wrong."""
    if how is not None and how not in HOWS:
        raise FileProblem("Choose a table, one per line, or an empty line between them.")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip("\n")
    if not text.strip():
        raise FileProblem("There is nothing here yet. Paste your rows, or add a file.")
    if len(text) > MAX_CHARS:
        raise FileProblem("This is too long. Paste fewer rows, or add them as a file.")
    if how is None:
        how = _guess(text)
    if how == "table":
        return _finish(_split(text, "\t" if "\t" in text else _delimiter(text)), how, [])
    parts = re.split(r"\n[ \t]*\n", text) if how == "blocks" else text.split("\n")
    return _finish([[p] for p in parts], how, [])


def _guess(text: str) -> str:
    if "\t" in text:
        return "table"
    if _is_csv(text):
        return "table"
    blocks = [b for b in re.split(r"\n[ \t]*\n", text) if b.strip()]
    return "blocks" if len(blocks) > 1 and any("\n" in b.strip() for b in blocks) else "lines"


def _is_csv(text: str) -> bool:
    """Text a comma separates by accident ("Hi, thanks") must not become a table."""
    try:
        rows = [r for r in _split(text, _delimiter(text)) if any(c.strip() for c in r)]
    except FileProblem:
        return False
    if len(rows) < 3 or len(rows[0]) < 2 or len({len(r) for r in rows}) != 1:
        return False
    return all(c.strip() and len(c) <= 40 and not _SENTENCE.search(c.strip()) for c in rows[0])


def _delimiter(text: str) -> str:
    """The separator used most in the first line, outside quotes."""
    first = re.sub(r'"[^"]*"', "", text.lstrip("\ufeff\n").split("\n", 1)[0])
    return max(_DELIMITERS, key=first.count)


def _split(text: str, delimiter: str) -> list[list[str]]:
    rows: list[list[str]] = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True):
            if any(c.strip() for c in row):
                rows.append(row)
            if len(rows) > READ_ROWS:
                break
    except csv.Error:
        raise FileProblem(
            f"Row {len(rows) + 1} can't be read: it has a quote mark that is never closed, or a"
            " very long cell. Fix it in the spreadsheet and save it again."
        ) from None
    return rows


def _finish(rows: Sequence[Sequence[str]], how: str, notes: list[str]) -> Table:
    out = [[c.replace("\r\n", "\n").strip() for c in r[:MAX_COLS]] for r in rows]
    out = [r for r in out if any(r)]
    if not out:
        raise FileProblem("No rows were found.")
    if any(len(r) > MAX_COLS for r in rows):
        notes = [*notes, f"Only the first {MAX_COLS} columns were read."]
    if any(len(c) > MAX_CELL for r in out for c in r):
        raise FileProblem(f"A cell is too long: the limit is {MAX_CELL:,} characters.")
    if len(out) > READ_ROWS:
        out = out[:READ_ROWS]
        notes = [*notes, f"This is long: only its first {READ_ROWS:,} rows were read."]
    width = max(map(len, out))
    out = [r + [""] * (width - len(r)) for r in out]
    keep = [i for i in range(width) if any(r[i] for r in out)]  # columns with nothing in them
    out = [[r[i] for i in keep] for r in out]
    return Table(out, how == "table" and _has_header(out), how, notes)


def _has_header(rows: list[list[str]]) -> bool:
    if len(rows) < 2:
        return False
    first = rows[0]
    if not all(first) or len({fold(c) for c in first}) != len(first):
        return False
    if any(len(c) > 60 or "\n" in c or _SENTENCE.search(c) or _number(c)[1] for c in first):
        return False
    if len(first) > 1:
        return True
    rest = sorted(len(r[0]) for r in rows[1:])
    return len(first[0]) <= 25 and rest[len(rest) // 2] > 3 * len(first[0])


# -- columns and questions ----------------------------------------------------------------------
def columns_of(rows: Sequence[Sequence[str]], header: bool) -> list[str]:
    """Every column's name, each one different."""
    width = max(map(len, rows), default=0)
    names = [c.strip() for c in rows[0]] if header and rows else []
    out: list[str] = []
    for i in range(width):
        name = " ".join((names[i] if i < len(names) else "").split())[:80] or f"Column {i + 1}"
        base, n = name, 2
        while name in out:
            name, n = f"{base} ({n})", n + 1
        out.append(name)
    return out


def match(questions: Sequence[dict[str, Any]], columns: Sequence[str]) -> dict[str, int]:
    """{question name: column index}: the same words first, then one inside the other; a single
    column answers the main question whatever it is called, and so does the text of a list made
    from files (columns File and Text, web `rowsOfFiles`)."""
    out: dict[str, int] = {}
    names = [fold(c) for c in columns]
    if names == ["file", "text"] and (main := main_question(questions)) is not None:
        out[main["name"]] = 1

    def words(q: dict[str, Any]) -> list[str]:
        key = str(q["name"])
        return [w for w in (fold(str(q.get("label") or "")), fold(key.replace("_", " "))) if w]

    def pair(same: Any) -> None:
        for q in questions:
            if q["name"] in out:
                continue
            for i, n in enumerate(names):
                if i not in out.values() and n and any(same(n, w) for w in words(q)):
                    out[q["name"]] = i
                    break

    pair(lambda n, w: n.strip(" ?:") == w.strip(" ?:"))
    pair(lambda n, w: min(len(n), len(w)) >= 4 and (n in w or w in n))
    if not out and len(columns) == 1 and (q := main_question(questions)) is not None:
        out[q["name"]] = 0
    return out


def main_question(questions: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """What one column on its own answers: the first long question, else the first text one,
    the required ones first."""
    for need in (True, False):
        for kind in ("long", "text"):
            for q in questions:
                if q["kind"] == kind and bool(q.get("required")) >= need:
                    return q
    return questions[0] if questions else None


# -- values -------------------------------------------------------------------------------------
def _number(text: str) -> tuple[float | int | None, bool]:
    s = re.sub(r"^[$€£¥₫]\s*|\s*[$€£¥₫%]$|[\s\u00a0\u202f]", "", text)
    if not s or not any(c.isdigit() for c in s) or not _NUMBER.match(s):
        return None, False
    v = float(s.replace(",", ""))
    return (int(v) if v == int(v) and "." not in s else v), True


def convert(q: dict[str, Any], cell: str) -> tuple[Any, str | None]:
    """(value, None), or (None, why not). An empty cell is (None, None): not answered."""
    text, kind = cell.strip(), q["kind"]
    if not text:
        return None, None
    shown = text if len(text) <= 40 else text[:39].rstrip() + "\u2026"
    if kind == "number":
        v, ok = _number(text)
        return (v, None) if ok else (None, f"\u201c{shown}\u201d isn't a number")
    if kind == "yes-no":
        if (word := fold(text)) in _YES | _NO:
            return word in _YES, None
        return None, f"\u201c{shown}\u201d isn't yes or no"
    if kind == "choice":
        choices = [str(c) for c in q.get("choices") or []]
        found = next((c for c in choices if fold(c) == fold(text)), None)
        if found is not None:
            return found, None
        return None, f"\u201c{shown}\u201d isn't one of: {', '.join(choices)}"
    if kind == "list":
        return [x.strip() for x in re.split(r"\n|;" if re.search(r"\n|;", text) else ",", text)
                if x.strip()], None  # fmt: skip
    return text, None


def csv_text(rows: Sequence[Sequence[str]]) -> str:
    """RFC 4180 with a byte order mark, text a spreadsheet
    would run as a formula gets a leading apostrophe."""

    def safe(v: str) -> str:
        risky = re.match(r"[=+\-@\t\r]", v) and not re.fullmatch(r"[+-]?[\d.,]+%?", v)
        return f"'{v}" if risky else v

    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\r\n").writerows([[safe(c) for c in r] for r in rows])
    return "\ufeff" + out.getvalue()
