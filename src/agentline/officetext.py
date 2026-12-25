"""PowerPoint, OpenDocument and RTF files for `textfiles.read_file` (phase 137). Standard library
only, the same limits: every part is read through `_Zip`, the XML through `_parse` (no DTD), and
reading stops at `MAX_CHARS`.
"""

from __future__ import annotations

import codecs
import contextlib
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from agentline.textfiles import (
    MAX_CHARS,
    MAX_COLS,
    MAX_ROWS,
    MAX_SHEETS,
    FileProblem,
    _Enough,
    _one_line,
    _parse_part,
    _Zip,
)


def _nothing(*_: object) -> None:
    return None


# -- PowerPoint -------------------------------------------------------------------------------
_NOT_CONTENT = {"sldNum", "dt", "ftr", "hdr", "sldImg"}


class _Slide:
    """The shapes of one slide (or its notes page): `(placeholder type, lines)`."""

    def __init__(self) -> None:
        self.shapes: list[tuple[str, list[str]]] = []
        self.hidden = False
        self.kind = ""
        self.lines: list[str] = []
        self.para: list[str] = []
        self.row: list[list[str]] | None = None
        self.on = False
        self.fallback = 0

    def start(self, tag: str, a: dict[str, str]) -> None:
        if tag == "Fallback":
            self.fallback += 1
        elif self.fallback:
            return
        elif tag == "sld":
            self.hidden = a.get("show") in ("0", "false")
        elif tag in ("sp", "graphicFrame"):
            self.kind, self.lines = "", []
        elif tag == "ph":
            self.kind = a.get("type", "body")
        elif tag == "tr":
            self.row = []
        elif tag == "tc" and self.row is not None:
            self.row.append([])
        elif tag == "t":
            self.on = True
        elif tag == "br":
            self.para.append(" ")

    def end(self, tag: str) -> None:
        if tag == "Fallback":
            self.fallback -= 1
        elif self.fallback:
            return
        elif tag == "t":
            self.on = False
        elif tag == "p":
            line = _one_line("".join(self.para))
            self.para = []
            if line and self.row:
                self.row[-1].append(line)
            elif line:
                self.lines.append(line)
        elif tag == "tr" and self.row is not None:
            self.lines.append(" | ".join(" ".join(c) for c in self.row))
            self.row = None
        elif tag in ("sp", "graphicFrame"):
            if self.lines and self.kind not in _NOT_CONTENT:
                self.shapes.append((self.kind, self.lines))
            self.lines = []

    def text(self, s: str) -> None:
        if self.on and not self.fallback:
            self.para.append(s)


def _rels(z: _Zip, part: str) -> dict[str, tuple[str, str]]:
    """`{id: (kind, part name)}` of what `part` points at inside the file."""
    folder, name = posixpath.split(part)
    raw = z.read(f"{folder}/_rels/{name}.rels")
    out: dict[str, tuple[str, str]] = {}

    def on(tag: str, a: dict[str, str]) -> None:
        if tag == "Relationship" and a.get("TargetMode") != "External":
            target = posixpath.normpath(posixpath.join("/" + folder, a.get("Target", "")))
            out[a.get("Id", "")] = (a.get("Type", "").rsplit("/", 1)[-1], target.lstrip("/"))

    if raw is not None:
        _parse_part(z, raw, on, _nothing, _nothing)
    return out


def _slide(z: _Zip, part: str) -> _Slide | None:
    raw = z.read(part)
    if raw is None:
        return None
    s = _Slide()
    _parse_part(z, raw, s.start, s.end, s.text)
    return s


def pptx(data: bytes, notes: list[str]) -> str:
    z = _Zip(data, "PowerPoint")
    main = z.read("ppt/presentation.xml")
    if main is None:
        raise z.broken()
    order: list[str] = []
    _parse_part(
        z, main, lambda t, a: order.append(a.get("id", "")) if t == "sldId" else None,
        _nothing, _nothing,
    )  # fmt: skip
    rels = _rels(z, "ppt/presentation.xml")
    out: list[str] = []
    hidden = size = 0
    for n, rid in enumerate(order, 1):
        part = rels.get(rid, ("", ""))[1]
        slide = _slide(z, part)
        if slide is None:
            continue
        if slide.hidden:
            hidden += 1
            continue
        title = next((" ".join(x) for k, x in slide.shapes if k in ("title", "ctrTitle")), "")
        lines = [f"## Slide {n}: {title}" if title else f"## Slide {n}"]
        for kind, x in slide.shapes:
            if kind not in ("title", "ctrTitle"):
                lines += x
        for kind, target in _rels(z, part).values():
            if kind == "notesSlide" and (page := _slide(z, target)) is not None:
                said = " ".join(line for k, x in page.shapes if k == "body" for line in x)
                lines += [f"Notes: {said}"] if said else []
        if len(lines) > 1 or title:
            out.append("\n".join(lines))
            size += len(out[-1])
        if size > MAX_CHARS:
            break
    if hidden:
        notes.append("Hidden slides were left out.")
    return "\n\n".join(out)


# -- OpenDocument (LibreOffice, Google Docs exports) ------------------------------------------
_ODF_SKIP = {
    "tracked-changes", "annotation", "note", "forms", "sequence-decls", "title", "desc",
    "scripts", "font-face-decls",
}  # fmt: skip


@dataclass
class OdfSheet:
    name: str
    hidden: bool = False
    rows: list[list[str]] = field(default_factory=list)
    cut: bool = False
    size: int = 0


class _Odf:
    """`content.xml`: headings as `#`, list items as `- `, tables as `a | b`; for a spreadsheet
    the tables of the first level are kept apart in `sheets`."""

    def __init__(self, sheets: bool, max_rows: int, max_chars: int, breaks: str) -> None:
        self.apart, self.max_rows, self.max_chars, self.breaks = sheets, max_rows, max_chars, breaks
        self.sheets: list[OdfSheet] = []
        self.out: list[str] = []
        self.size = 0
        self.skip = 0
        self.para: list[str] | None = None
        self.prefix = ""
        self.rows: list[list[tuple[list[str], int]]] = []  # a stack: tables can hold tables
        self.repeat: list[int] = []
        self.off: set[str] = set()  # table styles that hide a sheet
        self.style = ""
        self.slides = 0

    def start(self, tag: str, a: dict[str, str]) -> None:
        if self.skip or tag in _ODF_SKIP:
            self.skip += 1
        elif tag in ("p", "h"):
            self.para = []
            if tag == "h":
                self.prefix = "#" * min(6, max(1, _int(a.get("outline-level"), 1))) + " "
        elif tag == "list-item":
            self.prefix = "- "
        elif tag == "s" and self.para is not None:
            self.para.append(" " * min(200, _int(a.get("c"), 1)))
        elif tag == "tab" and self.para is not None:
            self.para.append("\t")
        elif tag == "line-break" and self.para is not None:
            self.para.append("\n")
        elif tag == "style":
            self.style = a.get("name", "")
        elif tag == "table-properties" and a.get("display") == "false":
            self.off.add(self.style)
        elif tag == "table" and self.apart and not self.rows:
            self.sheets.append(OdfSheet(a.get("name", ""), a.get("style-name") in self.off))
        elif tag == "table-row":
            self.rows.append([])
            self.repeat.append(_int(a.get("number-rows-repeated"), 1))
        elif tag in ("table-cell", "covered-table-cell") and self.rows:
            self.rows[-1].append(([], _int(a.get("number-columns-repeated"), 1)))
        elif tag == "page":
            self.slides += 1
            self.add(f"\n## Slide {self.slides}\n")

    def end(self, tag: str) -> None:
        if self.skip:
            self.skip -= 1
        elif tag in ("p", "h") and self.para is not None:
            line = "".join(self.para).strip()
            self.para = None
            if self.rows and self.rows[-1]:
                if line:
                    self.rows[-1][-1][0].append(line)
            else:
                self.add(f"{self.prefix}{line}\n" if line else "\n")
            self.prefix = ""
        elif tag == "table-row" and self.rows:
            self.row(self.rows.pop(), self.repeat.pop())

    def row(self, cells: list[tuple[list[str], int]], times: int) -> None:
        while cells and not cells[-1][0]:  # sheets end in thousands of empty cells
            cells.pop()
        if not cells:
            return
        values: list[str] = []
        wide = False
        for parts, n in cells:
            room = MAX_COLS - len(values)
            wide = wide or n > room
            text = self.breaks.join(parts)
            if self.breaks != "\n":
                text = text.replace("\n", " ")
            values += [text] * min(n, room)
        if self.rows and self.rows[-1]:
            self.rows[-1][-1][0].append(" | ".join(values))
        elif self.apart and self.sheets:
            s = self.sheets[-1]
            s.cut = s.cut or wide
            each = sum(map(len, values)) + 3 * len(values)
            for _ in range(min(times, self.max_rows + 1)):
                if len(s.rows) >= self.max_rows or s.size > self.max_chars:
                    s.cut = True
                    break
                s.rows.append(values)
                s.size += each
        else:
            for _ in range(min(times, MAX_ROWS)):
                self.add(" | ".join(values) + "\n")

    def text(self, s: str) -> None:
        if self.para is not None and not self.skip:
            self.para.append(re.sub(r"[ \t\r\n]+", " ", s))

    def add(self, s: str) -> None:
        self.out.append(s)
        self.size += len(s)
        if self.size > MAX_CHARS + 1000:
            raise _Enough


def _int(value: str | None, default: int) -> int:
    return int(value) if value and value.isdigit() and len(value) < 10 else default


def _odf(data: bytes, sheets: bool, max_rows: int, max_chars: int, breaks: str) -> _Odf:
    z = _Zip(data, "OpenDocument")
    raw = z.read("content.xml")
    if raw is None:
        raise z.broken()
    manifest = z.read("META-INF/manifest.xml") or b""
    if b"encryption-data" in manifest:
        raise FileProblem(
            "This file has a password. Open it, save a copy without a password and add that one."
        )
    doc = _Odf(sheets, max_rows, max_chars, breaks)
    with contextlib.suppress(_Enough):
        _parse_part(z, raw, doc.start, doc.end, doc.text)
    return doc


def odf_text(data: bytes) -> str:
    """An .odt or .odp file."""
    return "".join(_odf(data, False, MAX_ROWS, MAX_CHARS, " ").out)


def ods_sheets(
    data: bytes, max_rows: int, max_chars: int = MAX_CHARS, breaks: str = " "
) -> tuple[list[OdfSheet], bool]:
    """(the visible sheets with something in them, were there hidden ones)."""
    got = _odf(data, True, max_rows, max_chars, breaks).sheets
    return [s for s in got if s.rows and not s.hidden], any(s.hidden for s in got)


def ods(data: bytes, notes: list[str]) -> str:
    sheets, hidden = ods_sheets(data, MAX_ROWS)
    out = []
    for s in sheets[:MAX_SHEETS]:
        title = [f"## {s.name}"] if len(sheets) > 1 else []
        out.append("\n".join([*title, *(" | ".join(r) for r in s.rows)]))
        if s.cut:
            notes.append(
                f"Sheet {s.name} is big: only its first {MAX_ROWS:,} rows and {MAX_COLS} columns"
                " were added."
            )
    if len(sheets) > MAX_SHEETS:
        notes.append(f"Only the first {MAX_SHEETS} of {len(sheets)} sheets were added.")
    if hidden:
        notes.append("Hidden sheets were left out.")
    return "\n\n".join(out)


# -- RTF --------------------------------------------------------------------------------------
_RTF = re.compile(
    r"\\'([0-9a-fA-F]{2})|\\([a-zA-Z]{1,32})(-?\d{1,10})?[ ]?|\\([^a-zA-Z])|([{}])|[\r\n]+"
    r"|([^\\{}\r\n]+)",
    re.S,
)
_RTF_SKIP = {
    "colortbl", "stylesheet", "info", "pict", "object", "header", "headerl", "headerr", "headerf",
    "footer", "footerl", "footerr", "footerf", "fldinst", "listtable", "listoverridetable",
    "revtbl", "rsidtbl", "generator", "themedata", "datastore", "annotation", "xe", "tc",
    "nonshppict",
}  # fmt: skip
_RTF_WORDS = {
    "par": "\n", "line": "\n", "sect": "\n\n", "page": "\n\n", "row": "\n", "cell": "\x1f",
    "nestcell": "\x1f", "nestrow": "\n", "tab": "\t", "emdash": "\u2014", "endash": "\u2013",
    "lquote": "\u2018", "rquote": "\u2019", "ldblquote": "\u201c", "rdblquote": "\u201d",
    "bullet": "\u2022", "emspace": " ", "enspace": " ",
}  # fmt: skip
_CHARSETS = {
    128: "cp932", 129: "cp949", 134: "gbk", 136: "big5", 161: "cp1253", 162: "cp1254",
    163: "cp1258", 177: "cp1255", 178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874",
    238: "cp1250", 77: "mac_roman",
}  # fmt: skip


@dataclass(frozen=True)
class _Group:
    skip: bool = False
    fonts: bool = False
    hidden: bool = False
    uc: int = 1
    cp: str = "cp1252"


def _codec(name: str, default: str) -> str:
    with contextlib.suppress(LookupError):
        return codecs.lookup(name).name
    return default


def rtf(data: bytes) -> str:
    src = data.decode("latin-1")
    out: list[str] = []
    raw = bytearray()  # bytes of the current code page: some letters take two
    stack: list[_Group] = []
    g = _Group()
    base = "cp1252"
    fonts: dict[int, str] = {}
    font = size = left = 0  # left: characters that stand for a \\u already written
    star = False
    at = 0

    def flush() -> None:
        nonlocal size
        if raw:
            out.append(raw.decode(g.cp, "replace"))
            size += len(raw)
            raw.clear()

    def put(s: str) -> None:
        nonlocal size
        flush()
        out.append(s)
        size += len(s)

    while size <= MAX_CHARS + 1000 and (m := _RTF.match(src, at)):
        at = m.end()
        hexed, word, num, sign, brace, text = m.groups()
        quiet = g.skip or g.hidden
        if brace == "{":
            flush()
            if len(stack) > 5_000:
                raise FileProblem("This RTF file is damaged. Copy its text into the box.")
            stack.append(g)
            left = 0
        elif brace == "}":
            flush()
            g = stack.pop() if stack else g
            left = 0
        elif sign == "*":
            star = True
            continue
        elif hexed or text or sign:
            if hexed:
                piece = bytes.fromhex(hexed)
            elif text:
                piece = text.encode("latin-1")
            else:
                piece = {"~": b" ", "_": b"-", "-": b""}.get(
                    sign, sign.encode("latin-1") if sign in "\\{}" else b""
                )
                if sign in "\r\n" and not quiet:
                    put("\n")
            drop = min(left, len(piece))
            left -= drop
            if not quiet and not g.fonts:
                raw += piece[drop:]
        elif word:
            n = int(num) if num else None
            if word == "bin":
                at += max(0, n or 0)
            elif word == "ansicpg" and n:
                base = _codec(f"cp{n}", base)
                g = replace(g, cp=base)
            elif word == "fonttbl":
                g = replace(g, fonts=True)
            elif word == "f" and n is not None:
                font = n
                if not g.fonts:
                    flush()
                    g = replace(g, cp=fonts.get(n, base))
            elif word == "fcharset" and g.fonts and n in _CHARSETS:
                fonts[font] = _CHARSETS[n]
            elif word in _RTF_SKIP or star:
                g = replace(g, skip=True)
            elif word in ("listtext", "pntext"):
                if not quiet:
                    put("- ")
                g = replace(g, skip=True)
            elif word in ("v", "deleted"):
                flush()
                g = replace(g, hidden=n != 0)
            elif word == "plain":
                flush()
                g = replace(g, hidden=False, cp=base)
            elif word == "uc":
                g = replace(g, uc=max(0, min(n or 0, 10)))
            elif word == "u" and n is not None:
                if not quiet:
                    put(chr(n & 0xFFFF))
                left = g.uc
            elif word in _RTF_WORDS and not quiet:
                put(_RTF_WORDS[word])
        star = False
    flush()
    joined = "".join(out).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    joined = re.sub(r"\x1f\s*(?=\n|$)", "", joined)  # the last cell of a row
    return joined.replace("\x1f", " | ")


Reader = Callable[[bytes, list[str]], str]
READERS: dict[str, Reader] = {
    "pptx": pptx,
    "odt": lambda data, _: odf_text(data),
    "odp": lambda data, _: odf_text(data),
    "ods": ods,
    "rtf": lambda data, _: rtf(data),
}
