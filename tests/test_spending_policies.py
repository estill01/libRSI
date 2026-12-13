"""Policy-level acceptance paths using metered operations and direct decisions."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, replace
from typing import Any

import pytest

from librsi.identity import canonical_json
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sessions.metrics import Criterion, Goal, Metric, assess, look_alpha
from librsi.sessions.policies import Policy

type Record = dict[str, Any]

_ACCURACY = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "correct / eligible",
    "complete synthetic cohort",
    "router-v1",
    "reference-v1",
    aggregation="rate",
)
_GOAL = Goal((Criterion(_ACCURACY, kind="relative", target=0.10),))


def _confirm(
    correct: int, *, look: int, baseline: int = 160, incumbent: int | None = None
) -> Record:
    """Fresh, complete 200-case cohorts. No sampling inference is asserted."""

    def rows(n: int) -> list[Record]:
        return [dict(accuracy=i < n, _id=f"{look}-{i}") for i in range(200)]

    return assess(
        _GOAL,
        rows(baseline),
        rows(correct),
        incumbent=rows(incumbent or baseline),
        alpha=look_alpha(_GOAL.alpha, look),
        census=True,
    )


def test_ext_021_fixed() -> None:
    policy = Policy()
    ledger = Ledger(
        Budget(
            evaluations=3,
            tokens=8,
            model_calls=2,
            max_cost_usd=30,
            compute_units=10,
            memory_mb=6,
            seconds=10,
        ),
        clock=lambda: 0,
    )
    history: list[Record] = []
    with ledger.reserve(evaluations=1, cost_usd=5, memory_mb=2) as audit:
        for i, correct in enumerate([176, 150, 190], 1):
            funded = ledger.remaining_evaluations > 0 and (ledger.remaining_tokens or 0) >= 3
            decision = policy.decide(history, [dict(cost=9, funded=funded)])
            if decision["choice"] is None:
                break
            with ledger.reserve(
                cost_usd=9, model_calls=1, evaluations=1, tokens=3, compute_units=4, memory_mb=4
            ) as operation:
                result = _confirm(correct, look=i)
                history.append(
                    dict(
                        cost=7,
                        gain=result["gain"],
                        target_met=result["target_met"],
                        confirmed_gain=result["gain"] if result["qualified"] else None,
                    )
                )
                operation.settle(
                    cost_usd=7, model_calls=1, evaluations=1, tokens=3, compute_units=3, memory_mb=3
                )
        assert len(history) == 2
        assert decision["reason"] == "budget_exhausted" and decision["target_met"]
        assert decision["trajectory"]["best_confirmed_gain"] == 0.08
        with pytest.raises(BudgetExceeded):
            ledger.charge(evaluations=1)
        audit.settle(evaluations=1, cost_usd=4, memory_mb=1)
    assert ledger.remaining_cost_usd == 12 and ledger.remaining_evaluations == 0
    assert ledger.usage["tokens"] == 6 and ledger.usage["memory_mb"] == 3
    assert ledger.usage["compute_units"] == 6 and ledger.remaining_model_calls == 0
    assert Ledger.resume(ledger.checkpoint()).usage["cost_usd"] == 18
    assert policy.decide(history[:1], [])["reason"] == "search_exhausted"
    assert policy.decide([], [dict(cost=7, funded=False), dict(cost=5)])["choice"] == 1


def test_dollar_balance_can_only_narrow_funded_actions() -> None:
    options = [
        dict(cost=12, probability=1, expected_gain=0.9, funded=True),
        dict(cost=1, probability=1, expected_gain=0.2, funded=False),
        dict(cost=5, probability=0.2, expected_gain=0.1),
    ]
    before = canonical_json(options)
    for policy in (
        Policy(),
        Policy(least_cost=True),
        Policy(economic=True, uses_per_period=100, dollars_per_unit=1),
    ):
        result = policy.decide([], options, remaining=5)
        assert result["choice"] == 2 and result["forecast"]["increment"] == 5
        assert [e["funded"] for e in result["estimates"]] == [False, False, True]
        assert policy.decide([], options, remaining=4.99)["reason"] == "budget_exhausted"
    assert canonical_json(options) == before
    with pytest.raises(ValueError, match="remaining"):
        Policy().decide([], options, remaining=-1)


def test_ext_022_target() -> None:
    stop = Policy(on_target="stop")
    milestone = Policy(on_target="continue")
    options = [dict(cost=6)]
    rounds: list[Record] = []
    # +11% in development fails direct confirmation. The two later trials
    # achieve +10% and +13% relative to the same original 50% accuracy.
    for look, (development, observed) in enumerate([(111, 109), (110, 110), (113, 113)], 1):
        direct = _confirm(observed, look=look, baseline=100)
        rounds.append(
            dict(
                cost=6,
                elapsed=2,
                gain=(development - 100) / 100,
                target_met=direct["target_met"],
                confirmed_gain=direct["metrics"]["accuracy"]["relative"],
            )
        )
    first = stop.decide(rounds[:1], options)
    assert first["reason"] == "continue" and not first["target_met"]
    second = stop.decide(rounds[:2], options)
    assert second["reason"] == "target_reached" and second["choice"] is None
    assert stop.decide(rounds[:2], [])["reason"] == "target_reached"
    assert stop.decide([dict(gain=0.11, target_met=True, confirmed=False)], options)["choice"] == 0
    assert milestone.decide(rounds[:2], options)["choice"] == 0
    final = milestone.decide(rounds, [])
    assert final["target_met"] and final["reason"] == "search_exhausted"
    assert final["trajectory"]["best_confirmed_gain"] == 0.13
    assert final["trajectory"]["cost_to_target"] == 12
    assert final["trajectory"]["time_to_target"] == 4
    missed = milestone.decide(rounds[:1], [])
    assert missed["reason"] == "search_exhausted" and not missed["target_met"]


def test_ext_023_least_cost() -> None:
    # Each route includes the same $2 independent confirmation.
    routes = [
        dict(method="large", cost=20, probability=0.9),
        dict(method="small", cost=4, probability=0.5),
        dict(method="medium", cost=5, probability=0.5),
    ]

    def run(least_cost: bool, medium_wins: bool) -> Record:
        options = routes.copy()
        policy = Policy(on_target="stop", least_cost=least_cost)
        history: list[Record] = []
        while True:
            decision = policy.decide(history, options)
            if decision["choice"] is None:
                assert decision["reason"] == "target_reached"
                return decision["trajectory"]
            trial = options.pop(decision["choice"])
            success = trial["method"] == "large" or (trial["method"] == "medium" and medium_wins)
            result = _confirm(176 if success else 150, look=len(history) + 1)
            history.append(
                dict(
                    cost=trial["cost"],
                    elapsed=1,
                    gain=0.08,
                    successful=result["qualified"],
                    target_met=result["target_met"],
                    confirmed_gain=result["gain"] if result["qualified"] else None,
                )
            )

    fixed = run(False, True)
    cheap = run(True, True)
    assert cheap["best_confirmed_gain"] == fixed["best_confirmed_gain"] == 0.08
    assert cheap["unsuccessful_spend"] == 4 and cheap["time_to_target"] == 2
    assert cheap["cost_to_target"] == 9 < fixed["cost_to_target"] == 20
    # A wrong prior for medium causes two failures before the expensive success.
    assert run(True, False)["cost_to_target"] == 29
    unknown = Policy(least_cost=True).decide([], [dict(cost=2), dict(cost=1, probability=0)])
    assert unknown["reason"] == "insufficient_information"


def test_ext_024_value() -> None:
    policy = Policy(economic=True, periods=2, uses_per_period=30, dollars_per_unit=2)
    history = [dict(cost=100, gain=0.05)]
    small = dict(cost=9, expected_gain=0.10)
    costly = dict(cost=15, expected_gain=0.10)
    buy = policy.decide(history, [costly, small])
    assert buy["choice"] == 1 and buy["forecast"]["increment"] == 9
    assert buy["estimates"][1]["benefit"] == pytest.approx(12)
    assert buy["estimates"][1]["net"] == pytest.approx(3)
    assert policy.decide([], [costly])["reason"] == "low_value"
    tied = Policy(economic=True, uses_per_period=3, dollars_per_unit=1).decide(
        [], [dict(cost=0.30, expected_gain=0.10)]
    )
    assert tied["reason"] == "low_value" and tied["estimates"][0]["net"] == 0
    assert replace(policy, margin=3).decide([], [small])["reason"] == "low_value"
    for missing in ("dollars_per_unit", "uses_per_period"):
        incomplete = Policy.from_dict({**policy.to_dict(), missing: None})
        assert incomplete.decide([], [small])["reason"] == "insufficient_information"
    assert policy.decide([], [dict(cost=1)])["reason"] == "insufficient_information"

    # One downstream gain and one saving across 60 uses, discounted for two layers.
    recursive = replace(policy, risk=0.2).decide([], [dict(small, savings_per_use=0.1, depth=1)])
    assert recursive["estimates"][0]["benefit"] == pytest.approx(60 * 0.3 * 0.8**2)
    assert recursive["reason"] == "continue"
    penalty = policy.decide([], [dict(small, savings_per_use=-0.3)])
    assert penalty["estimates"][0]["net"] == pytest.approx(-15)
    trace = [dict(cost=10, gain=0.01 * i) for i in range(1, 10)]
    implicit = policy.decide(trace, [dict(cost=10), dict(cost=20)])
    assert all(o["expected_gain"] is not None for o in implicit["estimates"])


def test_economic_risk_discount_does_not_reduce_losses() -> None:
    policy = Policy(economic=True, uses_per_period=10, dollars_per_unit=1, risk=0.5)
    offers = [
        dict(cost=0.4, expected_gain=0.2, savings_per_use=-0.1),
        dict(cost=0.4, expected_gain=-0.1, savings_per_use=0.2),
    ]
    result = policy.decide([], offers)
    assert result["reason"] == "low_value"
    for estimate in result["estimates"]:
        assert estimate["benefit"] == 0 and estimate["net"] == -0.4
    assert replace(policy, risk=0).decide([], offers)["choice"] == 0


def test_ext_026_compose() -> None:
    policy = Policy(
        on_target="continue",
        least_cost=True,
        economic=True,
        uses_per_period=1000,
        dollars_per_unit=20,
        increment=10,
        min_gain=0.002,
        patience=2,
        bound=0.20,
    )
    options = [dict(cost=10, expected_gain=0.001, probability=0.5)]
    rounds: list[Record] = []
    active = 160
    for index, correct in enumerate([176, 180] + [179] * 7, 1):
        assert policy.decide(rounds, options)["choice"] == 0
        direct = _confirm(correct, incumbent=active, look=index)
        if direct["qualified"]:
            active = correct
        rounds.append(
            dict(
                gain=(active - 160) / 200,
                cost=10,
                target_met=direct["target_met"],
                confirmed_gain=direct["gain"] if direct["qualified"] else None,
            )
        )
    result = policy.decide(rounds, options)
    assert result["trajectory"]["first_target"] == 1
    assert result["trajectory"]["best_confirmed_gain"] == 0.10
    assert result["trajectory"]["total_spend"] == 90
    assert result["target_met"] and result["choice"] is None
    assert result["reason"] == "diminishing_returns" and active == 180
    assert policy.decide(rounds, options, after_review=len(rounds))["reason"] == "continue"
    assert policy.decide(rounds, options, hard_stop="cancelled")["reason"] == "cancelled"
    assert policy.decide(rounds, [dict(options[0], funded=False)])["reason"] == "budget_exhausted"

    below = [dict(cost=10, gain=g, confirmed_gain=g) for g in [0.04] + [0.06] * 14]
    missed = policy.decide(below, options)
    assert missed["reason"] == "diminishing_returns" and not missed["target_met"]
    assert missed["trajectory"]["best_confirmed_gain"] == 0.06
    assert missed["trajectory"]["cost_to_target"] is None


def test_round_trip_rejects_conflicting_or_invalid_settings() -> None:
    policy = Policy(increment=12, min_gain=0.01)
    assert Policy.from_dict(json.loads(canonical_json(policy.to_dict()))) == policy
    with pytest.raises(FrozenInstanceError):
        setattr(policy, "risk", 2)  # noqa: B010
    for invalid in (
        dict(order=["target", "hard_cap"]),
        dict(on_target="both"),
        dict(patience=0),
        dict(risk=2),
        dict(least_cost="yes"),
        dict(increment=1),
        dict(min_gain=0.1),
        dict(increment=0, min_gain=1),
    ):
        with pytest.raises(ValueError):
            Policy.from_dict(invalid)
    with pytest.raises(ValueError, match="probability"):
        policy.decide([], [dict(cost=1, probability=1.1)])
    with pytest.raises(ValueError, match="mandatory stop"):
        policy.decide([], [], hard_stop="continue")
    with pytest.raises(ValueError, match="checkpoint"):
        policy.decide([], [], after_review=2)
