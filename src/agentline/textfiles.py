"""The text of a file someone drops on the Start a run form (phase 83). Standard library only.

`read_file(name, data)` -> `FileText(text, words, notes)`; a file that can't be read raises
`FileProblem` with a plain sentence that says what to do instead. The type comes from the file
name's ending and the bytes. Files are untrusted: everything stays in memory (no path is ever
opened), unpacking a .docx / .xlsx is bounded (`MAX_UNPACKED`, `MAX_ENTRIES`), and XML with a
DTD is refused, so there are no entities to expand.

Tables (Word, Excel, HTML) come out as `a | b | c` lines. PowerPoint, OpenDocument and RTF are in
`officetext`. PDFs are read by `pdftext` in a process
of their own (the `server` extra; without it, a sentence says what to do instead).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.message import EmailMessage
from html.parser import HTMLParser
from xml.parsers import expat

from agentline import pdftext

MAX_BYTES = 10 * 1024 * 1024
MAX_CHARS = 200_000
MAX_UNPACKED = 40 * 1024 * 1024  # all parts read from one .docx / .xlsx
MAX_ENTRIES = 5_000
MAX_SHEETS = 5
MAX_ROWS = 2_000
MAX_COLS = 50

OFFICE = ("pptx", "odt", "ods", "odp", "rtf")  # agentline.officetext
KINDS = ("txt", "md", "csv", "tsv", "json", "html", "htm", "docx", "xlsx", "eml", "pdf", *OFFICE)

_COPY = "Open it, copy the text and paste it in the box"
_NOT_YET = {
    "doc": "This is an old Word file (.doc). Open it, save it as .docx and add that one.",
    "xls": "This is an old Excel file (.xls). Open it, save it as .xlsx and add that one.",
    "pages": "Pages files can't be read here."
    " In Pages, export it as Word (.docx) and add that one.",
    "numbers": "Numbers files can't be read here."
    " In Numbers, export it as Excel (.xlsx) or CSV and add that one.",
    "ppt": "This is an old PowerPoint file (.ppt). Open it, save it as .pptx and add that one.",
    "key": "Keynote files can't be read here."
    " In Keynote, export it as PowerPoint (.pptx) and add that one.",
    "msg": f"Outlook .msg files can't be read here. {_COPY}, or save the email as .eml.",
}
_PICTURES = {"png", "jpg", "jpeg", "gif", "webp", "heic", "tif", "tiff", "bmp", "svg"}


class FileProblem(Exception):
    """A file that can't be read, as a sentence for the person who added it."""


class _Enough(Exception):
    """The text reached MAX_CHARS: stop reading."""


@dataclass
class FileText:
    text: str
    words: int
    notes: list[str] = field(default_factory=list)  # what was left out, in plain sentences


def picture_type(data: bytes) -> str | None:
    """The media type of a picture an AI can read, from its first bytes; None for anything else."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def word_count(text: str) -> int:
    return len(re.findall(r"\w+(?:['\u2019.,-]\w+)*", text))


def kind_of(name: str, data: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"{\\rtf"):  # also one that is called .doc
        return "rtf"
    if ext in ("markdown", "text", "log"):
        return "txt"
    return ext


def read_file(name: str, data: bytes) -> FileText:
    if len(data) > MAX_BYTES:
        raise FileProblem(
            f"This file is too big: the limit is {MAX_BYTES // 1024 // 1024} MB."
            " Copy the part you need and paste it in the box."
        )
    if not data.strip():
        raise FileProblem("This file is empty.")
    kind = kind_of(name, data)
    if kind in _NOT_YET:
        raise FileProblem(_NOT_YET[kind])
    if picture_type(data) is not None:  # the page sends these to vision.read_picture instead
        raise FileProblem(
            "Pictures are read by an AI only when you add them to a text box in Start a run,"
            " where you can check the text."
        )
    if kind in _PICTURES:
        raise FileProblem(
            "Pictures of this kind can't be read here. Save it as PNG or JPEG and add that one."
        )
    notes: list[str] = []
    if kind == "docx":
        text = _docx(data, notes)
    elif kind == "xlsx":
        text = _xlsx(data, notes)
    elif kind == "pdf":
        try:
            pdf = pdftext.read_pdf(data)
        except pdftext.PdfProblem as e:
            raise FileProblem(str(e)) from None
        text = pdf.text
        notes += [pdf.note] if pdf.note else []
    elif kind in OFFICE:
        from agentline.officetext import READERS

        if kind == "rtf" and not data.lstrip().startswith(b"{\\rtf"):
            raise FileProblem("This isn't really an RTF file. Copy its text into the box.")
        text = READERS[kind](data, notes)
    elif kind == "eml":
        text = _eml(data, notes)
    elif kind in ("html", "htm"):
        text = html_text(decode(data))
    elif kind in KINDS or kind == "" or looks_like_text(data):
        text = decode(data)
    else:
        raise FileProblem(
            "This kind of file can't be read here. Use a text, Word (.docx), Excel (.xlsx),"
            " PowerPoint (.pptx), PDF, CSV, web page or email file, or paste the text in the box."
        )
    text = _tidy(text)
    if not text:
        raise FileProblem("No text was found in this file. If it holds pictures, type the text.")
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit("\n", 1)[0].rstrip() or text[:MAX_CHARS]
        notes.append(f"The file is long: only its first {MAX_CHARS:,} characters were added.")
    return FileText(text, word_count(text), notes)


# -- plain text -------------------------------------------------------------------------------
_BINARY = re.compile(r"[\x00-\x08\x0e-\x1a\x1c-\x1f]")


def looks_like_text(data: bytes) -> bool:
    try:
        data[:4096].decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < len(data[:4096]) - 4:
            return False
    return b"\x00" not in data[:4096]


def decode(data: bytes) -> str:
    """UTF-8, UTF-16 with a mark, else Windows Latin (older Office exports)."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    if _BINARY.search(text[:4096]):
        raise FileProblem(
            "This doesn't look like a text file. Open it in the app that made it, and copy the"
            " text into the box."
        )
    return text


def _tidy(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ").replace("\x00", "")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# -- web pages --------------------------------------------------------------------------------
_BLOCKS = {
    "address", "article", "aside", "blockquote", "dd", "div", "dl", "dt", "fieldset", "figure",
    "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "main", "nav", "ol", "p",
    "pre", "section", "table", "tr", "ul",
}  # fmt: skip
_SKIP = {"script", "style", "noscript", "template", "svg", "title"}


class _Html(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.pre = 0
        self.cells = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP:
            self.skip += 1
        elif tag == "br":
            self.out.append("\n")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("td", "th"):
            if self.cells:
                self.out.append(" | ")
            self.cells += 1
        elif tag in _BLOCKS:
            self.cells = 0
            self.pre += tag == "pre"
            self.out.append("\n" if tag == "tr" else "\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCKS and tag != "tr":
            self.pre = max(0, self.pre - (tag == "pre"))
            self.out.append("\n\n" if not self.cells else " ")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def html_text(markup: str) -> str:
    p = _Html()
    p.feed(markup)
    p.close()
    lines = [line.strip() for line in "".join(p.out).split("\n")]
    return "\n".join(lines)


# -- email ------------------------------------------------------------------------------------
def _part_text(part: EmailMessage) -> str:
    try:
        return str(part.get_content())
    except (LookupError, ValueError, KeyError):  # an unknown charset
        raw = part.get_payload(decode=True)
        return decode(raw) if isinstance(raw, bytes) else ""


def _eml(data: bytes, notes: list[str]) -> str:
    msg = message_from_bytes(data, policy=policy.default)
    if not isinstance(msg, EmailMessage) or not (msg.get("From") or msg.get("Subject")):
        raise FileProblem("This doesn't look like an email file. Paste the email's text instead.")
    head = []
    for k in ("From", "To", "Cc", "Date", "Subject"):
        try:
            v = str(msg.get(k) or "").strip()
        except Exception:  # a malformed header must not lose the message
            v = ""
        if v:
            head.append(f"{k}: {v}")
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if isinstance(body, EmailMessage):
        text = _part_text(body)
        if body.get_content_type() == "text/html":
            text = html_text(text)
    names = [n for p in msg.iter_attachments() if (n := p.get_filename())]
    if names:
        notes.append(f"Attachments aren't included: {', '.join(names[:5])}.")
    return "\n".join(head) + "\n\n" + text


# -- Office files (zip + XML) -----------------------------------------------------------------
class _Zip:
    """Bounded access to an Office file's parts: names are only looked up, never written."""

    def __init__(self, data: bytes, what: str) -> None:
        self.what = what
        if data.startswith(b"\xd0\xcf\x11\xe0"):  # an encrypted Office file is an OLE container
            raise FileProblem(
                f"This {what} file has a password or is in an old format. Open it, save a copy"
                " without a password and add that one."
            )
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            self.names = {i.filename: i for i in self.zip.infolist()}
        except (zipfile.BadZipFile, ValueError, NotImplementedError, OSError):
            raise self.broken() from None
        if len(self.names) > MAX_ENTRIES:
            raise self.broken()
        self.left = MAX_UNPACKED

    def broken(self) -> FileProblem:
        return FileProblem(
            f"This {self.what} file is damaged or isn't really a {self.what} file."
            " Open it, save it again and add the new copy."
        )

    def read(self, name: str) -> bytes | None:
        info = self.names.get(name)
        if info is None:
            return None
        try:
            with self.zip.open(info) as f:
                data = f.read(self.left + 1)  # the declared size can lie: count what comes out
        except Exception:  # zlib, CRC, an encrypted entry, an unknown method
            raise self.broken() from None
        if len(data) > self.left:
            raise FileProblem(
                f"This {self.what} file is too big when opened. Copy the part you need and paste"
                " it in the box."
            )
        self.left -= len(data)
        return data


Start = Callable[[str, dict[str, str]], None]


def _parse(
    data: bytes, start: Start, end: Callable[[str], None], text: Callable[[str], None]
) -> None:
    """Expat with local names (`w:p` -> `p`); a DTD, and so any entity, is refused."""

    def refuse(*_: object) -> None:
        raise FileProblem("This file has parts that aren't safe to open. Paste its text instead.")

    def local(name: str) -> str:
        return name.rsplit("}", 1)[-1]

    p = expat.ParserCreate(namespace_separator="}")
    p.buffer_text = True
    p.StartDoctypeDeclHandler = refuse
    p.EntityDeclHandler = refuse

    def attrs(a: dict[str, str]) -> dict[str, str]:
        out = {local(k): v for k, v in a.items()}
        if len(out) != len(a):  # `id` and `r:id`: the one with a namespace is the one wanted
            out |= {local(k): v for k, v in a.items() if "}" in k}
        return out

    p.StartElementHandler = lambda n, a: start(local(n), attrs(a))
    p.EndElementHandler = lambda n: end(local(n))
    p.CharacterDataHandler = text
    p.Parse(data, True)


def _parse_part(z: _Zip, data: bytes, start: Start, end: Callable, text: Callable) -> None:  # type: ignore[type-arg]
    try:
        _parse(data, start, end, text)
    except (expat.ExpatError, ValueError, OverflowError):  # not XML, or a nonsense attribute
        raise z.broken() from None


class _Word:
    """Collects paragraphs from `word/document.xml`: headings as `#`, list items as `- `, table
    rows as `a | b`. Deleted (tracked) text is not `w:t`, so it stays out."""

    def __init__(self) -> None:
        self.out: list[str] = []
        self.size = 0
        self.para: list[str] = []
        self.prefix = ""
        self.in_text = False
        self.fallback = 0
        self.rows: list[list[list[str]]] = []  # a stack: tables can hold tables

    def start(self, tag: str, a: dict[str, str]) -> None:
        if tag == "Fallback":  # the same text again, for old programs
            self.fallback += 1
        if self.fallback:
            return
        if tag == "p":
            self.prefix = ""
        elif tag == "t":
            self.in_text = True
        elif tag == "tab" and "val" not in a:
            self.para.append("\t")
        elif tag in ("br", "cr"):
            self.para.append("\n")
        elif tag == "pStyle":
            m = re.match(r"(?:heading|title)\s*(\d?)", a.get("val", ""), re.I)
            if m:
                self.prefix = "#" * min(6, int(m.group(1) or 1)) + " "
        elif tag == "numPr" and not self.prefix:
            self.prefix = "- "
        elif tag == "tr":
            self.rows.append([])
        elif tag == "tc" and self.rows:
            self.rows[-1].append([])

    def end(self, tag: str) -> None:
        if tag == "Fallback":
            self.fallback -= 1
            return
        if self.fallback:
            return
        if tag == "t":
            self.in_text = False
        elif tag == "p":
            line = "".join(self.para).strip()
            self.para = []
            if self.rows and self.rows[-1]:
                if line:
                    self.rows[-1][-1].append(line)
            else:
                self.add(f"{self.prefix}{line}\n" if line else "\n")
        elif tag == "tr" and self.rows:
            cells = [" ".join(c).replace("\n", " ") for c in self.rows.pop()]
            line = " | ".join(cells)
            if self.rows and self.rows[-1]:
                self.rows[-1][-1].append(line)
            elif line.strip(" |"):
                self.add(line + "\n")

    def text(self, s: str) -> None:
        if self.in_text and not self.fallback:
            self.para.append(s)

    def add(self, s: str) -> None:
        self.out.append(s)
        self.size += len(s)
        if self.size > MAX_CHARS + 1000:
            raise _Enough


def _docx(data: bytes, notes: list[str]) -> str:
    z = _Zip(data, "Word")
    doc = z.read("word/document.xml")
    if doc is None:
        raise z.broken()
    w = _Word()
    with contextlib.suppress(_Enough):
        _parse_part(z, doc, w.start, w.end, w.text)
    return "".join(w.out)


_DATE_IDS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}


def _is_date_format(code: str) -> bool:
    bare = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code)
    return bool(re.search(r"[ymdhs]", bare, re.I)) and "general" not in bare.lower()


class _Styles:
    """Which cell styles are dates and percentages (Excel stores both as plain numbers)."""

    def __init__(self) -> None:
        self.formats: dict[int, str] = {}
        self.cells: list[int] = []
        self.in_cells = False

    def start(self, tag: str, a: dict[str, str]) -> None:
        if tag == "numFmt":
            self.formats[int(a.get("numFmtId") or 0)] = a.get("formatCode", "")
        elif tag == "cellXfs":
            self.in_cells = True
        elif tag == "xf" and self.in_cells:
            self.cells.append(int(a.get("numFmtId") or 0))

    def end(self, tag: str) -> None:
        if tag == "cellXfs":
            self.in_cells = False

    def show(self, raw: str, style: int, base: dt.datetime) -> str:
        try:
            n = float(raw)
        except ValueError:
            return raw
        fid = self.cells[style] if 0 <= style < len(self.cells) else 0
        code = self.formats.get(fid, "")
        if fid in _DATE_IDS or (code and _is_date_format(code)):
            try:
                t = base + dt.timedelta(seconds=round(n * 86400))
            except (OverflowError, ValueError):
                return raw
            if 0 <= n < 1:
                return t.strftime("%H:%M")
            return t.strftime("%Y-%m-%d" if n == int(n) else "%Y-%m-%d %H:%M")
        if fid in (9, 10) or "%" in code:
            return f"{round(n * 100, 2):g}%"
        return str(int(n)) if n == int(n) and abs(n) < 1e15 else f"{n:.12g}"


def _one_line(s: str) -> str:
    return " ".join(s.split())


def _keep_lines(s: str) -> str:
    """A cell's text with its own line breaks (Excel writes them as `_x000D_` or a newline)."""
    return "\n".join(_one_line(x) for x in s.replace("_x000D_", "").splitlines()).strip()


class _Sheet:
    """The rows of a sheet that have something in them, at most `max_rows` and `max_chars`."""

    def __init__(
        self,
        strings: list[str],
        styles: _Styles,
        base: dt.datetime,
        max_rows: int = MAX_ROWS,
        max_chars: int = MAX_CHARS,
        tidy: Callable[[str], str] = _one_line,
    ) -> None:
        self.strings, self.styles, self.base = strings, styles, base
        self.max_rows, self.max_chars, self.tidy = max_rows, max_chars, tidy
        self.rows: list[list[str]] = []
        self.size = 0
        self.row: dict[int, str] = {}
        self.row_size = 0
        self.full = False  # stopped at max_chars: there may be more
        self.col = -1
        self.type, self.style = "", 0
        self.value: list[str] = []
        self.reading = False
        self.cut = False

    def start(self, tag: str, a: dict[str, str]) -> None:
        if tag == "row":
            self.row, self.col, self.row_size = {}, -1, 0
        elif tag == "c":
            letters = re.match(r"[A-Za-z]{1,3}", a.get("r", ""))
            n = 0
            for ch in letters.group(0).upper() if letters else "":
                n = n * 26 + ord(ch) - 64
            self.col = n - 1 if letters else self.col + 1
            self.type = a.get("t", "")
            self.style = int(a["s"]) if a.get("s", "").isdigit() else 0
            self.value = []
        elif tag in ("v", "t"):
            self.reading = True

    def text(self, s: str) -> None:
        if self.reading:
            self.value.append(s)

    def end(self, tag: str) -> None:
        if tag in ("v", "t"):
            self.reading = False
        elif tag == "c":
            v = self.shown("".join(self.value))
            if v and self.col >= MAX_COLS:
                self.cut = True
            elif v:
                self.row[self.col] = v
                self.row_size += len(v)
                # one shared text can fill many cells: stop inside the row, not after it
                if self.size + self.row_size > self.max_chars:
                    self.end("row")
        elif tag == "row" and self.row:
            if len(self.rows) >= self.max_rows:
                self.cut = True
                raise _Enough
            cells = [self.row.get(i, "") for i in range(max(self.row) + 1)]
            self.rows.append(cells)
            self.size += sum(map(len, cells)) + 3 * (len(cells) - 1)
            if self.size > self.max_chars:
                self.full = True
                raise _Enough

    def shown(self, raw: str) -> str:
        if self.type == "s":
            ok = raw.isdigit() and int(raw) < len(self.strings)
            return self.strings[int(raw)] if ok else ""
        if self.type == "b":
            return "Yes" if raw == "1" else "No"
        if self.type in ("str", "inlineStr", "e", "d"):
            return self.tidy(raw)
        return self.styles.show(raw, self.style, self.base) if raw else ""


class _Strings:
    """`xl/sharedStrings.xml`: one entry per <si>, phonetic hints (<rPh>) left out."""

    def __init__(self, tidy: Callable[[str], str] = _one_line) -> None:
        self.tidy = tidy
        self.all: list[str] = []
        self.cur: list[str] = []
        self.on = False
        self.hint = False

    def start(self, tag: str, a: dict[str, str]) -> None:
        if tag == "si":
            self.cur = []
        elif tag == "rPh":
            self.hint = True
        elif tag == "t":
            self.on = not self.hint

    def end(self, tag: str) -> None:
        if tag == "si":
            self.all.append(self.tidy("".join(self.cur)))
        elif tag == "rPh":
            self.hint = False
        elif tag == "t":
            self.on = False

    def text(self, s: str) -> None:
        if self.on:
            self.cur.append(s)


class _Book:
    """An .xlsx file: `shown` are its visible sheets (name, relation id)."""

    def __init__(self, data: bytes, tidy: Callable[[str], str] = _one_line) -> None:
        self.tidy = tidy
        z = self.z = _Zip(data, "Excel")
        book = z.read("xl/workbook.xml")
        if book is None:
            raise z.broken()
        sheets: list[tuple[str, str, bool]] = []  # name, relation id, hidden
        self.targets: dict[str, str] = {}
        self.base = dt.datetime(1899, 12, 30)

        def on_book(tag: str, a: dict[str, str]) -> None:
            if tag == "sheet":
                sheets.append((a.get("name", ""), a.get("id", ""), a.get("state", "") != ""
                               and a.get("state") != "visible"))  # fmt: skip
            elif tag == "workbookPr" and a.get("date1904") in ("1", "true"):
                self.base = dt.datetime(1904, 1, 1)

        def on_rel(tag: str, a: dict[str, str]) -> None:
            if tag == "Relationship":
                self.targets[a.get("Id", "")] = a.get("Target", "")

        def nothing(*_: object) -> None:
            return None

        _parse_part(z, book, on_book, nothing, nothing)
        if (rels := z.read("xl/_rels/workbook.xml.rels")) is not None:
            _parse_part(z, rels, on_rel, nothing, nothing)
        self.strings, self.styles = _Strings(tidy), _Styles()
        if (raw := z.read("xl/sharedStrings.xml")) is not None:
            strings = self.strings
            _parse_part(z, raw, strings.start, strings.end, strings.text)
        if (raw := z.read("xl/styles.xml")) is not None:
            _parse_part(z, raw, self.styles.start, self.styles.end, nothing)
        self.shown = [(name, rid) for name, rid, hidden in sheets if not hidden]
        self.hidden = len(sheets) - len(self.shown)

    def sheet(self, rid: str, max_rows: int = MAX_ROWS, max_chars: int = MAX_CHARS) -> _Sheet:
        sheet = _Sheet(
            self.strings.all, self.styles, self.base, max_rows, max_chars, tidy=self.tidy
        )
        target = self.targets.get(rid, "")
        part = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
        if (raw := self.z.read(part)) is not None:
            with contextlib.suppress(_Enough):
                _parse_part(self.z, raw, sheet.start, sheet.end, sheet.text)
        return sheet


def _xlsx(data: bytes, notes: list[str]) -> str:
    book = _Book(data)
    out: list[str] = []
    for name, rid in book.shown[:MAX_SHEETS]:
        sheet = book.sheet(rid)
        if sheet.rows:
            title = [f"## {name}"] if len(book.shown) > 1 else []
            out.append("\n".join([*title, *(" | ".join(r) for r in sheet.rows)]))
        if sheet.cut:
            notes.append(
                f"Sheet {name} is big: only its first {MAX_ROWS:,} rows and {MAX_COLS} columns"
                " were added."
            )
    if len(book.shown) > MAX_SHEETS:
        notes.append(f"Only the first {MAX_SHEETS} of {len(book.shown)} sheets were added.")
    if book.hidden:
        notes.append("Hidden sheets were left out.")
    return "\n\n".join(out)


def sheet_rows(data: bytes, max_rows: int, max_chars: int) -> tuple[list[list[str]], list[str]]:
    """The rows of an .xlsx file's first visible sheet that has any (line breaks in a cell are
    kept), and notes about what wasn't read. A caller that must know whether there was more asks
    for one row more than it needs."""
    book = _Book(data, tidy=_keep_lines)
    for name, rid in book.shown[:MAX_SHEETS]:
        sheet = book.sheet(rid, max_rows, max_chars)
        if sheet.rows:
            others = len(book.shown) - 1
            notes = [f"Only the sheet {name} was read."] if others else []
            if sheet.full:
                if len(sheet.rows) > 1:
                    sheet.rows.pop()  # it may be half a row
                notes.append(f"This is long: only its first {len(sheet.rows):,} rows were read.")
            return sheet.rows, notes
    return [], []


__all__ = [
    "KINDS",
    "MAX_BYTES",
    "MAX_CHARS",
    "FileProblem",
    "FileText",
    "read_file",
    "sheet_rows",
]
