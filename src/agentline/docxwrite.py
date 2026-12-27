"""A small, valid Word file (.docx) from the blocks of a result (phase 83). Standard library only.

Blocks (from the web's Markdown reader, `web/src/lib/exports.ts`):
  {"t": "h", "level": 1-3, "runs": [run]}     {"t": "p", "runs": [run], "quote"?: true}
  {"t": "li", "ordered": bool, "depth": 0-3, "list": n, "start"?: 1, "runs": [run]}
  {"t": "table", "rows": [[[run], ...], ...]}  (the first row is the header)
  {"t": "code", "text": "..."}                (what follows {"t": "page"} starts a new page)
run: {"text": "...", "bold"?: true, "italic"?: true, "code"?: true}

Numbered lists get one numbering instance per `list`, so each starts at its own number.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any
from xml.sax.saxutils import escape

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_WIDTH = 9360  # text width in twentieths of a point: Letter with 1 inch margins

_TYPES = f"""{_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\
<Default Extension="xml" ContentType="application/xml"/>\
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>\
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>\
<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>\
</Types>"""  # noqa: E501
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
_RELS = (
    f'{_HEAD}<Relationships xmlns="{_PKG}">'
    f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
_DOC_RELS = (
    f'{_HEAD}<Relationships xmlns="{_PKG}">'
    f'<Relationship Id="rId1" Type="{_REL}/styles" Target="styles.xml"/>'
    f'<Relationship Id="rId2" Type="{_REL}/numbering" Target="numbering.xml"/>'
    "</Relationships>"
)


def _style(sid: str, name: str, ppr: str, rpr: str) -> str:
    return (
        f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/>'
        f'<w:basedOn w:val="Normal"/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>'
    )


_STYLES = (
    f"{_HEAD}<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>"
    '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/>'
    "</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>"
    '<w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    '</w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
    '<w:name w:val="Normal"/></w:style>'
    + "".join(
        _style(
            f"Heading{i}",
            f"heading {i}",
            f'<w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="{i - 1}"/>',
            f'<w:b/><w:sz w:val="{size}"/>',
        )
        for i, size in ((1, 32), (2, 26), (3, 23))
    )
    + _style("Quote", "Quote", '<w:ind w:left="480"/>', "<w:i/>")
    + "</w:styles>"
)


def _runs(runs: Any, bold: bool = False) -> str:
    out = []
    for r in runs if isinstance(runs, list) else []:
        if not isinstance(r, dict):
            continue
        props = "<w:b/>" if bold or r.get("bold") else ""
        props += "<w:i/>" if r.get("italic") else ""
        if r.get("code"):
            props = '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/>' + props
        lines = _ILLEGAL.sub("", str(r.get("text") or "")).split("\n")
        body = "<w:br/>".join(f'<w:t xml:space="preserve">{escape(x)}</w:t>' for x in lines)
        out.append(f"<w:r>{f'<w:rPr>{props}</w:rPr>' if props else ''}{body}</w:r>")
    return "".join(out)


def _p(content: str, ppr: str = "") -> str:
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{content}</w:p>"


def _int(v: Any, low: int, high: int) -> int:
    return max(low, min(high, v)) if isinstance(v, int) and not isinstance(v, bool) else low


def _table(rows: Any) -> str:
    rows = [r for r in rows if isinstance(r, list)] if isinstance(rows, list) else []
    cols = max((len(r) for r in rows), default=0)
    if not cols:
        return ""
    width = _WIDTH // cols
    border = "".join(
        f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        for s in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    grid = f'<w:gridCol w:w="{width}"/>' * cols
    out = [
        f'<w:tbl><w:tblPr><w:tblW w:w="{_WIDTH}" w:type="dxa"/>'
        f"<w:tblBorders>{border}</w:tblBorders></w:tblPr><w:tblGrid>{grid}</w:tblGrid>"
    ]
    for i, row in enumerate(rows):
        out.append("<w:tr>" + ("<w:trPr><w:tblHeader/></w:trPr>" if i == 0 else ""))
        for cell in [*row, *[[]] * (cols - len(row))]:
            out.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
                f"{_p(_runs(cell, bold=i == 0))}</w:tc>"
            )
        out.append("</w:tr>")
    return "".join(out) + "</w:tbl>" + _p("")


def _numbering(starts: list[int]) -> str:
    """Abstract list 0 is bullets, 1 is numbers; each numbered list is its own instance."""

    def levels(ordered: bool) -> str:
        return "".join(
            f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/>'
            f'<w:numFmt w:val="{"decimal" if ordered else "bullet"}"/>'
            f'<w:lvlText w:val="{f"%{i + 1}." if ordered else "•"}"/><w:lvlJc w:val="left"/>'
            f'<w:pPr><w:ind w:left="{480 * (i + 1)}" w:hanging="320"/></w:pPr></w:lvl>'
            for i in range(4)
        )

    nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(
        f'<w:num w:numId="{i + 2}"><w:abstractNumId w:val="1"/>'
        + "".join(
            f'<w:lvlOverride w:ilvl="{lv}"><w:startOverride w:val="{s if lv == 0 else 1}"/>'
            "</w:lvlOverride>"
            for lv in range(4)
        )
        + "</w:num>"
        for i, s in enumerate(starts)
    )
    return (
        f'{_HEAD}<w:numbering {W}><w:abstractNum w:abstractNumId="0">{levels(False)}'
        f'</w:abstractNum><w:abstractNum w:abstractNumId="1">{levels(True)}</w:abstractNum>'
        f"{nums}</w:numbering>"
    )


def write_docx(blocks: list[dict[str, Any]]) -> bytes:
    body: list[str] = []
    lists: dict[int, int] = {}  # the caller's list number -> our numbering instance
    starts: list[int] = []
    for b in blocks:
        t = b.get("t")
        if t == "h":
            body.append(_p(_runs(b.get("runs")),
                           f'<w:pStyle w:val="Heading{_int(b.get("level"), 1, 3)}"/>'))  # fmt: skip
        elif t == "li":
            num = 1
            if b.get("ordered"):
                key = _int(b.get("list"), 0, 10**9)
                if key not in lists:
                    starts.append(_int(b.get("start"), 0, 10**6))
                    lists[key] = len(starts) + 1
                num = lists[key]
            ppr = f'<w:ilvl w:val="{_int(b.get("depth"), 0, 3)}"/><w:numId w:val="{num}"/>'
            body.append(_p(_runs(b.get("runs")), f"<w:numPr>{ppr}</w:numPr>"))
        elif t == "table":
            body.append(_table(b.get("rows")))
        elif t == "page":
            body.append(_p('<w:r><w:br w:type="page"/></w:r>'))
        elif t == "code":
            body.append(_p(_runs([{"text": b.get("text"), "code": True}])))
        elif t == "p":
            ppr = '<w:pStyle w:val="Quote"/>' if b.get("quote") else ""
            body.append(_p(_runs(b.get("runs")), ppr))
    page = (
        '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720"'
        ' w:footer="720" w:gutter="0"/></w:sectPr>'
    )
    doc = f"{_HEAD}<w:document {W}><w:body>{''.join(body)}{page}</w:body></w:document>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in (
            ("[Content_Types].xml", _TYPES),
            ("_rels/.rels", _RELS),
            ("word/document.xml", doc),
            ("word/_rels/document.xml.rels", _DOC_RELS),
            ("word/styles.xml", _STYLES),
            ("word/numbering.xml", _numbering(starts)),
        ):
            z.writestr(name, text)
    return buf.getvalue()


def write_zip(documents: list[tuple[str, list[dict[str, Any]]]]) -> bytes:
    """A zip with a Word file per document: "01 Name.docx", so that they sort as given."""
    digits = max(2, len(str(len(documents))))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (name, blocks) in enumerate(documents, 1):
            clean = " ".join(re.sub(r"[^\w.,()&+-]+", " ", name).split())
            clean = re.sub(r"\.(docx?|pdf|txt|md|rtf|odt)$", "", clean, flags=re.I)[:60].strip(". ")
            z.writestr(f"{i:0{digits}d} {clean or 'Document'}.docx", write_docx(blocks))
    return buf.getvalue()


__all__ = ["write_docx", "write_zip"]
