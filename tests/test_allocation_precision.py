"""Resolve actual spending decisions before publishing a rounded forecast."""

from collections.abc import Iterable
from dataclasses import replace
from decimal import Inexact, localcontext
from fractions import Fraction

import pytest

from librsi.resources import AllocationPolicy, Opportunity, Return

HIGH = 2**53
CANDIDATE = Opportunity("task", "trial", (3,), (), 0.3, 0.1)


def test_zero_and_decimal_margins_hold_at_exact_break_even() -> None:
    for policy in (
        AllocationPolicy(initial_fraction=1),
        AllocationPolicy(initial_fraction=1, minimum_net=0.2),
    ):
        cost = 0.1 if policy.minimum_net else 0.3
        operation = replace(CANDIDATE, next_cost=cost)
        estimate = policy.forecast(operation)
        assert estimate.expected_net == policy.minimum_net
        assert estimate.decision == "low-value"
        assert policy.choose([operation], available=cost) is None
    noise = Return(0.1, 0.2, 2, True)
    assert noise.value == 0.3
    gain = replace(
        CANDIDATE, next_cost=0.3, recent_uses=(1,), remaining_gain_per_use=1, returns=(noise,)
    )
    assert AllocationPolicy().choose([gain], available=1) is None


def test_integer_volumes_and_history_keep_the_last_spendable_unit() -> None:
    policy = AllocationPolicy(initial_fraction=1)
    first = replace(CANDIDATE, recent_uses=(HIGH + 1,), next_cost=HIGH, remaining_gain_per_use=1)
    assert (quote := policy.choose([first], available=HIGH))
    assert quote.expected_net == 1 and quote.future_uses == HIGH + 1
    tie = replace(first, recent_uses=(HIGH + 3,), next_cost=HIGH + 3)
    assert policy.choose([tie], available=HIGH + 3) is None
    many = replace(
        first,
        recent_uses=(1, HIGH + 3, HIGH + 5),
        returns=(Return(1, 0, HIGH, True), Return(1, 0, 1, True)),
    )
    estimate = replace(policy, window=2).forecast(many)
    assert estimate.expected_net == 4
    assert estimate.historical_cost == HIGH + 1


def test_choose_uses_exact_returns_and_costs_before_display_rounding() -> None:
    policy = AllocationPolicy(initial_fraction=1)
    first = replace(CANDIDATE, recent_uses=(10**18,), next_cost=1, remaining_gain_per_use=1)
    better = replace(first, strategy="next", next_cost=0.99)
    # A higher expected net wins even if it costs more. Both displays round
    # to 10**18 because the exact gains contain fractional units.
    best = replace(first, strategy="highest", recent_uses=(10**18 + 2,), next_cost=1.5)
    assert policy.forecast(better).expected_net == policy.forecast(best).expected_net
    assert (selected := policy.choose([better, best], available=2))
    assert selected.opportunity == best
    wide = replace(first, recent_uses=(10**24,), next_cost=1e23)
    assert policy.choose([wide], available=10**23 - 1) is None
    assert policy.choose([wide], available=10**23) is not None


def test_depth_discounts_only_gains_and_never_known_costs() -> None:
    policy = AllocationPolicy(depth_discount=0.5)
    candidate = replace(
        CANDIDATE,
        remaining_gain_per_use=1,
        recent_uses=(100,),
        returns=(Return(0.2, -0.15, 2, True),),
        depth=1,
        next_cost=0,
    )
    # A benefit worth ten after discount cannot cover fifteen in operating costs.
    quote = policy.forecast(candidate)
    assert quote.marginal_gain_per_use == 0.05
    assert quote.expected_net == -5 and quote.decision == "low-value"
    mixed = replace(candidate, returns=(Return(-0.15, 0.2, 4, True), Return(0.9, 1, 3, False)))
    assert policy.forecast(mixed).expected_net == -2.5
    assert policy.forecast(mixed).historical_cost == 7
    # Two benefits capped at a total of 3 per use, less 2 in extra expense.
    capped = replace(candidate, returns=(Return(5, -2, 2, True),), depth=2)
    assert policy.forecast(capped).expected_net == -125


def test_nonterminating_mean_and_discount_do_not_authorize_a_tie() -> None:
    policy = AllocationPolicy(periods=3, depth_discount=0.7)
    item = replace(
        CANDIDATE,
        recent_uses=(3, 3, 4),
        returns=(Return(0.1, 0, 0, True),),
        depth=3,
        next_cost=0.343,
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        assert policy.forecast(item).expected_net == 0
        assert policy.choose([item], available=1) is None
        huge = replace(item, depth=10**100)
        assert policy.forecast(huge).expected_net == -0.343
    # The qualifying improvement can be smaller than one ulp of the gross value.
    improved = replace(item, returns=(Return(0.1, 1e-19, 1, True),), remaining_gain_per_use=1)
    expected = Fraction(1, 10**19) * 10 * Fraction(7, 10) ** 3
    assert policy.forecast(improved).expected_net == float(expected)
    assert policy.choose([improved], available=1) is not None


def test_consumable_records_keep_failures_and_require_real_traffic() -> None:
    uses: Iterable[int] = iter([1000])
    results: Iterable[Return] = iter([Return(1, 0, 5, False)])
    item = Opportunity("app", "replay", uses, results, 0, 1)  # type: ignore[arg-type]
    estimate = AllocationPolicy(patience=1).forecast(item)
    assert estimate.future_uses == 1000
    assert estimate.decision == "stagnation" and estimate.historical_cost == 5
    with pytest.raises(ValueError, match="at least one"):
        replace(item, recent_uses=iter([]))  # type: ignore[arg-type]
