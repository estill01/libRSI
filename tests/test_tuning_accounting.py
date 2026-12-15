"""Inclusive pricing and later decisions stay separate from the original search."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Literal

import pytest

from librsi.autonomous import RSI, ImpactPolicy, Result
from librsi.identity import digest
from librsi.resources import Cancelled
from librsi.tuning import Case, PricedAdvice, account_followup, followup, prepare, study


def cases(first):
    return [Case(i, i, group=f"store-{i // 2}") for i in range(first, first + 8)]


def setup(calls, *, clock=1, compute=0, uses=100, profile=None, version=None):
    def lookup(x, *, width: Literal[1, 4] = 1):
        calls.append(width)
        return x

    def score(value, case):
        return {"reads": 10 if calls[-1] == 1 else 1}

    job = prepare(
        lookup,
        cases(0),
        qualification=cases(8),
        verification=cases(16),
        objective="minimize reads",
        measure=score,
        profile=profile,
        version=version,
        case_key=b"this-local-key--" * 2,
        run_id="check",
        impact=ImpactPolicy(
            uses=uses, value_per_unit=1, cost_per_second=clock, compute_unit_cost=compute
        ),
    )
    prior = job.run()
    assert prior.config == {"width": 4}
    return job, prior


def test_automatic_clock_prices_planning_and_first_execution_without_approval_wait(monkeypatch):
    calls: list[int] = []
    job, prior = setup(calls)

    class Clock:
        tick = 0

        @classmethod
        def perf_counter_ns(cls):
            cls.tick += 1
            return cls.tick * 1_000_000_000

    monkeypatch.setattr(study, "time", Clock)
    monkeypatch.setattr(followup, "time", Clock)
    check = job.prepare_followup(cases(32), host_seconds=10, extra_cost=4, retain_measurements=True)
    with pytest.raises(RuntimeError, match="complete"):
        check.account()
    assert not job.followup_record()
    planning = Clock.tick - 1
    assert planning == 1
    Clock.tick += 100_000
    start = Clock.tick
    original = check.run()
    elapsed = Clock.tick - start - 1 + planning
    assert original["accepted"] and len(calls) == 64
    checked = check.account()
    assert isinstance(checked, PricedAdvice)
    assert checked.report["followup_seconds"] == elapsed
    assert checked.report["total_cost"] == 14 + elapsed
    assert checked.choice_for(89) == {"width": 4}
    assert not checked.report["deployment_authorized"]
    assert checked.report["root"] == digest(
        {k: v for k, v in checked.report.items() if k != "root"}
    )
    Clock.tick += 100_000
    assert check.run() is original
    assert check.account().report == checked.report
    with pytest.raises(ValueError, match="omits observed"):
        check.account(followup_seconds=elapsed - 1)
    # Include independent review and an additional implementation bill.
    revised = check.account(followup_seconds=800, extra_cost=86)
    assert revised.report["total_cost"] == 900 and revised.report["worst"]["lower"] == 0
    assert not revised.report["accepted"] and revised.report["first_passing_use"] == 101
    assert revised.report["reasons"] == (
        {"panel": "all", "control": "baseline", "reason": "additional-cost"},
    )
    assert revised.choice_for(89) == {"width": 1} and check.choice_for(89) == {"width": 4}
    assert job.followup_record()["report"] == original and job.run() is prior and len(calls) == 64
    assert (
        account_followup(
            prior.result,
            check.plan,
            original,
            expected_root=original["root"],
            followup_seconds=800,
            extra_cost=86,
        )
        == revised.report
    )
    job.cancel()
    with pytest.raises(Cancelled):
        checked.choice_for(89)
    with pytest.raises(Cancelled):
        check.account()


def test_extra_per_request_cost_recomputes_repayment_and_blocks_the_batch():
    calls: list[int] = []
    job, _ = setup(calls, clock=0, compute=0.5)
    check = job.prepare_followup(cases(32), mode="batch")
    result = check.run()
    assert result["accepted"] and "measurements" not in result
    assert check.account().report["total_cost"] == 32
    positive = check.account(extra_cost=10, extra_per_use_cost=2)
    assert positive.report["total_cost"] == 42
    assert positive.report["worst"]["lower"] == 658
    assert positive.report["first_passing_use"] == 7
    assert positive.choices_for(cases(60)) == ({"width": 4},) * 8
    held = check.account(extra_per_use_cost=9)
    assert held.report["first_passing_use"] is None and not held.report["accepted"]
    assert held.choices_for(cases(60)) == ({"width": 1},) * 8
    with pytest.raises(ValueError, match="batch"):
        held.choice_for(60)
    with pytest.raises(ValueError, match="positive clock price"):
        check.account(followup_seconds=3)
    assert len(calls) == 64


def test_pricing_a_hold_cannot_erase_reasons_or_change_the_frozen_comparisons():
    job, prior = setup([], clock=0)
    check = job.prepare_followup(
        cases(32), controls={"fixed": {"width": 4}}, retain_measurements=True
    )
    report = check.run()
    assert not report["accepted"]
    bill = check.account(extra_cost=1e-28, extra_per_use_cost=1e-27)
    assert not bill.report["accepted"] and bill.report["reasons"] == report["reasons"]
    assert bill.choice_for(52) == prior.fallback
    assert bill.report["report_root"] == report["root"]
    for name, pair in bill.report["panels"]["all"].items():
        assert pair["original_projection"] == report["panels"]["all"][name]["projection"]
    assert len(bill.report["panels"]["all"]) == 2


def test_precise_ledger_and_clock_disallow_a_positive_rounded_tie():
    # A tiny cost remains binding when it is smaller than the displayed unit.
    calls: list[int] = []
    job, _ = setup(calls, clock=0, compute=1e-23)
    check = job.prepare_followup(cases(32), extra_cost=899)
    assert check.run()["accepted"]
    bill = check.account(extra_cost=1).report
    assert bill["original_cost"] == 899 and bill["total_cost"] == 900
    exact = 900 + 64 * Fraction(1, 10**23)
    assert Fraction(*bill["cost_ratios"]["total"]) == exact
    assert Fraction(str(bill["worst"]["lower"])) == 900 - exact
    assert not bill["clears_net"] and bill["first_passing_use"] == 101


@pytest.mark.parametrize(
    "inputs",
    [
        {"followup_seconds": 0},
        {"extra_cost": True},
        {"extra_cost": -1},
        {"extra_per_use_cost": float("nan")},
    ],
)
def test_archived_comparison_rejects_incomplete_clocks_or_invalid_prices(inputs):
    job, prior = setup([])
    check = job.prepare_followup(cases(32), retain_measurements=True)
    original = check.run()
    with pytest.raises(ValueError):
        account_followup(prior.result, check.plan, original, **inputs)


def test_reopened_result_needs_a_saved_clock_and_exact_replay_before_repricing(tmp_path: Path):
    calls: list[int] = []

    def resume():
        job, original = setup(calls, profile=RSI.open(tmp_path), version="project-v1")
        check = job.prepare_followup(
            cases(32), host_seconds=6, extra_cost=3, retain_measurements=True
        )
        return original, check, check.run()

    old, live, first = resume()
    assert len(calls) == 64
    later, reopened, result = resume()
    assert first == result and old.result.to_dict() == later.result.to_dict()
    with pytest.raises(ValueError, match="original inclusive"):
        reopened.account()
    with pytest.raises(ValueError, match="original inclusive"):
        account_followup(later.result, reopened.plan, result)
    review = reopened.account(followup_seconds=20)
    assert live.account(followup_seconds=20).report == review.report
    assert review.report["total_cost"] == 29 and review.report["accepted"]
    prior, plan, report = json.loads(
        json.dumps([later.result.to_dict(), reopened.plan.to_dict(), result.to_dict()])
    )
    separate = Result.from_dict(prior)
    trusted = report["root"]
    assert (
        account_followup(separate, plan, report, followup_seconds=20, expected_root=trusted)
        == review.report
    )
    report["measurements"]["candidate"][0]["reads"] = 9
    report["root"] = digest({k: v for k, v in report.items() if k != "root"})
    with pytest.raises(ValueError, match="trusted report root"):
        account_followup(separate, plan, report, expected_root=trusted, followup_seconds=20)
    with pytest.raises(ValueError, match="measurement commitment"):
        account_followup(separate, plan, report, followup_seconds=20)
    assert len(calls) == 64
