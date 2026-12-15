"""Host-supplied opportunity decisions, bounded projections and cancellation."""

from __future__ import annotations

import json
import time
from pathlib import Path
from threading import Event
from typing import Any, Literal

import pytest

from examples.application_opportunities import choose
from librsi.autonomous import ImpactPolicy
from librsi.identity import digest
from librsi.observatory import Observatory
from librsi.observatory.contracts import canonical
from librsi.observatory.journal import Conflict
from librsi.observatory.opportunities import submit_opportunity
from librsi.tuning import Activity, Case, TrialEstimate, prepare, prepare_pilot, prioritize

from .test_tuning_pilot import _activity, _option


def test_live_host_summary_roundtrips_early_prefix_and_recovery_without_private_data(
    tmp_path: Path,
) -> None:
    decision = choose()
    initial = decision.summary().to_dict()
    with Observatory(tmp_path) as owner:
        rid = submit_opportunity(owner, decision, submission="private-annotation")
        assert rid.startswith("live-") and not owner.history(mode="demo")
        saved = owner.wait(rid, timeout=10)
        assert saved["state"] == "completed" and saved["outcome"]["decision"] == "recommend"
        event = next(item for item in saved["events"] if item["kind"] == "plan")
        assert event["evidence"]["decision"] == {"workflow": "opportunity", **initial}
        prefix = owner.read(rid, through=event["seq"])
        assert not prefix["outcome"] and not prefix["usage"]
        assert prefix["events"][-1]["evidence"]["decision"]["result"] is None
        assert [
            item["evidence"]["progress"]["application_calls"]
            for item in saved["events"]
            if item["kind"] == "stage"
        ] == [0, 0, 18, 30]
        end = saved["outcome"]["evidence"]["decision"]
        assert end == {"workflow": "opportunity", **decision.summary().to_dict()}
        assert end["result"]["usage"] == saved["usage"]
        assert end["application_calls"] == saved["usage"]["compute_units"] == 54
        assert end["result"]["impact"]["comparisons"][1]["net_lower"] == 3818
        assert end["result"]["realized_impact"] is None and not end["deployment_authorized"]
        assert not any(
            word in json.dumps(saved)
            for word in ("uploads", "exports", "private-annotation", "block")
        )
        assert submit_opportunity(owner, decision, submission="private-annotation") == rid
        with pytest.raises(Conflict):
            submit_opportunity(owner, decision, submission="recharge")
    with Observatory(tmp_path) as owner:
        assert submit_opportunity(owner, decision, submission="private-annotation") == rid
        assert owner.read(rid) == saved
        with pytest.raises(Conflict):
            submit_opportunity(owner, choose(deny=True), submission="private-annotation")


def test_no_permission_vs_an_experiment_held_by_a_better_control(tmp_path: Path) -> None:
    with Observatory(tmp_path) as owner:
        denied = choose(deny=True)
        run = submit_opportunity(owner, denied, submission="disabled")
        held = owner.wait(run, timeout=10)
        assert not held["usage"] and not any(e["kind"] == "stage" for e in held["events"])
        screen = held["outcome"]["evidence"]["decision"]
        assert screen["result"] is None and screen["state"] == "held"
        assert all(c["decision"] == "not-permitted" for c in screen["candidates"])
        targeted = choose(target="uploads", start=2000)
        explicit = owner.wait(
            submit_opportunity(owner, targeted, submission="only-one"), timeout=10
        )
        assert explicit["outcome"]["decision"] == held["outcome"]["decision"] == "hold"
        decision = explicit["outcome"]["evidence"]["decision"]
        assert decision["state"] == "completed" and decision["mode"] == "explicit"
        assert decision["target"] == decision["selected"] == 2
        assert decision["result"]["qualification"]["accepted"]
        assert decision["result"]["impact"]["comparisons"][1]["net"] == -732
        assert not decision["result"]["recommended"] and explicit["usage"]["compute_units"] == 54
        assert "passed qualification" in explicit["outcome"]["summary"]


@pytest.mark.parametrize("result", ["selected", "failed", "unfunded"])
def test_pilot_costs_stay_visible_and_separate_from_main_trial(tmp_path: Path, result: str) -> None:
    calls: list[tuple[str, int, int]] = []
    gains = [10, 1] if result == "selected" else [0, 0]
    studies = [_option("rare", calls, gain=gains[0]), _option("busy", calls, gain=gains[1])]
    screen = prepare_pilot(
        _activity(),
        studies,
        unit="work",
        available=0 if result == "unfunded" else 10,
        maximum_calls=28,
    )
    decision = screen.run()
    pilot_calls = 0 if result == "unfunded" else 16
    assert len(calls) == pilot_calls
    with Observatory(tmp_path) as owner:
        rid = submit_opportunity(owner, decision, submission="checked-pilot")
        saved = owner.wait(rid, timeout=10)
        pilot = next(e for e in saved["events"] if "pilot" in e.get("evidence", {}))
        prefix = owner.read(rid, through=pilot["seq"])
    assert saved["state"] == "completed" and not prefix["usage"] and not prefix["outcome"]
    assert pilot["evidence"]["pilot"] == {
        "scope": "previous-pilot",
        "decision_root": decision.report["root"],
        "quote": 6 if pilot_calls else 0,
        "unit": "work",
        "usage": decision.summary()["pilot_usage"].to_dict(),
    }
    assert pilot["evidence"]["pilot"]["usage"]["compute_units"] == pilot_calls
    outcome = saved["outcome"]
    if result == "selected":
        assert outcome["decision"] == "recommend"
        assert saved["usage"]["compute_units"] == len(calls) - pilot_calls == 12
    else:
        assert outcome["decision"] == "hold" and "No main trial" in outcome["limitation"]
        assert ("consumed resources" in outcome["limitation"]) == bool(pilot_calls)
        assert not saved["usage"] and len(calls) == pilot_calls
    assert not any(text in json.dumps(saved) for text in ("rare", "busy", "family-"))


@pytest.mark.parametrize("action", ["cancel", "withdraw", "failure"])
def test_unreturned_receipt_keeps_actual_dispatch_count_and_unknown_charges(
    tmp_path: Path, action: str
) -> None:
    started, release = Event(), Event()
    revision = ["private-v1"]
    calls: list[int] = []
    scores: list[int] = []

    def app(x: int, *, setting: Literal[1, 2] = 1) -> int:
        calls.append(x)
        started.set()
        assert release.wait(5)
        if action == "failure":
            raise ValueError("private-text-from-host")
        return x // setting

    def judge(x: int, _: Case) -> dict[str, int]:
        scores.append(x)
        return {"work": x}

    trial = prepare(
        app,
        [Case(i) for i in range(8)],
        name="private-account",
        objective="minimize work",
        measure=judge,
    )
    activity = Activity()
    activity.record_total("private-account", calls=6, elapsed_ns=100, work=100)
    proposal = prioritize(
        activity,
        [TrialEstimate(trial, next_cost=1)],
        unit="work",
        available=5,
        current_revision=lambda: revision[0],
    )
    with Observatory(tmp_path) as owner:
        rid = submit_opportunity(owner, proposal, submission="opaque")
        try:
            assert started.wait(5)
            if action != "failure":
                assert owner.control(rid, "pause")["state"] == "pausing"
        finally:
            release.set()
        if action != "failure":
            deadline = time.monotonic() + 5
            while owner.read(rid)["state"] != "paused":
                assert time.monotonic() < deadline
                time.sleep(0.01)
            assert len(calls) == 1 and not scores
            if action == "withdraw":
                revision[0] = "private-revoked"
                owner.control(rid, "resume")
            else:
                owner.control(rid, "cancel")
        receipt = owner.wait(rid, timeout=10)
        assert receipt["state"] == ("cancelled" if action == "cancel" else "failed")
        assert not receipt["usage"] and receipt["outcome"] is None
        assert "private-" not in json.dumps(receipt)
        assert len(calls) == 1 and not scores
        stop = next(item for item in receipt["events"] if item["kind"] == "finding")
        assert stop["evidence"]["progress"] == dict(
            phase="development", application_calls=1, native_usage_known=False
        )
        assert submit_opportunity(owner, proposal, submission="opaque") == rid
        assert len(calls) == 1 and not trial.available


def _pages(outcome: dict[str, Any], field: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for event in outcome["events"]:
        evidence = event.get("evidence", {})
        assert len(canonical(evidence)) <= 16384
        page = evidence.get("opportunity_page")
        if page and page["field"] == field:
            assert page["offset"] == len(rows)
            rows.extend(page["rows"])
    assert len(rows) == outcome["outcome"]["evidence"]["page_counts"][field]
    return rows


def test_bounded_evidence_pages_cover_all_registered_trials_and_fresh_comparisons(
    tmp_path: Path,
) -> None:
    def app(n: int, *, batch: Literal[1, 2, 4] = 1) -> int:
        return 100 // batch

    activity = Activity()
    alternatives = []
    for index in range(28):
        name = f"private-target-{index:03d}"
        activity.record_total(name, calls=4, elapsed_ns=250, work=1000)
        verification = None
        impact = None
        if index == 27:
            verification = {
                f"private-panel-{i}": [Case(100 + i * 2), Case(101 + i * 2)] for i in range(20)
            }
            impact = ImpactPolicy(
                uses=500,
                value_per_unit=1,
                compute_unit_cost=1,
                controls={"private-control": {"batch": 2}},
            )
        trial = prepare(
            app,
            [Case(i) for i in range(8)],
            name=name,
            objective="minimize work",
            measure=lambda x, case: {"work": x},
            verification=verification,
            impact=impact,
        )
        alternatives.append(TrialEstimate(trial, next_cost=28 - index))
    proposal = prioritize(activity, alternatives, unit="work", available=50)
    with Observatory(tmp_path) as owner:
        run = submit_opportunity(owner, proposal, submission="many")
        receipt = owner.wait(run, timeout=15)
    assert receipt["state"] == "completed" and "private-" not in json.dumps(receipt)
    evidence = receipt["outcome"]["evidence"]
    assert len(canonical(evidence)) <= 16384
    merged = evidence["decision"]
    assert merged.pop("workflow") == "opportunity"
    assert merged["selected"] == merged["candidates"][-1]["ordinal"] == 28
    merged["candidates"] = _pages(receipt, "candidates")
    merged["result"]["impact"]["comparisons"] = _pages(receipt, "comparisons")
    assert merged == proposal.summary().to_dict()
    assert merged.pop("root") == digest(merged)
