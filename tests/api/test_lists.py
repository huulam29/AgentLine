"""Run a list: checks, the loop, limits, pausing by itself, the CSV (spec 021)."""

from __future__ import annotations

import asyncio
import csv
import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentline import App, SqliteLedger, costs, lists
from agentline.api.server import create_server
from agentline.live import LivePipelines

FORM = """\
version: 1
name: replies
start:
  fields:
    message: { label: Their message, kind: long, required: true }
    tone: { label: Tone, kind: choice, choices: [Friendly, Formal] }
nodes:
  write: { type: action, uses: shell.run, with: { cmd: "echo {{payload.tone}}" }, out: reply }
  approve: { type: gate, in: [reply], prompt: OK? }
edges:
  - write -> approve
"""
FAILS = """\
version: 1
name: fails
nodes:
  a:
    type: action
    uses: shell.run
    with: { cmd: "echo {{payload.x}} & exit 3" }
    max_attempts: 1
edges: []
"""
CHAT = """\
version: 1
name: talk
nodes:
  c: { type: chat, prompt: Ask what they need }
  a: { type: action, uses: shell.run, with: { cmd: "echo hi" } }
edges:
  - c -> a
"""
ROWS = [["Their message", "Tone"], ["It broke", "formal"], ["Thanks", ""], ["Hi", "Friendly"]]


@pytest.fixture
def c(tmp_path: Path) -> tuple[TestClient, App, Path]:
    root = tmp_path / "pipelines"
    root.mkdir()
    for name, text in (("replies", FORM), ("fails", FAILS), ("talk", CHAT)):
        (root / f"{name}.yaml").write_text(text)
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.redactor.add("MY_TOKEN", "correct-horse-battery")
    assert not LivePipelines(app, root, None).reload()["problems"]
    return TestClient(create_server(app, [], pipelines_dir=root)), app, root


def post(client: TestClient, path: str, body: dict[str, Any] | None = None, code: int = 200) -> Any:
    r = client.post(f"/api/lists{path}", json=body)
    assert r.status_code == code, r.text
    return r.json()


def work(app: App) -> None:
    asyncio.run(app.worker(poll_interval=0.01).run_until_idle())


def set_all(app: App, status: str, **more: Any) -> None:
    """Pretend every run of a list that is going ended (or waits)."""
    with app.ledger.tx() as tx:
        for r in tx.list_runs(None, 1000):
            if r.status == "pending":
                tx.update_run(r.id, status=status, **more)


BODY = {"pipeline": "replies", "rows": ROWS, "header": True}


def test_read_and_check(c: tuple[TestClient, App, Path]) -> None:
    client, _, _ = c
    r = client.post("/api/lists/read", content="Their message\tTone\nIt broke\tFormal\nOK\tbad")
    t = r.json()
    assert t["header"] and len(t["rows"]) == 3
    seen = post(client, "/check", {"pipeline": "replies", "rows": t["rows"], "header": True})
    assert seen["mapping"] == {"message": 0, "tone": 1}
    assert (seen["rows"], seen["ready"]) == (2, 1)
    assert seen["problems"] == [
        {"row": 2, "text": "Tone: \u201cbad\u201d isn't one of: Friendly, Formal."}
    ]
    assert seen["estimate"] is None and seen["stopped_by"] is None
    r = client.post("/api/lists/read", content=b"%PDF-", headers={"X-File-Name": "a.pdf"})
    assert r.status_code == 422


def test_what_cant_run_is_a_sentence(c: tuple[TestClient, App, Path]) -> None:
    client, _, _ = c
    assert "conversation" in post(client, "", {**BODY, "pipeline": "talk"}, 422)["detail"]
    assert "no pipeline" in post(client, "", {**BODY, "pipeline": "gone"}, 422)["detail"]
    many = {"pipeline": "replies", "rows": [["x"]] * 201}
    assert "at most 200" in post(client, "", many, 422)["detail"]
    none = {**BODY, "mapping": {"tone": 1}}
    assert "Their message" in post(client, "", none, 422)["detail"]
    bad = {**BODY, "rows": [*ROWS, ["", "Formal"]]}
    assert "row 4: Their message: this is empty." in post(client, "", bad, 422)["detail"]
    assert client.get("/api/lists").json()["lists"] == []


def test_start_works_through_the_rows(
    c: tuple[TestClient, App, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, app, _ = c
    body = {**BODY, "title": "June", "at_once": 2, "request_key": "k1"}
    first = post(client, "", body)
    assert post(client, "", body) == {"id": first["id"], "created": False}
    runner = lists.ListRunner(app)
    r = client.get(f"/api/lists/{first['id']}/together")
    assert r.status_code == 422 and "No row" in r.json()["detail"]
    assert runner.step() == 2 and runner.step() == 0  # two at a time
    work(app)  # both now wait for an approval, which takes no place
    assert runner.step() == 1
    work(app)
    v = client.get(f"/api/lists/{first['id']}").json()
    assert v["counts"] == {**dict.fromkeys(v["counts"], 0), "total": 3, "needs_you": 3}
    assert [w["row"] for w in v["waiting"]] == [1, 2, 3]
    assert v["rows"][0]["cells"] == ["It broke", "formal"] and v["title"] == "June"
    run = app.get_run(v["rows"][0]["run_id"])
    assert run is not None and run.payload == {"message": "It broke", "tone": "Formal"}
    assert app.get_run(v["rows"][1]["run_id"]).payload["tone"] == "Friendly"  # type: ignore[union-attr]
    r = client.post(f"/api/runs/{run.id}/approve", json={})
    assert r.status_code == 200, r.text
    work(app)
    text = client.get(f"/api/lists/{first['id']}/csv")
    assert "June.csv" in text.headers["content-disposition"]
    table = list(csv.reader(io.StringIO(text.text.lstrip("\ufeff"), newline="")))
    assert table[0][:3] == ["Their message", "Tone", "Status"] and "Stdout tail" in table[0]
    assert table[1][2] == "Done" and "Formal" in table[1][table[0].index("Stdout tail")]
    assert table[2][2] == "Waiting for you"
    got = client.get(f"/api/lists/{first['id']}/together").json()  # only what is finished
    assert (got["title"], got["results"], got["rows"]) == ("June", 1, 3)
    assert got["text"].startswith("# June\n\n## It broke\n\n### ") and "Formal" in got["text"]
    one = client.get(f"/api/lists/{first['id']}/results").json()
    assert (one["title"], [r["name"] for r in one["results"]]) == ("June", ["It broke"])
    assert "Formal" in one["results"][0]["value"]["stdout_tail"]
    monkeypatch.setattr(lists, "MAX_CHARS", 10)
    r2 = client.get(f"/api/lists/{first['id']}/together")
    assert r2.status_code == 422 and "too long together" in r2.json()["detail"]


def test_a_new_loop_goes_on_and_no_row_has_two_runs(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    post(client, "", {**BODY, "at_once": 1})
    for _ in range(6):  # every pass is a new process
        lists.ListRunner(app).step()
        set_all(app, "done")
    with app.ledger.read() as tx:
        keys = [r.dedupe_key for r in tx.list_runs(None, 100)]
    assert len(keys) == len(set(keys)) == 3


def test_leaving_out_bad_rows(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    body = {**BODY, "rows": [*ROWS, ["", "Formal"]], "leave_out": True, "at_once": 9}
    list_id = post(client, "", body)["id"]
    assert lists.ListRunner(app).step() == 3
    row = client.get(f"/api/lists/{list_id}").json()["rows"][3]
    assert (row["state"], row["note"], row["run_id"]) == (
        "left-out", "Their message: this is empty.", None,
    )  # fmt: skip


def test_pause_resume_stop(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    list_id = post(client, "", {**BODY, "at_once": 1})["id"]
    runner = lists.ListRunner(app)
    assert post(client, f"/{list_id}/pause")["state"] == "paused"
    assert runner.step() == 0
    assert post(client, f"/{list_id}/resume")["state"] == "active"
    assert runner.step() == 1
    v = post(client, f"/{list_id}/stop")
    assert (
        v["stopped"] and v["counts"]["left_out"] == 2 and v["state"] == "active"
    )  # one still runs
    set_all(app, "done")
    assert runner.step() == 0
    assert client.get("/api/lists").json()["lists"][0]["state"] == "stopped"
    post(client, f"/{list_id}/resume", code=422)
    post(client, f"/{list_id}/nonsense", code=404)
    post(client, "/l_none/pause", code=404)


def test_run_a_list_again(c: tuple[TestClient, App, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    client, app, _ = c
    # columns with other names, matched by hand, a row left out, one answer for all of them
    rows = [["What", "Who"], ["Friendly", "It broke"], ["", "Thanks"], ["loud", "Hi"]]
    body = {
        "pipeline": "replies", "title": "June", "rows": rows, "header": True, "leave_out": True,
        "mapping": {"message": 1, "tone": 0},
    }  # fmt: skip
    list_id = post(client, "", body)["id"]
    got = client.get(f"/api/lists/{list_id}/again").json()
    assert got == {
        "pipeline": "replies", "title": "June", "rows": rows, "shared": {},
        "mapping": {"message": 1, "tone": 0},
    }  # fmt: skip
    one = {"pipeline": "replies", "rows": [["A"], ["B"]], "shared": {"tone": "Formal"}}
    list_id = post(client, "", one)["id"]
    got = client.get(f"/api/lists/{list_id}/again").json()
    assert (got["mapping"], got["shared"]) == ({"message": 0}, {"tone": "Formal"})
    assert got["rows"] == [["Column 1"], ["A"], ["B"]]
    seen = post(client, "/check", {**got, "header": True})  # what the page does with it
    assert seen["ready"] == 2 and not seen["stopped_by"]
    monkeypatch.setattr(app, "flow_names", list)  # the pipeline was deleted
    r = client.get(f"/api/lists/{list_id}/again")
    assert r.status_code == 422 and "no pipeline" in r.json()["detail"]


def test_failures_in_a_row_pause_it_and_retry_goes_on(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    body = {"pipeline": "fails", "rows": [[str(i)] for i in range(8)], "at_once": 5}
    list_id = post(client, "", body)["id"]
    runner = lists.ListRunner(app)
    assert runner.step() == 5
    work(app)
    assert runner.step() == 0
    v = client.get(f"/api/lists/{list_id}").json()
    assert v["state"] == "paused" and v["paused_because"] == "failing" and "last 5" in v["note"]
    assert v["counts"]["failed"] == 5
    v = post(client, f"/{list_id}/retry")
    assert v["state"] == "active" and v["counts"]["queued"] == 8
    assert runner.step() == 5
    with app.ledger.read() as tx:
        assert len(tx.list_runs(None, 100)) == 5  # the same runs, retried
        assert [a.action for a in tx.list_audit()].count("retry") == 5


def test_no_new_row_while_one_waits_for_its_next_try(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    rows = [[str(i)] for i in range(6)]
    post(client, "", {"pipeline": "fails", "rows": rows, "at_once": 3})
    runner = lists.ListRunner(app)
    assert runner.step() == 3
    with app.ledger.tx() as tx:  # two are done; one had "too many requests" and tries again
        first, *others = [r.id for r in tx.list_runs(None, 10)]
        tx.update_run(first, status="failed")
        for r in others:
            tx.update_run(r, status="done")
    assert runner.step() == 0
    with app.ledger.tx() as tx:
        tx.update_run(first, status="running")
    assert runner.step() == 2


def test_a_used_up_budget_refuses_and_pauses(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    list_id = post(client, "", {**BODY, "at_once": 1})["id"]
    runner = lists.ListRunner(app)
    runner.step()
    with app.ledger.tx() as tx:
        run = tx.list_runs(None, 1)[0]
        tx.add_cost(run.id, tx.list_executions(run.id)[0].id, 1, 5.0, "")
    set_all(app, "done")
    costs.set_budget(4)
    assert runner.step() == 0
    v = client.get(f"/api/lists/{list_id}").json()
    assert v["paused_because"] == "budget" and "$5.00 of $4.00" in v["note"]
    assert "budget" in post(client, "", BODY, 422)["detail"]
    assert "budget" in post(client, "/check", BODY)["stopped_by"]
    costs.set_budget(100)
    post(client, f"/{list_id}/resume")
    assert runner.step() == 1


def test_a_deleted_pipeline_pauses_it(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    list_id = post(client, "", BODY)["id"]
    (c[2] / "replies.yaml").unlink()
    LivePipelines(app, c[2], None).reload()
    assert lists.ListRunner(app).step() == 0
    assert "isn't there any more" in client.get(f"/api/lists/{list_id}").json()["note"]


def test_estimate_needs_three_runs(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    for n in range(3):
        assert post(client, "/check", BODY)["estimate"] is None
        run_id = app.submit_sync("replies", {}).run_id
        with app.ledger.tx() as tx:
            tx.add_cost(run_id, tx.list_executions(run_id)[0].id, 1, 0.01 * (n + 1), "")
            tx.update_run(run_id, status="done")
    assert post(client, "/check", BODY)["estimate"] == {"usd": 0.06, "each": 0.02, "from_runs": 3}


def test_secrets_are_not_stored(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    secret = "correct-horse-battery"
    body = {**BODY, "rows": [["Their message"], [f"key {secret}"]], "title": secret}
    list_id = post(client, "", {**body, "shared": {"tone": "Formal"}})["id"]
    lists.ListRunner(app).step()
    assert secret not in client.get(f"/api/lists/{list_id}").text
    with app.ledger.read() as tx:
        assert secret not in str((tx.get_batch(list_id), tx.next_batch_row(list_id)))
        assert secret not in str(tx.list_runs(None, 5))


def test_a_list_is_one_entry_elsewhere(c: tuple[TestClient, App, Path]) -> None:
    client, app, _ = c
    list_id = post(client, "", {**BODY, "title": "June"})["id"]
    lists.ListRunner(app).step()
    work(app)
    rows = client.get("/api/runs/search").json()["runs"]
    assert {r["list"]["id"] for r in rows} == {list_id} and len(rows) == 3
    assert client.get("/api/runs/search", params={"lists": "apart"}).json()["runs"] == []
    asked = client.get("/api/approvals").json()
    asked = asked["approvals"] if isinstance(asked, dict) else asked
    assert sorted((a["list"]["title"], a["list"]["row"]) for a in asked) == [
        ("June", 1), ("June", 2), ("June", 3)
    ]  # fmt: skip
