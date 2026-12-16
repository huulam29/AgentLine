"""Host and Origin checks (phase 62): DNS rebinding and cross-site requests can't reach the
API; webhooks keep working behind a tunnel; people tokens and the shared token still work."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server, host_allowed, origin_allowed, split_host
from agentline.people import PeopleStore

TOKEN = "t" * 43


@pytest.mark.parametrize(
    ("host", "ok"),
    [
        ("127.0.0.1:8080", True),
        ("localhost:8080", True),
        ("[::1]:8080", True),
        ("192.168.1.4:8080", True),  # an IP literal: no DNS, no rebinding
        ("evil.example:8080", False),
        ("tunnel.example", True),
        ("", False),
    ],
)
def test_host_allowed(host: str, ok: bool) -> None:
    assert host_allowed(host, ["tunnel.example"]) is ok


def test_split_host_and_origin() -> None:
    assert split_host("[::1]:8080") == "::1" and split_host("Example.COM:1") == "example.com"
    host = "127.0.0.1:8080"
    assert origin_allowed("", host, [])
    assert origin_allowed("http://127.0.0.1:8080", host, [])
    assert origin_allowed("http://localhost:5173", host, [])  # the Vite dev server
    assert not origin_allowed("https://evil.example", host, [])
    assert not origin_allowed("null", host, [])
    assert origin_allowed("https://tunnel.example", host, ["tunnel.example"])


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = App(SqliteLedger(tmp_path / "l.db"))
    server = create_server(
        app, [], pipelines_dir=tmp_path / "p", token=TOKEN, allowed_hosts=["tunnel.example"]
    )
    return TestClient(server, base_url="http://127.0.0.1:8080")


def test_api_needs_the_token(client: TestClient) -> None:
    assert client.get("/api/runs").status_code == 401
    assert client.get("/api/runs", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
    _, person_token = PeopleStore().add("alice")
    assert (
        client.get("/api/runs", headers={"Authorization": f"Bearer {person_token}"}).status_code
        == 200
    )


def test_foreign_host_is_refused_but_webhooks_are_not(client: TestClient) -> None:
    auth = {"Authorization": f"Bearer {TOKEN}"}
    r = client.get("/api/runs", headers={**auth, "Host": "evil.example:8080"})
    assert r.status_code == 421 and "--allow-host" in r.json()["detail"]
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 421
    # webhooks have their own signature check and work behind a tunnel under any name
    r = client.post("/webhooks/github", headers={"Host": "abc.ngrok.example"}, content=b"{}")
    assert r.status_code != 421
    assert client.get("/healthz", headers={"Host": "abc.ngrok.example"}).status_code == 200


def test_cross_origin_api_requests_are_refused(client: TestClient) -> None:
    auth = {"Authorization": f"Bearer {TOKEN}"}
    r = client.get("/api/runs", headers={**auth, "Origin": "https://evil.example"})
    assert r.status_code == 403
    same = {**auth, "Origin": "http://127.0.0.1:8080"}
    assert client.get("/api/runs", headers=same).status_code == 200


def test_no_host_check_without_allowed_hosts(tmp_path: Path) -> None:
    app = App(SqliteLedger(tmp_path / "l.db"))
    c = TestClient(create_server(app, [], pipelines_dir=tmp_path / "p", token=TOKEN))
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert c.get("/api/runs", headers={**auth, "Host": "anything.example"}).status_code == 200


def test_favicon_is_never_a_404(tmp_path: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<html></html>")
    app = App(SqliteLedger(tmp_path / "l.db"))
    c = TestClient(create_server(app, [], pipelines_dir=tmp_path / "p", static_dir=static))
    assert c.get("/favicon.ico").status_code == 204
    (static / "favicon.svg").write_text("<svg/>")
    r = c.get("/favicon.ico")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
