"""Compare two stopping rules for a finite, offline message buffer simulator."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Exploration,
    Goal,
    Host,
    Metric,
    Policy,
    Request,
    Scope,
    Sessions,
)


def registration(*, protect: bool, large_batch: bool = True) -> Host:
    """Each stage receives a full, independent finite population of messages."""
    lengths = [1] * 10 + [2, 3] + [14 if large_batch else 30] * 5 + [32] * 3

    def messages(panel: str) -> Cohort:
        return Cohort(
            panel,
            [
                Case(f"{panel}-{i}", {"bytes": length, "message": f"{panel}-{i}"})
                for i, length in enumerate(lengths)
            ],
        )

    def measure(config: Mapping[str, Any], cohort: Cohort) -> list[dict[str, int]]:
        return [
            {"complete": int(case.payload["bytes"] <= config["capacity"])} for case in cohort.cases
        ]

    metric = Metric(
        "complete",
        "fraction",
        "maximize",
        "messages delivered in full / all messages",
        "all simulated messages in this panel",
        "buffer-v1",
        "message lengths v1",
        aggregation="rate",
    )
    sizes = range(2, 17)
    return Host(
        "message-buffer",
        {"capacity": 1},
        Scope({"capacity": list(range(1, 17))}),
        Cohorts(
            messages("development"),
            [messages(f"confirmation-{size}") for size in sizes],
            [messages(f"verification-{size}") for size in sizes],
            [messages("audit-1"), messages("audit-2")],
        ),
        measure,
        {"complete": metric},
        {"dollars": 100},
        {
            name: {"dollars": cost}
            for name, cost in (
                ("search", 4),
                ("confirmation", 2),
                ("verification", 2),
                ("audit", 10),
            )
        },
        goal=Goal((Criterion(metric, kind="relative", target=0.25),)),
        candidates=[{"capacity": n} for n in sizes],
        policy=Policy(
            increment=8,
            min_gain=0.01,
            bound=0.5,
            exploration=Exploration(reserve=16, max_probes=2) if protect else None,
        ),
        version="late-batch" if large_batch else "exhausted",
        census=True,
    )


def compare(directory: Path) -> list[dict[str, Any]]:
    """Independent profiles allow a matched comparison. Reopening is idempotent."""
    results = []
    for late in (True, False):
        for protect in (False, True):
            label = "delayed" if late else "exhausted"
            rule = "reserve" if protect else "original"
            host = registration(protect=protect, large_batch=late)
            with Sessions(directory / label / rule, host) as sessions:
                run = sessions.start("buffer", Request())
            results.append(
                {
                    "workload": label,
                    "rule": rule,
                    "attempts": [row["config"]["capacity"] for row in run["rounds"]],
                    "probes": [
                        row["config"]["capacity"]
                        for row in run["rounds"]
                        if row.get("strategy") == "probe"
                    ],
                    "spent": run["spent"],
                    "status": run["status"],
                    "reason": run["reason"],
                    "recommended": run["recommended"],
                    "active": run["active"],
                    "audit_supported": run["audit_supported"],
                }
            )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    print(json.dumps(compare(parser.parse_args().directory), indent=2))
