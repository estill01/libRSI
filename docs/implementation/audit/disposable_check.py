"""Measure one fresh comparison after warming the imports. Run once per source per pair."""

from __future__ import annotations

import json
from time import perf_counter_ns
from typing import Literal

from librsi.autonomous import ImpactPolicy
from librsi.identity import digest
from librsi.tuning import Case, prepare


def check() -> dict[str, object]:
    calls = []

    def amount(
        index: int, lines: list[int], *, method: Literal["double", "once"] = "double"
    ) -> int:
        calls.append((index, method))
        if method == "once":
            return sum(lines)
        return (sum(lines) + sum(lines)) // 2

    def panel(first: int, n: int) -> list[Case]:
        return [
            Case.call((i, list(range(i, i + 128))), expected=128 * i + 8128)
            for i in range(first, first + n)
        ]

    rows, reference = panel(1, 48), panel(200, 18)
    start = perf_counter_ns()
    trial = prepare(
        amount,
        rows,
        objective="minimize reads",
        measure=lambda result, case: {"reads": 128 if calls[-1][1] == "once" else 256},
        verification=reference,
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1),
    )
    dispatch = perf_counter_ns()
    report = trial.run()
    end = perf_counter_ns()
    if (
        report.config != {"method": "once"}
        or report.fallback != {"method": "double"}
        or not report.impact
        or report.impact["total_cost"] != 132
        or report.result.resource_usage["compute_units"] != len(calls)
        or len(calls) != trial.plan["maximum_calls"]
        or len(calls) != 132
        or report.result.adopted
    ):
        raise ValueError("unexpected calls, price, activation or decision")
    return dict(
        plan_ns=dispatch - start,
        execute_ns=end - dispatch,
        calls=len(calls),
        order=digest(calls),
        charge=report.impact["total_cost"],
        evidence=digest(report.result.improvements),
    )


if __name__ == "__main__":
    warm = check()
    trial = check()
    if any(warm[k] != trial[k] for k in ("calls", "order", "charge", "evidence")):
        raise ValueError("inconsistent comparison")
    print(json.dumps(trial, sort_keys=True))
