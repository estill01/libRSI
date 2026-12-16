"""One-variable price sensitivity leaves quotes and their authorities untouched."""

from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.intelligence.demand import compare, price_limit

from .test_intelligence_demand import NEED, allow
from .test_intelligence_demand_menu import BUY, LOCAL, RESEARCH


def limit(*menu, **overrides):
    return price_limit(
        NEED,
        menu,
        "buy",
        **{
            "available": 100,
            "now": 20,
            "permit": allow,
            "quantum": 0.01,
            "delay_price": 0.5,
            **overrides,
        },
    )


def test_maximum_beats_the_next_best_choice_and_margin_strictly():
    # 16 minus 3 fixed, 2 width and 1 delay leaves 10 before the quoted cost.
    before = limit(BUY, LOCAL)
    assert (before.competitor, before.break_even, before.maximum) == ("try", 6, Fraction(599, 100))
    assert (
        before.selection
        == compare(NEED, [LOCAL, BUY], available=100, now=20, permit=allow, delay_price=0.5).root
    )
    assert limit(BUY, LOCAL, RESEARCH).maximum == Fraction(399, 100)
    assert limit(BUY).competitor == "stop"
    assert limit(BUY, margin=0.5).maximum == Fraction(949, 100)
    stronger = replace(LOCAL, offer=replace(LOCAL.offer, benefit=12))
    dominated = limit(BUY, stronger)
    assert dominated.maximum is None and dominated.blocked == ("insufficient_advantage",)
    assert limit(BUY, available=6).maximum == 3
    assert limit(BUY, available=3).maximum == 0
    assert limit(BUY, available=2).blocked == ("fixed_cost",)


def test_a_zero_quote_cannot_clear_an_authority_or_an_unknown():
    assert "cap:delay" in limit(BUY, max_delay=1).blocked
    assert limit(BUY, now=200).maximum is None
    assert limit(BUY, permit=lambda c: c.subject != BUY.root).blocked == ("unapproved_terms",)
    changed = replace(BUY, offer=replace(BUY.offer, cost=0))
    assert (
        limit(changed, permit=lambda c: c.action != "appraise" or c.subject == BUY.root).maximum
        is None
    )
    holds = replace(BUY, offer=replace(BUY.offer, blocked=("low_value",)))
    assert limit(holds).maximum is None
    missing = replace(BUY, offer=replace(BUY.offer, benefit=None))
    assert "insufficient_information" in limit(missing).blocked
    with pytest.raises(ValueError, match="positive"):
        limit(BUY, quantum=0)
    with pytest.raises(ValueError, match="unknown"):
        limit(LOCAL)


@pytest.mark.parametrize("weight", [0, 0.1, 0.2, 0.25, 0.3, 1])
def test_exact_decimal_cost_and_risk_limits_match_fresh_comparisons(weight):
    # Compare against a brute force grid of prices. Ties do not qualify.
    rival = replace(LOCAL, offer=replace(LOCAL.offer, benefit=0.3, cost=0.2))
    offer = replace(
        BUY.offer, benefit=2.6, verification=0.1, implementation=0.1, risk=weight, delay=0.2
    )
    test = replace(BUY, offer=offer)
    result = limit(test, rival, quantum=0.05)
    wins = []
    for tick in range(11):
        priced = replace(test, offer=replace(offer, cost=tick / 20))
        plan = compare(NEED, [priced, rival], available=100, now=20, permit=allow, delay_price=0.5)
        if plan.choice == "buy" and plan.estimates["buy"]["net"] > plan.estimates["try"]["net"]:
            wins.append(Fraction(tick, 20))
    assert result.maximum == max(wins, default=None)


def test_price_limit_uses_exact_net_when_display_rounds_away_a_charge():
    level = 2**52
    item = replace(BUY, offer=replace(BUY.offer, benefit=level, cost=3.125))
    plan = compare(NEED, [item, LOCAL], now=20, available=level, delay_price=0.5, permit=allow)
    assert "net_ratio" in plan.estimates["buy"]
    cap = limit(item, LOCAL, quantum=0.125, available=level)
    assert cap.break_even == level - 10
    assert cap.maximum == Fraction((level - 10) * 8 - 1, 8)
