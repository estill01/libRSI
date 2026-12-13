"""Minimize operation count under exact real-number equivalence in one session."""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from librsi.representations import arithmetic
from librsi.resources import Budget, Ledger
from librsi.sessions import Batch, Host, Request, Sessions
from librsi.sessions.inputs import Case, Cohort, Cohorts, Scope
from librsi.sessions.metrics import Criterion, Goal, Metric
from librsi.symbolic import Expression, fit_polynomial, verify

ORIGINAL = "x*x + 2*x + 1"
TRAIN = tuple(range(-4, 5))
OVERFIT = "(x + 1)**2 + " + " * ".join(f"(x - ({i}))" for i in TRAIN)
_FIT = "quadratic-fit"
_UNITS = 2048
_COUNT = Metric(
    "operations",
    "operations",
    "minimize",
    "Arithmetic operators in the bounded expression",
    "Real univariate polynomials",
    "expression-ast-v1",
    "Original operation count",
)
_EXACT = Metric(
    "equivalent",
    "fraction",
    "maximize",
    "Exact identity with matching executable result",
    "All reals, plus the registered executable checks",
    "z3-real-v1",
    "Real counterexample query against original",
    aggregation="rate",
)
GOAL = Goal((Criterion(_COUNT), Criterion(_EXACT, role="constraint", scope="case")))


def _cohort(name: str, points: range) -> Cohort:
    return Cohort(name, [Case(f"{name}/{x}", {"x": x}) for x in points])


def _discovery(original: Expression, ledger: Ledger) -> Expression:
    rows = [{"x": x} for x in TRAIN]
    ledger.charge(compute_units=len(rows) * original.operations)
    fit = fit_polynomial(rows, [original.evaluate(r) for r in rows], max_degree=2, ledger=ledger)
    if fit is None:
        raise ValueError("no identifiable quadratic")
    return fit.expression


def _floating_checks(before: Expression, after: Expression, ledger: Ledger) -> dict[str, bool]:
    """The real proof gives no binary floating-point substitution guarantee."""
    close = math.nextafter(-1.0, 0.0)
    checks = {}
    for name, x in (("near_cancellation", close), ("overflow", 1e308), ("nonfinite", math.inf)):
        outputs = []
        for term in (before, after):
            ledger.charge(compute_units=term.operations)
            try:
                value = arithmetic(term.source, {"x": x})
            except ValueError:
                value = None
            outputs.append(value)
        checks[name + ("_matches" if x == close else "_both_rejected")] = (
            outputs[0] == outputs[1] if x == close else outputs == [None, None]
        )
    return checks


def evaluate(config: Mapping[str, Any], cohort: Cohort, *, ledger: Ledger) -> Batch:
    """Rebuild the frozen algorithm from development inputs only, even after restart."""
    ledger = ledger.child(config["method"], Budget(compute_units=_UNITS))
    original = Expression(ORIGINAL)
    procedure = original.procedure()
    proposed = original
    status = "reference"
    witness: dict[str, Any] = {}
    certificate = None
    proof_details: dict[str, Any] = {}
    probes = {}
    method = config["method"]
    if method != "original":
        if method == _FIT:
            proposed = _discovery(original, ledger)
        elif method == "training-only":
            proposed = Expression(OVERFIT)
        else:
            raise ValueError("unregistered rewrite")
        try:
            proof = verify(original, proposed, ledger=ledger)
        except TimeoutError:
            status = "timeout"
        else:
            status = proof.status
            certificate = proof.record.root
            witness = proof.counterexample.to_dict()
            proof_details = {
                "solver": "Z3",
                "assumptions": list(proof.assumptions),
                "dependencies": proof.dependencies.to_dict(),
            }
            if status == "verified":
                procedure = proof.replacement(ledger=ledger)
                probes = _floating_checks(original, proposed, ledger)

    # A solver failure is always disqualifying, even on an exact numerical fit.
    proved = status in {"reference", "verified"}
    rows = []
    matches = 0
    for case in cohort.cases:
        ledger.charge(compute_units=original.operations)
        expected = original.evaluate(case.payload)
        if proved:
            value = procedure.run(case.payload, ledger=ledger)["value"]
        else:
            ledger.charge(compute_units=proposed.operations)
            value = proposed.evaluate(case.payload)
        matches += value == expected
        rows.append(
            {"operations": proposed.operations, "equivalent": int(proved and value == expected)}
        )
    return Batch(
        rows,
        evidence={
            "original": ORIGINAL,
            "expression": proposed.source,
            "domain": "all exact reals",
            "permitted": ["+", "-", "*", "bounded integer powers"],
            "status": status,
            "certificate": certificate,
            "counterexample": witness,
            "procedure": procedure.root if proved else None,
            "operations": [original.operations, proposed.operations],
            "matched": matches,
            "checked": len(rows),
            "binary64": probes,
            **proof_details,
        },
        actual={"compute_units": ledger.usage["compute_units"]},
    )


def registration(*, negative_control: bool = False) -> Host:
    candidate = "training-only" if negative_control else _FIT
    cohorts = Cohorts(
        _cohort("development", range(-4, 5)),
        [_cohort("confirmation", range(5, 11))],
        [_cohort("verification", range(-10, -4))],
        [_cohort("audit", range(11, 75))],
        source="quadratic-integers-v1",
    )
    stages = ("search", "confirmation", "verification", "audit")
    return Host(
        "real-quadratic",
        {"method": "original"},
        Scope({"method": ["original", candidate]}),
        cohorts,
        evaluate,
        {m.key: m for m in GOAL.metrics},
        {"compute_units": 3 * _UNITS * len(stages)},
        {key: {"compute_units": 3 * _UNITS} for key in stages},
        candidates=({"method": candidate},),
        evaluator_id="quadratic-certificate-v1",
        cases_id=cohorts.source,
        goal=GOAL,
        census=True,
    )


def demonstrate(directory: Path, *, negative_control: bool = False) -> dict[str, Any]:
    with Sessions(directory, registration(negative_control=negative_control)) as sessions:
        return sessions.start("quadratic", Request(GOAL))


def summary(report: Mapping[str, Any]) -> dict[str, Any]:
    """Expose the relevant solver result even if the rewrite never reached audit."""
    compact = {
        key: report[key]
        for key in ("status", "reason", "active", "recommended", "target_met", "spent", "remaining")
    }
    if report["audit"]:
        compact["audit"] = report["audit"].get("evidence")
    elif report["rounds"]:
        compact["development"] = report["rounds"][0]["search"].get("evidence")
    return compact


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("math-study"))
    parser.add_argument("--summary", action="store_true", help="Show only the decision and proof")
    parser.add_argument(
        "--negative-control",
        action="store_true",
        help="Try an expression that only fits the training points",
    )
    args = parser.parse_args()
    report = demonstrate(args.directory, negative_control=args.negative_control)
    print(json.dumps(summary(report) if args.summary else report, indent=2))
