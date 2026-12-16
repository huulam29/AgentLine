"""Nesting ledger transactions on one thread (phase 69): a read inside a write reuses the open
transaction, a write inside a write is a savepoint, a write inside a read is refused."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentline.ledger import SqliteLedger
from agentline.ledger.base import Run


def _run(i: str) -> Run:
    return Run(id=i, flow="f", flow_hash="h", payload={}, status="pending")


@pytest.fixture
def ledger(tmp_path: Path) -> SqliteLedger:
    return SqliteLedger(tmp_path / "l.db")


def test_read_inside_tx_sees_the_open_writes(ledger: SqliteLedger) -> None:
    with ledger.tx() as tx:
        tx.insert_run(_run("r1"))
        with ledger.read() as inner:
            assert inner.get_run("r1") is not None  # the same transaction
        tx.insert_run(_run("r2"))  # still writable afterwards
    with ledger.read() as tx:
        assert {r.id for r in tx.list_runs(None, 10)} == {"r1", "r2"}
        with ledger.read() as inner:  # read inside read
            assert inner.get_run("r2") is not None
    with ledger.tx() as tx:  # the connection is usable again
        tx.insert_run(_run("r3"))
    ledger.close()


def test_tx_inside_tx_is_a_savepoint(ledger: SqliteLedger) -> None:
    with ledger.tx() as tx:
        tx.insert_run(_run("a"))
        with pytest.raises(ValueError), ledger.tx() as inner:
            inner.insert_run(_run("b"))
            raise ValueError("undo only b")
        with ledger.tx() as inner:
            inner.insert_run(_run("c"))
    with ledger.read() as tx:
        assert {r.id for r in tx.list_runs(None, 10)} == {"a", "c"}
    ledger.close()


def test_an_error_in_the_outer_tx_rolls_back_the_nested_work(ledger: SqliteLedger) -> None:
    with pytest.raises(RuntimeError, match="boom"), ledger.tx() as tx:
        tx.insert_run(_run("a"))
        with ledger.tx() as inner:
            inner.insert_run(_run("b"))
        raise RuntimeError("boom")
    with ledger.read() as tx:
        assert tx.list_runs(None, 10) == []
    ledger.close()


def test_tx_inside_read_is_refused(ledger: SqliteLedger) -> None:
    refused = pytest.raises(RuntimeError, match=r"can.t write inside ledger\.read")
    with ledger.read(), refused, ledger.tx():
        pass
    with ledger.tx() as tx:
        tx.insert_run(_run("ok"))
    ledger.close()
