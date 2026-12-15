"""Measure all pilot arms, keep their ledger separate, and settle the whole decision once."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from librsi.autonomous import ImpactPolicy, Result
from librsi.identity import digest
from librsi.tuning import (
    Case,
    Pilot,
    TrialEstimate,
    prepare,
    resume_pilot,
    verify_followup,
    verify_pilot,
)
from tests.test_tuning_pilot_family import cases, proposal, proposals

RATE = ImpactPolicy(uses=6, value_per_unit=1, compute_unit_cost=1)


def with_review(calls: list[int], price: ImpactPolicy) -> Pilot:
    def lookup(request: int, *, index: int = 0) -> int:
        calls.append(index)
        return request

    def work(solution: int, case: Case) -> dict[str, int]:
        return {"work": 20 - 5 * calls[-1]}

    trial = prepare(
        lookup,
        cases(11),
        name="big",
        measure=work,
        objective="minimize work",
        space={"index": [0, 1]},
        impact=price,
        verification=cases(41),
    )
    return Pilot(TrialEstimate(trial, next_cost=2), setting={"index": 1}, cases=cases(111), cost=1)


@pytest.mark.parametrize("mode", ["memory", "persistent", "resume", "replay"])
def test_charging_the_whole_pilot_reverses_a_favorable_followup(tmp_path: Path, mode: str) -> None:
    calls: list[int] = []
    path = tmp_path if mode != "memory" else None
    small, big = (proposal(path, name, calls) for name in ("small", "big"))
    study = proposals(small, big)
    selection = study.run()
    assert selection.report["selected"] == "big"
    trial = big.estimate.trial
    if mode == "resume":
        trial = proposal(path, "big", calls).estimate.trial
        selection = resume_pilot(trial, expected_root=selection.report["root"])
    answer = selection.run()
    assert answer.config and len(calls) == 24
    if mode == "replay":
        trial = proposal(path, "big", calls).estimate.trial
        assert trial.run().result.to_dict() == answer.result.to_dict() and len(calls) == 24

    source = Result.from_dict(json.loads(json.dumps(answer.result.to_dict())))
    assert source.pilot is not None
    assert source.pilot["resource_usage"] == selection.report["resource_usage"]
    assert source.pilot["resource_usage"]["compute_units"] == 16
    assert source.resource_usage["compute_units"] == 8
    root = selection.report["root"]
    verify_pilot(study.plan, selection.report, expected_root=root, result=source)
    with pytest.raises(ValueError, match="pilot invoice"):
        verify_pilot(
            study.plan, selection.report, expected_root=root, result=replace(source, pilot=None)
        )

    audit = trial.prepare_followup(cases(201), impact=RATE, retain_measurements=True)
    assert audit.plan["prior_cost"] == 24 and audit.plan["pilot_decision"] == root
    report = audit.run()
    assert not report["accepted"]
    assert report["costs"]["total"] == len(calls) == 32
    assert report["panels"]["all"]["baseline"]["projection"]["net"] == -2
    verify_followup(source, audit.plan, report, expected_root=report["root"])
    if path:
        again = proposal(path, "big", calls).estimate.trial
        assert again.run().config
        later = again.prepare_followup(cases(201), impact=RATE, retain_measurements=True)
        assert later.run() == report and len(calls) == 32


def test_impact_can_hold_on_pilot_cost_and_cannot_be_repriced_into_approval() -> None:
    calls: list[int] = []
    big = with_review(calls, RATE)
    selected = proposals(proposal(None, "small", calls), big).run()
    advice = selected.run()
    assert len(calls) == 32 and advice.result.disposition == "impact-hold"
    assert not advice.config and advice.impact
    assert advice.impact["schema"] == "librsi.impact-result/v2"
    assert advice.impact["costs"] == {
        "pilot": 16,
        "reported": 0,
        "compute": 16,
        "elapsed": 0,
        "other": 0,
    }
    assert advice.impact["total_cost"] == 32 and not advice.impact["accepted"]
    assert not advice.reprice_impact(uses=1000)["accepted"]
    damaged = advice.result.to_dict()
    damaged["verification"]["pilot"]["resource_usage"]["compute_units"] = 8
    del damaged["verification"]["root"]
    damaged["verification"]["root"] = digest(damaged["verification"])
    with pytest.raises(ValueError, match="invoice"):
        Result.from_dict(damaged).reprice_impact()
    with pytest.raises(ValueError, match="disagree"):
        replace(advice.result, pilot=None).reprice_impact()
    assert len(calls) == 32


def test_followup_after_priced_verification_never_charges_pilot_or_setup_twice() -> None:
    calls: list[int] = []
    price = replace(RATE, uses=10, setup_cost=1, compute_unit_cost=0.1)
    big = with_review(calls, price)
    selection = proposals(proposal(None, "small", calls), big).run()
    answer = selection.run()
    assert answer.config and answer.impact and answer.impact["total_cost"] == 4.2
    assert len(calls) == 32
    review = big.estimate.trial.prepare_followup(cases(201), retain_measurements=True)
    assert review.plan["prior_cost"] == 4.2
    report = review.run()
    assert report["accepted"] and report["costs"]["total"] == 5
    assert len(calls) == 40
    verify_followup(answer.result, review.plan, report)


@pytest.mark.parametrize("priced", [True, False])
def test_inclusive_host_time_covers_both_ledger_intervals_only_once(priced: bool) -> None:
    calls: list[int] = []
    rates = replace(RATE, uses=200, compute_unit_cost=0, cost_per_second=0.125)
    big = with_review(calls, rates) if priced else proposal(None, "big", calls)
    selection = proposals(proposal(None, "small", calls), big).run()
    answer = selection.run()
    trial = big.estimate.trial
    main = (
        answer.impact["charged_through_measurement"]
        if answer.impact
        else answer.result.resource_usage
    )
    assert selection.report["resource_usage"]["seconds"] > 0
    if priced:
        with pytest.raises(ValueError, match="duration"):
            answer.reprice_impact(host_seconds=main["seconds"])
        assert answer.reprice_impact(host_seconds=800)["total_cost"] == 100
    offered = None if priced else rates
    with pytest.raises(ValueError, match="duration"):
        trial.prepare_followup(cases(201), impact=offered, host_seconds=main["seconds"])
    review = trial.prepare_followup(
        cases(201), impact=offered, host_seconds=800, retain_measurements=True
    )
    assert review.plan["prior_cost"] == 100
    report = review.run()
    assert report["costs"]["prior"] == 100
    verify_followup(answer.result, review.plan, report)


def test_exact_cost_survives_a_displayed_tie_above_two_to_the_53() -> None:
    calls: list[int] = []
    fixed = 2**57
    rate = replace(RATE, setup_cost=fixed, uses=1, value_per_unit=(fixed + 32) // 5)
    big = with_review(calls, rate)
    answer = proposals(proposal(None, "small", calls), big).run().run()
    assert answer.impact
    bill = answer.impact
    assert type(bill["total_cost"]) is int and bill["total_cost"] == fixed + 32
    assert 5 * rate.value_per_unit <= fixed + 32
    assert bill["costs"]["pilot"] == 16
    assert not bill["accepted"]
    # Verify a sub-unit fee separately on the unrounded sum.
    extra = replace(rate, compute_unit_cost=0.1)
    next_option = with_review(calls, extra)
    additional = proposals(proposal(None, "small", calls), next_option).run().run()
    assert additional.impact and Fraction(
        *additional.impact["cost_ratios"]["total"]
    ) == fixed + Fraction(16, 5)
    assert additional.reprice_impact()["total_cost"] == float(fixed)
    assert additional.reprice_impact()["accepted"]


def test_abandoned_measurements_carry_actual_spend_into_independent_main(tmp_path: Path) -> None:
    calls: list[int] = []
    a, b = proposal(tmp_path, "small", calls, fail=True), proposal(tmp_path, "big", calls)
    pilot = proposals(a, b)
    with pytest.raises(TimeoutError):
        pilot.run()
    assert pilot.report and 0 < len(calls) < 16
    partial = len(calls)
    trial = proposal(tmp_path, "big", calls).estimate.trial
    main = trial.run()
    assert main.result.pilot and main.result.pilot["state"] == "aborted"
    assert main.result.pilot["resource_usage"]["compute_units"] == partial
    audit = trial.prepare_followup(cases(201), impact=RATE, retain_measurements=True)
    assert audit.plan["prior_cost"] == len(calls) == partial + 8
    result = audit.run()
    assert result["costs"]["total"] == len(calls) == partial + 16
    verify_followup(main.result, audit.plan, result)
