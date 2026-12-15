"""A lost process cannot silently renew a physical measurement allowance."""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Target, UnresolvedMeasurement, journal
from librsi.errors import MeasurementStorageError
from librsi.identity import digest
from librsi.resources import BudgetExceeded, Cancelled, Ledger

_BILL = {"model_calls": 1, "tokens": 7, "cost_usd": 0.125}


def _calls(directory: Path) -> int:
    path = directory / "calls"
    return path.stat().st_size if path.exists() else 0


def _request(path: Path, cap: int = 9) -> dict[str, Any]:
    def evaluate(config, case, *, ledger):
        ledger.charge(**_BILL)
        with (path / "calls").open("ab") as stream:
            stream.write(b"x")
        return {"loss": 1 - config["offset"]}

    return dict(
        target=Target("sensor", {"offset": 0}, {"offset": [0, 1]}),
        evaluator=evaluate,
        objective="minimize loss",
        development_cases=[0, 1],
        qualification_cases=[2, 3],
        search="grid",
        transfer=False,
        budget=Budget(evaluations=4, compute_units=cap, max_cost_usd=1.125),
        run_id="trial",
    )


def _child(directory: Path, cap: int, committed: bool, compact: bool) -> None:
    record = journal.Journal.record

    def crash(run, key, value):
        if _calls(directory) == 3 and not committed:
            os._exit(73)
        record(run, key, value)
        if _calls(directory) == 3:
            os._exit(74)

    with patch.object(journal.Journal, "record", crash):
        RSI.open(directory, compact_checkpoints=compact).improve(**_request(directory, cap))


def _interrupt(
    directory: Path, *, cap: int = 9, committed: bool = False, compact: bool = False
) -> dict[str, Any]:
    child = get_context("spawn").Process(target=_child, args=(directory, cap, committed, compact))
    child.start()
    try:
        child.join(timeout=30)
        assert child.exitcode == (74 if committed else 73)
    finally:
        if child.is_alive():
            child.kill()
            child.join()
        child.close()
    assert _calls(directory) == 3
    assert not RSI.open(directory).history()
    return _request(directory, cap)


def _state(path: Path, count: int) -> dict[str, Any]:
    with closing(sqlite3.connect(path / "investigations.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM measurements").fetchone()[0] == count
        body, root = db.execute("SELECT body,root FROM runs").fetchone()
    state = json.loads(body)
    assert digest(state) == root
    return state


def test_hard_exit_requires_exact_receipt_and_new_paid_attempt(tmp_path: Path) -> None:
    args = _interrupt(tmp_path)
    client = RSI.open(tmp_path)
    target = args["target"]
    manifest = _state(tmp_path, 2)["ledger"]
    # A previous reader cannot silently reopen an incomplete invoice.
    with pytest.raises(ValueError, match="resource checkpoint"):
        Ledger.resume(manifest)
    prior = Ledger.resume(manifest["checkpoint"]).usage
    assert prior["compute_units"] == 3 and prior["model_calls"] == 2
    with pytest.raises(UnresolvedMeasurement) as first:
        client.improve(**args)
    with pytest.raises(UnresolvedMeasurement) as second:
        RSI.open(tmp_path).improve(**args)
    pending = first.value
    assert pending.run_id == "trial" and pending.stage == "development"
    assert pending.key == digest(["development", {"offset": 1}, 0])
    assert pending.operation_id == second.value.operation_id and _calls(tmp_path) == 3

    def settle(operation=pending.operation_id, bill=_BILL, owner=target):
        client.reconcile_measurement(owner, "trial", operation_id=operation, additional_usage=bill)

    with journal.owner(tmp_path, target.name), pytest.raises(RuntimeError, match="owns"):
        settle()
    with pytest.raises(ValueError, match="another target"):
        settle(owner=replace(target, version="2"))
    with pytest.raises(ValueError, match="matching unresolved"):
        settle(operation="unrelated")
    with pytest.raises(ValueError, match="only missing"):
        settle(bill={"operation_id": "collision"})
    with pytest.raises(ValueError, match="nonnegative"):
        settle(bill={"cost_usd": -1})
    settle()
    settle()
    with pytest.raises(ValueError, match="conflicting"):
        settle(bill={})
    assert _calls(tmp_path) == 3 and not client.history()
    result = client.improve(**args)
    assert result.disposition == "qualified"
    usage = result.resource_usage
    assert usage["compute_units"] == usage["model_calls"] == _calls(tmp_path) == 9
    assert usage["tokens"] == 63 and usage["cost_usd"] == 1.125 and usage["evaluations"] == 4
    settle()
    assert client.improve(**args) == result and _calls(tmp_path) == 9
    assert len(_state(tmp_path, 8)["measurement_receipts_v1"]) == 1


def test_hard_exit_cannot_renew_exhausted_compute(tmp_path: Path) -> None:
    args = _interrupt(tmp_path, cap=8)
    client = RSI.open(tmp_path)
    with pytest.raises(UnresolvedMeasurement) as pending:
        client.improve(**args)
    client.reconcile_measurement(
        args["target"], "trial", operation_id=pending.value.operation_id, additional_usage=_BILL
    )
    for _ in range(2):
        with pytest.raises(BudgetExceeded):
            client.improve(**args)
        assert _calls(tmp_path) == 8
    assert not client.history()
    assert Ledger.resume(_state(tmp_path, 7)["ledger"]).usage["compute_units"] == 8


def test_hard_exit_after_commit_replays_without_renewing_attempt(tmp_path: Path) -> None:
    args = _interrupt(tmp_path, cap=8, committed=True)
    paid = Ledger.resume(_state(tmp_path, 3)["ledger"]).usage
    assert paid["compute_units"] == paid["model_calls"] == 3
    result = RSI.open(tmp_path).improve(**args)
    assert result.disposition == "qualified"
    assert result.resource_usage["compute_units"] == _calls(tmp_path) == 8


def test_reconciliation_records_actual_overrun_and_revokes_authority(tmp_path: Path) -> None:
    args = _interrupt(tmp_path)
    client = RSI.open(tmp_path)
    with pytest.raises(UnresolvedMeasurement) as pending:
        client.improve(**args)
    with pytest.raises(BudgetExceeded, match="cost_usd"):
        client.reconcile_measurement(
            args["target"],
            "trial",
            operation_id=pending.value.operation_id,
            additional_usage={**_BILL, "cost_usd": 2},
        )
    account = Ledger.resume(_state(tmp_path, 2)["ledger"])
    assert account.usage["cost_usd"] == 2.25
    with pytest.raises(Cancelled):
        account.check()
    with pytest.raises(Cancelled):
        client.improve(**args)
    assert _calls(tmp_path) == 3


def test_reconciliation_cannot_restore_stale_authority(tmp_path: Path) -> None:
    args = _interrupt(tmp_path)
    client = RSI.open(tmp_path)
    with pytest.raises(UnresolvedMeasurement) as pending:
        client.improve(**args)
    client.maintain(
        target=args["target"],
        objective=args["objective"],
        evaluator=lambda config, case: {"loss": 1 - config["offset"]},
        policy=MaintenancePolicy([10, 11], now=1, context="new"),
    )
    client.reconcile_measurement(
        args["target"], "trial", operation_id=pending.value.operation_id, additional_usage=_BILL
    )
    with pytest.raises(ValueError, match="stale"):
        client.improve(**args)
    assert _calls(tmp_path) == 3 and not client.history()


def test_issue_failure_prevents_execution_and_releases_unused_charge(tmp_path: Path) -> None:
    args = _request(tmp_path, cap=8)
    with journal.owner(tmp_path, "sensor") as db:
        db.execute("""
            CREATE TRIGGER reject BEFORE UPDATE ON runs
            WHEN instr(NEW.body, '"issued_measurement_v1"') > 0
            BEGIN SELECT RAISE(ABORT, 'injected write failure'); END
        """)
    with pytest.raises(MeasurementStorageError, match="authorize measurement"):
        RSI.open(tmp_path).improve(**args)
    assert _calls(tmp_path) == 0
    assert Ledger.resume(_state(tmp_path, 0)["ledger"]).usage["compute_units"] == 0
    with journal.owner(tmp_path, "sensor") as db:
        db.execute("DROP TRIGGER reject")
    result = RSI.open(tmp_path).improve(**args)
    assert result.resource_usage["compute_units"] == _calls(tmp_path) == 8
