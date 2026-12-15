"""Charge every route, reject bad constructions, and demand independent confirmation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from librsi.observatory import _invention_demo as cartons
from librsi.observatory.contracts import Context, Document
from librsi.observatory.native import Native
from librsi.observatory.supervisor import Cancelled, Observatory
from librsi.resources import Budget, BudgetExceeded, Ledger


def test_carton_constructions_reconcile_with_native_session_charges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections import Counter

    oracle = cartons._oracle
    calls: Counter[int] = Counter()

    def check(n: int) -> int:
        calls[n] += 1
        return oracle(n)

    monkeypatch.setattr(cartons, "_oracle", check)
    events: list[Document] = []
    result = cartons.DEMO.run(Context("comparison", tmp_path, events.append, lambda: None))
    # Every trial order is checked in both arms of four routes. Construction
    # uses the supplied labels and never consults the independent oracle.
    assert calls == {n: 8 for n in range(6, 30)}
    assert result.decision == "recommend" and result.evidence["recommendation"] == "direct"
    assert not result.evidence["adopted"] and result.active == "Original counting rule"
    assert result.usage == dict(
        evaluations=68,
        compute_units=982,
        model_calls=0,
        tokens=0,
        cost_usd=0,
    )
    assert [e["sample"]["value"] for e in events if e["sample"]] == [1, 6, 6, 6, 6]
    findings = {e["evidence"]["route"]: e for e in events if "route" in e["evidence"]}
    cumulative = 0
    for route, charge, preparation in (
        ("direct", 96, 0),
        ("composition", 380, 236),
        ("architecture", 185, 41),
        ("reformulation", 321, 49),
    ):
        row = findings[route]
        native = Native(tmp_path / route)
        [item] = native.view()["journals"]
        record = native.read(item["id"])
        view = record["events"][-1]["evidence"]["decision"]
        assert view == row["evidence"]["decision"]
        assert view["target_met"] and view["audit_for_recommendation"] and view["audit_supported"]
        assert view["saved_active"] == "baseline"
        assert view["selected"]["origin"] == ("supplied" if route == "direct" else "preparation")
        assert view["invoice"]["complete"] and not view["invoice"]["failed"]
        stages = view["invoice"]["by_stage"]
        assert stages.get("preparation", {}).get("compute_units", 0) == preparation
        assert sum(b["compute_units"] for b in stages.values()) == charge
        assert row["evidence"]["usage"] == record["usage"]
        cumulative += charge
        assert row["usage"]["compute_units"] == cumulative
        assert preparation == result.evidence["routes"][route]["preparation_units"]
    assert cumulative == result.usage["compute_units"]
    composition = findings["composition"]["evidence"]["construction"]
    assert composition["attempts"] == 30
    assert composition["measured"] == 12 and composition["invalid"] == 10
    assert composition["duplicates"] == 8
    assert composition["stages"] == ["plus-five", "divide"]
    edited = findings["architecture"]["evidence"]["construction"]
    assert edited["before"] == 2 and edited["after"] == 3 and edited["mandatory_checks"] == 1
    assert edited["invalid"] == 1 and edited["undo_checked"] and edited["selected_offset"] == 5
    assert [r["correct"] for r in edited["alternatives"]] == [2, 6]
    reduction = findings["reformulation"]["evidence"]["construction"]
    assert reduction["stages"] == ["encode", "minimum", "decode"]
    assert reduction["invalid"] == 1 and reduction["original_checks"] == 6
    assert all(
        row["evidence"]["construction"]["undo_checked"]
        for key, row in findings.items()
        if key != "direct"
    )
    for hidden in (
        "artifact_root",
        "trial:0",
        "case_id",
        "expressions",
        "preparation_meter",
        str(tmp_path),
    ):
        assert hidden not in json.dumps(events)


def test_closing_failure_can_veto_every_qualified_route(tmp_path: Path, monkeypatch) -> None:
    # Only the last independent audit observation differs.
    actual = cartons._oracle
    monkeypatch.setattr(cartons, "_oracle", lambda n: actual(n) + int(n == 29))
    events: list[Document] = []
    result = cartons.DEMO.run(Context("drift", tmp_path, events.append, lambda: None))
    assert result.decision == "hold" and result.evidence["recommendation"] is None
    findings = [e for e in events if "route" in e["evidence"]]
    assert len(findings) == 4
    for row in findings:
        decision = row["evidence"]["decision"]
        assert decision["target_met"] and not decision["audit_supported"]
        assert row["disposition"] == "hold" and row["sample"]["value"] == 5
    assert result.usage["compute_units"] == 982 and not result.evidence["adopted"]


def test_synthesis_cannot_exceed_grant_or_start_after_cancellation(tmp_path: Path) -> None:
    ledger = Ledger(Budget(evaluations=2, compute_units=512))
    with pytest.raises(BudgetExceeded):
        cartons._compose(ledger)
    assert ledger.usage["evaluations"] == 2 and ledger.usage["compute_units"] > 0
    events: list[Document] = []

    def boundary():
        if events and events[-1]["evidence"].get("route") == "direct":
            raise Cancelled

    with pytest.raises(Cancelled):
        cartons.DEMO.run(Context("cancel", tmp_path, events.append, boundary))
    assert events[-1]["usage"]["compute_units"] == 96
    assert not (tmp_path / "composition").exists()


def test_invention_demo_uses_the_separate_demo_journal(tmp_path: Path) -> None:
    with Observatory(tmp_path) as observer:
        job = observer.submit(cartons.DEMO, mode="demo", submission="one")
        record = observer.wait(job, timeout=30)
        assert record["state"] == "completed"
        assert record["outcome"]["evidence"]["recommendation"] == "direct"
        assert observer.history(mode="live") == []
        assert observer.submit(cartons.DEMO, mode="demo", submission="one") == job
    with Observatory(tmp_path, readonly=True) as viewer:
        assert viewer.read(job)["outcome"] == record["outcome"]
