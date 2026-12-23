"""PDF files as text (spec 024): the PDFs here are written by hand, no real documents."""

from __future__ import annotations

import os
import time
import zlib

import pytest

from agentline import pdftext, textfiles


def pdf(pages: list[str], packed: bytes | None = None) -> bytes:
    """A small PDF with a line of Helvetica per line of text. `packed`: a ready content stream."""
    n = len(pages)
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {n} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, text in enumerate(pages):
        lines = "".join(
            f"({x.replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj 0 -14 Td "
            for x in text.split("\n")
        )
        raw = f"BT /F1 12 Tf 72 720 Td {lines}ET".encode("cp1252") if text else b""
        body = packed if packed is not None else zlib.compress(raw)
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * i} 0 R"
            " /Resources << /Font << /F1 3 0 R >> >> >>"
        )
        objs.append(
            f"<< /Length {len(body)} /Filter /FlateDecode >>\nstream\n".encode()
            + body
            + b"\nendstream"
        )
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        o = o.encode() if isinstance(o, str) else o
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{x:010d} 00000 n \n".encode() for x in at)
    return out + (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )


def test_the_text_of_each_page() -> None:
    data = pdf(["Offer for Zo\u00eb (draft)\nWe can deliver the re-\nport on Friday.", "Page two"])
    r = textfiles.read_file("offer.pdf", data)
    assert r.text == "Offer for Zo\u00eb (draft)\nWe can deliver the report on Friday.\n\nPage two"
    assert r.notes == [] and r.words == 13
    assert textfiles.read_file("offer.bin", data).text == r.text  # known by its bytes


def test_look_alike_letters_become_the_usual_ones() -> None:
    assert pdftext.tidy("\u2f47\u672c  of\ufb01ce") == "\u65e5\u672c office"
    assert pdftext.tidy("e-\nmail, A-\nB, 10-\n12") == "e-\nmail, A-\nB, 10-\n12"


def test_what_was_left_out_is_said() -> None:
    r = textfiles.read_file("a.pdf", pdf(["x"] * (pdftext.MAX_PAGES + 2)))
    assert r.notes == ["The PDF is long: only its first 300 of 302 pages were read."]
    long = pdf(["word " * 20_000] * 4)
    r = textfiles.read_file("a.pdf", long)
    assert len(r.text) <= textfiles.MAX_CHARS and r.notes[-1].startswith("The file is long")


@pytest.mark.parametrize(
    "data,why",
    [
        (pdf(["", ""]), "pictures of its pages"),
        (b"%PDF-1.7 and then nothing", "damaged"),
        (pdf(["a"]).replace(b"/Kids [4 0 R]", b"/Kids [2 0 R]"), "read"),  # a page tree in a loop
    ],
)
def test_problems_are_plain_sentences(data: bytes, why: str) -> None:
    with pytest.raises(textfiles.FileProblem, match=why):
        textfiles.read_file("a.pdf", data)


def test_a_password_says_so() -> None:
    import io

    from pypdf import PdfReader, PdfWriter

    w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf(["secret"]))))
    w.encrypt("open sesame", algorithm="RC4-128")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(textfiles.FileProblem, match="password"):
        textfiles.read_file("a.pdf", buf.getvalue())


def test_a_file_made_to_fill_memory_ends_in_a_sentence() -> None:
    bomb = zlib.compress(b"BT " + b" " * 400_000_000, 1)
    start = time.monotonic()
    with pytest.raises(textfiles.FileProblem):
        textfiles.read_file("a.pdf", pdf(["x"], packed=bomb))
    assert time.monotonic() - start < pdftext.TIMEOUT + 5


def test_a_slow_file_is_ended() -> None:
    with pytest.raises(pdftext.PdfProblem, match="too long"):
        pdftext.read_pdf(pdf(["x"]), timeout=0.001)


def test_the_child_gets_no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, str]] = []
    real = pdftext.subprocess.Popen

    def popen(*a: object, **kw: object) -> object:
        seen.append(kw["env"])  # type: ignore[arg-type]
        return real(*a, **kw)  # type: ignore[call-overload]

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-x")
    monkeypatch.setattr(pdftext.subprocess, "Popen", popen)
    pdftext.read_pdf(pdf(["x"]))
    assert "OPENROUTER_API_KEY" not in seen[0] and set(seen[0]) <= set(os.environ)


def test_without_the_library_the_old_sentence_stays(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdftext, "available", lambda: False)
    with pytest.raises(textfiles.FileProblem, match="can't be read here yet"):
        textfiles.read_file("a.pdf", pdf(["x"]))
