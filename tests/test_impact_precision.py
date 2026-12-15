"""A fixed decision must survive grouping, realistic price ties and native recovery."""

from __future__ import annotations

from decimal import Inexact, Rounded, localcontext
from fractions import Fraction
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy, Objective, Target
from librsi.identity import digest
from librsi.tuning import Case, prepare

_HIGH = 2**53
_INPUTS = [Case(i) for i in range(4)]
_GROUPS = [Case(i, group=str(i // 2)) for i in range(10, 14)]


def _score(value, case):
    return {"score": value}


def test_true_group_difference_controls_the_net_decision_at_large_offsets():
    def task(n, *, mode: Literal[1, 2] = 1):
        if n < 10:
            return mode * 2
        return _HIGH + 2 * (n % 2) if mode == 1 else _HIGH + 2

    # Every raw observation is exactly representable. In each family, the
    # paired deltas are 2 and 0. Rounding the baseline group mean gives a
    # misleading gain of 2 and incorrectly pays for the fixed cost.
    trial = prepare(
        task,
        _INPUTS,
        objective="maximize score",
        measure=_score,
        verification=_GROUPS,
        impact=ImpactPolicy(uses=1, value_per_unit=1, compute_unit_cost=0, setup_cost=1.5),
    )
    review = trial.run()
    assert review.config is None and trial.choice() == {"mode": 1}
    assert review.impact and not review.impact["accepted"]
    contrast = review.impact["panels"]["all"]["baseline"]
    metric = contrast["comparison"]["metrics"]["score"]
    assert metric["baseline"] == _HIGH + 1 and metric["candidate"] == _HIGH + 2
    assert metric["deltas"] == (1, 1) and metric["n"] == 2
    assert metric["mean"] == metric["lower"] == 1
    assert contrast["projection"]["net"] == -0.5
    assert contrast["projection"]["first_passing_use"] == 2


def test_single_unit_violation_survives_native_measurement_and_custom_scoring():
    def task(n, *, mode: Literal[1, 2] = 1):
        return mode * 2, _HIGH + int(mode == 2 and n == 10)

    def judge(result, case):
        return {"score": result[0], "bytes": result[1]}

    goal = Objective(maximize="score", constraints=[f"bytes <= {_HIGH}"])
    row = goal.measure({"score": 4, "bytes": _HIGH + 1})
    assert row["bytes"] == _HIGH + 1 and goal.violations(row) == ("bytes",)
    exact = Objective(maximize="score", constraints=[f"bytes == {_HIGH + 1}.0"])
    assert not exact.violations(row)
    assert exact.violations({"score": 4, "bytes": _HIGH}) == ("bytes",)
    with pytest.raises(ValueError, match="precision"):
        Objective(maximize="score", constraints=["bytes <= 1.00000000000000001"])
    with pytest.raises(ValueError, match="finite"):
        goal.measure({"score": 4, "bytes": 10**500})
    review = prepare(
        task,
        _INPUTS,
        objective=goal,
        measure=judge,
        verification=_GROUPS,
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0),
    ).run()
    assert review.result.improvements["qualification"]["accepted"]
    assert review.config is None and review.impact
    check = review.impact["panels"]["all"]["baseline"]
    assert check["comparison"]["violations"] == ("bytes",)
    assert [row["reason"] for row in review.impact["reasons"]] == ["constraint"]


@pytest.mark.parametrize("decimal", [True, False], ids=["decimal-delta", "recurring-mean"])
def test_exact_break_even_cannot_be_rounded_into_a_positive_recommendation(decimal):
    def task(n, *, mode: Literal[0, 1] = 0):
        if decimal:
            return 0.8 if mode else 0.1
        return (3 if n % 3 == 0 else 1) if mode else 0

    def rows(start):
        return [Case(i, group=str(i // 3)) for i in range(start, start + 6)]

    uses, cost = (1, 0.7) if decimal else (3, 5)
    options: dict[str, Any] = dict(
        objective="maximize score", measure=_score, qualification=rows(6)
    )
    first = prepare(task, rows(0), **options).run()
    assert first.config == {"mode": 1}
    assert first.net_lower(uses=uses, value_per_unit=1, investigation_cost=cost) == 0
    policy = ImpactPolicy(uses=uses, value_per_unit=1, compute_unit_cost=0, setup_cost=cost)
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = context.traps[Rounded] = True
        review = prepare(task, rows(0), **options, verification=rows(12), impact=policy).run()
    assert review.impact and review.config is None
    row = review.impact["panels"]["all"]["baseline"]
    assert row["projection"]["lower"] == row["projection"]["net"] == 0
    assert not row["projection"]["clears_net"]
    assert row["projection"]["first_passing_use"] == uses + 1
    metric = row["comparison"]["metrics"]["score"]
    if decimal:
        assert metric["lower"] == 0.7 and "ratios" not in metric
    else:
        assert metric["lower"] == 5 / 3 and metric["ratios"]["lower"] == (5, 3)


def test_centering_preserves_group_variation_and_adjusted_student_uncertainty():
    goal = Objective(maximize="gain", minimize="wait")
    baseline = [goal.measure({"gain": 0, "wait": 5})] * 4
    # Unrounded group gains are 2**53 - 0.5 and 2**53 + 0.5. Both means
    # collapse to the same float without centering before the Student fit.
    candidate = [goal.measure({"gain": _HIGH + change, "wait": 5}) for change in (-1, 0, 0, 1)]
    review = goal.compare(baseline, candidate, comparisons=2, groups=("a", "a", "b", "b"))
    assert review["accepted"]
    metric = review["metrics"]["gain"]
    assert metric["alpha"] == 0.05 / 4 and metric["n"] == 2
    assert metric["mean"] == _HIGH and metric["lower"] < _HIGH < metric["upper"]
    # For one degree of freedom the Student quantile is a Cauchy quantile.
    from math import pi, tan

    radius = Fraction(_HIGH) - Fraction(*metric["ratios"]["lower"])
    assert float(radius) == pytest.approx(0.5 / tan(pi * metric["alpha"] / 2))
    assert review["metrics"]["wait"]["ties"] == 2


def test_reopened_review_keeps_sub_ulp_charges_and_the_interrupted_call(tmp_path):
    seen = []

    def judge(config, row, *, ledger):
        pair = config["option"], row
        seen.append(pair)
        if pair == (0, 0):
            ledger.charge(cost_usd=1)
        if pair == (0, 1):
            ledger.charge(cost_usd=1.1e-16)
        if len(seen) == 9:
            raise InterruptedError("first verification call")
        return {"score": config["option"]}

    # 3 * 0.33333333333333337 exactly covers both reported charges. The
    # public float total alone is one and would make the decision positive.
    inputs: dict[str, Any] = dict(
        target=Target("deferred", {"option": 0}, {"option": [0, 1]}),
        evaluator=judge,
        objective="maximize score",
        development_cases=[0, 1],
        qualification_cases=[2, 3],
        verification_cases=[4, 5],
        impact=ImpactPolicy(uses=3, value_per_unit=0.33333333333333337, compute_unit_cost=0),
        budget=Budget(evaluations=6, compute_units=13),
        search="grid",
        transfer=False,
    )
    with pytest.raises(InterruptedError):
        RSI.open(tmp_path).improve(**inputs)
    stopped = seen[-1]
    result = RSI.open(tmp_path).improve(**inputs)
    assert result.disposition == "impact-hold"
    assert result.resource_usage["compute_units"] == len(seen) == 13
    assert len(set(seen)) == 12 and seen.count(stopped) == 2
    review = result.verification
    assert review["total_cost"] == 1.0
    assert Fraction(*review["cost_ratios"]["reported"]) == 1 + Fraction("1.1e-16")
    assert review["cost_ratios"]["total"] == review["cost_ratios"]["reported"]
    projection = review["panels"]["all"]["baseline"]["projection"]
    assert projection["lower"] == 0 and projection["first_passing_use"] == 4
    assert digest({key: value for key, value in review.items() if key != "root"}) == review["root"]
    assert RSI.open(tmp_path).improve(**inputs) == result and len(seen) == 13


def test_extreme_measurements_are_either_finite_or_refused_before_reporting():
    objective = Objective(maximize="score")
    assert objective.scores([objective.measure(1e308)] * 2) == (1e308,)
    with pytest.raises(ValueError, match="precision"):
        Objective(maximize="score", constraints=["cost >= 1e-999999999999999999999"])
    with pytest.raises(ValueError, match="finite"):
        objective.compare([objective.measure(-1e308)] * 2, [objective.measure(1e308)] * 2)
    with pytest.raises(ValueError, match="independent"):
        objective.compare(
            [objective.measure(1)] * 2, [objective.measure(2)] * 2, groups=("one", "one")
        )

    def task(n, *, mode: Literal[0, 1] = 0):
        return mode / 10

    options: dict[str, Any] = dict(objective="maximize score", measure=_score)
    qualified = prepare(task, _INPUTS, **options).run()
    with pytest.raises(ValueError, match="rescale"):
        qualified.net_lower(uses=1, value_per_unit=5e-324, investigation_cost=0)
    policy = ImpactPolicy(uses=1, value_per_unit=5e-324, compute_unit_cost=0)
    trial = prepare(task, _INPUTS, **options, verification=_GROUPS, impact=policy)
    with pytest.raises(ValueError, match="rescale"):
        trial.run()
    with pytest.raises(RuntimeError, match="complete"):
        trial.choice()
