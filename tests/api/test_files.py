"""POST /api/files/text and /api/files/docx: bytes in, text or a Word file out, nothing kept."""

from __future__ import annotations

import os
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
    assert r.status_code == 422 and r.json()["detail"].startswith("PDF files can't be read")
    big = c.post("/api/files/text", content=b"x" * (textfiles.MAX_BYTES + 5))
    assert big.status_code == 422 and "10 MB" in big.json()["detail"]


def test_docx_download(tmp_path: Path) -> None:
    c = client(tmp_path)
    r = c.post("/api/files/docx", json={"blocks": [{"t": "p", "runs": [{"text": "Hi"}]}]})
    assert r.status_code == 200 and r.content.startswith(b"PK")
    assert textfiles.read_file("a.docx", r.content).text == "Hi"
    assert c.post("/api/files/docx", json={"blocks": "x"}).status_code == 422


def test_needs_the_token(tmp_path: Path) -> None:
    c = client(tmp_path, token="not-a-real-token")
    assert c.post("/api/files/text", content=b"hi").status_code == 401
    assert c.post("/api/files/docx", json={"blocks": []}).status_code == 401
