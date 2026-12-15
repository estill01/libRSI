"""Change two native component policies and revisit one after a demand shift.

All orders and equipment readings are synthetic. Each independent panel has
three tasks. The example exercises the publication rules on a small workload.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from librsi.autonomous import RSI, Budget, Objective
from librsi.component_tuning import ComponentBinding, Task, experiment_policy, search_policy
from librsi.experimental import Probe
from librsi.identity import FrozenMap
from librsi.resources import Ledger
from librsi.search import Integer, Space


def offline(units: int, *, evaluations: int = 0) -> Budget:
    return Budget(
        evaluations=evaluations, compute_units=units, model_calls=0, tokens=0, max_cost_usd=0
    )


def planning() -> ComponentBinding:
    """Select a two-probe optimizer for scheduling a fleet of delivery vans."""
    fleet = Space({"vans": Integer(0, 8)})

    def estimate(point: FrozenMap, request: FrozenMap) -> float:
        return -abs(point["vans"] * request["capacity"] - request["forecast"])

    def score(point: FrozenMap, required: int) -> dict[str, int]:
        error = point["vans"] - required
        return {"mismatch": abs(error), "idle": max(0, error)}

    return ComponentBinding(
        role="search-strategy",
        version="fleet-v1",
        initial="grid-v1",
        revisions={
            name + "-v1": search_policy(name, fleet, estimate, trials=2)
            for name in ("grid", "local", "scipy")
        },
        allowance=offline(2),
        objective=Objective(minimize="mismatch", constraints=("idle <= 2",)),
        measure=score,
        scorer_id="observed-demand-v1",
        allow_adoption=True,
    )


def orders(start: int, *, quiet: bool = False) -> list[Task]:
    tasks = []
    for i, capacity in enumerate(range(start, start + 3)):
        forecast = (1 if quiet else 4) * capacity + (3, -2, 4)[i]
        required = 1 if quiet else (4, 5, 4)[(start + i) % 3]
        request = {"capacity": capacity, "forecast": forecast}
        tasks.append(Task(request, required))
    return tasks


def diagnostics() -> ComponentBinding:
    """Choose a sensor test using different fault priors under one probe per machine."""
    faults = ("motor", "cooling", "filter")
    probes = tuple(
        Probe(
            fault,
            fault,
            "screen",
            1,
            {other: 0.9 if fault == other else 0.1 for other in faults},
        )
        for fault in faults
    )
    priors = {
        "motor-v1": (0.5, 0.35, 0.15),
        "cooling-v1": (0.2, 0.5, 0.3),
        "filter-v1": (0.25, 0.25, 0.5),
    }

    def observe(probe: Probe, measurements: FrozenMap) -> bool:
        return measurements[probe.name] >= 50

    def brier(prediction: FrozenMap, diagnosis: str) -> float:
        return sum(
            (probability - int(fault == diagnosis)) ** 2
            for fault, probability in prediction["posterior"].items()
        )

    return ComponentBinding(
        role="experiment-design",
        version="diagnostics-v1",
        initial="motor-v1",
        revisions={
            name: experiment_policy(dict(zip(faults, values, strict=True)), probes, observe)
            for name, values in priors.items()
        },
        allowance=offline(1),
        objective=Objective(minimize="brier"),
        measure=brier,
        scorer_id="technician-diagnosis-v1",
        allow_adoption=True,
    )


def inspections(start: int) -> list[Task]:
    return [
        Task({"motor": i, "cooling": 45 - i, "filter": 60 + i}, "filter")
        for i in range(start, start + 3)
    ]


def run(directory: Path) -> dict[str, Any]:
    profile = RSI.open(directory)
    report = {}
    for binding, panel, units in ((planning(), orders, 108), (diagnostics(), inspections, 72)):
        study = binding.compete(
            profile,
            run_id=binding.version,
            development=panel(10),
            qualification=panel(20),
            verification=panel(30),
            budget=offline(units, evaluations=12),
            authorized=True,
        )
        live = RSI.open(directory)
        output = binding.execute(live, panel(40)[0].payload, ledger=Ledger(binding.allowance))
        report[binding.role] = {
            "decision": study.disposition,
            "initial": binding.initial,
            "after_review": study.active["revision"],
            "on_reopen": live.active(binding.target(live))["revision"],
            "fresh_output": output.to_dict(),
            "native_receipt": study.native_root,
            "compute_units": study.resource_usage["compute_units"],
        }
    fleet = planning()
    tick = fleet.monitor(
        profile,
        tasks=orders(50, quiet=True),
        now=1,
        budget=offline(18, evaluations=2),
        authorized=True,
    )
    report["demand_shift"] = {
        "decision": tick["decision"]["action"],
        "serving": tick["active"]["revision"],
        "fresh_output": fleet.execute(
            RSI.open(directory), orders(60, quiet=True)[0].payload, ledger=Ledger(offline(2))
        ).to_dict(),
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    print(json.dumps(run(parser.parse_args().data_dir), indent=2))
