"""Account for paid work between demo findings without approving a partial result."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from librsi.observatory import _invention_demo as cartons
from librsi.observatory import _network_demo as packing
from librsi.observatory.contracts import Context, Document
from librsi.observatory.native import Native
from librsi.observatory.supervisor import Cancelled, Observatory
from librsi.resources import Ledger
from librsi.sessions.store import SessionStore


def test_cancel_mid_comparison_survives_cleanup_and_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = threading.Event(), threading.Event()
    oracle = cartons._oracle
    calls = 0

    def wait_on_confirmation(n: int) -> int:
        nonlocal calls
        calls += 1
        if calls == 17:
            entered.set()
            assert release.wait(10)
        return oracle(n)

    monkeypatch.setattr(cartons, "_oracle", wait_on_confirmation)
    with Observatory(tmp_path) as observer:
        job = observer.submit(cartons.DEMO, mode="demo", submission="cancel")
        try:
            assert entered.wait(10)
            before = observer.control(job, "cancel")
            assert before["state"] == "cancelling"
        finally:
            release.set()
        record = observer.wait(job, timeout=10)
        assert record["state"] == "cancelled" and record["outcome"] is None
        assert calls == 17
        [checkpoint] = [e for e in record["events"] if e["kind"] == "checkpoint"]
        assert checkpoint["disposition"] == "hold"
        assert checkpoint["evidence"] == dict(
            settled=dict(evaluations=2, compute_units=24),
            pending_minimum=dict(evaluations=1, compute_units=10),
            reserved=dict(evaluations=2, compute_units=128),
            pending=1,
            complete=False,
        )
        assert (
            record["usage"]
            == checkpoint["usage"]
            == dict(evaluations=3, compute_units=34, cost_usd=0, model_calls=0, tokens=0)
        )
        assert observer.read(job, through=before["seq"]) == before
        assert not (tmp_path / "demo" / f"work-{job}").exists()
    with Observatory(tmp_path, readonly=True) as reader:
        assert reader.read(job) == record
        assert reader.history(mode="demo")[0]["usage"] == record["usage"]
        assert reader.history(mode="live") == []


def test_interrupted_preparation_adds_to_prior_route_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = cartons._checked_copy

    def stop_after_copy(artifact, ledger):
        original(artifact, ledger)
        raise Cancelled

    monkeypatch.setattr(cartons, "_checked_copy", stop_after_copy)
    events: list[Document] = []
    with pytest.raises(Cancelled):
        cartons.run(Context("comparison", tmp_path, events.append, lambda: None))
    with SessionStore(tmp_path / "composition" / "sessions.sqlite") as store:
        token, (prep,) = store.snapshot("comparison")
    assert token["status"] == "cancelled"
    assert prep["status"] == "dispatched" and prep["actual"] is None
    assert prep["minimum"] == dict(compute_units=236, evaluations=31)
    checkpoint = events[-1]
    assert checkpoint["evidence"] == dict(
        pending_minimum=prep["minimum"],
        settled={},
        reserved=prep["maximum"],
        pending=1,
        complete=False,
    )
    assert events[-2]["usage"]["compute_units"] == 96
    assert checkpoint["usage"]["compute_units"] == 96 + 236
    assert checkpoint["usage"]["evaluations"] == 8 + 31
    assert not (tmp_path / "architecture").exists()


def test_projection_failure_cannot_erase_settled_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_read(*args):
        raise RuntimeError("private data")

    monkeypatch.setattr(Native, "read", fail_read)
    events: list[Document] = []
    with pytest.raises(RuntimeError, match="private data"):
        cartons.run(Context("comparison", tmp_path, events.append, lambda: None))
    assert events[-1]["usage"]["compute_units"] == 96
    assert events[-1]["evidence"]["complete"]
    assert events[-1]["evidence"]["pending_minimum"] == {}
    assert events[-1]["disposition"] == "hold"
    assert "private data" not in json.dumps(events)


def test_packing_partial_second_arm_keeps_its_inclusive_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    observe = packing.observe
    events: list[Document] = []
    calls = 0

    def count(config, case):
        nonlocal calls
        calls += 1
        return observe(config, case)

    def stop() -> None:
        # 24 settled + a complete arm of 12 + three in the other arm.
        if calls == 39:
            raise Cancelled

    monkeypatch.setattr(packing, "observe", count)
    ctx = Context("control", tmp_path, events.append, stop)
    host = packing._session_host(tmp_path / "study.db", ctx)
    with pytest.raises(Cancelled):
        packing._Study(ctx).plan(tmp_path, packing._fresh_cases(host, "control"), "control")
    with SessionStore(tmp_path / "control" / "sessions.sqlite") as store:
        token, (settled, dispatched) = store.snapshot("packing")
    assert token["status"] == "cancelled"
    assert settled["actual"] == dict(evaluations=24, dollars=0.12)
    assert dispatched["actual"] is None
    assert dispatched["minimum"] == dict(evaluations=15, dollars=0.075)
    assert calls == 39
    [checkpoint] = events
    assert checkpoint["usage"] == dict(
        evaluations=39, scenario_usd=0.195, cost_usd=0, model_calls=0
    )
    assert checkpoint["evidence"] == dict(
        settled=dict(evaluations=24, scenario_usd=0.12),
        pending_minimum=dict(evaluations=15, scenario_usd=0.075),
        reserved=dict(evaluations=24, scenario_usd=0.12),
        pending=1,
        complete=False,
    )
    assert "control-confirmation" not in json.dumps(events)


def test_stop_during_first_pilot_retains_prepayment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    observe = packing.observe
    events: list[Document] = []
    calls = 0

    def count(config, case):
        nonlocal calls
        calls += 1
        return observe(config, case)

    def stop() -> None:
        if calls == 3:
            raise Cancelled

    monkeypatch.setattr(packing, "observe", count)
    with pytest.raises(Cancelled):
        packing.run(Context("pilot", tmp_path, events.append, stop))
    assert calls == 3
    assert events[-1]["usage"] == dict(evaluations=16, scenario_usd=0.08, cost_usd=0, model_calls=0)
    assert events[-1]["evidence"] == dict(prepaid_evaluations=16, returned=3)
    assert not any(event["kind"] == "network" for event in events)


def test_stop_after_debit_before_window_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    events: list[Document] = []
    original = Ledger.charge

    def charge(ledger, **usage):
        charged = original(ledger, **usage)
        if usage.get("operation_id") and usage.get("evaluations") == 1024:
            raise Cancelled
        return charged

    monkeypatch.setattr(Ledger, "charge", charge)
    with pytest.raises(Cancelled):
        packing.run(Context("trial", tmp_path, events.append, lambda: None))
    assert events[-1]["usage"] == dict(
        evaluations=1056 + 96 + 1024,
        scenario_usd=10.88,
        cost_usd=0,
        model_calls=0,
    )
    assert events[-1]["evidence"] == dict(prepaid_evaluations=1024, returned=0)
    assert not any(e["source"] == "MeasurementProgress" for e in events)


def test_stop_in_measurement_observer_keeps_suppression_receipt(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    events: list[Document] = []

    def stop() -> None:
        if events and events[-1]["source"] == "MeasurementProgress":
            raise Cancelled

    with pytest.raises(Cancelled):
        packing.run(Context("trial", tmp_path, events.append, stop))
    started, stopped = [e for e in events if e["source"] == "MeasurementProgress"]
    assert (
        started["usage"]
        == stopped["usage"]
        == dict(
            evaluations=1056 + 96 + 1024,
            scenario_usd=10.88,
            cost_usd=0,
            model_calls=0,
        )
    )
    evidence = stopped["evidence"]
    assert evidence["stage"] == "stopped" and evidence["stop_reason"] == "interrupted"
    assert evidence["entered"] == evidence["outstanding"] == 0
    assert evidence["suppressed"] == evidence["prepaid_evaluations"] == 1024
    assert not (tmp_path / "dispatch" / "advised").exists()
