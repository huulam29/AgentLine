"""POST /api/files/text and /api/files/docx: bytes in, text or a Word file out, nothing kept."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, textfiles
from agentline.api.server import create_server


def client(tmp: Path, token: str | None = None) -> TestClient:
    (tmp / "pipelines").mkdir()
    app = App(SqliteLedger(tmp / "l.db"))
    return TestClient(create_server(app, [], pipelines_dir=tmp / "pipelines", token=token))


def test_text_comes_back_and_nothing_is_stored(tmp_path: Path) -> None:
    c = client(tmp_path)
    home = Path(os.environ["AGENTLINE_HOME"])
    before = sorted(home.rglob("*"))
    r = c.post(
        "/api/files/text",
        content="Réunion à 9h".encode(),
        headers={"X-File-Name": quote("../../été.txt")},
    )
    assert r.json() == {"name": "été.txt", "text": "Réunion à 9h", "words": 3, "notes": []}
    assert sorted(home.rglob("*")) == before


def test_problems_are_plain_sentences(tmp_path: Path) -> None:
    c = client(tmp_path)
    r = c.post("/api/files/text", content=b"%PDF-1.4", headers={"X-File-Name": "a.pdf"})
    assert r.status_code == 422 and r.json()["detail"].startswith("This PDF is damaged")
    big = c.post("/api/files/text", content=b"x" * (textfiles.MAX_BYTES + 5))
    assert big.status_code == 422 and "10 MB" in big.json()["detail"]


def test_docx_download(tmp_path: Path) -> None:
    c = client(tmp_path)
    r = c.post("/api/files/docx", json={"blocks": [{"t": "p", "runs": [{"text": "Hi"}]}]})
    assert r.status_code == 200 and r.content.startswith(b"PK")
    assert textfiles.read_file("a.docx", r.content).text == "Hi"
    assert c.post("/api/files/docx", json={"blocks": "x"}).status_code == 422


def test_a_word_file_for_each_in_a_zip(tmp_path: Path) -> None:
    c = client(tmp_path)
    text = {"t": "p", "runs": [{"text": "Hi"}]}
    names = ["Offer.pdf", "Offer.pdf", "../../x: a/b", "", "Rückfrage " + "x" * 90]
    body = {"documents": [{"name": n, "blocks": [text]} for n in names]}
    r = c.post("/api/files/docx-zip", json=body)
    assert r.status_code == 200, r.text
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        got = z.namelist()
        assert got[:4] == ["01 Offer.docx", "02 Offer.docx", "03 x a b.docx", "04 Document.docx"]
        assert got[4].startswith("05 Rückfrage xxx") and len(got[4]) < 80
        assert textfiles.read_file("a.docx", z.read(got[1])).text == "Hi"
    assert c.post("/api/files/docx-zip", json={"documents": []}).status_code == 422
    pages = c.post("/api/files/docx", json={"blocks": [text, {"t": "page"}, text]})
    with zipfile.ZipFile(io.BytesIO(pages.content)) as z:
        assert z.read("word/document.xml").count(b'<w:br w:type="page"/>') == 1


def test_needs_the_token(tmp_path: Path) -> None:
    c = client(tmp_path, token="not-a-real-token")
    assert c.post("/api/files/text", content=b"hi").status_code == 401
    assert c.post("/api/files/docx", json={"blocks": []}).status_code == 401
