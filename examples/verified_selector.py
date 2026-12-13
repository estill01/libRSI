"""Publish and reuse a selector on a deliberately narrow family of two-probe tasks.

This controlled example makes a gain detectable. For a less favorable comparison
across unfamiliar numerical tasks, run examples/recursive_selector.py.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from random import Random
from typing import Any

from librsi.autonomous import RSI, Budget, Objective, Target
from librsi.resources import Ledger
from librsi.search import Real, search


def quality(point: Mapping[str, float], radius: float) -> float:
    """Peaks on either side of the midpoint, separated by twice the radius."""
    return 10 - ((abs(point["x"] - 0.5) - radius) / radius) ** 2


def utility(selector: Mapping[str, Any], radius: float, *, ledger: Ledger) -> float:
    trials = search(
        {"x": Real(0, 1)},
        lambda point: (quality(point, radius),),
        baseline=(4.5,),
        max_trials=2,
        selector=selector,
        ledger=ledger.child("probes"),
        evaluation_meter="compute_units",
    ).trials
    return (max(t.scores[0] for t in trials) - 4.5) / len(trials)


def run(directory: Path) -> dict[str, Any]:
    profile = RSI.open(directory)
    selector = profile.search_selector
    rng = Random(42)
    cases = [rng.uniform(0.22, 0.28) for _ in range(15)]
    # Two seeded outer challengers run the same adaptive inner optimizer.
    # Each probe and all three independent stages share a single budget.
    study = profile.improve(
        run_id="two-probe-policy",
        target=selector,
        objective=Objective(maximize="utility", minimum_effect=0.15),
        evaluator=utility,
        development_cases=cases[:5],
        qualification_cases=cases[5:10],
        verification_cases=cases[10:],
        budget=Budget(evaluations=12, compute_units=180, model_calls=0),
        seed=3,
        search="random",
        scorer_id="two-probe-peaks-v1",
        adoption="automatic_if_qualified",
    )

    if not study.adopted:
        raise RuntimeError(f"Selector was not adopted ({study.disposition})")
    # No selector is passed in. Ordinary adaptive search reads the saved revision.
    fresh = RSI.open(directory)
    task = Target("peaks", {"x": 0.05}, {"x": Real(0, 1)})
    result = fresh.improve(
        run_id="serve-new-peaks",
        target=task,
        objective="maximize quality",
        evaluator=quality,
        development_cases=(0.235, 0.265),
        qualification_cases=(0.245, 0.255),
        budget=Budget(evaluations=5, model_calls=0),
    )
    return {
        "decision": study.disposition,
        "initial": dict(selector.initial),
        "active": dict(fresh.active(selector)),
        "used_by_next_task": result.recursion["selector"].to_dict(),
        "probe_strategies": [trial["strategy"] for trial in result.experiments],
        "downstream_gain_per_probe": study.improvements["qualification"]["metrics"]["utility"][
            "mean"
        ],
        "usage": study.resource_usage.to_dict(),
        "native_receipt": study.native_root,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    print(json.dumps(run(parser.parse_args().data_dir), indent=2))
