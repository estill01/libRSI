"""Estimate the value of a discriminator without peeking at the hidden case."""

from dataclasses import replace
from fractions import Fraction
from itertools import product

import pytest

from librsi.identity import digest
from librsi.intelligence.demand import Scenario, information

from .test_intelligence_demand import NEED

BASIS = digest("feasible methods, whole cents, fixed horizon")
A = Scenario(case="clear", answer="pass", weight=3, net={"apply": 20, "manual": 4})
B = Scenario(case="noise", answer="pass", weight=1, net={"apply": -8, "manual": 4})
C = Scenario(case="miss", answer="hold", weight=2, net={"apply": -18, "manual": 4})


def test_imperfect_answer_is_worth_less_than_learning_the_hidden_case():
    view = information(NEED, [C, B, A], basis=BASIS)
    assert view.fixed_action == "manual" and view.fixed == 4
    assert view.responses == (("hold", "manual"), ("pass", "apply"))
    assert (view.informed, view.gain, view.perfect) == (10, 6, 12)
    assert view.root == information(NEED, [A, B, C], basis=BASIS).root
    assert view.root != information(NEED, [A, B, C], basis=digest("new units")).root
    useless = information(NEED, [A, B, replace(C, answer="pass")], basis=BASIS)
    assert useless.gain == 0 and useless.perfect == 12 and useless.root != view.root
    complete = information(NEED, [A, replace(B, answer="noise"), C], basis=BASIS)
    assert complete.informed == view.perfect


def test_values_equal_an_independent_search_over_every_observable_response_rule():
    methods = ("apply", "manual", "stop")
    for other, loss, third in product((-7, 0, 4, 11), (-12, -1, 2), (1, 2, 15)):
        cases = (A, replace(B, net={"apply": loss, "manual": other}), replace(C, weight=third))
        view = information(NEED, cases, basis=BASIS)

        def score(rule, cases=cases):
            total = 0
            for row, action in zip(cases, rule, strict=True):
                value = row.net.get(action, 0)
                assert value is not None
                total += row.weight * value
            return Fraction(total, sum(row.weight for row in cases))

        assert view.fixed == max(score([a, a, a]) for a in methods)
        assert view.informed == max(score([a, a, b]) for a, b in product(methods, repeat=2))
        assert view.perfect == max(map(score, product(methods, repeat=3)))


def test_unknown_payoff_stays_unknown_and_changing_the_input_cannot_reprice_it():
    menu: dict[str, int | None] = {"apply": None, "manual": 4}
    state = replace(A, net=menu)
    menu["apply"] = 0
    view = information(NEED, (B, C, state), basis=BASIS)
    assert view.missing == (("clear", "apply"),) and view.responses == ()
    assert view.fixed is view.informed is view.perfect is view.gain is None
    assert view.root != information(NEED, (B, C, replace(A, net=menu)), basis=BASIS).root


def test_stopping_ties_and_exact_large_weights():
    tie = replace(A, net={"b": 5, "a": 5}, weight=2**53 - 1)
    loss = replace(C, net={"b": 0, "a": -1}, weight=1)
    view = information(NEED, (tie, loss), basis=BASIS)
    assert view.responses == (("hold", "stop"), ("pass", "a"))
    assert view.fixed_action == "b" and view.gain == 0
    assert view.informed == Fraction(5 * tie.weight, 2**53)
    assert information(NEED, [loss], basis=BASIS).fixed_action == "stop"


@pytest.mark.parametrize("bad", [0, -1, 2**53, 0.5, True])
def test_ambiguous_weights_and_invalid_payouts_are_rejected(bad):
    with pytest.raises(ValueError):
        replace(A, weight=bad)
    with pytest.raises(ValueError):
        replace(A, net={"apply": 2**53 if type(bad) is int else bad})


def test_scenarios_must_share_a_fixed_action_set_and_distinct_identities():
    for rows in ([], [A, A], [A, replace(B, net={"apply": -3})]):
        with pytest.raises(ValueError):
            information(NEED, rows, basis=BASIS)
    with pytest.raises(ValueError):
        replace(A, net={"stop": 3})
    with pytest.raises(ValueError):
        information(NEED, [A], basis="missing-pins")


def test_equal_means_under_new_assumptions_need_a_new_appraisal_and_selection():
    from librsi.intelligence.demand import Check, compare, price_limit

    from .test_intelligence_demand_menu import LAB, LOCAL, RESEARCH

    estimate = information(NEED, [A, B, C], basis=BASIS)
    assert estimate.informed == RESEARCH.offer.benefit == 10
    first = replace(RESEARCH, forecast=estimate.root)
    grants = {Check(NEED.root, "inspect", LAB.root), Check(NEED.root, "appraise", first.root)}

    def choose(route):
        return compare(NEED, (LOCAL, route), now=20, available=20, permit=grants.__contains__)

    plan = choose(first)
    assert plan.choice == "lab" and plan.estimates["lab"]["net"] == 6
    limit = price_limit(
        NEED,
        [first, LOCAL],
        "lab",
        now=20,
        available=20,
        permit=grants.__contains__,
        quantum=1,
    )
    assert limit.maximum == 5 and limit.break_even == estimate.gain == 6
    update = information(NEED, [A, B, C], basis=digest("different pilot"))
    next_offer = replace(first, forecast=update.root)
    assert update.informed == estimate.informed and choose(next_offer).choice == "try"
    grants.add(Check(NEED.root, "appraise", next_offer.root))
    assert choose(next_offer).choice == "lab" and choose(next_offer).binding != plan.binding
    with pytest.raises(ValueError):
        replace(first, forecast="unbound")
