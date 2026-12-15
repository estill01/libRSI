"""Host choices, measured uncertainty, ownership and outcome evidence."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from typing import Literal

import pytest

from examples.application_opportunities import choose
from librsi.identity import FrozenMap, digest
from librsi.resources import AllocationPolicy, Cancelled
from librsi.tuning import Activity, Case, Trial, TrialEstimate, prepare, prioritize

_NAME = "sensitive-client"


def _traffic(work: int, calls: int = 4) -> Activity:
    activity = Activity(limit=1)
    assert activity.record_total(_NAME, calls=calls, work=work, elapsed_ns=100)
    return activity


def _trial(calls: list[int], name: str = _NAME) -> Trial:
    def fetch(n: int, *, private_setting: Literal[1, 2] = 1) -> int:
        calls.append(n)
        return 100 // private_setting

    return prepare(
        fetch,
        [Case(i, group=f"private-user-{i}") for i in range(8)],
        objective="minimize work",
        name=name,
        measure=lambda n, case: {"work": n},
    )


def test_measured_traffic_ranks_below_a_more_stable_alternative_and_reprices_controls() -> None:
    selected = choose()
    before = selected.summary()
    assert before["state"] == "selected" and before["result"] is None
    assert before["mode"] == "autonomous" and before["target"] is None
    stable, busy = before["candidates"]
    assert before["selected"] == stable["ordinal"] == 1
    assert busy["activity_rank"] == 1 and busy["calls"] == 32
    assert busy["reference_calls"] == 5 and busy["signal_total"] == 3212
    assert busy["expected_net"] == 54418 > stable["ranking_net"] == 17918
    assert busy["ranking_net"] == busy["reference_net"] == 5143
    assert stable["splits"] == {"development": 6, "qualification": 6, "verification": 8}
    assert stable["direction"] == "minimize" and stable["primary"] == "work"
    report = selected.run()
    summary = selected.summary().to_dict()
    assert summary.pop("root") == digest(summary)
    assert summary["decision_root"] == before["decision_root"]
    assert before["result"] is None and summary["state"] == "completed"
    assert selected.run() is report
    assert report.config == {"block": 512} and report.fallback == {"block": 32}
    assert not summary["deployment_authorized"]
    result = summary["result"]
    assert result["recommended"] and result["realized_impact"] is None
    assert result["result_root"] == digest(report.result.to_dict())
    assert result["usage"]["compute_units"] == 54 and not result["usage"]["model_calls"]
    assert result["qualification"]["n"] == 6 and result["qualification"]["mean"] == 67
    impact = result["impact"]
    assert impact["accepted"] and impact["total_cost"] == 3982
    baseline, direct = impact["comparisons"]
    assert baseline["control"] == 0 and baseline["net_lower"] == 36218
    assert direct["control"] == 1 and direct["net_lower"] == 3818
    assert direct["n"] == direct["wins"] == 8 and direct["first_passing_use"] == 307
    for forbidden in ("uploads", "exports", "block", "simple", "payload", "errors"):
        assert forbidden not in json.dumps(summary)

    targeted = choose(target="uploads", start=2000)
    assert targeted.report["selected"] == "uploads"
    assert targeted.report["trials"]["exports"]["decision"] == "outside-target"
    assert not targeted.run().config
    summary = targeted.summary().to_dict()
    assert summary["mode"] == "explicit" and summary["target"] == summary["selected"] == 2
    assert summary["result"]["qualification"]["accepted"]
    assert not summary["result"]["recommended"]
    held = summary["result"]["impact"]["comparisons"][1]
    assert held["accepted"] and held["net"] == -732 and held["reasons"] == ["net"]


def test_permission_closes_selection_without_disabling_observation_or_running_another_trial() -> (
    None
):
    calls: list[int] = []
    trial = _trial(calls)
    other = _trial(calls, "other")
    trials = [TrialEstimate(t, next_cost=1) for t in (trial, other)]
    current = Activity()
    for name in (_NAME, "other"):
        current.record_total(name, calls=10, elapsed_ns=10, work=100)
    denied = prioritize(
        current, trials, unit="work", target=_NAME, permitted=["other"], available=2
    )
    assert denied.report["trials"][_NAME]["decision"] == "not-permitted"
    assert denied.report["trials"]["other"]["decision"] == "outside-target"
    assert not denied.investigation and denied.summary()["state"] == "held"
    with pytest.raises(ValueError, match="no trial"):
        denied.run()
    assert all(row["calls"] == 10 for row in denied.summary()["candidates"])
    assert not calls and trial.available and other.available
    with pytest.raises(ValueError, match="registered"):
        prioritize(current, trials, unit="work", target="unknown", available=2)
    with pytest.raises(ValueError, match="registered"):
        prioritize(current, trials, unit="work", permitted=["unknown"], available=2)
    with pytest.raises(TypeError, match="sequence"):
        prioritize(current, trials, unit="work", permitted=_NAME, available=2)
    assert not choose(deny=True).investigation


def test_revisit_only_with_supported_evidence_rechecks_both_windows_and_material_revision() -> None:
    calls: list[int] = []
    trial = _trial(calls)
    current, prior = _traffic(70), _traffic(2)
    approved = ["private-revision-1"]

    def screen():
        return prioritize(
            current,
            [TrialEstimate(trial, next_cost=1)],
            unit="work",
            available=1,
            reference=prior,
            current_revision=lambda: approved[0],
        )

    held = screen()
    summary = held.summary()
    assert not held.investigation
    assert summary["state"] == "held" and summary["revision_guard"]
    assert summary["candidates"][0]["decision"] == "reference-hold"
    assert summary["candidates"][0]["ranking_net"] == -0.8
    assert summary["candidates"][0]["expected_net"] == 6
    assert _NAME not in json.dumps(summary.to_dict())
    prior.record(_NAME, elapsed_ns=3, work=50)
    unlocked = screen()
    assert unlocked.investigation
    current.record(_NAME, elapsed_ns=3, work=10)
    with pytest.raises(ValueError, match="traffic changed"):
        unlocked.run()
    reviewed = screen()
    approved[0] = "private-revision-2"
    with pytest.raises(ValueError, match="host revision"):
        reviewed.run()
    with pytest.raises(ValueError, match="differs"):
        replace(reviewed, _guard=None).run()
    assert not calls and trial.available
    renewed = screen()
    assert renewed.report["root"] != reviewed.report["root"]
    renewed.run()
    assert len(calls) == 16
    assert reviewed.summary()["state"] == "unavailable"
    assert reviewed.summary()["result"] is None and renewed.summary()["result"]["recommended"]
    approved[0] = "withdrawn"
    with pytest.raises(ValueError, match="host revision"):
        trial.choice()
    assert renewed.summary()["result"]["usage"]["compute_units"] == 16
    assert "private-" not in json.dumps(renewed.summary().to_dict())


def test_guard_change_inside_host_stops_later_dispatch_and_preserves_historical_projection() -> (
    None
):
    calls: list[int] = []
    approved = ["v1"]
    started, finish = Event(), Event()

    def app(n: int, *, group: Literal[1, 2] = 1) -> int:
        calls.append(n)
        started.set()
        if not finish.wait(5):
            raise AssertionError("test did not release application")
        return n // group

    trial = prepare(
        app,
        [Case(i) for i in range(8)],
        name=_NAME,
        objective="minimize work",
        measure=lambda n, c: {"work": n},
    )
    decision = prioritize(
        _traffic(100),
        [TrialEstimate(trial, next_cost=1)],
        available=5,
        unit="work",
        current_revision=lambda: approved[0],
    )
    with ThreadPoolExecutor(max_workers=1) as workers:
        result = workers.submit(decision.run)
        try:
            assert started.wait(5)
            active = decision.summary()
            assert active["state"] == "running" and active["result"] is None
            approved[0] = "v2"
        finally:
            finish.set()
        with pytest.raises(ValueError, match="host revision"):
            result.result(timeout=5)
    assert len(calls) == 1
    assert decision.summary()["state"] == "interrupted" and not trial.available
    assert active["state"] == "running"
    trial.cancel()
    assert decision.summary()["state"] == "cancelled"
    with pytest.raises(Cancelled):
        decision.run()


def test_exact_window_net_and_missing_or_dropped_reference_do_not_license_positive_claims() -> None:
    trial = _trial([])
    estimate = TrialEstimate(trial, next_cost=2**53)
    current = _traffic(2**53 + 2)
    policy = AllocationPolicy(initial_fraction=1)

    def compare(ref: Activity):
        return prioritize(
            current, [estimate], reference=ref, unit="work", policy=policy, available=2**53
        )

    with pytest.raises(ValueError, match="distinct"):
        compare(current)
    thin = compare(_traffic(2**53 + 1, calls=2))
    assert thin.report["trials"][_NAME]["decision"] == "insufficient-reference"
    assert thin.summary()["candidates"][0]["ranking_net"] is None
    lost = _traffic(2**53 + 1)
    assert not lost.record("unregistered", elapsed_ns=50)
    assert compare(lost).summary()["candidates"][0]["reference_reason"] == "dropped-observations"
    assert compare(_traffic(2**53 + 1)).summary()["candidates"][0]["ranking_net"] == 1
    assert not compare(_traffic(2**53)).investigation


def test_summary_is_callback_free_even_for_custom_metrics_and_unrelated_dispatches() -> None:
    calls: list[int] = []
    guard_reads: list[int] = []

    def current() -> str:
        guard_reads.append(1)
        return "private-terms"

    trial = _trial(calls)
    decision = prioritize(
        _traffic(43),
        [TrialEstimate(trial, next_cost=1, remaining_gain_per_use=10)],
        available=2,
        unit="private-conversion",
        current_revision=current,
    )
    count = len(guard_reads)
    snapshot = decision.summary()
    assert snapshot["unit"] == "custom" and "private-" not in json.dumps(snapshot.to_dict())
    assert len(guard_reads) == count and not calls
    altered = FrozenMap({**decision.report, "unit": "work"})
    with pytest.raises(ValueError, match="differs"):
        replace(decision, report=altered).summary()
    prior = trial.run()
    assert decision.summary()["state"] == "unavailable"
    assert decision.summary()["result"] is None and len(guard_reads) == count
    assert decision.run() is prior
    assert decision.summary()["result"] is None and len(calls) == 16
