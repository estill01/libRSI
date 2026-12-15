"""Connect a real activity window to one priced local investigation."""

import json
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Literal

import pytest

from librsi.identity import digest
from librsi.resources import AllocationPolicy, Cancelled, Return
from librsi.tuning import (
    Activity,
    Case,
    FunctionProfile,
    ProfileReport,
    Project,
    Trial,
    TrialEstimate,
    prepare,
    prioritize,
    select,
)


def _prepare(name: str, calls: list[str], *, count: int = 6) -> Trial:
    def app(order: int, *, batch: Literal[1, 2] = 1) -> int:
        calls.append(name)
        return (order + batch - 1) // batch

    return prepare(
        app,
        [Case(i) for i in range(1, count + 1)],
        name=name,
        objective="minimize work",
        measure=lambda operations, case: {"work": operations},
    )


def test_busiest_trial_loses_to_a_better_net_and_only_the_winner_runs() -> None:
    calls: list[str] = []
    large, small = _prepare("large", calls), _prepare("small", calls, count=12)
    activity = Activity()
    activity.record_total("large", calls=100, elapsed_ns=10000, work=900)
    activity.record_total("small", calls=50, elapsed_ns=500, work=400)
    direct = select(activity, [large, small])
    assert direct and direct.trial is large
    options = [TrialEstimate(large, next_cost=88), TrialEstimate(small, next_cost=4)]
    decision = prioritize(activity, options, unit="work", available=100)
    plan = decision.investigation
    assert plan and plan.trial is small
    assert plan.lead.component == "small" and [a.component for a in plan.alternatives] == ["large"]
    report = json.loads(json.dumps(decision.report.to_dict()))
    root = report.pop("root")
    assert digest(report) == root and report["evidence_root"] == plan.lead.evidence_root
    assert report["trials"]["large"]["expected_net"] == 2
    assert report["trials"]["small"]["expected_net"] == 36
    assert report["trials"]["large"]["activity_rank"] == 1
    assert report["trials"]["small"]["decision"] == "selected"
    assert not calls and not report["deployment_authorized"]
    assert prioritize(activity, options, unit="work", available=100).report["root"] == root
    filtered = prioritize(activity, options, unit="work", available=4)
    assert filtered.report["trials"]["large"]["decision"] == "unfunded"
    assert filtered.report["root"] != root
    with pytest.raises(ValueError, match="differs"):
        replace(decision, investigation=replace(plan, trial=large)).run()
    result = decision.run()
    assert result.config == {"batch": 2} and result.fallback == {"batch": 1}
    assert set(calls) == {"small"} and len(calls) <= small.plan["maximum_calls"]
    assert decision.run() is result and large.available and not small.available
    assert prioritize(activity, options, unit="work", available=100).report["selected"] == "large"


def test_positive_forecast_does_not_weaken_qualification_or_retry_the_runner_up() -> None:
    calls: list[str] = []
    first, other = _prepare("first", calls), _prepare("other", calls)
    activity = Activity()
    for name in ("first", "other"):
        activity.record_total(name, calls=20, elapsed_ns=200, work=150)
    options = [TrialEstimate(first, next_cost=1), TrialEstimate(other, next_cost=2)]
    decision = prioritize(activity, options, unit="work", available=5)
    assert decision.report["selected"] == "first"
    result = decision.run()
    effect = result.result.improvements["qualification"]["metrics"]["work"]
    # Both held-out groups improve, but uncertainty includes a loss.
    assert effect["wins"] == effect["n"] == 2 and effect["lower"] < 0
    assert result.config is None and result.fallback == {"batch": 1}
    assert set(calls) == {"first"} and other.available


def test_inadequate_dropped_or_cancelled_work_cannot_consume_an_alternative() -> None:
    calls: list[str] = []
    trial = _prepare("queue", calls)
    meter = Activity(limit=1)
    terms = [TrialEstimate(trial, next_cost=1)]

    def status(*, cap: int | None = None) -> str:
        decision = prioritize(meter, terms, unit="work", available=2, maximum_calls=cap)
        with pytest.raises(ValueError, match="no trial"):
            decision.run()
        return str(decision.report["trials"]["queue"]["decision"])

    meter.record_total("queue", calls=2, elapsed_ns=30, work=100)
    assert status() == "no-supported-signal"
    meter.record("queue", elapsed_ns=9, work=10)
    assert status(cap=trial.plan["maximum_calls"] - 1) == "call-limit"
    chosen = prioritize(
        meter, terms, unit="work", available=2, maximum_calls=trial.plan["maximum_calls"]
    )
    assert chosen.investigation
    assert not meter.record("unknown", elapsed_ns=50)
    assert status() == "dropped-observations"
    trial.cancel()
    assert status() == "unavailable"
    with pytest.raises(Cancelled):
        chosen.run()
    assert not calls


def test_declared_utility_requires_a_ceiling_and_retains_failed_history() -> None:
    trial = _prepare("load", [])
    meter = Activity()
    meter.record_total("load", calls=4, elapsed_ns=36, work=7)
    estimate = TrialEstimate(trial, next_cost=1)
    with pytest.raises(ValueError, match="per-use ceiling"):
        prioritize(meter, [estimate], available=2, unit="points")
    with pytest.raises(ValueError, match="one trial"):
        prioritize(meter, [estimate, estimate], available=2, unit="work")
    policy = AllocationPolicy(patience=1, periods=2, depth_discount=0.5)
    terms = replace(
        estimate, remaining_gain_per_use=1, depth=1, returns=(Return(0.5, -0.1, 20, True),)
    )
    plan = prioritize(meter, [terms], policy=policy, available=2, unit="points")
    rec = plan.report["trials"]["load"]
    assert plan.investigation and rec["expected_net"] == 0.2 and rec["historical_cost"] == 20
    assert rec["future_uses"] == 8 and rec["measured_cap"] is False
    failed = replace(terms, returns=(*terms.returns, Return(1000, 1, 6, False)))
    hold = prioritize(meter, [failed], policy=policy, available=2, unit="points")
    assert not hold.investigation
    assert hold.report["trials"]["load"]["decision"] == "stagnation"
    assert hold.report["trials"]["load"]["historical_cost"] == 26


def test_measured_upper_bound_keeps_an_indivisible_unit_and_blocks_ties() -> None:
    high = 2**53
    trial = _prepare("work", [])
    terms = TrialEstimate(trial, next_cost=high, remaining_gain_per_use=10**19)
    meter = Activity()
    policy = AllocationPolicy(initial_fraction=1)
    for increment in (0, 1):
        meter.snapshot(reset=True)
        meter.record_total("work", calls=7, elapsed_ns=1, work=high + increment)
        decision = prioritize(meter, [terms], available=high, unit="work", policy=policy)
        assert bool(decision.investigation) == bool(increment)
        assert decision.report["trials"]["work"]["expected_net"] == increment
    narrow = replace(terms, remaining_gain_per_use=0.2, next_cost=1.4)
    assert not prioritize(meter, [narrow], available=2, unit="work", policy=policy).investigation


def test_profile_self_time_can_supply_a_cap_only_with_adequate_coverage(tmp_path: Path) -> None:
    path = tmp_path / "quotes.py"
    source = """from typing import Literal
def lookup(n, *, batch: Literal[1, 2] = 1):
    return n*n
"""
    path.write_text(source, encoding="utf-8")
    mod = ModuleType("quotes")
    exec(compile(source, str(path), "exec", dont_inherit=True), vars(mod))
    project = Project.inspect(tmp_path)
    trial = prepare(mod.lookup, [Case(i, i * i) for i in range(6)], project=project)
    app = project.application
    name = "quotes:lookup"
    row = FunctionProfile(name, 3, 0, 0, 100, 180)
    sampled = ProfileReport(app.root, (row,), 1, 100, 200, ())
    terms = [TrialEstimate(trial, next_cost=9)]
    offer = prioritize(sampled, terms, available=12, application=app)
    assert offer.investigation and offer.report["trials"][name]["expected_net"] == 1
    thin = replace(sampled, unmapped_self_ns=101, wall_ns=201)
    hold = prioritize(thin, terms, available=12, application=app)
    assert hold.report["trials"][name]["decision"] == "insufficient-coverage"
    assert not hold.investigation and trial.available
    with pytest.raises(ValueError, match="application"):
        prioritize(sampled, terms, available=12)
