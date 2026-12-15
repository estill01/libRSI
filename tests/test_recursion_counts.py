"""One count of improvement must remain one through every selector gate."""

import json
import sys
from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.contextual import optimize_contextual
from librsi.identity import digest
from librsi.recursion import (
    RecursionPolicy,
    SelectorProblem,
    evaluate_direct,
    evaluate_selector,
    optimize_selector,
)
from librsi.search import Real, Space, selector_defaults
from tests.test_contextual_recursion import _COSTS, _learn, _ledger, _tasks

BASE = 10**18


def _fixed(value, baseline=0, price=0.0):
    return SelectorProblem(
        "count", Space({"x": [1]}), lambda _: (value,), (baseline,), trials=3, cost_weight=price
    )


def test_direct_and_adaptive_use_the_same_exact_score_difference_and_real_invoice():
    for value, baseline in (
        (BASE + 1, float(BASE)),
        (float(BASE), BASE - 1),
        (float(BASE + 128), BASE + 127),
        (-BASE + 1, -BASE),
    ):
        problem = _fixed(value, baseline, 0.25)
        owner = _ledger(6)
        direct = evaluate_direct("grid", problem, ledger=owner)
        adaptive = evaluate_selector({}, problem, ledger=owner)
        assert direct == adaptive == {"gain": 1, "cost": 1, "utility": 0.75}
        assert owner.remaining_evaluations == 4
    paid = evaluate_direct("grid", _fixed(BASE + 65, price=BASE + 64), ledger=_ledger())
    assert paid["gain"] == BASE + 65 and paid["utility"] == 1


def test_decimal_tariff_and_mixed_gain_retain_their_exact_fraction():
    problem = _fixed(BASE + 1, 0.25, 0.1)
    receipt = evaluate_direct("grid", problem, ledger=_ledger())
    ratios = json.loads(json.dumps(receipt))["ratios"]
    assert Fraction(*ratios["gain"]) == BASE + Fraction(3, 4)
    assert Fraction(*ratios["utility"]) == BASE + Fraction(13, 20)
    owner = _ledger()
    # A lifted task accepts only one numeric score from its child.
    with pytest.raises(ValueError, match="rescale"):
        evaluate_selector({}, problem.lift(2), ledger=owner)
    assert owner.usage["evaluations"] == 2


def test_unreportable_gain_fails_closed_after_the_actual_charge():
    cap = int(sys.float_info.max)
    with pytest.raises(ValueError, match="baseline"):
        _fixed(0, cap + 1)
    with pytest.raises(ValueError, match="cost"):
        _fixed(0, price=10**400)
    owner = _ledger()
    with pytest.raises(ValueError, match="finite"):
        evaluate_direct("grid", _fixed(cap, -cap), ledger=owner)
    assert owner.usage["evaluations"] == 1


def _landscape(index, bonus):
    # At the center both policies earn a gain of BASE + 64. The default
    # second probe visits the boundary. The revised selector probes locally.
    def score(point):
        local = abs(point["x"] - 0.5) == 0.25
        return (2 * BASE + 64 + (bonus if local else 0),)

    return SelectorProblem(
        f"site-{index}",
        Space({"x": Real(0, 1)}),
        score,
        (BASE,),
        trials=2,
        seed=index,
        cost_weight=0.125,
    )


def _study(train, held_out, minimum):
    return optimize_selector(
        [_landscape(0, train)],
        [_landscape(i, gain) for i, gain in enumerate(held_out, 1)],
        ledger=_ledger(),
        policy=RecursionPolicy(minimum_gain=minimum),
    )


def test_one_count_does_not_buy_a_ten_count_development_or_held_out_win():
    stopped = _study(1, [1, 1], 10)
    assert stopped.stop_reason == "no-development-gain"
    assert stopped.levels[0]["cost"]["evaluations"] == 8
    hold = _study(100, [1, 1], 10)
    assert hold.stop_reason == "insufficient-downstream-gain"
    assert hold.levels[0]["effect"]["mean"] == 1
    assert hold.levels[0]["cost"]["evaluations"] == 16
    assert not hold.cumulative_gain and hold.selector == selector_defaults()
    win = _study(1, [1, 1], 0)
    assert win.stop_reason == "qualified" and win.cumulative_gain == 1
    level = win.levels[0]
    ratios = level["utility_ratios"]
    assert Fraction(*ratios[digest(level["original"])]) == BASE + Fraction(255, 4)
    assert Fraction(*ratios[digest(level["proposed"])]) == BASE + Fraction(259, 4)
    assert level["effect"]["wins"] == 2


def test_large_gain_offset_does_not_erase_held_out_uncertainty():
    offset = 10**16
    result = _study(offset + 100, [offset + 3, offset + 4, offset + 5], offset + 2)
    assert result.stop_reason == "insufficient-downstream-gain"
    effect = result.levels[0]["effect"]
    assert effect["mean"] == offset + 4 and effect["lower"] <= offset + 2
    assert Fraction(*effect["ratios"]["lower"]) < offset + 2
    assert effect["wins"] == 3 and effect["ties"] == 0


def _contextual(stages):
    def task(problem, gains):
        proposed, direct = gains

        def score(point):
            # The history revision tries 0. Fixed random tries 45. The
            # incumbent visits neither within three trials at this seed.
            return (BASE + {0: proposed, 45: direct}.get(point["x"], 0),)

        return replace(problem, evaluate=score, seed=0)

    groups = [
        tuple(task(problem, gains) for problem in group)
        for group, gains in zip(_tasks(), stages, strict=True)
    ]
    return optimize_contextual(
        *groups,
        proposals=_learn(),
        economics=replace(_COSTS, prior_gain=1000),
        ledger=_ledger(72),
        minimum_gain=10,
        direct_controls=("random",),
    )


@pytest.mark.parametrize(
    "stage,reason,cost",
    [(0, "direct-control", 18), (1, "qualification-failed", 45), (2, "confirmation-failed", 72)],
)
def test_contextual_direct_contrast_cannot_round_a_one_count_margin_to_128(stage, reason, cost):
    gains = [(200, 0)] * 3
    gains[stage] = (65, 64)
    study = _contextual(gains)
    assert not study.qualified and study.stop_reason == reason and study.cost == cost
    assert study.selector == selector_defaults()
    assert study.development is not None
    if stage == 0:
        assert study.development["direct_means"]["random"] == 1
        assert study.qualification is None
    else:
        report = study.qualification if stage == 1 else study.confirmation
        assert report and not report["accepted"]
        assert report["effects"]["incumbent"]["mean"] == 65
        assert report["effects"]["random"]["lower"] == 1
        assert report["effects"]["random"]["alpha"] == pytest.approx(0.05 / 6)
    assert digest(json.loads(json.dumps(study.to_dict()))) == study.root


def test_contextual_positive_win_repays_the_whole_comparison_at_the_true_margin():
    study = _contextual([(84, 64)] * 3)
    assert study.qualified and study.confirmation is not None and study.cost == 72
    assert study.confirmation["repayment"] == dict(gain_lower=20, benefit=8000, effort=72, net=7928)
    assert study.cumulative_gain == 84
