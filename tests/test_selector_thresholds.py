"""Exercise paid and thresholded selector gates through real downstream searches."""

from dataclasses import replace

import pytest

from librsi.experimental import paired_effect
from librsi.recursion import RecursionPolicy, SelectorProblem, evaluate_selector, optimize_selector
from librsi.resources import Budget, Ledger
from librsi.search import Real, Space, selector_defaults


def _task(
    index: int,
    visits: list[tuple[int, float]],
    *,
    baseline: float = 0.25,
    center: float = 0.50,
    boundary: float = 0.50,
    local: float = 0.62,
    price: float = 0.10,
) -> SelectorProblem:
    # Both arms start at the center. The next point is a boundary for the
    # incumbent and a quarter step from the center for each proposed policy.
    def score(point):
        x = point["x"]
        visits.append((index, x))
        return ({0.5: center, 0.25: local, 0.75: local}.get(x, boundary),)

    return SelectorProblem(
        f"site-{index}",
        Space({"x": Real(0, 1)}),
        score,
        (baseline,),
        2,
        seed=index,
        cost_weight=price,
    )


def test_opposing_paid_results_cancel_before_any_held_out_calls() -> None:
    calls: list[tuple[int, float]] = []
    first = _task(0, calls, baseline=0.10, center=0.30, boundary=0.30, local=0.40)
    second = _task(1, calls, boundary=0.60, local=0.50)
    owner = Ledger(Budget(evaluations=22))
    study = optimize_selector([first, second], [_task(i, calls) for i in (2, 3)], ledger=owner)
    # After two 0.10 payments, (0 + 0.15)/2 equals (0.10 + 0.05)/2.
    level = study.levels[0]
    assert level["baseline_utility"] == 0.075
    assert [r["scores"] for r in level["candidates"]] == [(0.075,), (0.075,)]
    assert study.stop_reason == "no-development-gain" and study.selector == selector_defaults()
    assert [i for i, _ in calls] == [0, 0, 1, 1] * 3
    assert all(x == 0.5 for _, x in calls[::2])
    assert all(x in (0, 1) for _, x in calls[1:4:2])
    assert all(x in (0.25, 0.75) for _, x in calls[5::2])
    assert owner.usage["evaluations"] == level["cost"]["evaluations"] == 14


@pytest.mark.parametrize(("price", "initial"), [(0.10, 0.0), (0.0, 0.20)])
def test_nonzero_reference_is_settled_before_a_strict_margin(price: float, initial: float) -> None:
    calls: list[tuple[int, float]] = []
    train = _task(0, calls, baseline=0.10, center=0.30, boundary=0.30, local=0.40, price=price)
    study = optimize_selector(
        [train],
        [_task(i, calls, price=price) for i in (1, 2)],
        ledger=Ledger(Budget(evaluations=16)),
        policy=RecursionPolicy(minimum_gain=0.10),
    )
    level = study.levels[0]
    assert study.stop_reason == "no-development-gain" and not level["accepted"]
    assert level["baseline_utility"] == initial
    assert level["cost"]["evaluations"] == 8 and len(calls) == 6
    assert {i for i, _ in calls} == {0}


@pytest.mark.parametrize(
    ("train", "held", "reason", "gain"),
    [
        (0.62, 0.90, "no-development-gain", 0.0),
        (0.95, 0.62, "insufficient-downstream-gain", 0.0),
        (0.95, 0.6200000000000001, "qualified", 0.1200000000000001),
    ],
)
def test_exactly_reportable_utilities_still_need_settled_differences(
    train: float, held: float, reason: str, gain: float
) -> None:
    # Both utilities can be displayed exactly in decimal. Binary arithmetic
    # would still make 0.17 > 0.05 + 0.12 and 0.17 - 0.05 > 0.12.
    calls: list[tuple[int, float]] = []
    owner = Ledger(Budget(evaluations=16))
    study = optimize_selector(
        [_task(0, calls, local=train)],
        [_task(i, calls, local=held) for i in (1, 2)],
        ledger=owner,
        policy=RecursionPolicy(minimum_gain=0.12),
    )
    level = study.levels[0]
    assert study.stop_reason == reason and study.cumulative_gain == gain
    assert level["accepted"] == (gain > 0)
    assert (study.selector == selector_defaults()) == (gain == 0)
    if reason == "no-development-gain":
        assert level["baseline_utility"] == 0.05 and "effect" not in level
        assert [r["scores"] for r in level["candidates"]] == [(0.17,), (0.17,)]
        assert [i for i, _ in calls] == [0] * 6 and owner.usage["evaluations"] == 8
    else:
        assert [i for i, _ in calls] == [0] * 6 + [1, 1, 2, 2] * 2
        assert owner.usage["evaluations"] == 16
        assert level["effect"]["lower"] == level["effect"]["mean"] == (gain or 0.12)
        assert level["effect"]["wins"] == 2


def test_lifted_gain_is_settled_and_all_calls_are_charged_once() -> None:
    leaf = SelectorProblem(
        "leaf", Space({"x": [1]}), lambda _: (0.30,), (0.10,), 1, cost_weight=0.10
    )
    prior = leaf.lift(2)
    expected = evaluate_selector({}, prior, ledger=Ledger(Budget(evaluations=4)))
    assert expected == {"gain": 0.20, "cost": 4.0, "utility": -0.20}
    owner = Ledger(Budget(evaluations=32))
    study = optimize_selector(
        [prior], [replace(leaf, name=f"h-{i}").lift(2) for i in (1, 2)], ledger=owner
    )
    assert study.stop_reason == "no-development-gain" and owner.usage["evaluations"] == 14
    assert study.levels[0]["baseline_utility"] == expected["utility"]
    assert "utility_ratios" not in study.levels[0]


def test_price_in_child_alone_cannot_bypass_lossless_lifting() -> None:
    leaf = SelectorProblem(
        "leaf", Space({"x": [1]}), lambda _: (0.50,), (0.12345678901234568,), 1, cost_weight=0.10
    )
    wrapper = replace(leaf.lift(2), cost_weight=0)
    visits: list[tuple[int, float]] = []
    owner = Ledger(Budget(evaluations=32))
    with pytest.raises(ValueError, match="rescale"):
        optimize_selector([wrapper], [_task(i, visits, price=0) for i in (1, 2)], ledger=owner)
    assert owner.usage["evaluations"] == 2 and not visits


def test_original_free_zero_threshold_studies_keep_native_binary_signals() -> None:
    visits: list[tuple[int, float]] = []
    cases = [
        _task(i, visits, baseline=0.10, center=0.30, boundary=0.30, local=0.40, price=0)
        for i in range(3)
    ]
    study = optimize_selector(cases[:1], cases[1:], ledger=Ledger(Budget(evaluations=16)))
    old, new = 0.30 - 0.10, 0.40 - 0.10
    level = study.levels[0]
    assert study.stop_reason == "qualified" and level["baseline_utility"] == old
    assert level["effect"] == paired_effect([new - old] * 2).to_dict()
    assert level["revision"][0] == {"gain": new, "cost": 2.0, "utility": new}
