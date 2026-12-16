"""Separate absolute follow-up readings, economic estimates and operating choices."""

from dataclasses import replace

import pytest

from librsi.identity import digest
from librsi.intelligence.demand import Check, Outcome, Window, compare, derive, followup

from .test_intelligence_demand import NEED, ROWS, TARGET
from .test_intelligence_demand_menu import LOCAL

PLAN = compare(NEED, [LOCAL], available=8, now=20)
SCOPE = Window(
    demand=NEED.root,
    selection=PLAN.root,
    intervention=digest("changed"),
    start=40,
    end=60,
    scale=10,
    estimate=75,
)
RESULT = Outcome(
    window=SCOPE.root, status="adverse", actual=130, samples=10, evidence=digest("paired-cases")
)


def test_inferred_criterion_needs_separate_confirmation_before_selecting():
    inference = derive(replace(TARGET, origin="inferred", criterion=digest("hypothesis")), ROWS)
    hypothesis = replace(LOCAL, demand=inference.root)
    assert compare(inference, [hypothesis], available=8, now=20).choice is None
    consent = Check(inference.root, "confirm-objective", inference.target.root)
    assert (
        compare(inference, [hypothesis], available=8, now=20, permit=lambda c: c == consent).choice
        == "try"
    )
    assert inference.root != NEED.root


def test_forecast_can_fail_and_a_guard_can_outweigh_the_primary():
    assert (
        Window.from_json(SCOPE.encode()) == SCOPE and Outcome.from_json(RESULT.encode()) == RESULT
    )
    assert PLAN.estimates["try"]["net"] == 4
    for record in (RESULT, replace(RESULT, actual=60)):
        row = followup(
            NEED,
            [LOCAL],
            PLAN,
            SCOPE,
            record,
            expected_window=SCOPE.root,
            expected_outcome=record.root,
            now=60,
        )
        assert row["primary_met"] == (record.actual == 60)
        assert row["status"] == "adverse" and row["investigate"]
        assert row["signed_error"] == (-55 if record == RESULT else 15)


def test_unavailable_outcomes_and_different_measurement_contexts_cannot_be_reused():
    for reason in ("withdrawn", "unknown"):
        with pytest.raises(ValueError):
            replace(RESULT, status=reason)
        record = replace(RESULT, status=reason, actual=None, samples=0)
        row = followup(
            NEED,
            [LOCAL],
            PLAN,
            SCOPE,
            record,
            expected_window=SCOPE.root,
            expected_outcome=record.root,
            now=60,
        )
        assert row["actual"] is row["signed_error"] is row["primary_met"] is None
    for scope in (
        replace(SCOPE, end=59),
        replace(SCOPE, scale=1),
        replace(SCOPE, demand=digest("other")),
        replace(SCOPE, selection=digest("other")),
        replace(SCOPE, intervention=digest("other")),
    ):
        with pytest.raises(ValueError):
            followup(
                NEED,
                [LOCAL],
                PLAN,
                scope,
                RESULT,
                expected_window=SCOPE.root,
                expected_outcome=RESULT.root,
                now=60,
            )
    with pytest.raises(ValueError, match="complete"):
        followup(
            NEED,
            [LOCAL],
            PLAN,
            SCOPE,
            RESULT,
            expected_window=SCOPE.root,
            expected_outcome=RESULT.root,
            now=59,
        )
    with pytest.raises(ValueError, match="different comparison"):
        followup(
            NEED,
            [replace(LOCAL, expires_at=199)],
            PLAN,
            SCOPE,
            RESULT,
            expected_window=SCOPE.root,
            expected_outcome=RESULT.root,
            now=60,
        )
    with pytest.raises(ValueError):
        replace(RESULT, actual=True)
    with pytest.raises(ValueError):
        replace(SCOPE, scale=0)


def test_pasting_a_menu_binding_onto_a_different_offer_cannot_create_a_training_label():
    from librsi.intelligence.selection import choose

    other = choose(
        [replace(LOCAL.offer, cost=0)], available=8, context=PLAN.context, binding=PLAN.binding
    )
    window = replace(SCOPE, selection=other.root)
    outcome = replace(RESULT, window=window.root)
    with pytest.raises(ValueError, match="different offer"):
        followup(
            NEED,
            [LOCAL],
            other,
            window,
            outcome,
            expected_window=window.root,
            expected_outcome=outcome.root,
            now=90,
        )


def test_measured_without_a_forecast_is_not_a_zero_error_or_an_unobserved_result():
    window = replace(SCOPE, estimate=None)
    actual = replace(RESULT, window=window.root)
    seen = followup(
        NEED,
        [LOCAL],
        PLAN,
        window,
        actual,
        expected_window=window.root,
        expected_outcome=actual.root,
        now=window.end,
    )
    assert seen["signed_error"] is None and not seen["primary_met"] and seen["investigate"]
    with pytest.raises(ValueError):
        replace(RESULT, samples=-1)
    with pytest.raises(ValueError):
        replace(RESULT, samples=0)
    with pytest.raises(ValueError):
        replace(RESULT, status="observed", actual=None)
