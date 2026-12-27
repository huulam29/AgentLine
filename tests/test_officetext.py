"""PowerPoint, OpenDocument and RTF files (phase 137). The XML is what python-pptx, odfpy and
macOS write, cut down to the parts that are read."""

# ruff: noqa: E501, RUF001 - file formats as they are, and Cyrillic on purpose
from __future__ import annotations

import io
import random
import zipfile

import pytest

from agentline import tables
from agentline.textfiles import FileProblem, read_file


def packed(parts: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return out.getvalue()


P = 'xmlns:p="urn:p" xmlns:a="urn:a" xmlns:r="urn:r"'
RELS = '<Relationships xmlns="urn:rels">{}</Relationships>'


def rel(rid: str, kind: str, target: str) -> str:
    return f'<Relationship Id="{rid}" Type="http://x/relationships/{kind}" Target="{target}"/>'


def shape(kind: str, *lines: str) -> str:
    text = "".join(f"<a:p><a:r><a:t>{x}</a:t></a:r></a:p>" for x in lines)
    return f'<p:sp><p:nvPr><p:ph type="{kind}"/></p:nvPr><p:txBody>{text}</p:txBody></p:sp>'


def slides() -> bytes:
    table = (
        "<p:graphicFrame><a:tbl><a:tr><a:tc><a:p><a:r><a:t>Bread</a:t></a:r></a:p></a:tc>"
        "<a:tc><a:p><a:r><a:t>3.20</a:t></a:r></a:p></a:tc></a:tr></a:tbl></p:graphicFrame>"
    )
    return packed(
        {
            "ppt/presentation.xml": f'<p:presentation {P}><p:sldIdLst><p:sldId r:id="rId8" id="257"/>'
            '<p:sldId id="256" r:id="rId7"/><p:sldId id="258" r:id="rId9"/></p:sldIdLst></p:presentation>',
            "ppt/_rels/presentation.xml.rels": RELS.format(
                rel("rId7", "slide", "slides/slide1.xml")
                + rel("rId8", "slide", "/ppt/slides/slide2.xml")
                + rel("rId9", "slide", "slides/slide3.xml")
            ),
            "ppt/slides/slide1.xml": f"<p:sld {P}>{shape('title', 'Plan')}{shape('body', 'Grow', 'Hire')}"
            f"{shape('sldNum', '1')}</p:sld>",
            "ppt/slides/_rels/slide1.xml.rels": RELS.format(
                rel("rId1", "notesSlide", "../notesSlides/n1.xml")
            ),
            "ppt/notesSlides/n1.xml": f"<p:notes {P}>{shape('body', 'Say it slowly')}{shape('sldNum', '1')}</p:notes>",
            "ppt/slides/slide2.xml": f"<p:sld {P}>{shape('ctrTitle', 'Costs')}{table}</p:sld>",
            "ppt/slides/slide3.xml": f'<p:sld {P} show="0">{shape("title", "Secret")}</p:sld>',
        }
    )


def test_slides_in_the_order_they_are_shown() -> None:
    got = read_file("talk.pptx", slides())
    assert got.text == (
        "## Slide 1: Costs\nBread | 3.20\n\n## Slide 2: Plan\nGrow\nHire\nNotes: Say it slowly"
    )
    assert got.notes == ["Hidden slides were left out."]


OFFICE = 'xmlns:office="urn:o" xmlns:table="urn:t" xmlns:text="urn:x" xmlns:style="urn:s" xmlns:draw="urn:d"'


def odf(body: str) -> bytes:
    return packed(
        {"content.xml": f"<office:document-content {OFFICE}>{body}</office:document-content>"}
    )


def test_open_document_text() -> None:
    got = read_file(
        "a.odt",
        odf(
            '<text:tracked-changes><text:p>gone</text:p></text:tracked-changes><text:h text:outline-level="2">Trip</text:h>'
            '<text:p>Two<text:s text:c="2"/>days<text:line-break/>in <text:span>May</text:span></text:p>'
            "<text:list><text:list-item><text:p>Pack</text:p></text:list-item></text:list>"
            "<table:table><table:table-row><table:table-cell><text:p>Bus</text:p></table:table-cell>"
            "<table:table-cell><text:p>9</text:p></table:table-cell></table:table-row></table:table>"
        ),
    )
    assert got.text == "## Trip\nTwo  days\nin May\n- Pack\nBus | 9"


def sheet(name: str, *rows: list[str], style: str = "ta1") -> str:
    out = ""
    for r in rows:
        cells = "".join(f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" for c in r)
        out += f'<table:table-row>{cells}<table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
    return (
        f'<table:table table:name="{name}" table:style-name="{style}">{out}'
        '<table:table-row table:number-rows-repeated="1000000"><table:table-cell/></table:table-row></table:table>'
    )


HIDE = '<style:style style:name="ta2"><style:table-properties table:display="false"/></style:style>'


def test_open_document_sheets_and_a_list_from_one() -> None:
    data = odf(
        HIDE
        + sheet("People", ["Name", "Age"], ["Ana", "31"], ["", "7"])
        + sheet("Old", ["secret"], style="ta2")
        + sheet("More", ["x"])
    )
    got = read_file("a.ods", data)
    assert got.text == "## People\nName | Age\nAna | 31\n | 7\n\n## More\nx"
    assert got.notes == ["Hidden sheets were left out."]
    rows = tables.read_rows("a.ods", data)
    assert rows.rows == [["Name", "Age"], ["Ana", "31"], ["", "7"]]
    assert rows.notes == ["Only the sheet People was read."]


def test_a_row_repeated_a_million_times_is_cut() -> None:
    row = (
        '<table:table-row table:number-rows-repeated="1000000"><table:table-cell'
        ' table:number-columns-repeated="16384"><text:p>x</text:p></table:table-cell></table:table-row>'
    )
    got = read_file("a.ods", odf(f'<table:table table:name="S">{row}</table:table>'))
    assert len(got.text) <= 200_000 and "is big" in got.notes[0]


def test_a_password_is_said() -> None:
    data = packed({"content.xml": "x", "META-INF/manifest.xml": "<m:encryption-data/>"})
    with pytest.raises(FileProblem, match="password"):
        read_file("a.odt", data)


RTF = rb"""{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0\fnil\fcharset0 Arial;}{\f1\fnil\fcharset204 Arial Cyr;}}
{\colortbl;\red255\green0\blue0;}{\*\generator Riched20;}{\info{\title hidden}}{\header top}
\pard\b R\'e9union\b0\par
{\field{\*\fldinst{HYPERLINK "https://x.test"}}{\fldrslt a link}} \u26085?\u-10179?\u-8704? \{ok\}\par
{\f1 \'cf\'f0\'e8}\par{\listtext\bullet\tab}One\par
{\deleted old}{\v hidden}new\par\trowd\intbl Bread\cell 3,20 \'80\cell\row{\pict\bin4 }}}}end\par}"""


def test_rtf() -> None:
    want = "Réunion\na link 日😀 {ok}\nПри\n- One\nnew\nBread | 3,20 €"
    assert read_file("a.rtf", RTF).text.startswith(want)
    assert read_file("letter.doc", RTF).text.startswith("Réunion")  # often called .doc
    with pytest.raises(FileProblem, match="isn't really an RTF"):
        read_file("a.rtf", b"plain words")


def test_damaged_files_give_a_sentence_and_never_an_error() -> None:
    rnd = random.Random(7)
    good = {"a.rtf": RTF, "a.pptx": slides(), "a.ods": odf(sheet("S", ["a", "b"]))}
    for name, data in good.items():
        for _ in range(300):
            bad = bytearray(data)
            for _ in range(rnd.randint(1, 6)):
                bad[rnd.randrange(len(bad))] = rnd.randrange(256)
            try:
                read_file(name, bytes(bad[: rnd.randint(20, len(bad))]))
            except FileProblem as e:
                assert str(e).endswith((".", '"'))
    with pytest.raises(FileProblem, match="damaged"):
        read_file("a.rtf", b"{\\rtf1 " + b"{" * 100_000)


@pytest.mark.parametrize("name", ["a.pptx", "a.odt", "a.ods", "a.odp"])
def test_xml_with_a_dtd_is_refused(name: str) -> None:
    evil = '<!DOCTYPE a [<!ENTITY b "bb">]><a>&b;</a>'
    with pytest.raises(FileProblem, match="aren't safe"):
        read_file(name, packed({"content.xml": evil, "ppt/presentation.xml": evil}))
