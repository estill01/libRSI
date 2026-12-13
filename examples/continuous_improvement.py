"""Optimize meal packing at two kitchens, then respond to a staffing change.

Run with an unused directory, e.g.
    python examples/continuous_improvement.py --data-dir ./meal-planning

Each simulated service day records paid orders and actual demand. The kitchens
also feed staff, who do not place orders. Only scoring uses actual demand.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Result, Target
from librsi.search import Integer


def pack(config: Mapping[str, int], day: Mapping[str, int]) -> int:
    return day["orders"] + config["extra"]


def score(packed: int, day: Mapping[str, int]) -> dict[str, int]:
    """Each emergency meal costs twice as much as an unused meal."""
    surplus = max(0, packed - day["demand"])
    shortage = max(0, day["demand"] - packed)
    return {"cost": 2 * shortage + surplus, "surplus": surplus}


def days(*orders: int, staff: int) -> list[dict[str, int]]:
    return [{"orders": count, "demand": count + staff} for count in orders]


def summary(result: Result) -> dict[str, Any]:
    if not result.adopted:
        raise RuntimeError(f"{result.run_id} stopped at {result.disposition}")
    effect = result.improvements["qualification"]["metrics"]["cost"]
    return {
        "extra": result.active["extra"],
        "mean_saving": effect["mean"],
        "verification": result.verification["verification"],
        "native_root": result.native_root,
    }


def run(directory: Path) -> dict[str, Any]:
    """Run once per profile so each monitoring tick consumes fresh evidence."""
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("Use a fresh directory for this simulation.")
    client = RSI.open(directory)
    north = Target(
        "north",
        initial={"extra": 0},
        space={"extra": Integer(0, 6)},
        implementation=pack,
        family="catering",
        version="packing-v1",
    )
    south = replace(north, name="south")
    goal = Objective(minimize="cost", constraints=["surplus <= 2"], minimum_effect=0.5)

    # Include a bounded search over search strategies in the first kitchen.
    initial = client.improve(
        run_id="north-start",
        target=north,
        objective=goal,
        evaluator=score,
        development_cases=days(62, 90, 73, staff=4),
        qualification_cases=days(82, 76, staff=4),
        verification_cases=days(68, 83, staff=4),
        budget=Budget(evaluations=80, model_calls=0),
        search="adaptive",
        recursive=True,
        adoption="automatic_if_qualified",
        seed=7,
    )
    report = {"north": summary(initial)}

    # North's discovery is a proposal. South supplies its own independent days.
    transfer = client.improve(
        run_id="south-start",
        target=south,
        objective=goal,
        evaluator=score,
        development_cases=days(43, 59, staff=4),
        qualification_cases=days(49, 55, staff=4),
        verification_cases=days(50, 46, staff=4),
        budget=Budget(evaluations=24, model_calls=0),
        search="adaptive",
        transfer=True,
        adoption="automatic_if_qualified",
    )
    report["south"] = summary(transfer)
    report["south"]["transferred_from_north"] = initial.discoveries[0] in transfer.discoveries

    healthy = client.maintain(
        target=south,
        objective=goal,
        evaluator=score,
        policy=MaintenancePolicy(
            now=1,
            authorized=True,
            qualification_cases=days(51, 44, staff=4),
            budget=Budget(evaluations=2, model_calls=0),
        ),
    )

    # South switches to one staff meal. Monitoring can withdraw the old rule.
    # Replacing it requires three more cohorts for search and both gates.
    drift = client.maintain(
        target=south,
        objective=goal,
        evaluator=score,
        policy=MaintenancePolicy(
            now=2,
            authorized=True,
            replace_on_drift=True,
            qualification_cases=days(42, 58, staff=1),
            development_cases=days(48, 41, staff=1),
            replacement_cases=days(57, 45, staff=1),
            verification_cases=days(52, 47, staff=1),
            budget=Budget(evaluations=24, model_calls=0),
        ),
    )
    report["monitoring"] = {
        "before": healthy["decision"]["action"],
        "after": drift["decision"]["action"],
        "reason": drift["decision"]["reason"],
        "violations": drift["comparison"]["violations"],
    }
    report["replacement"] = summary(Result.from_dict(drift["replacement"]))

    # Reopen the profile and serve a new order without the demand label.
    reopened = RSI.open(directory)
    today = {"orders": 60}
    report["packed_after_restart"] = {
        kitchen.name: reopened.execute(kitchen, today) for kitchen in (north, south)
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    print(json.dumps(run(parser.parse_args().data_dir), indent=2))
