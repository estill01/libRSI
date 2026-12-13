"""Policy replay, measured coverage and bounded work after a quiet spell."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, replace
from typing import Any

import pytest

from librsi.identity import FrozenMap, canonical_json, digest
from librsi.sessions.exploration import Exploration
from librsi.sessions.forecast import forecast
from librsi.sessions.policies import Policy

type Row = dict[str, Any]

_LIMITS = Exploration(reserve=16, max_probes=2)
_POLICY = Policy(increment=8, min_gain=0.002, exploration=_LIMITS)


def _trace(gains: list[float] | None = None, **fields: Any) -> list[Row]:
    return [
        dict(gain=gain, cost=8, config={"x": i}, method="local", **fields)
        for i, gain in enumerate(gains or [0.08] + [0.10] * 8)
    ]


def _offer(x: int, cost: float = 8, **fields: Any) -> Row:
    return dict(config={"x": x}, method="local", cost=cost, **fields)


def test_exploration_contract() -> None:
    assert (
        digest(Policy().to_dict())
        == "205d1126decbba4e50cdcd86a899d6e4def54f6835594c61a1b004c38cce85be"
    )
    legacy = replace(_POLICY, exploration=None)
    older = legacy.decide(_trace(), [_offer(12)])
    assert older["reason"] == "diminishing_returns"
    assert "exploration" not in legacy.to_dict() and "exploration" not in older
    assert "delayed" not in older["forecast"]
    assert legacy.decide(_trace(), [_offer(12)], after_review=4)["reason"] == older["reason"]
    assert Policy.from_dict(json.loads(canonical_json(_POLICY.to_dict()))) == _POLICY
    assert Exploration.from_dict(_LIMITS.to_dict()) == _LIMITS
    assert Policy.from_dict(dict(exploration=None)) == Policy()
    with pytest.raises(FrozenInstanceError):
        setattr(_LIMITS, "reserve", 1000)  # noqa: B010
    with pytest.raises(ValueError, match="typed"):
        Policy(exploration=_LIMITS)
    for bad in [
        dict(reserve=0, max_probes=2),
        dict(reserve=10, max_probes=0),
        dict(reserve=1, max_probes=2, coverage_goal=1.1),
        dict(reserve=5, max_probes=True),
        dict(reserve=100, unlimited=True),
    ]:
        with pytest.raises((ValueError, TypeError)):
            Policy.from_dict(dict(increment=10, min_gain=0.1, exploration=bad))


def test_delayed_forecast() -> None:
    # Three past recoveries after 2, 3 and 2 quiet windows respectively.
    # The last two quiet windows are an open spell, with no outcome yet.
    rows = _trace([0, 0, 0.04, 0.04, 0.04, 0.04, 0.10, 0.10, 0.10, 0.16, 0.16, 0.16])
    result = forecast(rows, increment=8, material_gain=0.002, bound=0.20)
    delayed = result["delayed"]
    assert delayed["status"] == "estimated" and delayed["quiet_windows"] == 2
    assert delayed["recoveries"] == 3 and delayed["longest_recovery"] == 3
    assert delayed["matches"] == 3 and delayed["probability"] == pytest.approx(2 / 3)
    lo, hi = delayed["probability_interval"]
    assert 0 < lo < 2 / 3 < hi < 1
    assert delayed["gain"] == pytest.approx((0.04 + 0 + 0.06) / 3)
    assert delayed["upper"] == pytest.approx(0.04)
    assert result["ceiling"] is None and result["bound"] == 0.20
    assert result["probability"] is None
    proxy = [dict(r, proxy=True) for r in rows]
    quoted = replace(_POLICY, uses_per_period=1000, dollars_per_unit=1).preview(
        proxy, [8], remaining=80, target_gain=0.18
    )[0]
    assert quoted["net"] is None and quoted["probability"] is None
    failures = [dict(r, successful=False) for r in rows]
    assert _POLICY.preview(failures, [8], remaining=80, target_gain=0.18)[0]["probability"] is None
    assert set(result["models"]) == {"local", "exponential", "hyperbolic"}
    assert _POLICY.preview(rows, [8], remaining=80)[0]["delayed"]["matches"] == 3

    def model(history: list[Row]) -> Row:
        return forecast(history, increment=8, material_gain=0.002)["delayed"]

    assert model(rows[:5])["probability"] is None
    assert model(rows[:-2])["reason"] == "no_current_gap"
    assert model([*rows, dict(gain=0.16, cost=1)])["reason"] == "incomplete_window"
    assert model([dict(r, uncertainty=0.2) for r in rows])["recoveries"] == 0
    assert model([dict(r, cost=4) for r in rows])["status"] == "unavailable"
    assert (
        model([*rows, dict(gain=0.16, cost=8, distribution="shift")])["reason"]
        == "conditions_changed"
    )
    assert model([dict(r, cluster="same") for r in rows])["reason"] == "dependent_observations"
    assert model(_trace([0] * 12))["probability"] is None
    with pytest.raises(ValueError, match="material"):
        forecast(rows, increment=8, material_gain=0)


def test_space_coverage() -> None:
    history: list[Row] = [
        dict(config={"x": 1, "mode": "a"}, method="grid"),
        dict(config={"x": 1, "mode": "a"}, method="local"),
        dict(config={"x": 2, "mode": "a"}, method="grid", successful=False),
        dict(config={"x": 3, "mode": "b"}, method="other", failed=True),
        dict(config={"x": 4, "mode": "c"}, method="other", search={"error": "timeout"}),
    ]
    assert _LIMITS.coverage(history, space_size=10) == {
        "size": 10,
        "fraction": 0.2,
        "tested": 2,
        "attempted": 4,
        "dimensions": {"x": 2, "mode": 1},
        "methods": ["grid", "local"],
    }
    assert _LIMITS.coverage(history)["fraction"] is None
    with pytest.raises(ValueError, match="exceed"):
        _LIMITS.coverage(history, space_size=1)
    changed = [*_trace(), dict(gain=0.15, cost=8, distribution="new", config={"x": 0})]
    result = _POLICY.decide(changed, [_offer(3)], remaining=50, space_size=20)
    assert result["exploration"]["coverage"]["fraction"] == 0.05

    # Different method labels do not make duplicate configurations new.
    choices = [dict(_offer(1), method="renamed"), _offer(9), _offer(100, cost=12)]
    rows = _trace()
    selection = _POLICY.decide(rows, choices, remaining=30)
    assert selection["reason"] == "probe" and selection["choice"] == 2
    assert selection["exploration"]["selected"]["distance"] == pytest.approx(0.92)
    assert _POLICY.increment is not None
    assert selection["exploration"]["selected"]["quote"] == 12 > _POLICY.increment
    assert "unknown_extent" in selection["exploration"]["evidence"]
    changed_order = _POLICY.decide(rows, list(reversed(choices)), remaining=30)
    assert changed_order["choice"] == 0
    assert changed_order["exploration"] == selection["exploration"]
    assert _POLICY.decide(rows, choices[:1], remaining=30)["choice"] is None

    categories = [dict(r, config={"x": r["config"]["x"], "kind": "usual"}) for r in rows]
    diverse = dict(cost=8, method="other", config={"x": 9, "kind": "rare", "extra": True})
    result = _POLICY.decide(categories, [diverse, diverse], remaining=30)
    assert result["exploration"]["selected"]["strategy"] == "new_method"
    assert result["exploration"]["selected"]["distance"] == pytest.approx((1 / 9 + 2) / 3)


def test_adaptive_patience() -> None:
    rows = _trace()
    options = [_offer(9)]
    exhausted = _POLICY.decide(rows, options, space_size=10, remaining=40)
    partial = _POLICY.decide(rows, options, space_size=100, remaining=40)
    distinct = _POLICY.decide(rows, [_offer(90)], space_size=10, remaining=40)
    assert exhausted["plateau"] == partial["plateau"] == distinct["plateau"]
    assert (
        exhausted["reason"] == "diminishing_returns" and exhausted["exploration"]["patience"] == 0
    )
    assert partial["reason"] == "probe" and partial["exploration"]["patience"] == 2
    assert distinct["reason"] == "probe" and distinct["exploration"]["patience"] == 1
    assert "distant_candidate" in distinct["exploration"]["evidence"]
    wide = _POLICY.decide(_trace(uncertainty=0.02), options, space_size=10, remaining=16)
    assert wide["plateau"]["status"] == "uncertain" and wide["reason"] == "probe"
    assert wide["exploration"]["patience"] == 2
    assert "uncertain_returns" in wide["exploration"]["evidence"]
    delayed = _trace([0, 0, 0.04, 0.04, 0.04, 0.04, 0.1, 0.1, 0.1, 0.16, 0.16, 0.16])
    recovery = _POLICY.decide(delayed, [_offer(12)], space_size=13, remaining=16)
    assert recovery["exploration"]["patience"] == 2
    assert "delayed_recovery" in recovery["exploration"]["evidence"]
    physical = replace(_POLICY, bound=0.10).decide(rows, options, space_size=100, remaining=40)
    assert physical["choice"] is None and physical["exploration"]["status"] == "physical_limit"


def test_exploration_reserve() -> None:
    options = [_offer(100, 12), _offer(9), _offer(50)]
    earlier = _trace([0.05, 0.08])
    ordinary = _POLICY.decide(earlier, options, remaining=24, space_size=20)
    assert ordinary["reason"] == "continue" and ordinary["choice"] == 1
    assert ordinary["exploration"]["held"] == 16
    # Only protected dollars remain. An expensive single probe would preclude
    # two independent attempts. Start with the farther of the two $8 routes.
    protected = _POLICY.decide(earlier, options, remaining=16, space_size=20)
    assert protected["reason"] == "probe" and protected["choice"] == 2
    assert "reserve_reached" in protected["exploration"]["evidence"]
    failure = dict(options[2], strategy="probe", failed=True, probe_cost=6, gain=0.08)
    # Recovery before exhausting the lifetime allocation returns to ordinary
    # work. The unused credit remains protected for a possible later gap.
    recovered = [dict(failure, failed=False), dict(_offer(17, 2), strategy="probe", gain=0.14)]
    running = replace(_POLICY, exploration=Exploration(24, 3)).decide(
        recovered, [_offer(22)], remaining=80
    )
    assert running["reason"] == "continue" and running["exploration"]["held"] == 16
    history = [*earlier, failure]
    mutable = [dict(_offer(12, 12), quote={"dollars": 10})]
    next_step = _POLICY.decide(history, mutable, remaining=80, space_size=20)
    exp = next_step["exploration"]
    assert next_step["reason"] == "probe" and "followup" in exp["evidence"]
    assert exp["spent"] == 6 and exp["remaining"] == 10 and exp["remaining_probes"] == 1
    assert exp["selected"]["quote"] == 10
    assert canonical_json(next_step) == canonical_json(
        _POLICY.decide([FrozenMap(r) for r in history], mutable, remaining=80, space_size=20)
    )

    success = dict(_offer(12, 10), strategy="probe", gain=0.14, target_met=True)
    spent = [*history, success]
    review = _POLICY.decide(spent, [_offer(14)], remaining=80, space_size=20)
    assert review["reason"] == "exploration_exhausted" and review["choice"] is None
    assert review["target_met"] and review["exploration"]["remaining"] == 0
    # Approval authorizes a separate tranche. The probe account does not reset.
    approved = _POLICY.decide(
        spent, [_offer(14)], remaining=8, space_size=20, after_review=len(spent)
    )
    assert approved["reason"] == "continue" and approved["choice"] == 0
    assert approved["exploration"]["held"] == 0 and approved["exploration"]["spent"] == 16
    residue = _POLICY.decide(history, [_offer(14, 11)], remaining=15)
    assert residue["reason"] == "exploration_exhausted"
    count = _POLICY.decide([*history, dict(success, probe_cost=0.1)], [_offer(14)], remaining=80)
    assert count["reason"] == "exploration_exhausted" and count["exploration"]["remaining"] == 9.9
    fractional = Exploration(0.3, 3).usage([dict(strategy="probe", cost=n) for n in (0.1, 0.2)])
    assert fractional["remaining"] == 0 and fractional["spent"] == 0.3


def test_exploration_precedence() -> None:
    rows = _trace()
    actions = [_offer(10)]
    assert _POLICY.decide(rows, actions, remaining=80, hard_stop="cancelled")["choice"] is None
    assert _POLICY.decide(rows, [], remaining=80)["reason"] == "search_exhausted"
    assert _POLICY.decide(rows, actions, remaining=7)["reason"] == "budget_exhausted"
    assert (
        _POLICY.decide(rows, [_offer(10, funded=False)], remaining=10)["reason"]
        == "budget_exhausted"
    )
    assert _POLICY.decide(rows, actions)["reason"] == "insufficient_information"
    missing = [*rows, dict(strategy="probe", gain=0.10, cost=None)]
    assert _POLICY.decide(missing, actions, remaining=80)["reason"] == "insufficient_information"
    met = [*rows, dict(gain=0.10, cost=8, target_met=True)]
    stop = replace(_POLICY, on_target="stop")
    assert stop.decide(met, actions, remaining=80)["reason"] == "target_reached"

    priced = replace(_POLICY, economic=True, dollars_per_unit=1, uses_per_period=10)
    losing = _offer(99, expected_gain=0.1)
    assert priced.decide(rows, [losing], remaining=80)["reason"] == "low_value"
    assert priced.decide(rows, [losing, _offer(12, expected_gain=1)], remaining=80)["choice"] == 1
    assert replace(_POLICY, least_cost=True).decide(rows, actions, remaining=80)["choice"] is None

    prior = [dict(strategy="probe", cost=8, gain=0.09)] * 2
    reset = _POLICY.decide(rows, actions, remaining=100, probe_history=[*prior, *rows])
    assert reset["reason"] == "exploration_exhausted"
    with pytest.raises(ValueError, match="probe history"):
        _POLICY.decide(rows, actions, remaining=90, probe_history=prior)
    with pytest.raises(ValueError, match="mandatory"):
        _POLICY.decide(rows, actions, remaining=90, hard_stop="probe")
