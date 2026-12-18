"""Phase 71: the "Needs setup" Fix form tests a Jira / GitHub connection with typed values
(never saved by the test) against fake servers."""

from __future__ import annotations

import base64
import json
import socketserver
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentline import connections
from agentline.secrets import read_secrets

GOOD = "Basic " + base64.b64encode(b"me@example.com:test-token").decode()


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name, self.server_port = str(host), int(port)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        auth = self.headers.get("Authorization", "")
        if self.path == "/rest/api/3/myself":
            if auth == GOOD:
                self._send(200, {"accountId": "a1", "displayName": "Test Person"})
            else:
                self._send(401, {"errorMessages": ["no"]})
        elif self.path == "/user":
            if auth == "Bearer gh-test":
                self._send(200, {"login": "octo"})
            else:
                self._send(401, {"message": "Bad credentials"})
        else:
            self._send(404, {})


@pytest.fixture
def fake_api() -> Iterator[str]:
    srv = _Server(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "GITHUB_TOKEN", "GITHUB_API_URL"):
        monkeypatch.delenv(k, raising=False)


def test_jira_with_typed_values(fake_api: str) -> None:
    ok = connections.test(
        "jira",
        {"JIRA_BASE_URL": fake_api, "JIRA_EMAIL": "me@example.com", "JIRA_API_TOKEN": "test-token"},
    )
    assert ok == {"ok": True, "message": "Connected to Jira as Test Person."}
    bad = connections.test(
        "jira",
        {"JIRA_BASE_URL": fake_api, "JIRA_EMAIL": "me@example.com", "JIRA_API_TOKEN": "nope"},
    )
    assert not bad["ok"] and "didn't accept" in bad["error"]
    assert "nope" not in json.dumps(bad)
    missing = connections.test("jira", {"JIRA_BASE_URL": fake_api})
    assert not missing["ok"] and "API token" in missing["error"]
    scheme = connections.test("jira", {"JIRA_BASE_URL": "example.atlassian.net"})
    assert "https://" in scheme["error"]
    assert read_secrets() == {}  # typed values are never saved by a test


def test_github_and_the_api(fake_api: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from agentline import App
    from agentline.api import create_server
    from agentline.ledger import SqliteLedger

    monkeypatch.setenv("GITHUB_API_URL", fake_api)
    ledger = SqliteLedger(tmp_path / "l.db")
    try:
        server = create_server(App(ledger), [], pipelines_dir=tmp_path / "p", token="")
        with TestClient(server) as c:
            r = c.post("/api/connections/github/test", json={"values": {"GITHUB_TOKEN": "gh-test"}})
            assert r.json() == {"ok": True, "message": "Connected to GitHub as octo."}
            r = c.post("/api/connections/github/test", json={})
            assert r.json() == {"ok": False, "error": "Paste a GitHub token first."}
            assert c.post("/api/connections/slack/test", json={}).status_code == 404
    finally:
        ledger.close()
