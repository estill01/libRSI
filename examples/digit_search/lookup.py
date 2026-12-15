"""Find a faster implementation of nearest-image lookup with a local correctness oracle."""

from __future__ import annotations

import json
import math
from pathlib import Path
from time import perf_counter_ns
from typing import Any

import numpy as np

from librsi.autonomous import Budget, ImpactPolicy
from librsi.tuning import Case, scout


# Existing synchronous application functions. The domain consists of nonempty
# galleries of equal-sized images with integer pixel values between 0 and 16.
def nearest(query, gallery):
    best = math.inf
    chosen = None
    for i, pixels in enumerate(gallery):
        total = 0
        for x, y in zip(pixels, query, strict=True):
            total += (x - y) ** 2
        if total < best:
            best = total
            chosen = i
    return chosen


def vectorized(query, gallery):
    diff = np.asarray(gallery, dtype=np.int64) - query
    return int(np.argmin((diff * diff).sum(axis=1)))


type Request = tuple[list[int], list[list[int]]]


def search(requests: list[Request]) -> list[int]:
    return [nearest(query, gallery) for query, gallery in requests]


def witness(request: Request) -> Case:
    query, gallery = request
    expected = min(range(len(gallery)), key=lambda i: math.dist(query, gallery[i]))
    return Case.call(request, expected=expected)


def sample() -> list[Request]:
    """Use disjoint images from scikit-learn's local copy of the UCI digits data."""
    from sklearn.datasets import load_digits  # type: ignore[import-untyped]

    pixels = load_digits().data
    if (
        pixels.shape != (1797, 64)
        or not np.all((pixels >= 0) & (pixels <= 16))
        or not np.array_equal(pixels, pixels.astype(np.int64))
        or len(np.unique(pixels, axis=0)) != len(pixels)
    ):
        raise ValueError("unexpected digits panel")
    rows = pixels.astype(np.int64).tolist()
    return [(rows[i], rows[i + 1 : i + 65]) for i in range(0, 26 * 65, 65)]


def main() -> dict[str, Any]:
    start = perf_counter_ns()
    requests = sample()
    ranking = scout(
        Path(__file__).resolve().parent,
        lambda: search(requests[:6]),
        allow=[nearest, vectorized],
        match_tests=True,
    )
    if not ranking.lead:
        return {"decision": "hold", "reasons": ranking.skipped.to_dict()}
    window = ranking.capture(capacity=12, max_bytes=4 << 20)
    captured = window.collect(lambda: search(requests[6:18]))
    trial = window.prepare(
        budget=Budget(compute_units=132),
        verification=[witness(row) for row in requests[18:]],
        impact=ImpactPolicy(
            uses=200_000, value_per_unit=1e-9, cost_per_second=1, compute_unit_cost=0
        ),
    )
    if not trial.available:
        return {"decision": "hold", "reasons": list(trial.plan["blockers"])}
    prepared = perf_counter_ns()
    outcome = trial.run()
    completed = perf_counter_ns()
    report: dict[str, Any] = dict(
        elapsed_ns=dict(
            preparation=prepared - start, trial=completed - prepared, total=completed - start
        ),
        qualification=outcome.result.improvements.to_dict().get("qualification"),
        candidates=list(ranking.substitutes[ranking.lead.component]),
        profiled=ranking.lead.component,
        captured=captured["accepted"],
        regression_cases=trial.plan["regression_cases"],
        maximum_calls=trial.plan["maximum_calls"],
        calls=outcome.result.resource_usage["compute_units"],
        decision=outcome.result.disposition,
        suggested=trial.choice().to_dict(),
        active=outcome.fallback.to_dict(),
    )
    if outcome.impact:
        report["impact"] = outcome.impact.to_dict()
        panel = outcome.impact["panels"]["all"]["baseline"]
        report["verification"] = panel["comparison"]["metrics"]["elapsed_ns"].to_dict()
        report["net_positive"] = panel["projection"]["clears_net"]
    return report


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True))
