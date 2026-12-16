"""Anonymous, bounded target checks and forecasts from RSI.improve.

Read the group's *recorded* paired estimates. Never re-evaluate the
host, copy user identifiers, or treat a weighted request as evidence of
another independent case.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

from ..objectives import Objective, _reported, _units
from ._native_records import _count
from .contracts import Document, require


def number(value: Any) -> float:
    require(type(value) in (int, float) and abs(value) <= 1e300, "Invalid measured quantity")
    return value


def _ratio(pair: Any, shown: float) -> Fraction:
    require(
        isinstance(pair, list)
        and len(pair) == 2
        and all(type(x) is int for x in pair)
        and pair[1] > 0,
        "Invalid exact quantity",
    )
    amount = Fraction(*pair)
    require(_reported(amount) == shown, "Invalid rounded quantity")
    return amount


def _bound(row: Document, name: str) -> Fraction:
    ratio = row.get("ratios", {}).get(name)
    shown = number(row[name])
    return _units(shown) if ratio is None else _ratio(ratio, shown)


def _threshold(row: Document, required: float) -> float:
    value = number(row["threshold"])
    require(_units(value) == _units(required), "Inconsistent required gain")
    return value


def _groups(row: Document) -> int:
    n = _count(row["n"])
    signs = [_count(row[field]) for field in ("wins", "ties", "losses")]
    require(n >= 2 and sum(signs) == n, "Inconsistent group counts")
    if "deltas" in row:
        effects = [number(d) for d in row["deltas"]]
        require(
            len(effects) == n
            and sum(x > 0 for x in effects) == signs[0]
            and sum(x < 0 for x in effects) == signs[2],
            "Inconsistent group directions",
        )
    return n


def _weights(row: Document, minimum: float) -> Document:
    threshold = _threshold(row, minimum)
    gain = _ratio(row["ratio"], number(row["mean"]))
    passed = gain >= _units(threshold)
    require(row["accepted"] is passed, "Inconsistent frequency veto")
    return dict(
        baseline=number(row["baseline"]),
        candidate=number(row["candidate"]),
        gain=row["mean"],
        threshold=threshold,
        passed=passed,
    )


def comparisons(request: Document, data: Document) -> Document:
    """Check every protected metric, including any omitted from the bounded display."""
    goal = Objective(**request)
    names = goal.priorities
    metrics = data["metrics"]
    require(set(names) == set(metrics), "Incomplete objective panel")
    violations = data["violations"]
    require(
        isinstance(violations, list)
        and set(violations).issubset(name for name, _, _ in goal.rules)
        and len(violations) == len(set(violations)),
        "Invalid violation record",
    )
    mix = data.get("request_mix")
    if mix is not None:
        require(set(mix["metrics"]) == set(names), "Incomplete request mix")
        require(_count(mix["requests"]) >= _count(mix["distinct"]), "Invalid requests")

    groups = _groups(metrics[names[0]])
    checks = []
    failed = weighted_failures = 0
    for i, name in enumerate(names, start=1):
        row = metrics[name]
        require(_groups(row) == groups, "Inconsistent paired panels")
        low, center, high = (_bound(row, k) for k in ("lower", "mean", "upper"))
        require(low <= center <= high, "Invalid comparison bounds")
        minimum = _threshold(row, goal.minimum_effect if i == 1 else 0)
        passed = low >= _units(minimum)
        weighted = _weights(mix["metrics"][name], minimum) if mix is not None else None
        failed += not passed
        weighted_failures += weighted is not None and not weighted["passed"]
        if i <= 12:
            checks.append(
                dict(
                    priority=i,
                    direction="min" if name in goal.minimize else "max",
                    baseline=number(row["baseline"]),
                    candidate=number(row["candidate"]),
                    groups=groups,
                    wins=row["wins"],
                    ties=row["ties"],
                    losses=row["losses"],
                    method="student" if row.get("method") == "student" else "other",
                    alpha=number(row["alpha"]),
                    mean=row["mean"],
                    lower=row["lower"],
                    upper=row["upper"],
                    threshold=minimum,
                    exact_lower="lower" in row.get("ratios", {}),
                    passed=passed,
                    weighted=weighted,
                )
            )

    if mix is not None:
        require(
            groups <= mix["distinct"] and mix["accepted"] is (weighted_failures == 0),
            "Inconsistent request mix",
        )
    require(
        data["accepted"] is (not (violations or failed or weighted_failures)),
        "Inconsistent comparison decision",
    )
    return dict(
        criteria=checks,
        omitted=len(names) - len(checks),
        failed_metrics=failed,
        violated_metrics=len(violations),
        request_mix=None
        if mix is None
        else dict(
            requests=mix["requests"],
            distinct=mix["distinct"],
            failed_metrics=weighted_failures,
            accepted=mix["accepted"],
        ),
    )


def forecast(trial: Document) -> Document | None:
    """Only the fixed statistical fields emitted by Portfolio.rank are public."""
    row = trial.get("forecast")
    if not row:
        return None
    if "source" in row:
        return dict(source="transfer", consolidated=bool(row.get("consolidation")))
    fields = (
        "expected_gain",
        "success_probability",
        "uncertainty",
        "information_gain",
        "index",
        "prior_weight",
    )
    if not all(k in row for k in (*fields, "observations", "model_ready")):
        return None
    values = {k: number(row[k]) for k in fields}
    require(
        0 <= values["success_probability"] <= 1
        and min(values[k] for k in ("uncertainty", "information_gain", "prior_weight")) >= 0
        and type(row["model_ready"]) is bool,
        "Invalid forecast",
    )
    return dict(
        source="portfolio",
        observations=_count(row["observations"]),
        model_ready=row["model_ready"],
        **values,
    )
