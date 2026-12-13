"""Chronological checks of metered marginal returns and abstention."""

from __future__ import annotations

import math
from typing import Any

import pytest

from librsi.identity import FrozenMap, canonical_json
from librsi.sessions.forecast import forecast, trajectory
from librsi.sessions.policies import Policy


def _trace(gains: list[float], **kwargs: Any) -> list[dict[str, Any]]:
    return [dict(cost=10, gain=gain, **kwargs) for gain in gains]


def test_ext_017_curve() -> None:
    rounds = [
        dict(cost=0.1, gain=0, elapsed=8, attempts=3),
        dict(cost=0.2, gain=0, elapsed=5),
        dict(
            cost=0.5,
            gain=0.08,
            elapsed=4,
            confirmed_gain=0.08,
            target_met=True,
            operating_cost=0.01,
        ),
        dict(cost=0.2, gain=0.06, elapsed=1),
    ]
    report = trajectory(rounds)
    assert report["attempts"] == 6
    assert report["total_spend"] == 1 and report["unsuccessful_spend"] == 0.5
    assert report["first_target"] == 3 and report["cost_to_target"] == 0.8
    assert report["elapsed"] == 18 and report["time_to_target"] == 17
    assert report["best_confirmed_gain"] == 0.08
    windows = report["windows"]
    assert [w["gain_per_cost"] for w in windows] == pytest.approx([0, 0, 0.16, -0.1])
    assert [w["cumulative_cost"] for w in windows] == [0.1, 0.3, 0.8, 1]
    assert windows[2]["operating_cost"] == 0.01
    pairs = trajectory(rounds, window=2)["windows"]
    assert pairs[0]["gain_per_cost"] is None
    assert pairs[2]["gain_per_cost"] == pytest.approx(0.08 / 0.7)
    shifted = trajectory([*rounds, dict(gain=0.09, cost=4, distribution="winter")])
    assert shifted["total_spend"] == 5
    assert shifted["windows"][-1]["gain_per_cost"] is None
    assert shifted["first_target"] is None and shifted["best_confirmed_gain"] is None

    defect = [dict(gain=0.01, cost=0), dict(gain=0.03), dict(gain=0.05, cost=2, target_met=True)]
    broken = trajectory(defect)
    assert broken["total_spend"] is None and broken["known_spend"] == 2
    assert broken["cost_to_target"] is None and broken["time_to_target"] is None
    assert [w["gain_per_cost"] for w in broken["windows"][:2]] == [None, None]
    assert trajectory(defect, window=2)["windows"][-1]["gain_per_cost"] is None


def test_failed_or_unqualified_rows_cannot_claim_milestones() -> None:
    # Even an apparent development gain and an inconsistent positive flag
    # cannot turn a paid failure into an independent success.
    rows = [
        dict(cost=3, gain=0.03, confirmed_gain=0.02),
        dict(cost=5, gain=0.04, confirmed_gain=0.04, target_met=True, failed=True),
        dict(cost=7, gain=0.05, confirmed_gain=0.05, target_met=True, qualified=False),
        dict(cost=9, gain=0.06, confirmed_gain=0.06, target_met=True, successful=False),
    ]
    decision = Policy(on_target="stop").decide(rows, [dict(cost=1)])
    history = decision["trajectory"]
    assert decision["choice"] == 0 and not decision["target_met"]
    assert history["first_target"] is history["cost_to_target"] is None
    assert history["total_spend"] == 24 and history["unsuccessful_spend"] == 21
    assert history["best_confirmed_gain"] == 0.02
    assert all(row["confirmed_gain"] is None for row in history["windows"][1:])


def test_ext_018_forecast() -> None:
    # The physical maximum is +.20, the conditional data-generating limit +.15.
    gains = [0.15 * (1 - math.exp(-i)) for i in range(1, 32)]
    result = forecast(_trace(gains[:-1]), increment=10, bound=0.2)
    assert result["status"] == "estimated"
    assert result["calibration"] == 3
    assert set(result["models"]) == {"local", "exponential", "hyperbolic"}
    assert result["lower"] <= gains[-1] - gains[-2] <= result["upper"]
    assert result["ceiling"]["lower"] <= 0.15 <= result["ceiling"]["upper"] < result["bound"]
    assert result["bound"] == 0.2

    linear = _trace([i * 0.005 for i in range(1, 16)])
    for stop in (5, 8, 12):
        estimate = forecast(linear[:stop], increment=10, bound=0.2)
        assert estimate["lower"] <= 0.005 <= estimate["upper"]
        assert estimate["ceiling"] is None
    noisy = _trace([0.04, 0.01, 0.07, 0.02, 0.09, 0.03, 0.05, 0.04, 0.03, 0.06, 0.04, 0.08])
    noisy_forecast = forecast(noisy, increment=10)
    assert noisy_forecast["ceiling"] is None and noisy_forecast["upper"] > 0.02
    delayed = forecast(_trace([0] * 10 + [0.09, 0.10]), increment=10)
    assert delayed["ceiling"] is None and delayed["upper"] >= 0.09
    disagreement = forecast(
        _trace([0.15 * (1 - math.exp(-i * 0.25)) for i in range(1, 21)]), increment=10
    )
    assert disagreement["ceiling_message"] == "No reliable ceiling estimate"
    shifted = forecast(
        [*linear, dict(gain=0.18, cost=10, distribution="new")], increment=10, bound=0.2
    )
    assert shifted["reason"] == "conditions_changed" and shifted["observations"] == 1
    assert shifted["upper"] is None and shifted["ceiling"] is None and shifted["bound"] == 0.2

    for rows, reason in [
        (linear[:4], "sparse"),
        (_trace(gains, cluster="same"), "dependent_observations"),
        (_trace(gains, uncertainty=None), "unknown_uncertainty"),
        ([*linear, dict(gain=0.12, cost=0)], "unmetered"),
        ([dict(gain=0.1, cost=1e100), *linear], "unmetered"),
        ([*linear, dict(gain=0.21, cost=10)], "inconsistent_bound"),
    ]:
        unavailable = forecast(rows, increment=10, bound=0.2)
        assert unavailable["reason"] == reason and unavailable["gain"] is None


def test_conditional_ceiling_requires_all_origins_and_supported_gains() -> None:
    # The most recent and oldest fits agree to within five percent. The
    # intermediate hyperbolic fit differs by more than that from the latest
    # exponential estimate. A short-horizon prediction remains available.
    drift = _trace([0.15 * (1 - math.exp(-0.75 * i)) for i in range(1, 34)])
    failed = _trace([0.15 * (1 - math.exp(-i)) for i in range(1, 31)], successful=False)
    for rows in (drift, failed):
        result = forecast(rows, increment=10, bound=0.2)
        assert result["status"] == "estimated" and result["bound"] == 0.2
        assert result["ceiling"] is None
        assert result["ceiling_message"] == "No reliable ceiling estimate"


def test_ext_019_diminishing() -> None:
    policy = Policy(increment=10, min_gain=0.002, bound=0.2)
    flat = _trace([0.08] + [0.10] * 8)
    options = [dict(cost=10)]
    partial = policy.decide(flat[:-1], options)
    assert partial["reason"] == "continue" and partial["plateau"]["status"] == "pending"
    paused = policy.decide(flat, options)
    assert paused["reason"] == "diminishing_returns" and paused["choice"] is None
    checks = paused["plateau"]["checks"]
    assert [c["round"] for c in checks] == [9, 8]
    assert all(c["upper"] < 0.002 for c in checks)
    assert policy.decide(flat, options, after_review=9)["reason"] == "continue"
    assert policy.decide(flat, options, after_review=8)["reason"] == "continue"

    different = dict(cost=8, method="constraint")
    probe = policy.decide(flat, [*options, different])
    assert probe["choice"] == 1 and probe["reason"] == "alternative"
    for failure in (dict(different, funded=False), dict(different, cost=11)):
        assert policy.decide(flat, [*options, failure])["reason"] == "diminishing_returns"
    rescued = [*flat, dict(different, gain=0.16)]
    assert policy.decide(rescued, options)["reason"] == "continue"
    unchanged = [*flat, dict(different, gain=0.10)]
    impatient = Policy(increment=10, min_gain=0.002, patience=1)
    assert impatient.decide(unchanged, [*options, different])["reason"] == "diminishing_returns"

    wide = policy.decide(_trace([0.08] + [0.1] * 8, uncertainty=0.01), options)
    assert wide["reason"] == "continue" and wide["plateau"]["status"] == "uncertain"
    stagnation = policy.decide(_trace([0] * 20), options)
    assert stagnation["plateau"]["status"] == "stagnation"
    assert stagnation["forecast"]["upper"] is None
    assert stagnation["forecast"]["ceiling"] is None and stagnation["choice"] == 0
    assert policy.decide([*flat, dict(gain=0.1, cost=2)], options, after_review=9)["choice"] == 0


def test_plateau_requires_current_horizon_and_retained_precision() -> None:
    policy = Policy(increment=10, min_gain=0.002)
    flat = _trace([0.08] + [0.10] * 10)
    options = [dict(cost=10)]
    stale = [*flat, dict(gain=0.1, cost=100)]
    result = policy.decide(stale, options)
    assert result["forecast"]["reason"] == "unsupported_horizon"
    assert result["plateau"]["status"] == "insufficient_evidence" and result["choice"] == 0
    assert forecast([*stale, *flat[-1:]], increment=10)["status"] == "unavailable"
    assert forecast([*stale, *flat[-2:]], increment=10)["calibration"] == 2
    # Individually compatible rounds may overfill a combined window. The
    # $21 pair contributes no additional check to the two supported origins.
    mixed = [*flat[:4], dict(gain=0.1, cost=12), dict(gain=0.1, cost=9)]
    assert forecast(mixed, increment=10)["calibration"] == 2

    flat[1]["uncertainty"] = 0.01
    retained = policy.decide(flat, options)
    assert retained["reason"] == "continue" and retained["plateau"]["status"] == "uncertain"
    assert retained["trajectory"]["windows"][-1]["uncertainty"] == 0.01
    assert retained["forecast"]["upper"] >= 0.02
    flat[1]["uncertainty"] = None
    refreshed = [*flat, dict(gain=0.1, cost=10, distribution="changed")]
    windows = trajectory(refreshed)["windows"]
    assert windows[-2]["uncertainty"] is None and windows[-1]["uncertainty"] == 0


def test_ext_020_preview() -> None:
    policy = Policy(uses_per_period=200, dollars_per_unit=10, bound=0.2)
    rounds = tuple(
        FrozenMap(dict(gain=i * 0.005, cost=10, confirmed_gain=i * 0.004)) for i in range(1, 11)
    )
    initial = canonical_json(rounds)
    stop, next_step, extra, too_far = policy.preview(
        rounds, [0, 10, 25, 80], remaining=20, target_gain=0.08
    )
    assert all(q["sunk"] == 100 and q["remaining"] == 20 for q in (stop, next_step, extra, too_far))
    assert stop["price"] == stop["gain"] == stop["net"] == stop["probability"] == 0
    assert next_step["funded"] and next_step["increment"] == 10
    assert next_step["net"] == pytest.approx(2000 * next_step["gain"] - 10)
    assert next_step["probability"] == 0 and next_step["probability_trials"] == 8
    assert extra["status"] == "estimated" and extra["increment"] == 25
    assert extra["lower"] <= extra["gain"] <= extra["upper"]
    assert extra["probability"] is None and not extra["funded"]
    assert too_far["reason"] == "unsupported_horizon" and too_far["gain"] is None
    assert policy.preview(rounds, [1], remaining=20)[0]["status"] == "unavailable"
    assert initial == canonical_json(rounds)
    met = [*rounds, dict(gain=0.08, cost=10, target_met=True)]
    assert [q["probability"] for q in policy.preview(met, [0, 10], remaining=0)] == [1, 1]
    sparse = policy.preview(rounds[:5], [10], remaining=10, target_gain=0.03)[0]
    assert sparse["probability"] is None and sparse["probability_trials"] == 3


def test_preview_counts_exact_target_ties_and_paid_failures() -> None:
    # Each historical one-point gain equals the final one-point gap.
    rows = [dict(cost=10, gain=i / 100, confirmed_gain=i / 100) for i in range(1, 10)]
    direct = forecast(rows, increment=10, target_gain=0.10)
    assert direct["probability_trials"] == 7 and direct["probability"] == 1
    paid = [*rows, dict(cost=10, gain=0.09, confirmed_gain=0.15, failed=True, target_met=True)]
    repeat = forecast(paid, increment=10, target_gain=0.10)
    assert repeat["probability_trials"] == 8 and repeat["probability"] == 7 / 8


def test_forecast_rejects_bad_measurements() -> None:
    with pytest.raises(ValueError, match="window"):
        trajectory([], window=0)
    with pytest.raises(ValueError, match="positive"):
        forecast([], increment=0)
    with pytest.raises(ValueError, match="positive"):
        forecast([], increment=10, min_observations=4)
    for row in (
        dict(method=""),
        dict(uncertainty=-1),
        dict(target_met=1),
        dict(gain=math.inf),
        dict(cost=-1),
        dict(cluster=" "),
    ):
        with pytest.raises(ValueError):
            trajectory([{"gain": 0.1, **row}])
