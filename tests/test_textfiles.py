"""Reading dropped files (agentline.textfiles) and writing Word files (agentline.docxwrite)."""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from agentline import textfiles
from agentline.docxwrite import write_docx
from agentline.textfiles import FileProblem, read_file

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def office(parts: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return buf.getvalue()


def docx(body: str) -> bytes:
    return office({"word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"})


def para(text: str, props: str = "") -> str:
    return f"<w:p><w:pPr>{props}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"


def problem(name: str, data: bytes) -> str:
    with pytest.raises(FileProblem) as e:
        read_file(name, data)
    text = str(e.value)
    assert text.endswith(".") and "Error" not in text and "Traceback" not in text
    return text


@pytest.mark.parametrize(
    ("name", "data", "text"),
    [
        ("a.txt", "Café at 3\r\nBring cake  \n\n\n\nBye".encode(), "Café at 3\nBring cake\n\nBye"),
        ("a.md", b"\xef\xbb\xbf# Hi", "# Hi"),
        ("a.csv", "name,note\nZoë,ok".encode("utf-16"), "name,note\nZoë,ok"),
        ("a.TXT", "naïve “quote”".encode("cp1252"), "naïve “quote”"),
        ("notes", b"no ending", "no ending"),
        ("a.json", b'{"a": 1}', '{"a": 1}'),
        ("a.py", b"print(1)", "print(1)"),
    ],
)
def test_plain_text(name: str, data: bytes, text: str) -> None:
    assert read_file(name, data).text == text


def test_word_count() -> None:
    assert read_file("a.txt", b"It's 3.5 well-known words").words == 4


def test_html_keeps_the_text_people_see() -> None:
    page = b"""<html><head><title>T</title><style>p{}</style></head><body><h1>Plan &amp; notes</h1>
    <script>alert(1)</script><p>Meet   at <b>nine</b>.<br>Bring tea.</p>
    <ul><li>One</li><li>Two</li></ul>
    <table><tr><th>Who</th><th>What</th></tr><tr><td>Ana</td><td>Cake</td></tr></table></body>"""
    text = read_file("p.html", page).text
    assert text.startswith("Plan & notes\n\nMeet at nine.\nBring tea.\n")
    assert "- One\n- Two" in text and "Who | What\nAna | Cake" in text
    assert "alert" not in text and "p{}" not in text


def test_docx_paragraphs_lists_tables_and_tracked_changes() -> None:
    cell = lambda t: f"<w:tc>{para(t)}</w:tc>"  # noqa: E731
    text = read_file(
        "notes.docx",
        docx(
            para("Kickoff", '<w:pStyle w:val="Heading2"/>')
            + para("First", "<w:numPr/>")
            + "<w:p><w:r><w:t>Meet </w:t></w:r><w:del><w:r><w:delText>Monday</w:delText></w:r>"
            "</w:del><w:ins><w:r><w:t>Tuesday</w:t></w:r></w:ins></w:p>"
            + f"<w:tbl><w:tr>{cell('Who')}{cell('What')}</w:tr>"
            f"<w:tr>{cell('Ana')}{cell('Cake')}</w:tr></w:tbl>"
        ),
    ).text
    assert text == "## Kickoff\n- First\nMeet Tuesday\nWho | What\nAna | Cake"


def xlsx(sheet: str, extra: dict[str, str] | None = None) -> bytes:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    return office(
        {
            "xl/workbook.xml": f"<workbook {ns} {r}><sheets>"
            '<sheet name="Plan" sheetId="1" r:id="r1"/>'
            '<sheet name="Pay" sheetId="2" state="hidden" r:id="r2"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships xmlns="x">'
            '<Relationship Id="r1" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="r2" Target="worksheets/sheet2.xml"/></Relationships>',
            "xl/sharedStrings.xml": f"<sst {ns}><si><t>Item</t></si>"
            "<si><r><t>Win</t></r><r><t>ter</t></r></si></sst>",
            "xl/styles.xml": f'<styleSheet {ns}><numFmts><numFmt numFmtId="170"'
            ' formatCode="dd/mm/yyyy"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="170"/>'
            '<xf numFmtId="9"/></cellXfs></styleSheet>',
            "xl/worksheets/sheet1.xml": f"<worksheet {ns}><sheetData>{sheet}</sheetData>"
            "</worksheet>",
            "xl/worksheets/sheet2.xml": f"<worksheet {ns}><sheetData><row><c><v>99999</v></c></row>"
            "</sheetData></worksheet>",
            **(extra or {}),
        }
    )


def test_xlsx_reads_strings_dates_percentages_and_skips_hidden_sheets() -> None:
    r = read_file(
        "plan.xlsx",
        xlsx(
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>Due</t></is></c>'
            '</row><row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" s="2"><v>0.185</v></c>'
            '<c r="C2" s="1"><v>46000</v></c><c r="D2"><v>12.50</v></c><c r="E2" t="b"><v>1</v></c>'
            "</row>"
        ),
    )
    assert r.text == "Item |  | Due\nWinter | 18.5% | 2025-12-09 | 12.5 | Yes"
    assert r.notes == ["Hidden sheets were left out."]


def test_xlsx_cuts_a_huge_sheet_and_says_so() -> None:
    rows = "".join(f"<row><c><v>{i}</v></c></row>" for i in range(2500))
    r = read_file("big.xlsx", xlsx(rows))
    assert len(r.text.splitlines()) == textfiles.MAX_ROWS
    assert any("only its first 2,000 rows" in n for n in r.notes)


def test_eml_headers_body_and_attachment_names() -> None:
    raw = (
        "From: Ana <ana@example.com>\r\nTo: bo@example.com\r\nSubject: =?utf-8?q?Caf=C3=A9?=\r\n"
        "Date: Mon, 5 Oct 2026 10:00:00 +0000\r\nMIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="b"\r\n\r\n--b\r\nContent-Type: text/html\r\n\r\n'
        "<p>Hello <b>Bo</b></p>\r\n--b\r\nContent-Type: application/pdf\r\n"
        'Content-Disposition: attachment; filename="offer.pdf"\r\n\r\nxx\r\n--b--\r\n'
    )
    r = read_file("m.eml", raw.encode())
    assert "Subject: Café" in r.text and r.text.endswith("Hello Bo")
    assert r.notes == ["Attachments aren't included: offer.pdf."]


def test_files_that_cannot_be_read_say_what_to_do() -> None:
    assert "PDF" in problem("a.pdf", b"%PDF-1.7 x") and "PDF" in problem("a.txt", b"%PDF-1.7 x")
    assert ".docx" in problem("a.doc", b"\xd0\xcf\x11\xe0abc")
    assert "password" in problem("a.docx", b"\xd0\xcf\x11\xe0abc")
    assert "Pictures" in problem("a.png", b"\x89PNG\r\n")
    assert "empty" in problem("a.txt", b"  \n")
    assert "damaged" in problem("a.docx", b"not a zip")
    assert "damaged" in problem("a.docx", office({"other.xml": "<a/>"}))
    assert "damaged" in problem("a.docx", office({"word/document.xml": "<a><b></a>"}))
    nonsense = {"xl/styles.xml": '<x><cellXfs><xf numFmtId="z"/></cellXfs></x>'}
    assert "damaged" in problem("a.xlsx", xlsx("", nonsense))
    assert "text file" in problem("a.txt", b"ab\x00\x01cd")
    assert "can't be read" in problem("a.bin", b"\x00\xff\xfe\x01" * 9)
    assert "No text" in problem("a.docx", docx(""))
    assert "10 MB" in problem("a.txt", b"x" * (textfiles.MAX_BYTES + 1))


def test_zip_bomb_and_xml_entities_are_refused_fast() -> None:
    start = time.time()
    bomb = office({"word/document.xml": b"<a>" + b" " * (60 * 1024 * 1024)})
    assert len(bomb) < 1024 * 1024
    assert "too big" in problem("a.docx", bomb)
    laughs = (
        '<!DOCTYPE x [<!ENTITY a "ha"><!ENTITY b "&a;&a;&a;">]><w:document ' + W + ">"
        "<w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>"
    )
    for data in (laughs.encode(), laughs.encode("utf-16")):
        assert "safe" in problem("a.docx", office({"word/document.xml": data}))
    outside = '<!DOCTYPE x SYSTEM "file:///etc/passwd"><x/>'
    assert "safe" in problem("a.docx", office({"word/document.xml": outside}))
    many = office({f"p{i}": "" for i in range(textfiles.MAX_ENTRIES + 1)})
    assert "damaged" in problem("a.xlsx", many)
    assert time.time() - start < 10


def test_long_text_is_cut_with_a_note() -> None:
    r = read_file("a.txt", b"word word\n" * 30_000)
    assert len(r.text) <= textfiles.MAX_CHARS and "200,000 characters" in r.notes[0]
    r = read_file("a.docx", docx(para("word " * 100) * 1000))
    assert len(r.text) <= textfiles.MAX_CHARS and r.notes


# -- writing ------------------------------------------------------------------------------------
BLOCKS = [
    {"t": "h", "level": 1, "runs": [{"text": "Tasks & dates"}]},
    {"t": "p", "runs": [{"text": "Ana "}, {"text": "must", "bold": True}, {"text": " <go>\x07"}]},
    {"t": "li", "ordered": True, "list": 1, "start": 3, "depth": 0, "runs": [{"text": "Third"}]},
    {"t": "li", "ordered": False, "list": 2, "depth": 1, "runs": [{"text": "Dot"}]},
    {"t": "table", "rows": [[[{"text": "Who"}], [{"text": "What"}]], [[{"text": "Ana"}]]]},
    {"t": "code", "text": "a\n  b"},
    {"t": "p", "quote": True, "runs": [{"text": "Said"}]},
    {"t": "nonsense"},
]


def test_docx_round_trips_through_our_own_reader() -> None:
    text = read_file("out.docx", write_docx(BLOCKS)).text
    assert text.startswith("# Tasks & dates\nAna must <go>\n- Third\n- Dot\nWho | What\nAna |")
    assert "a\n  b" in text and text.endswith("Said")


def test_docx_survives_wrong_shapes() -> None:
    odd = [{"t": "table", "rows": "x"}, {"t": "h", "level": "9", "runs": None}, {}, {"t": "li"}]
    assert write_docx(odd).startswith(b"PK")


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("textutil"), reason="macOS only")
def test_docx_opens_with_textutil(tmp_path: Path) -> None:
    f = tmp_path / "out.docx"
    f.write_bytes(write_docx(BLOCKS))
    out = subprocess.run(
        ["textutil", "-convert", "txt", "-stdout", str(f)], capture_output=True, text=True
    )
    assert out.returncode == 0
    for part in ("Tasks & dates", "Ana must <go>", "Third", "Who", "Said"):
        assert part in out.stdout, out.stdout


def test_one_long_shared_text_in_many_cells_stays_small() -> None:
    """2 MB of text in 50 cells of 40 rows would be 4 GB when every cell got its own copy."""
    big = "a" * 2_000_000
    row = "<row>" + '<c t="s"><v>0</v></c>' * 50 + "</row>"
    data = xlsx(row * 40, {"xl/sharedStrings.xml": f"<sst><si><t>{big}</t></si></sst>"})
    r = read_file("a.xlsx", data)
    assert len(r.text) <= textfiles.MAX_CHARS and "is long" in r.notes[-1]
    rows, _ = textfiles.sheet_rows(data, 100, 200_000)
    assert sum(len(c) for x in rows for c in x) <= len(big)


def test_a_list_cut_by_its_size_says_so() -> None:
    cell = '<c t="inlineStr"><is><t>' + "word " * 200 + "</t></is></c>"
    rows, notes = textfiles.sheet_rows(xlsx(f"<row>{cell}</row>" * 30), 100, 10_000)
    assert len(rows) == 10 and "only its first 10 rows were read" in notes[-1]
