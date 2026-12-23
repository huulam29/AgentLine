"""`agentline serve` on a port that another program uses: said before anything starts."""

from __future__ import annotations

import socket

import pytest

from agentline import paths
from agentline.cli.ports import port_problem
from tests.cli.helpers import Cli


def busy() -> socket.socket:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    return s


def test_a_used_port_names_a_free_one() -> None:
    with busy() as s:
        port = s.getsockname()[1]
        said = port_problem("127.0.0.1", port) or ""
    assert f"another program is using port {port}." in said and "agentline serve --port " in said
    assert port_problem("127.0.0.1", int(said.rsplit(" ", 1)[1])) is None
    assert port_problem("127.0.0.1", port) is None
    assert port_problem("127.0.0.1", 0) is None


def test_serve_stops_before_it_prints_a_link(cli: Cli) -> None:
    pytest.importorskip("uvicorn")
    with busy() as s:
        code, _, err = cli.run("serve", "--port", str(s.getsockname()[1]))
    assert code == 1 and "another program is using port" in err
    assert "#token=" not in err
    assert not (paths.home() / "engine.run.json").exists()  # not a crash at the next start
