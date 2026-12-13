"""Discover a smaller arithmetic program and verify it without applying a change."""

from __future__ import annotations

import json
from statistics import median
from time import process_time_ns
from typing import Any

from librsi.representations import Procedure
from librsi.resources import Budget, Ledger
from librsi.symbolic import Expression, fit_polynomial, verify


def demonstrate() -> dict[str, Any]:
    original = Expression("x*x + 2*x + 1")
    development = [{"x": x} for x in range(-4, 5)]
    validation = [{"x": x} for x in range(11, 75)]
    ledger = Ledger(Budget(compute_units=10_000))
    fit = fit_polynomial(
        development, [original.evaluate(row) for row in development], ledger=ledger
    )
    if fit is None:
        raise RuntimeError("no identifiable polynomial")
    proof = verify(original, fit.expression, ledger=ledger)
    procedures = (original.procedure(), proof.replacement(ledger=ledger))

    def run(procedure: Procedure) -> tuple[list[float], int]:
        start = process_time_ns()
        outputs = [procedure.run(row, ledger=ledger)["value"] for row in validation]
        return outputs, process_time_ns() - start

    timings: tuple[list[int], list[int]] = ([], [])
    for repeat in range(6):
        results = {}
        for index in (0, 1) if repeat % 2 == 0 else (1, 0):
            results[index], elapsed = run(procedures[index])
            timings[index].append(elapsed)
        if results[0] != results[1]:
            raise RuntimeError("implementations diverged on independent validation")
    return {
        "original": original.source,
        "proposed": fit.expression.source,
        "development_root": fit.data_root,
        "certificate_root": proof.record.root,
        "proof_over_reals": proof.status,
        "matched_inputs": len(validation),
        "operations": [original.operations, fit.expression.operations],
        "median_cpu_ns_per_input": [median(samples) / len(validation) for samples in timings],
    }


if __name__ == "__main__":
    print(json.dumps(demonstrate(), indent=2))
