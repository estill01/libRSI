"""A paid pilot can only choose where to investigate, never qualify a change."""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from typing import Literal

import pytest

from librsi.autonomous import ImpactPolicy, Objective
from librsi.identity import digest
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger, Return
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    TrialEstimate,
    prepare,
    prepare_pilot,
    prioritize,
    verify_pilot,
)

type Log = list[tuple[str, int, int]]


def _activity() -> Activity:
    activity = Activity()
    activity.record_total("busy", calls=20, work=400, elapsed_ns=1_000)
    activity.record_total("rare", calls=5, work=100, elapsed_ns=100)
    return activity


def _rows(first: int, count: int = 4) -> list[Case]:
    return [Case(i, i, group=f"family-{i}") for i in range(first, first + count)]


def _option(
    name: str,
    calls: Log,
    *,
    hook: Callable[[int, int], None] | None = None,
    wrong: int | None = None,
    failed: str | None = None,
    shift: bool = False,
    first: int = 1,
    gain: int | None = None,
) -> Pilot:
    def lookup(order: int, *, index: Literal[0, 1] = 0) -> int:
        calls.append((name, order, index))
        if hook is not None:
            hook(order, index)
        return -order if index and order == wrong else order

    def judge(answer: int, case: Case) -> dict[str, int]:
        selected = calls[-1][-1]
        delta = gain if gain is not None else 1 if name == "busy" else 10
        if shift and case.value < 100:
            delta = -2
        return {
            "work": 20 - selected * delta,
            "correct": int(failed != ("new" if selected else "old")),
        }

    trial = prepare(
        lookup,
        _rows(first, 6),
        measure=judge,
        name=name,
        objective=Objective(minimize="work", constraints=["correct == 1"]),
    )
    return Pilot(TrialEstimate(trial, next_cost=4), setting={"index": 1}, cases=_rows(100), cost=3)


def test_prices_all_pilots_then_runs_only_one_fresh_comparison() -> None:
    calls: Log = []
    activity = _activity()
    busy, rare = _option("busy", calls), _option("rare", calls)
    ordinary = prioritize(activity, [busy.estimate, rare.estimate], unit="work", available=10)
    assert ordinary.report["selected"] == "busy"
    pilot = prepare_pilot(activity, [rare, busy], unit="work", available=10, maximum_calls=28)
    assert pilot.plan["ready"] and not calls
    assert pilot.plan["order"] == ("busy", "rare") and pilot.plan["pilot_calls"] == 16
    # The approval covers a fixed window, not later traffic or changed host lists.
    activity.record_total("rare", calls=500, work=10000, elapsed_ns=10000)
    assert isinstance(rare.cases, list) and isinstance(rare.setting, dict)
    rare.cases.clear()
    rare.setting["index"] = 0
    parent = Ledger(Budget(evaluations=4, compute_units=16))
    decision = pilot.run(ledger=parent)
    record = decision.report
    assert pilot.report == record and pilot.run() is decision
    assert record["resource_usage"]["compute_units"] == parent.usage["compute_units"] == 16
    assert parent.usage["evaluations"] == 4
    assert calls == [
        (name, 100 + i, arm)
        for name in ("busy", "rare")
        for i in range(4)
        for arm in ((1, 0) if i % 2 else (0, 1))
    ]
    assert record["selected"] == "rare" and not record["deployment_authorized"]
    assert record["trials"]["rare"]["net_ratio"] == (40, 1)
    assert record["trials"]["busy"]["screened_net"] == 10
    assert record["trials"]["busy"]["comparison"]["metrics"]["work"]["alpha"] == 0.025
    encoded = json.dumps([pilot.plan.to_dict(), record.to_dict()])
    assert "family-" not in encoded
    plan, saved = json.loads(encoded)
    assert verify_pilot(plan, saved, expected_root=record["root"]) == record
    assert len(calls) == 16
    chosen = decision.run()
    assert chosen.config == {"index": 1} and chosen.fallback == {"index": 0}
    assert calls[16:] == [
        ("rare", i, k) for rows in (range(1, 5), range(5, 7)) for k in (0, 1) for i in rows
    ]
    assert decision.run() is chosen and len(calls) == 28 and busy.estimate.trial.available


@pytest.mark.parametrize("field", ["effect", "input", "selected", "charge", "order"])
def test_pilot_replay_rejects_edited_claims_even_with_new_digests(field: str) -> None:
    calls: Log = []
    pilot = prepare_pilot(
        _activity(), [_option("busy", calls)], unit="work", available=10, maximum_calls=20
    )
    result = pilot.run().report
    plan, record = pilot.plan.to_dict(), result.to_dict()
    if field == "effect":
        record["trials"]["busy"]["comparison"]["metrics"]["work"]["lower"] = 5
    elif field == "input":
        record["observations"]["busy"]["baseline"][0]["work"] += 1
    elif field == "charge":
        record["resource_usage"]["compute_units"] -= 1
    elif field == "order":
        plan["trials"]["busy"]["challenger"] = {"index": 0}
        plan["root"] = digest({k: v for k, v in plan.items() if k != "root"})
        record["plan_root"] = plan["root"]
    else:
        record["selected"] = None
    record["root"] = digest({k: v for k, v in record.items() if k != "root"})
    with pytest.raises(ValueError):
        verify_pilot(plan, record, expected_root=result["root"])
    assert len(calls) == 8


def test_call_and_cost_caps_are_inclusive_and_apply_before_sampling() -> None:
    calls: Log = []
    options = [_option(k, calls) for k in ("busy", "rare")]
    for cap, available, reason in [(27, 10, "call-limit"), (28, 9.999999999999998, "unfunded")]:
        pilot = prepare_pilot(
            _activity(), options, unit="work", maximum_calls=cap, available=available
        )
        assert not pilot.plan["ready"] and reason in [r["reason"] for r in pilot.plan["reasons"]]
        decision = pilot.run()
        assert not decision.investigation and not calls
        saved = decision.report
        assert saved["resource_usage"]["compute_units"] == 0
        assert verify_pilot(pilot.plan, saved, expected_root=saved["root"]) == saved
    pilot = prepare_pilot(_activity(), options, unit="work", maximum_calls=28, available=10)
    parent = Ledger(Budget(evaluations=4, compute_units=15))
    with pytest.raises(BudgetExceeded):
        pilot.run(ledger=parent)
    assert not calls and pilot.report and pilot.report["state"] == "aborted"
    assert all(option.estimate.trial.available for option in options)


def test_ceiling_tie_and_historical_failures_leave_the_pilot_unstarted() -> None:
    calls: Log = []
    case = _option("rare", calls)
    for ceiling, returns in [(1.4, ()), (10, (Return(100, 0, 1, False),) * 3)]:
        estimate = replace(case.estimate, remaining_gain_per_use=ceiling, returns=returns)
        plan = prepare_pilot(
            _activity(),
            [replace(case, estimate=estimate)],
            unit="work",
            available=7,
            maximum_calls=20,
        )
        assert plan.plan["reasons"][0]["reason"] == "low-value"
        assert plan.run().report["pilot_quote"] == 0
    assert not calls


def test_positive_pilot_can_fail_qualification_without_funding_second_choice() -> None:
    calls: Log = []
    a, b = _option("busy", calls), _option("rare", calls, shift=True)
    pilot = prepare_pilot(_activity(), [a, b], unit="work", available=10, maximum_calls=28)
    decision = pilot.run()
    assert decision.report["selected"] == "rare"
    recommendation = decision.run()
    assert recommendation.config is None and recommendation.fallback == {"index": 0}
    assert all(n == "rare" for n, _, _ in calls[16:]) and a.estimate.trial.available


def test_hard_constraints_and_reference_veto_override_large_primary_gain() -> None:
    calls: Log = []
    a, b = _option("busy", calls, failed="old"), _option("rare", calls, wrong=102)
    pilot = prepare_pilot(_activity(), [a, b], unit="work", available=10, maximum_calls=28)
    decision = pilot.run()
    assert decision.investigation is None
    rows = decision.report["trials"]
    assert rows["busy"]["decision"] == "invalid-baseline"
    assert rows["rare"]["comparison"]["violations"] == ("matches_reference",)
    assert rows["rare"]["decision"] == "pilot-failed"
    with pytest.raises(ValueError, match="no trial"):
        decision.run()


def test_same_input_or_group_never_counts_as_later_evidence() -> None:
    calls: Log = []
    a, b = _option("busy", calls), _option("rare", calls, first=20)
    bad = [
        [Case.call((), {"order": 4}, expected=4, group="a-new-name"), *_rows(100)],
        [Case(50, 50, group="family-6"), *_rows(100)],
        [Case(20, 20, group="another-name"), *_rows(100)],
    ]
    for rows in bad:
        with pytest.raises(ValueError, match="fresh|overlap"):
            prepare_pilot(
                _activity(),
                [replace(a, cases=rows), b],
                unit="work",
                maximum_calls=40,
                available=12,
            )
    assert not calls
    pilot = prepare_pilot(_activity(), [a, b], unit="work", maximum_calls=40, available=12)
    decision = pilot.run()
    assert decision.run().config
    trial = b.estimate.trial
    price = ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.01)
    for reused in (Case(103, 103, group="alias"), Case(401, 401, group="family-100")):
        with pytest.raises(ValueError, match="pilot"):
            trial.prepare_followup([reused, *_rows(200)], impact=price)
    report = trial.prepare_followup(_rows(200), impact=price).run()
    assert report["accepted"]


def test_cancellation_blocks_concurrent_trial_and_preserves_the_first_charge() -> None:
    calls: Log = []
    started, release = Event(), Event()

    def wait(order: int, arm: int) -> None:
        started.set()
        assert release.wait(5)

    a, b = _option("busy", calls, hook=wait), _option("rare", calls)
    pilot = prepare_pilot(_activity(), [a, b], unit="work", maximum_calls=28, available=10)
    competitor = prepare_pilot(_activity(), [b, a], unit="work", maximum_calls=28, available=10)
    ledger = Ledger(Budget(compute_units=16))
    with ThreadPoolExecutor(1) as pool:
        work = pool.submit(pilot.run, ledger=ledger)
        try:
            assert started.wait(5)
            assert not a.estimate.trial.available and not b.estimate.trial.available
            with pytest.raises(RuntimeError, match="during pilot"):
                b.estimate.trial.run()
            with pytest.raises(RuntimeError, match="sampled"):
                competitor.run()
            pilot.cancel()
        finally:
            release.set()
        with pytest.raises(Cancelled):
            work.result(timeout=5)
    assert len(calls) == 1 and ledger.usage["compute_units"] == 1
    assert pilot.report and pilot.report["state"] == "aborted"
    assert pilot.report["resource_usage"]["compute_units"] == 1
    with pytest.raises(RuntimeError, match="interrupted"):
        pilot.run()
    assert competitor.report and not competitor.report["observations"]


def test_failed_pilot_cannot_resample_or_silently_change_reports() -> None:
    calls: Log = []

    def fail(order: int, arm: int) -> None:
        if order >= 100 and arm == 1:
            raise TimeoutError("private details must not leak")

    a = _option("busy", calls, hook=fail)
    pilot = prepare_pilot(_activity(), [a], unit="work", maximum_calls=20, available=10)
    with pytest.raises(TimeoutError):
        pilot.run()
    assert pilot.report and "private details" not in str(pilot.report)
    assert pilot.report["resource_usage"]["compute_units"] == 2
    with pytest.raises(RuntimeError, match="sampled"):
        prepare_pilot(_activity(), [a], unit="work", maximum_calls=20, available=10).run()
    assert a.estimate.trial.run().config
    with pytest.raises(ValueError, match="pilot"):
        a.estimate.trial.prepare_followup(
            _rows(100), impact=ImpactPolicy(uses=3, value_per_unit=1, compute_unit_cost=1)
        )


def test_per_use_price_and_measured_work_keep_exact_large_unit() -> None:
    calls: Log = []
    amount = 2**53 + 1
    item = _option("rare", calls, gain=1)
    priced = replace(
        item,
        cost=1,
        value_per_unit=amount,
        estimate=replace(
            item.estimate, next_cost=5 * amount - 1, remaining_gain_per_use=2 * amount
        ),
    )
    pilot = prepare_pilot(
        _activity(), [priced], unit="units", available=5 * amount, maximum_calls=20
    )
    result = pilot.run()
    assert result.report["trials"]["rare"]["net_ratio"] == (0, 1)
    assert not result.investigation and len(calls) == 8
    with pytest.raises(ValueError, match="already"):
        prepare_pilot(_activity(), [priced], unit="work", maximum_calls=20, available=5 * amount)
