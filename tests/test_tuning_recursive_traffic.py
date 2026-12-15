"""Keep measured frame counts, replay opportunities and per-use prices distinct."""

from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest

from librsi.resources import AllocationPolicy, Return
from librsi.tuning import (
    Activity,
    Case,
    FunctionProfile,
    Pilot,
    ProfileReport,
    Project,
    TrialEstimate,
    prepare_pilot,
    prioritize,
    scout,
    select,
)

_BILLING = """from typing import Literal

def nested_fee(subaccounts, *, method: Literal["step", "onepass"]="step"):
    if method == "onepass":
        return sum(subaccounts)
    return subaccounts[0] + nested_fee(subaccounts[1:]) if subaccounts else 0

def replay(begin=1, count=3):
    for i in range(begin, begin + count):
        nested_fee(list(range(i, i + 50)))
"""

_NAME = "billing:nested_fee"


def _billing(tmp_path: Path):
    path = tmp_path / "billing.py"
    path.write_text(_BILLING, encoding="utf-8")
    app = ModuleType("billing")
    exec(compile(_BILLING, str(path), "exec", dont_inherit=True), vars(app))
    project = Project.inspect(tmp_path)
    ranking = scout(project, app.replay, allow=[app.nested_fee])
    window = ranking.capture()
    assert window.collect(lambda: app.replay(20, 6))["accepted"] == 6
    return app, project, ranking, window.prepare()


def test_billing_profile_counts_one_use_for_each_collectible_request(tmp_path: Path) -> None:
    app, project, ranking, trial = _billing(tmp_path)
    profile = ranking.profile
    row = next(x for x in profile.functions if x.component == _NAME)
    assert (row.calls, row.recursive_calls, row.outer_calls) == (153, 150, 3)
    assert profile.matched_calls == 154 and profile.call_coverage == 1
    assert ranking.lead.outer_calls == 3
    assert ranking.lead.observed["elapsed_ns"] == row.self_ns

    # Investigating costs five cents. Even eliminating the full one cent of
    # estimated work per request cannot recover that cost in this window.
    quote = TrialEstimate(trial, next_cost=5, remaining_gain_per_use=1)
    decision = prioritize(
        profile, [quote], unit="cents", available=10, application=project.application
    )
    receipt = decision.report["trials"][_NAME]
    assert receipt["observed"]["calls"] == 153
    assert receipt["observed"]["recursive_calls"] == 150
    assert receipt["future_uses"] == 3 and receipt["expected_net"] == -4.7
    assert receipt["decision"] == "low-value" and decision.investigation is None
    assert trial.available

    thin = scout(project, profile, allow=[app.nested_fee], minimum_calls=4)
    assert thin.lead is None and thin.skipped == {_NAME: "insufficient-calls"}
    assert select(profile, [trial], application=project.application, minimum_calls=4) is None


def test_recursive_measured_ceiling_and_pilot_history_use_the_same_call_unit(
    tmp_path: Path,
) -> None:
    _, project, _, trial = _billing(tmp_path)
    app = project.application
    # Nine unwinds across three requests are valid raw diagnostics, even
    # though only the three outer calls are eligible for separate replay.
    row = FunctionProfile(_NAME, 9, 6, 9, 31, 31)
    profile = ProfileReport(app.root, (row,), 0, 0, 31, ())
    (lead,) = profile.rank(application=app, focus="errors")
    assert lead.observed["failed"] == 9 and lead.outer_calls == 3
    quote = TrialEstimate(trial, next_cost=30)
    candidate = prioritize(
        profile, [quote], available=35, application=app, policy=AllocationPolicy(initial_fraction=1)
    )
    receipt = candidate.report["trials"][_NAME]
    assert receipt["remaining_gain_per_use"] == 31 / 3
    assert receipt["future_uses"] == 3 and receipt["expected_net"] == 1

    # Two periods with three requests each and a successful prior saving
    # of four units per request leave the next study one unit short.
    quote = replace(quote, next_cost=25, returns=(Return(4, 0, 1, True),))
    offer = Pilot(
        quote,
        setting={"method": "onepass"},
        cases=[Case([j, 2], j + 2) for j in range(70, 74)],
        cost=1,
    )
    study = prepare_pilot(
        profile,
        [offer],
        available=35,
        maximum_calls=100,
        application=app,
        policy=AllocationPolicy(periods=2),
    )
    plan = study.plan["trials"][_NAME]
    assert plan["ceiling_ratio"] == (31, 3) and plan["future_uses"] == 6
    assert plan["upper_before_pilots"] == -1 and plan["prior_decision"] == "low-value"
    assert not study.plan["ready"] and study.plan["reasons"] == ({"reason": "low-value"},)
    assert trial.available


def test_aggregate_recursion_keeps_raw_totals_and_breaks_ties_by_outer_volume() -> None:
    activity = Activity()
    for invalid in (-1, True, 2.5, 3, 4):
        with pytest.raises(ValueError):
            activity.record_total("billing", calls=3, recursive_calls=invalid, elapsed_ns=1)
    assert not activity.snapshot()["operations"]
    activity.record_total("billing", calls=102, recursive_calls=100, elapsed_ns=20)
    activity.record_total("billing", calls=51, recursive_calls=50, elapsed_ns=10)
    activity.record_total("shipping", calls=4, elapsed_ns=30)
    shipping, billing = activity.rank()
    assert shipping.component == "shipping" and "recursive_calls" not in shipping.observed
    assert (shipping.outer_calls, billing.outer_calls) == (4, 3)
    assert shipping.share == billing.share == 0.5
    (eligible,) = activity.rank(minimum_calls=4)
    assert eligible.component == "shipping" and eligible.share == 0.5
    assert not activity.snapshot(reset=True)["dropped"]
    assert not activity.rank()
