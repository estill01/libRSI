"""Metered trajectories and chronological forecasts of development gains.

Inputs contain aggregate measurements only. The direct confirmation flag comes
from the independent gate. Neither a prediction nor a development maximum can
set it. All gains use the favorable direction relative to a frozen comparator.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from statistics import median
from typing import Any

from ..resources.ledger import _number
from ._account import accounting

type Records = Sequence[Mapping[str, Any]]
type Report = dict[str, Any]


def _finite(value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected a finite measurement")
    return float(value)


def _label(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty condition or method name")
    return value


def _flag(value: bool) -> bool:
    if type(value) is not bool:
        raise ValueError("decision flags require booleans")
    return value


def _amount(value: float | None) -> Decimal | None:
    if value is None:
        return None
    _number("amount", value)
    return Decimal(str(value))


def _total(values: Sequence[Decimal | None]) -> float | None:
    if any(value is None for value in values):
        return None
    return float(sum(value for value in values if value is not None))


@dataclass(frozen=True)
class _Point:
    cost: Decimal | None
    elapsed: Decimal | None
    gain: float
    uncertainty: float | None
    confirmed_gain: float | None
    unsuccessful: bool
    target_met: bool
    method: str
    conditions: tuple[str, str, str]
    cluster: str | None


def _read(row: Mapping[str, Any]) -> _Point:
    width = row.get("uncertainty", 0)
    if width is not None:
        _number("uncertainty", width)
    failed = _flag(row.get("failed", False))
    successful = _flag(row.get("successful", True))
    qualified = _flag(row.get("qualified", True))
    unsuccessful = failed or not successful or not qualified
    independent = _flag(row.get("confirmed", True)) and not unsuccessful
    confirmed = row.get("confirmed_gain") if independent else None
    cluster = row.get("cluster")
    return _Point(
        _amount(row.get("cost")),
        _amount(row.get("elapsed")),
        _finite(row["gain"]),
        width,
        None if confirmed is None else _finite(confirmed),
        unsuccessful,
        _flag(row.get("target_met", False)) and independent,
        _label(row.get("method", "default")),
        (
            _label(row.get("objective", "default")),
            _label(row.get("environment", "default")),
            _label(row.get("distribution", "default")),
        ),
        None if cluster is None else _label(cluster),
    )


def _points(rounds: Records) -> list[_Point]:
    """Keep the uncertainty of a retained development winner across losing trials."""
    points: list[_Point] = []
    for row in rounds:
        point = _read(row)
        if points and point.conditions == points[-1].conditions and point.gain == points[-1].gain:
            old, new = points[-1].uncertainty, point.uncertainty
            width = None if old is None or new is None else max(old, new)
            point = replace(point, uncertainty=width)
        points.append(point)
    return points


@accounting
def trajectory(rounds: Records, *, window: int = 1) -> Report:
    """Summarize all costs, local changes and currently valid milestones.

    A missing receipt leaves the cumulative bill unknown. Changing the objective,
    environment or population invalidates earlier milestones and crossing windows.
    """
    _number("window", window, count=True)
    if window < 1:
        raise ValueError("window must be positive")
    points = _points(rounds)
    costs = [p.cost for p in points]
    times = [p.elapsed for p in points]
    windows: list[Report] = []
    failures: list[Decimal | None] = []
    first: int | None = None
    best: float | None = None
    start = attempts = 0
    known = Decimal(0)
    reconciled = True
    for i, p in enumerate(points):
        row = rounds[i]
        if i and p.conditions != points[i - 1].conditions:
            start, first, best = i, None, None
        if p.target_met and first is None:
            first = i + 1
        if p.confirmed_gain is not None and (best is None or best < p.confirmed_gain):
            best = p.confirmed_gain
        count = row.get("attempts", 1)
        _number("attempts", count, count=True)
        attempts += count
        operating = row.get("operating_cost")
        _amount(operating)
        prior = points[i - 1].gain if i > start else 0.0
        if p.unsuccessful or not row.get("successful", p.gain > prior):
            failures.append(p.cost)
        if p.cost is None:
            reconciled = False
        else:
            known += p.cost
        left = i + 1 - window
        complete = left > start or left == start == 0
        spend = _total(costs[left : i + 1]) if complete else None
        change = p.gain - (points[left - 1].gain if left else 0) if complete else None
        slope = None
        if spend and change is not None and all(costs[left : i + 1]):
            slope = change / spend
        windows.append(
            {
                "round": i + 1,
                "method": p.method,
                "conditions": list(p.conditions),
                "attempts": count,
                "elapsed": None if p.elapsed is None else float(p.elapsed),
                "cost": None if p.cost is None else float(p.cost),
                "cumulative_cost": float(known) if reconciled else None,
                "operating_cost": operating,
                "gain": p.gain,
                "uncertainty": p.uncertainty,
                "confirmed_gain": p.confirmed_gain,
                "target_met": p.target_met,
                "marginal_cost": spend,
                "marginal_gain": change,
                "gain_per_cost": slope,
            }
        )
    return {
        "windows": windows,
        "attempts": attempts,
        "known_spend": float(known),
        "total_spend": float(known) if reconciled else None,
        "unsuccessful_spend": _total(failures),
        "elapsed": _total(times),
        "target_met": first is not None,
        "first_target": first,
        "cost_to_target": None if first is None else _total(costs[:first]),
        "time_to_target": None if first is None else _total(times[:first]),
        "best_confirmed_gain": best,
        "segment_start": start,
    }


# A bounded profile search avoids nonlinear optimizer initialization dependence.
# Rates are inverse multiples of the observed span. Fits at the edges do not
# identify the ultimate level even if they predict the next increment well.
_RATES = tuple(2 ** (k / 4) for k in range(-24, 29))


def _response(t: float, exponential: bool) -> float:
    return -math.expm1(-t) if exponential else t / (1 + t)


@dataclass(frozen=True)
class _Fit:
    gain: float
    level: float | None
    error: float


def _fit(x: list[float], y: list[float], price: float, bound: float | None) -> list[_Fit]:
    """Compare recent local drift to two bounded least-squares saturations."""
    headroom = math.inf if bound is None else max(0.0, bound - y[-1])
    slope = (y[-1] - y[-3]) / (x[-1] - x[-3])
    fits = [_Fit(min(headroom, max(0.0, slope * price)), None, 0.0)]
    for exponential in (True, False):
        best = math.inf
        for rate in _RATES:
            basis = [_response(rate * t / x[-1], exponential) for t in x[1:]]
            amplitude = max(
                0.0,
                sum(v * b for v, b in zip(y[1:], basis, strict=True)) / sum(b * b for b in basis),
            )
            if bound is not None:
                amplitude = min(amplitude, bound)
            error = sum((v - amplitude * b) ** 2 for v, b in zip(y[1:], basis, strict=True))
            if error < best:
                best = error
                delta = _response(rate * (1 + price / x[-1]), exponential) - basis[-1]
                constrained = rate in (_RATES[0], _RATES[-1]) or amplitude == bound
                level = None if constrained else amplitude
                fit = _Fit(
                    min(headroom, max(0.0, amplitude * delta)), level, math.sqrt(error / len(basis))
                )
        fits.append(fit)
    return fits


def _ceiling(y: list[float], origins: list[list[_Fit]], error: float) -> Report | None:
    """Require shape, time stability, agreement and a small predictive error."""
    saturation = [model for models in origins for model in models[1:]]
    levels = [f.level for f in saturation if f.level is not None]
    scale = y[-1]
    if (
        len(y) < 11
        or len(levels) != len(saturation)
        or scale <= 0
        or y[len(y) // 2] < 0.75 * scale
        or max(levels) - min(levels) > 0.05 * scale
        or min(levels) < 0.975 * scale
        or max(f.error for f in saturation) > 0.05 * scale
        or error > 0.025 * scale
    ):
        return None
    return {
        "gain": max(scale, median(levels)),
        "lower": max(scale, min(levels) - error),
        "upper": max(scale, max(levels) + error),
    }


def _checks(costs: list[Decimal], price: Decimal) -> list[tuple[int, int]]:
    """Most recent disjoint, later-in-time checks covering the quoted horizon."""
    checks = []
    end = len(costs)
    spend = Decimal(0)
    for i in range(end - 1, 1, -1):
        # A single indivisible round outside the supported range cannot
        # belong to any validation window at this price. Require fresh checks.
        if costs[i] > 2 * price:
            break
        spend += costs[i]
        if spend >= price:
            if spend <= 2 * price:
                checks.append((i, end))
            end, spend = i, Decimal(0)
    return checks


def _probability(
    points: list[_Point],
    checks: list[tuple[int, int]],
    target: float | None,
    costs: list[Decimal],
    price: Decimal,
) -> tuple[float | None, int]:
    if any(p.target_met for p in points):
        return 1.0, 0
    if target is None:
        return None, 0
    # A paid failure leaves the retained version unchanged. Dropping the
    # failed windows would estimate success conditional on already succeeding.
    # Missing measurements without an explicit failure are not evidence.
    retained = [Decimal(0)]
    for point in points:
        if point.unsuccessful:
            retained.append(retained[-1])
        elif point.confirmed_gain is None:
            return None, 0
        else:
            retained.append(max(retained[-1], Decimal(str(point.confirmed_gain))))
    current = retained[-1]
    gap = Decimal(str(target)) - current
    if current <= 0 or gap <= 0:
        return None, 0
    # The trajectory backtest permits longer windows and fits each forecast
    # to its observed spend. A hit frequency needs the exact quoted horizon.
    changes = [retained[j] - retained[i] for i, j in checks if sum(costs[i:j]) == price]
    if len(changes) < 5:
        return None, len(changes)
    return sum(g >= gap for g in changes) / len(changes), len(changes)


def _smooth_forecast(
    rounds: Records,
    *,
    increment: float,
    min_observations: int = 5,
    bound: float | None = None,
    target_gain: float | None = None,
) -> Report:
    """Predict incremental development progress with an empirical error envelope.

    Disjoint later windows assess predictions at each historical origin. The
    envelope is a diagnostic under comparable conditions, without a nominal
    coverage guarantee. Final audit data must stay outside this interface.
    """
    _number("increment", increment)
    _number("min_observations", min_observations, count=True)
    if increment <= 0 or min_observations < 5:
        raise ValueError("positive price and at least five observations required")
    if bound is not None:
        _number("bound", bound)
    if target_gain is not None:
        _finite(target_gain)
    points = _points(rounds)
    report: Report = {
        "status": "unavailable",
        "reason": "sparse",
        "increment": increment,
        "gain": None,
        "lower": None,
        "upper": None,
        "bound": bound,
        "ceiling": None,
        "ceiling_message": "No reliable ceiling estimate",
        "probability": None,
        "probability_trials": 0,
        "observations": len(points),
        "calibration": 0,
        "models": {},
    }
    for i in range(len(points) - 1, 0, -1):
        if points[i].conditions != points[i - 1].conditions:
            points = points[i:]
            report.update(reason="conditions_changed", observations=len(points))
            break
    if not points:
        return report
    report.update(
        conditions=list(points[-1].conditions), methods=sorted({p.method for p in points})
    )
    if len(points) < min_observations:
        return report
    clusters = [p.cluster for p in points if p.cluster is not None]
    if len(set(clusters)) != len(clusters):
        return dict(report, reason="dependent_observations")
    costs = [p.cost for p in points if p.cost]
    widths = [p.uncertainty for p in points if p.uncertainty is not None]
    if len(costs) != len(points):
        return dict(report, reason="unmetered")
    if len(widths) != len(points):
        return dict(report, reason="unknown_uncertainty")
    y = [0.0, *(p.gain for p in points)]
    if bound is not None and max(y) > bound and not math.isclose(max(y), bound):
        return dict(report, reason="inconsistent_bound")
    improvements = sum(y[i] > y[i - 1] for i in range(1, len(y)))
    if not improvements:
        return dict(report, reason="stagnation", improvements=0)
    price = Decimal(str(increment))
    checks = _checks(costs, price)
    if len(checks) < 2:
        return dict(report, reason="unsupported_horizon")
    x = [0.0]
    for cost in costs:
        t = x[-1] + float(cost)
        if t <= x[-1] or not math.isfinite(t):
            return dict(report, reason="unmetered")
        x.append(t)
    fits = _fit(x, y, increment, bound)
    origins = [fits]
    errors = [0.0] * len(fits)
    for i, j in checks[:3]:
        prior = _fit(x[: i + 1], y[: i + 1], x[j] - x[i], bound)
        origins.append(prior)
        for k, prediction in enumerate(prior):
            errors[k] = max(errors[k], abs(y[j] - y[i] - prediction.gain))
    width = 2 * max(widths[checks[:3][-1][0] - 1 :])
    envelope = max(errors) + width
    changes = [m.gain for m in fits]
    supported = sum(not p.unsuccessful and p.gain > y[i] for i, p in enumerate(points))
    ceiling = _ceiling(y, origins, envelope) if supported >= 2 else None
    upper = max(changes) + envelope
    if bound is not None:
        upper = min(upper, max(0.0, bound - y[-1] + widths[-1]))
        if ceiling is not None:
            ceiling["upper"] = min(ceiling["upper"], bound)
    probability, trials = _probability(points, checks, target_gain, costs, price)
    return dict(
        report,
        status="estimated",
        reason="temporal_backtest",
        gain=median(changes),
        lower=max(0.0, min(changes) - envelope),
        upper=upper,
        calibration=min(3, len(checks)),
        probability=probability,
        probability_trials=trials,
        improvements=improvements,
        ceiling=ceiling,
        ceiling_message=report["ceiling_message"]
        if ceiling is None
        else "Conditional on the observed methods and conditions",
        models={
            name: {"gain": model.gain, "maximum_error": error}
            for name, model, error in zip(
                ("local", "exponential", "hyperbolic"), fits, errors, strict=True
            )
        },
    )


def _delayed(rounds: Records, smooth: Report, minimum: float) -> Report:
    """Estimate the chance of a jump after the currently observed quiet spell.

    Each completed quiet spell contributes at most one next-window observation
    at a given age. The open spell is right-censored. Never impute a failure
    merely because a delayed gain has not happened yet.
    """
    result: Report = {
        "status": "unavailable",
        "reason": smooth["reason"],
        "minimum": minimum,
        "quiet_windows": 0,
        "recoveries": 0,
        "longest_recovery": None,
        "matches": 0,
        "probability": None,
        "probability_interval": None,
        "gain": None,
        "upper": None,
    }
    if smooth["reason"] not in ("temporal_backtest", "stagnation"):
        return result
    points = _points(rounds[-smooth["observations"] :])
    price = Decimal(str(smooth["increment"]))
    previous = width = 0.0
    spend = Decimal(0)
    quiet = 0
    delays: list[int] = []
    observations: list[tuple[int, bool, float, float]] = []
    for point in points:
        assert point.cost is not None and point.uncertainty is not None
        spend += point.cost
        if spend < price:
            continue
        gain = point.gain - previous
        radius = point.uncertainty + width
        previous, width = point.gain, point.uncertainty
        material = gain - radius >= minimum
        if spend > 2 * price or (not material and gain + radius >= minimum):
            # An unresolved interval cannot prove either a recovery or a gap.
            quiet = 0
        else:
            if material and quiet >= 2:
                delays.append(quiet)
            if spend == price and quiet >= 2:
                observations.append((quiet, material, max(0.0, gain), radius))
            quiet = 0 if material else quiet + 1
        spend = Decimal(0)
    result.update(
        quiet_windows=quiet, recoveries=len(delays), longest_recovery=max(delays, default=None)
    )
    if spend or quiet < 2:
        return dict(result, reason="incomplete_window" if spend else "no_current_gap")
    matches = [entry for entry in observations if entry[0] == quiet]
    n = len(matches)
    if n < 3:
        return dict(result, reason="insufficient_matched_gaps", matches=n)
    p = sum(entry[1] for entry in matches) / n
    # Descriptive Wilson bounds conditional on comparable, independent spells.
    z = 1.96
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    limit = smooth["bound"]
    headroom = math.inf if limit is None else max(0.0, limit - previous + width)
    return dict(
        result,
        status="estimated",
        reason="matched_gaps",
        matches=n,
        probability=p,
        probability_interval=[max(0.0, center - half), min(1.0, center + half)],
        gain=min(headroom, math.fsum(entry[2] for entry in matches) / n),
        upper=min(headroom, max(entry[2] + entry[3] for entry in matches)),
    )


@accounting
def forecast(
    rounds: Records,
    *,
    increment: float,
    min_observations: int = 5,
    bound: float | None = None,
    target_gain: float | None = None,
    material_gain: float | None = None,
) -> Report:
    """Compare smooth returns and, if requested, delayed development gains.

    Only the direct evidence path estimates target attainment. A jump estimate
    describes historical development progress following a gap of the same age.
    """
    result = _smooth_forecast(
        rounds,
        increment=increment,
        min_observations=min_observations,
        bound=bound,
        target_gain=target_gain,
    )
    if material_gain is not None:
        _number("material_gain", material_gain)
        if not material_gain:
            raise ValueError("material gain must be positive")
        delayed = _delayed(rounds, result, material_gain)
        result["delayed"] = delayed
        if delayed["recoveries"]:
            result.update(ceiling=None, ceiling_message="No reliable ceiling estimate")
    return result
