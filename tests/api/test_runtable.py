"""Several runs' results as one spreadsheet (spec 037)."""

from __future__ import annotations

import asyncio
import csv
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger
from agentline.api.server import create_server
from agentline.builtins import default_registry
from agentline.pipeline import build_pipeline, parse_spec
from agentline.registry import RunRequest, RunResult

SCHEMA = (
    "{properties: {title: {type: string}, points: {}, receipts: {items: "
    "{properties: {seller: {}, amount: {}}}}}}"
)


class Fake:
    name = "fake"
    output: Any = None

    async def run(self, req: RunRequest) -> RunResult:
        if self.output is None:
            raise ValueError("no")
        return RunResult(output=self.output)


class World:
    def __init__(self, tmp: Path) -> None:
        self.app = App(SqliteLedger(tmp / "l.db"), backoff_base=0)
        self.fake = Fake()
        registry = default_registry()
        registry.add_runner(self.fake)
        for name in ("receipts", "notes"):
            step = (
                "{ type: agent, runner: fake, prompt: go, max_attempts: 1, output_schema: SCHEMA }"
            )
            step = step.replace("SCHEMA", SCHEMA)
            text = f"version: 1\nname: {name}\nnodes:\n  a: {step}\n"
            self.app.register_pipeline(build_pipeline(parse_spec(text), registry))
        (tmp / "p").mkdir()
        self.client = TestClient(create_server(self.app, [], pipelines_dir=tmp / "p", token=""))

    def run(self, output: Any, flow: str = "receipts") -> str:
        self.fake.output = output
        run = str(
            self.app.submit_sync(
                flow, {"title": output["title"] if isinstance(output, dict) else "x"}
            ).run_id
        )
        asyncio.run(self.app.worker(concurrency=1).run_until_idle())
        return run

    def table(self, *runs: str) -> tuple[list[list[str]], dict[str, Any]]:
        r = self.client.post("/api/runs/table", json={"runs": list(runs)})
        assert r.status_code == 200, r.text
        return list(csv.reader(io.StringIO(r.json()["csv"].lstrip("\ufeff")))), r.json()


@pytest.fixture
def w(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    yield world
    world.app.ledger.close()


def receipts(title: str, *amounts: str) -> dict[str, Any]:
    return {"title": title, "receipts": [{"seller": "A", "amount": a} for a in amounts]}


def test_tables_of_the_same_kind_are_joined(w: World) -> None:
    a, none, b = (
        w.run(receipts("March", "1.50", "2")),
        w.run(receipts("April")),
        w.run({"title": "May", "receipts": [{"seller": "=B()", "tax_paid": None}]}),
    )
    rows, got = w.table(b, a, none, a)
    assert rows[0] == ["Run", "Started", "Seller", "Amount", "Tax paid"]
    assert [[r[0], *r[2:]] for r in rows[1:]] == [
        ["March", "A", "1.50", ""],
        ["March", "A", "2", ""],
        ["May", "'=B()", "", ""],
    ]
    assert (got["name"], got["left_out"]) == ("Receipts", 0)


def test_other_results_are_one_row_each(w: World) -> None:
    a = w.run({"title": "One", "points": ["x", "y"]})
    b = w.run(receipts("Two", "3"), "notes")
    c = w.run("Only text")
    rows, got = w.table(a, b, c)
    assert rows[0] == ["Run", "Pipeline", "Started", "Title", "Points", "Receipts", "Result"]
    assert [r[1] for r in rows[1:]] == ["Receipts", "Notes", "Receipts"]
    assert rows[1][4] == "x\ny" and '"amount": "3"' in rows[2][5] and rows[3][6] == "Only text"
    assert got["name"] == "Results"


def test_runs_without_a_result_are_counted(w: World) -> None:
    good, bad = w.run({"title": "One"}), w.run(None)
    assert w.table(good, bad, "gone")[1]["left_out"] == 2
    many = [str(i) for i in range(501)]
    for ids, why in (([bad], "None of these"), ([], "Tick"), (many, "500")):
        r = w.client.post("/api/runs/table", json={"runs": ids})
        assert r.status_code == 422 and why in r.json()["detail"]
