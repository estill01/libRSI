"""Forced exits at the monitoring and selector callback boundaries."""

import json
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import pytest

from examples.strategy_reuse import investigation, populate
from librsi.autonomous import (
    RSI,
    Budget,
    MaintenancePolicy,
    Objective,
    Target,
    UnresolvedEvaluation,
    UnresolvedMeasurement,
    UnresolvedMonitoring,
)
from librsi.identity import canonical_json, digest
from librsi.recursion import RecursionPolicy
from librsi.resources import BudgetExceeded, Cancelled, Ledger

_BILL = {"model_calls": 1, "cost_usd": 0.125}
_EXIT_AT = {"monitor": 1, "selector": 4, "context": 9}


def _target(kind: str) -> Target:
    if kind == "context":
        return investigation("trial")["target"]
    return Target("predict", {"x": 0}, {"x": list(range(10))}, family="lab")


def _invoke(path: Path, kind: str, cap: int, *, crash: bool = False) -> Any:
    client = RSI.open(path)
    log = path / "physical"

    def evaluate(config, case, *, ledger):
        ledger.charge(**_BILL)
        with log.open("ab") as stream:
            stream.write(b"x")
        if crash and log.stat().st_size == _EXIT_AT[kind]:
            os._exit(73)
        if kind == "context":
            return {"punctual": float(config["wait"] == 0)}
        return {"quality": float(config["x"] in (1, 2))}

    target = _target(kind)
    goal = Objective(maximize="quality")
    budget = Budget(
        evaluations={"monitor": 1, "selector": 32, "context": 80}[kind],
        model_calls=cap,
        max_cost_usd=cap * 0.125,
        compute_units=3 if kind == "monitor" else None,
    )
    if kind == "monitor":
        return client.maintain(
            target=target,
            objective=goal,
            evaluator=evaluate,
            policy=MaintenancePolicy((21, 22), now=1, authorized=True, budget=budget),
        )
    if kind == "selector":
        return client.improve(
            target=target,
            objective=goal,
            evaluator=evaluate,
            development_cases=[0, 1, 2],
            qualification_cases=[5, 6],
            budget=budget,
            recursive=True,
            run_id="trial",
            recursion_policy=RecursionPolicy(fraction=1, downstream_trials=2),
        )
    if crash:
        populate(client)
    return client.improve(**{**investigation("trial"), "evaluator": evaluate, "budget": budget})


def _interrupt(path: Path, kind: str, cap: int) -> None:
    child = get_context("spawn").Process(
        target=_invoke, args=(path, kind, cap), kwargs={"crash": True}
    )
    child.start()
    try:
        child.join(timeout=30)
        assert child.exitcode == 73
    finally:
        if child.is_alive():
            child.kill()
            child.join()
        child.close()


def _usage(path: Path, kind: str) -> dict[str, int | float]:
    query = (
        "SELECT body FROM monitoring"
        if kind == "monitor"
        else "SELECT body FROM runs WHERE id='trial'"
    )
    with closing(sqlite3.connect(path / "investigations.sqlite")) as db:
        document = json.loads(db.execute(query).fetchone()[0])["ledger"]
    return Ledger.resume(document.get("checkpoint", document)).usage


@pytest.mark.parametrize(
    ("kind", "cap", "error"),
    [
        ("monitor", 2, UnresolvedMonitoring),
        ("selector", 4, UnresolvedMeasurement),
        ("context", 9, UnresolvedEvaluation),
    ],
)
def test_hard_exit_blocks_unpaid_retries_across_native_callbacks(
    tmp_path: Path, kind, cap, error
) -> None:
    _interrupt(tmp_path, kind, cap)
    client = RSI.open(tmp_path)
    target = _target(kind)
    attempted = _EXIT_AT[kind]
    log = tmp_path / "physical"
    with pytest.raises(error) as interrupted:
        _invoke(tmp_path, kind, cap)
    assert not client.history(target)
    pending = interrupted.value
    assert log.stat().st_size == _usage(tmp_path, kind)["compute_units"] == attempted
    assert _usage(tmp_path, kind)["model_calls"] == attempted - 1
    settle: Callable[..., None]
    if kind == "monitor":
        settle, key = client.reconcile_monitoring, pending.tick_id
    elif kind == "selector":
        assert pending.stage == "recursion"
        settle, key = client.reconcile_measurement, pending.run_id
    else:
        assert pending.precharged
        settle, key = client.reconcile_selector, pending.run_id

    def reconcile(owner=target, bill=_BILL):
        settle(owner, key, operation_id=pending.operation_id, additional_usage=bill)

    with pytest.raises(ValueError, match="another target"):
        reconcile(owner=replace(target, version="other"))
    reconcile()
    reconcile()
    with pytest.raises(ValueError):
        reconcile(bill={})
    assert _usage(tmp_path, kind)["model_calls"] == attempted
    for _ in range(2):
        with pytest.raises(BudgetExceeded):
            _invoke(tmp_path, kind, cap)
        assert log.stat().st_size == _usage(tmp_path, kind)["model_calls"] == cap
        assert _usage(tmp_path, kind)["cost_usd"] == cap * 0.125
        assert not client.history(target)


def test_monitoring_receipt_retains_charge_and_permits_funded_retry(tmp_path: Path) -> None:
    _interrupt(tmp_path, "monitor", 3)
    with pytest.raises(UnresolvedMonitoring) as interrupted:
        _invoke(tmp_path, "monitor", 3)
    pending = interrupted.value
    client = RSI.open(tmp_path)
    client.reconcile_monitoring(
        _target("monitor"),
        pending.tick_id,
        operation_id=pending.operation_id,
        additional_usage=_BILL,
    )
    result = _invoke(tmp_path, "monitor", 3)
    assert _invoke(tmp_path, "monitor", 3) == result
    usage = result["resource_usage"]
    assert (
        usage["compute_units"]
        == usage["model_calls"]
        == (tmp_path / "physical").stat().st_size
        == 3
    )
    assert usage["cost_usd"] == 0.375


def test_legacy_contextual_receipt_includes_unknown_native_charge(tmp_path: Path) -> None:
    _interrupt(tmp_path, "context", 9)
    # The prior contextual writer saved the operation ID before charging
    # the native unit. Reconstruct its process-exit checkpoint.
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        state = json.loads(db.execute("SELECT body FROM runs WHERE id='trial'").fetchone()[0])
        del state["learning"]["pending_compute_v1"]
        ledger = state["ledger"]
        for node in ledger["body"]["nodes"]:
            if node["label"] in {"root", "recursion", "callback"}:
                node["usage"]["compute_units"] = str(int(node["usage"]["compute_units"]) - 1)
        ledger["digest"] = digest(ledger["body"])
        db.execute(
            "UPDATE runs SET body=?,root=? WHERE id='trial'", (canonical_json(state), digest(state))
        )
    with pytest.raises(UnresolvedEvaluation) as interrupted:
        _invoke(tmp_path, "context", 9)
    assert not interrupted.value.precharged and _usage(tmp_path, "context")["compute_units"] == 8
    RSI.open(tmp_path).reconcile_selector(
        _target("context"),
        "trial",
        operation_id=interrupted.value.operation_id,
        additional_usage={**_BILL, "compute_units": 1},
    )
    assert _usage(tmp_path, "context")["compute_units"] == 9


def test_reconciled_selector_keeps_its_charge_and_abandons_interrupted_panel(
    tmp_path: Path,
) -> None:
    _interrupt(tmp_path, "selector", 100)
    with pytest.raises(UnresolvedMeasurement) as interrupted:
        _invoke(tmp_path, "selector", 100)
    client = RSI.open(tmp_path)
    client.reconcile_measurement(
        _target("selector"),
        "trial",
        operation_id=interrupted.value.operation_id,
        additional_usage=_BILL,
    )
    result = _invoke(tmp_path, "selector", 100)
    assert result.recursion["stop_reason"] == "interrupted-comparison"
    assert result.recursion["cost"] == 1 and not result.recursion["levels"]
    assert (tmp_path / "physical").stat().st_size == result.resource_usage["model_calls"]
    assert result.resource_usage["compute_units"] == result.resource_usage["model_calls"]


def test_contextual_overrun_revokes_authority_and_preserves_actual_bill(tmp_path: Path) -> None:
    _interrupt(tmp_path, "context", 9)
    with pytest.raises(UnresolvedEvaluation) as interrupted:
        _invoke(tmp_path, "context", 9)
    with pytest.raises(BudgetExceeded, match="cost_usd"):
        RSI.open(tmp_path).reconcile_selector(
            _target("context"),
            "trial",
            operation_id=interrupted.value.operation_id,
            additional_usage={"cost_usd": 1, "model_calls": 1},
        )
    assert _usage(tmp_path, "context")["cost_usd"] == 2
    with pytest.raises(Cancelled):
        _invoke(tmp_path, "context", 9)
    assert (tmp_path / "physical").stat().st_size == 9
