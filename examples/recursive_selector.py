"""Qualify a revision of libRSI's search selector by downstream numerical outcomes."""

from __future__ import annotations

import argparse
import json
from math import sin
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from librsi.autonomous import RSI, Budget
from librsi.recursion import RecursionPolicy
from librsi.search import Real, search

DEVELOPMENT = tuple(range(5))
QUALIFICATION = tuple(range(2000, 2024))
TRIALS = 8


def downstream(selector, problem, *, ledger):
    """Return numerical improvement per trial. Both arms use identical task seeds."""
    rng = Random(f"landscape-v1:{problem}")
    center = rng.uniform(-1, 1)
    frequency = rng.uniform(4, 12)
    amplitude = rng.uniform(0, 0.1)

    def quality(configuration):
        error = configuration["x"] - center
        return (-(error**2 + amplitude * sin(frequency * error) ** 2),)

    # The outer experiment counts a whole cohort as one evaluation. Bill each
    # inner function call to its shared compute allowance, including the baseline.
    account = ledger.child("downstream")
    incumbent = {"x": -1}
    account.charge(compute_units=1)
    initial = quality(incumbent)
    experiment = search(
        {"x": Real(-1, 1)},
        quality,
        ledger=account,
        selector=selector,
        evaluation_meter="compute_units",
        max_trials=TRIALS,
        seed=problem,
        baseline=initial,
        exclude=[incumbent],
    )
    best = max([initial[0], *(trial.scores[0] for trial in experiment.trials)])
    return (best - initial[0]) / (1 + len(experiment.trials))


def run_example(directory: Path):
    """Reopening the same profile retrieves the recorded recommendation."""
    rsi = RSI.open(directory)
    return rsi.improve(
        target=rsi.search_selector,
        objective="Improve downstream outcomes per unit of computation",
        evaluator=downstream,
        development_cases=DEVELOPMENT,
        qualification_cases=QUALIFICATION,
        budget=Budget(evaluations=88, compute_units=6000, model_calls=0),
        recursive=True,
        # Two trials per child allow both selector levels under this cap.
        recursion_policy=RecursionPolicy(fraction=0.9, trials=2, downstream_trials=2),
        scorer_id="numerical-landscapes-v1",
        seed=31,
        adoption="recommend",
        run_id="selector-study-v1",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, help="Retain this profile for inspection and replay"
    )
    parser.add_argument("--output", type=Path, help="Write all recorded decisions and experiments")
    args = parser.parse_args()
    with TemporaryDirectory() as scratch:
        result = run_example(args.data_dir or Path(scratch))
    if args.output:
        args.output.write_text(
            json.dumps(result.to_dict(), sort_keys=True) + "\n", encoding="utf-8"
        )
    print(
        json.dumps(
            {
                "decision": result.disposition,
                "recursive_stop": result.recursion["stop_reason"],
                "downstream_effect": result.improvements["qualification"]["metrics"][
                    "utility"
                ].to_dict(),
                "resource_usage": result.resource_usage.to_dict(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
