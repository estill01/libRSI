"""Deterministic downstream tests for selector qualification and nested budgets."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from statistics import fmean

import pytest

from librsi.experimental import paired_effect
from librsi.recursion import RecursionPolicy, SelectorProblem, evaluate_selector, optimize_selector
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import Real, Space, selector_defaults


def ledger(limit):
    return Ledger(Budget(evaluations=limit))


def _amount(row, field):
    ratio = row.get("ratios", {}).get(field)
    value = Fraction(*ratio) if ratio else Fraction(str(row[field]))
    assert row[field] == float(value)
    return value


def landscape(index, radius=0.25, visits=None):
    """Symmetric peaks at 0.5 ± radius. Local and boundary probes can each win.

    The incumbent scores 4.5. The midpoint earns 9 on every task, so only a
    selector's second evaluation can distinguish the alternatives. Different
    radii control which follow-up strategy is useful without inspecting it.
    """

    def score(point):
        if visits is not None:
            visits.append((index, point["x"]))
        error = (abs(point["x"] - 0.5) - radius) / radius
        return (10.0 - error**2,)

    return SelectorProblem(
        f"task-{index}",
        Space({"x": Real(0, 1)}),
        score,
        (4.5,),
        trials=2,
        seed=index,
        cost_weight=0.125,
    )


@pytest.mark.parametrize(
    ("radii", "expected_wins", "accepted"),
    [
        ((0.23, 0.25, 0.27), 3, True),
        ((0.47, 0.48, 0.49), 0, False),
        ((0.25, 0.25, 0.50), 2, False),  # A positive mean alone is insufficient.
    ],
)
def test_real_selector_competition_separates_development_from_unseen_tasks(
    radii, expected_wins, accepted
):
    calls: list[tuple[int, float]] = []
    training = [landscape(0, visits=calls)]
    holdout = [landscape(i, r, calls) for i, r in enumerate(radii, 1)]
    # Three development arms × 2, two policy proposals and two unseen arms × 6.
    owner = ledger(20)
    previous = selector_defaults()
    study = optimize_selector(training, holdout, ledger=owner, initial=previous)
    assert previous == selector_defaults()
    assert owner.usage["evaluations"] == 20
    assert [i for i, _ in calls] == [0] * 6 + ([1, 1, 2, 2, 3, 3] * 2)
    assert len(study.levels) == 1
    level = study.levels[0]
    assert level["training"] == ("task-0",)
    assert level["tasks"] == ("task-1", "task-2", "task-3")
    assert level["nested_stop"] == "evidence-limit"
    assert level["accepted"] is accepted
    assert level["cost"]["evaluations"] == 20
    assert max(t["scores"][0] for t in level["candidates"]) > level["baseline_utility"]
    # Independently recompute the two paired returns from the recorded queries.
    delta = []
    for i, task in enumerate(holdout):
        values = []
        independent = landscape(i + 1, radii[i])
        for j, arm in enumerate(("baseline", "revision")):
            start = 6 + j * 6 + 2 * i
            best = max(independent.evaluate({"x": x})[0] for _, x in calls[start : start + 2])
            gross = Fraction(str(best)) - Fraction(str(task.baseline[0]))
            expected = gross - task.trials * Fraction(str(task.cost_weight))
            report = level[arm][i]
            assert report["cost"] == task.trials
            assert _amount(report, "gain") == gross
            assert _amount(report, "utility") == expected
            values.append(expected)
        delta.append(values[1] - values[0])
    # The center and symmetry must survive reporting exactly. The independent
    # Student calculation operates on the unscaled floating-point deltas.
    measured = level["effect"]
    center = sum(delta, Fraction()) / len(delta)
    assert _amount(measured, "mean") == center
    assert _amount(measured, "lower") + _amount(measured, "upper") == 2 * center
    effect = paired_effect(list(map(float, delta)))
    for field, value in effect.to_dict().items():
        if field in ("mean", "lower", "upper"):
            assert measured[field] == pytest.approx(value, rel=1e-14, abs=1e-14)
        else:
            assert measured[field] == value
    assert effect.wins == expected_wins
    assert accepted == (effect.lower > 0)
    if accepted:
        assert study.stop_reason == "qualified"
        assert study.selector == {**previous, **level["proposed"]} != previous
        assert study.cumulative_gain == pytest.approx(fmean(delta))
    else:
        assert study.stop_reason == "insufficient-downstream-gain"
        assert study.selector == previous and study.cumulative_gain == 0
        if expected_wins:
            assert effect.mean > 0 and effect.lower < 0


def test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain():
    training = [landscape(i) for i in range(3)]
    holdout = [landscape(i, r) for i, r in enumerate((0.23, 0.25, 0.27), 3)]
    # The outer experiment needs 32 evaluations. A child needs at least
    # 3 × 6 + 2 + 2 × 12 = 44 for a complete independent comparison.
    below = ledger(75)
    one = optimize_selector(training, holdout, ledger=below)
    assert len(one.levels) == 1 and one.levels[0]["nested_stop"] == "insufficient-budget"
    assert below.usage["evaluations"] == 32
    owner = ledger(76)
    nested = optimize_selector(training, holdout, ledger=owner)
    inner, outer = nested.levels
    assert (inner["depth"], outer["depth"]) == (2, 1)
    assert inner["training"] == ("selector/task-0",)
    assert inner["reason"] == "no-development-gain" and not inner["accepted"]
    assert outer["training"] == tuple(p.name for p in training)
    assert outer["tasks"] == tuple(p.name for p in holdout)
    assert owner.usage["evaluations"] == 32 + inner["cost"]["evaluations"] == 52
    assert outer["accepted"] and nested.cumulative_gain == one.cumulative_gain > 0
    assert nested.cumulative_gain == outer["effect"]["mean"]
    limited = optimize_selector(
        training, holdout, ledger=ledger(76), policy=RecursionPolicy(max_depth=1)
    )
    assert len(limited.levels) == 1 and limited.levels[0]["nested_stop"] == "depth-limit"


def test_stops_without_spending_protected_allowance_or_exposing_unseen_work():
    visits: list[tuple[int, float]] = []
    train = [landscape(0, visits=visits)]
    test = [landscape(i, visits=visits) for i in (1, 2, 3)]
    short = ledger(19)
    insufficient = optimize_selector(train, test, ledger=short)
    assert insufficient.stop_reason == "insufficient-budget" and not insufficient.levels
    assert short.usage["evaluations"] == 0 and not visits
    cancelled = ledger(20)
    cancelled.cancel()
    with pytest.raises(Cancelled):
        optimize_selector(train, test, ledger=cancelled)
    assert not visits
    # Requiring strictly more than the achievable development gain prevents
    # looking at any protected cases, including when the threshold is met exactly.
    study = optimize_selector(
        train, test, ledger=ledger(20), policy=RecursionPolicy(minimum_gain=1.0)
    )
    assert study.stop_reason == "no-development-gain"
    assert study.cumulative_gain == 0
    assert [i for i, _ in visits] == [0] * 6
    assert study.levels[0]["cost"]["evaluations"] == 8


def test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged():
    task = replace(landscape(0), baseline=(0, 3), gain_index=1, evaluate=lambda _: (-1, 1000))
    result = evaluate_selector({}, task, ledger=ledger(2))
    assert result == {"gain": 0.0, "cost": 2.0, "utility": -0.25}
    viable = replace(task, evaluate=lambda _: (0, 5))
    assert evaluate_selector({}, viable, ledger=ledger(2))["utility"] == 1.75
    nested = viable.lift(2)
    assert nested.maximum == 6
    with pytest.raises(BudgetExceeded):
        evaluate_selector({}, nested, ledger=ledger(5))
    owner = ledger(6)
    assert evaluate_selector({}, nested, ledger=owner) == {
        "gain": 2.0,
        "cost": 6.0,
        "utility": 1.25,
    }
    assert owner.usage["evaluations"] == 6


@pytest.mark.parametrize(
    "fields",
    [
        {"name": " "},
        {"space": object()},
        {"evaluate": None},
        {"trials": True},
        {"trials": 0},
        {"seed": True},
        {"baseline": []},
        {"baseline": "25"},
        {"baseline": 0.1},
        {"baseline": (True,)},
        {"baseline": (float("inf"),)},
        {"gain_index": -1},
        {"gain_index": 1},
        {"gain_index": False},
        {"gain_index": 0.5},
        {"cost_weight": -1},
        {"cost_weight": True},
        {"cost_weight": float("nan")},
        {"child": object()},
    ],
)
def test_invalid_downstream_problem(fields):
    with pytest.raises(ValueError):
        replace(landscape(0), **fields)


def test_freeze_baseline_and_reject_incomplete_or_overlapping_splits():
    values = [4.5]
    task = replace(landscape(0), baseline=values)
    values[0] = 10.0
    assert task.baseline == (4.5,)
    with pytest.raises(ValueError, match="unique"):
        optimize_selector([task], [task, landscape(1)], ledger=ledger(80))
    with pytest.raises(ValueError, match="two unseen"):
        optimize_selector([task], [landscape(1)], ledger=ledger(80))
    with pytest.raises(ValueError, match="development"):
        optimize_selector([], [task, landscape(1)], ledger=ledger(80))


@pytest.mark.parametrize(
    "fields",
    [
        {"downstream_trials": 1},
        {"downstream_trials": True},
        {"cost_weight": -1},
        {"cost_weight": True},
        {"cost_weight": float("inf")},
        {"fraction": 0},
        {"fraction": True},
        {"fraction": 1.01},
        {"trials": 1},
        {"trials": 2.0},
        {"max_depth": False},
        {"max_depth": 0},
        {"minimum_gain": -0.1},
        {"minimum_gain": True},
        {"minimum_gain": float("nan")},
    ],
)
def test_invalid_recursive_policy(fields):
    with pytest.raises(ValueError):
        RecursionPolicy(**fields)
