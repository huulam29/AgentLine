"""A small, valid Excel file (.xlsx) from tables of text (spec 039). Standard library only.

The cells come as text or plain values. Text that is a number or a date in the one form that
can't be read two ways becomes one, so a column can be added up; everything else stays text, and
text is never a formula. The first row of each sheet is its header.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from collections.abc import Sequence
from typing import Any
from xml.sax.saxutils import escape, quoteattr

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_CELL = 32_767  # Excel's own limits
MAX_ROWS = 1_048_576
MAX_COLS = 16_384
_WIDEST = 60  # characters

_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006"
_CT = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ESCAPED = re.compile(r"_(?=x[0-9A-Fa-f]{4}_)")  # Excel would read _x0041_ as "A"
_INT = re.compile(r"-?(0|[1-9]\d{0,14})")
_DECIMAL = re.compile(r"-?(0|[1-9]\d{0,11})\.(\d{1,3})")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_FIRST_DAY = dt.date(1900, 3, 1)  # Excel counts a 29 February 1900 that never was
_DAY_ZERO = dt.date(1899, 12, 30)

_TEXT, _BOLD, _DAY, _CENTS, _NUMBER = range(5)  # cellXfs in _STYLES
_TOP = '<alignment vertical="top"/>'
_STYLES = (
    f'{_HEAD}<styleSheet xmlns="{_MAIN}">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="5">'
    + "".join(
        f'<xf numFmtId="{fmt}" fontId="{font}" fillId="0" borderId="0" xfId="0"'
        f' applyNumberFormat="1" applyFont="1" applyAlignment="1">{align}</xf>'
        for fmt, font, align in (
            (0, 0, '<alignment vertical="top" wrapText="1"/>'),
            (0, 1, '<alignment vertical="top" wrapText="1"/>'),
            (164, 0, _TOP),
            (2, 0, _TOP),
            (0, 0, _TOP),
        )
    )
    + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/>'
    "</cellStyles></styleSheet>"
)


def _column(i: int) -> str:
    name = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        name = chr(65 + r) + name
    return name


def _value(v: Any) -> tuple[str | None, int]:
    """(the number to write, its style); None: it is text."""
    if isinstance(v, bool):
        return None, _TEXT
    if isinstance(v, int) and abs(v) < 10**15:
        return str(v), _NUMBER
    if isinstance(v, float) and v == v and abs(v) < 1e15:
        return repr(v), _NUMBER
    if not isinstance(v, str):
        return None, _TEXT
    s = v.strip()
    if _INT.fullmatch(s):
        return s, _NUMBER
    if m := _DECIMAL.fullmatch(s):
        return s, _CENTS if len(m[2]) == 2 else _NUMBER
    if _DATE.fullmatch(s):
        try:
            day = dt.date.fromisoformat(s)
        except ValueError:
            return None, _TEXT
        if day >= _FIRST_DAY:
            return str((day - _DAY_ZERO).days), _DAY
    return None, _TEXT


def _text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    text = str(v).replace("\r\n", "\n").replace("\r", "\n")
    return _ESCAPED.sub("_x005F_", _ILLEGAL.sub("", text)[: MAX_CELL - 100])


def _sheet(rows: Sequence[Sequence[Any]]) -> str:
    widths: dict[int, int] = {}
    body = []
    for r, row in enumerate(rows[:MAX_ROWS], 1):
        cells = []
        for c, v in enumerate(row[:MAX_COLS]):
            text = _text(v)
            if not text:
                continue
            longest = max(map(len, text.split("\n")))
            widths[c] = max(widths.get(c, 0), min(longest + 2, _WIDEST))
            at = f'r="{_column(c)}{r}"'
            number, style = (None, _BOLD) if r == 1 else _value(v)
            if number is not None:
                cells.append(f'<c {at} s="{style}"><v>{number}</v></c>')
            else:
                cells.append(
                    f'<c {at} s="{style}" t="inlineStr"><is>'
                    f'<t xml:space="preserve">{escape(text)}</t></is></c>'
                )
        body.append(f'<row r="{r}">{"".join(cells)}</row>')
    cols = "".join(
        f'<col min="{c + 1}" max="{c + 1}" width="{w}" customWidth="1"/>'
        for c, w in sorted(widths.items())
    )
    pane = (
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2"'
        ' activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
    )
    return (
        f'{_HEAD}<worksheet xmlns="{_MAIN}">{pane}{f"<cols>{cols}</cols>" if cols else ""}'
        f"<sheetData>{''.join(body)}</sheetData></worksheet>"
    )


def _names(titles: Sequence[str]) -> list[str]:
    """Sheet names Excel takes: at most 31 characters, none of []:*?/\\, each one different."""
    out: list[str] = []
    for i, title in enumerate(titles, 1):
        base = " ".join(re.sub(r"[\[\]:*?/\\]", " ", _ILLEGAL.sub("", title)).split()).strip("'")
        base = base[:31].strip() or f"Table {i}"
        name, n = base, 2
        while name.lower() in {o.lower() for o in out} or name.lower() == "history":
            name, n = f"{base[: 31 - len(f' ({n})')]} ({n})", n + 1
        out.append(name)
    return out


def write_xlsx(sheets: Sequence[tuple[str, Sequence[Sequence[Any]]]]) -> bytes:
    """An Excel file with one sheet per `(title, rows)`. The same tables give the same bytes: a
    `file.save` that crashed finds its file by them."""
    sheets = list(sheets) or [("", [])]
    names = _names([t for t, _ in sheets])
    n = range(1, len(sheets) + 1)
    types = (
        f'{_HEAD}<Types xmlns="{_PKG}/content-types">'
        '<Default Extension="rels"'
        ' ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{_CT}.sheet.main+xml"/>'
        f'<Override PartName="/xl/styles.xml" ContentType="{_CT}.styles+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{_CT}.worksheet+xml"/>'
            for i in n
        )
        + "</Types>"
    )
    rels = (
        f'{_HEAD}<Relationships xmlns="{_PKG}/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    book = (
        f'{_HEAD}<workbook xmlns="{_MAIN}" xmlns:r="{_REL}"><sheets>'
        + "".join(
            f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>'
            for i, name in zip(n, names, strict=True)
        )
        + "</sheets></workbook>"
    )
    book_rels = (
        f'{_HEAD}<Relationships xmlns="{_PKG}/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="{_REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in n
        )
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="{_REL}/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    parts = {
        "[Content_Types].xml": types,
        "_rels/.rels": rels,
        "xl/workbook.xml": book,
        "xl/_rels/workbook.xml.rels": book_rels,
        "xl/styles.xml": _STYLES,
        **{f"xl/worksheets/sheet{i}.xml": _sheet(s[1]) for i, s in zip(n, sheets, strict=True)},
    }
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, text)
    return buf.getvalue()
