"""Offline comparison of fixed, cold adaptive and transferred search on new tasks."""

from __future__ import annotations

import argparse
import json
from math import sin
from pathlib import Path
from random import Random
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import digest
from librsi.resources import Budget, Ledger
from librsi.search import Real, search, selector_defaults

DEVELOPMENT = range(6)
HELD_OUT = range(20_260, 20_284)
COST_PER_TASK = 12
EXTRA = len(DEVELOPMENT) * COST_PER_TASK // len(HELD_OUT)
ALLOWANCE = (len(DEVELOPMENT) + len(HELD_OUT)) * COST_PER_TASK
FIXED = ("random", "local", "scipy", "evolution")


def run_problem(index: int, method: str, selector: dict[str, Any], ledger: Ledger, allowance: int):
    """The optimizer receives a bounded parameter space and observations only."""
    center = Random(index).uniform(-1, 1)

    def score(point):
        distance = point["x"] - center
        loss = (distance**2, abs(distance), distance**2 + 0.05 * sin(8 * distance) ** 2)[index % 3]
        return (-loss,)

    owner = ledger.child(str(index), Budget(evaluations=allowance))
    initial = {"x": -1}
    owner.charge(evaluations=1)
    baseline = score(initial)
    result = search(
        {"x": Real(-1, 1)},
        score,
        ledger=owner,
        seed=index,
        selector=selector,
        strategy=method,
        baseline=baseline,
        exclude=(initial,),
    )

    def best(limit):
        return max([baseline[0], *(trial.scores[0] for trial in result.trials[:limit])])

    return result.selector, {
        "id": index,
        "initial": baseline[0],
        "score": best(allowance - 1),
        "equal_online_score": best(COST_PER_TASK - 1),
        "cost": owner.usage["evaluations"],
        "schedule": [t.strategy for t in result.trials],
        "trials": [t.to_dict() for t in result.trials],
    }


def compare():
    """Train once, then freeze every policy across all unseen tasks."""
    arms = {}
    summary: dict[str, Any] = {}
    trained = selector_defaults()
    for name in (*FIXED, "adaptive", "transferred"):
        ledger = Ledger(Budget(evaluations=ALLOWANCE))
        policy = selector_defaults()
        training = []
        if name == "transferred":
            for index in DEVELOPMENT:
                policy, evidence = run_problem(index, "adaptive", policy, ledger, COST_PER_TASK)
                training.append(evidence)
            trained = policy
        discovery_cost = ledger.usage["evaluations"]
        method = "adaptive" if name == "transferred" else name
        allowance = COST_PER_TASK if training else COST_PER_TASK + EXTRA
        outcomes = [run_problem(i, method, policy, ledger, allowance)[1] for i in HELD_OUT]
        arms[name] = {"development": training, "held_out": outcomes}
        summary[name] = {
            "total_evaluations": ledger.usage["evaluations"],
            "development_evaluations": discovery_cost,
            "mean_score": fmean(row["score"] for row in outcomes),
            "mean_online_score": fmean(row["equal_online_score"] for row in outcomes),
            "mean_improvement": fmean(row["score"] - row["initial"] for row in outcomes),
        }
    comparisons = {}
    pairs = [("adaptive", m) for m in FIXED] + [("transferred", m) for m in (*FIXED, "adaptive")]
    for left, right in pairs:
        deltas = [
            a["score"] - b["score"]
            for a, b in zip(arms[left]["held_out"], arms[right]["held_out"], strict=True)
        ]
        comparisons[f"{left} over {right}"] = paired_effect(
            deltas, comparisons=len(pairs)
        ).to_dict()
    summary["comparisons"] = comparisons
    summary["revision"] = digest(trained)
    summary["reuse_supported"] = comparisons["transferred over adaptive"]["lower"] > 0
    return {"version": 1, "summary": summary, "selector": trained, "arms": arms}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Save all development and held-out observations"
    )
    args = parser.parse_args()
    report = compare()
    if args.output:
        args.output.write_text(json.dumps(report, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
