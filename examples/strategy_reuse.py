"""Observe native searches, then test a learned selector on fresh tasks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from librsi.autonomous import RSI, Budget, ContextualPolicy, Objective, Target
from librsi.contextual import ReuseEconomics
from librsi.recursion import RecursionPolicy


def investigation(
    name: str, *, strategy: str = "adaptive", seed: int = 0, uses: int = 200
) -> dict[str, Any]:
    """A controlled scheduling problem with one punctual dispatch slot.

    Each simulated order spends its entire deadline on the conveyor.
    Delaying dispatch by even one tick causes it to miss that deadline.
    """
    recursive = strategy == "adaptive"

    def panel(phase: str, count: int) -> list[dict[str, Any]]:
        return [
            {"order": f"{name}-{phase}-{i}", "travel": i + 1, "deadline": i + 1}
            for i in range(count)
        ]

    def measure(config, order):
        arrival = config["wait"] + order["travel"]
        return {"punctual": float(arrival <= order["deadline"])}

    return dict(
        target=Target("line-" + name, {"wait": 63}, {"wait": list(range(64))}, family="dispatch"),
        objective=Objective(maximize="punctual"),
        evaluator=measure,
        development_cases=panel("development", 8 if recursive else 2),
        qualification_cases=panel("audit", 4),
        group_key="order",
        scorer_id="deadline-v1",
        search=strategy,
        seed=seed,
        run_id=name,
        recursive=recursive,
        budget=Budget(evaluations=80 if recursive else 6),
        recursion_policy=RecursionPolicy(fraction=0.9, downstream_trials=3),
        contextual=ContextualPolicy(
            pool="dispatch-training",
            panel_size=3,
            economics=ReuseEconomics(
                uses_per_period=uses,
                periods=2,
                value_per_unit=1,
                cost_per_evaluation=1,
            ),
        ),
    )


def populate(profile: RSI) -> int:
    """Historical investigations have their own accounts. Keep the acquisition bill."""
    total = 0
    for method in ("grid", "random"):
        for index in range(4):
            result = profile.improve(
                **investigation(f"{method}-{index}", strategy=method, seed=index)
            )
            total += result.resource_usage["evaluations"]
    return total


def demonstrate(directory: Path) -> dict[str, Any]:
    # Separate journals prevent the first decision from training the second.
    first, second = RSI.open(directory / "short"), RSI.open(directory / "long")
    history_cost = populate(first)
    if populate(second) != history_cost:
        raise RuntimeError("inconsistent historical search costs")
    short = first.improve(**investigation("recipient", uses=1))
    long = second.improve(**investigation("recipient"))
    return {
        "setting": "Simulated dispatch with known deadlines and hypothetical unit costs",
        "historical_evaluations_per_profile": history_cost,
        "short_horizon": {
            "decision": short.recursion["stop_reason"],
            "selector_evaluations": short.recursion["cost"],
            "all_evaluations": short.resource_usage["evaluations"],
        },
        "long_horizon": {
            "decision": long.recursion["stop_reason"],
            "selector_evaluations": long.recursion["cost"],
            "all_evaluations": long.resource_usage["evaluations"],
            "audit": long.disposition,
            "recommended": long.best_candidate.to_dict() if long.best_candidate else None,
            "active": long.active.to_dict(),
            "first_method": long.experiments[0]["strategy"],
            "study_root": long.recursion.get("study_root"),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    print(json.dumps(demonstrate(parser.parse_args().directory), indent=2))
