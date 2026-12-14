"""Independent check of the installed packing demonstration.

Uses only Python's standard library. Reconstructs the deterministic problems
from their labels. Uses a sparse map of reachable weights and exact rational
ordering, independent of the demonstration's solver and floating point ratios.
No calls to the registry, host, benchmark scorer or optimization library.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

COUNT = 512
PRICE = 0.005


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def score(seed: str, shifted: bool) -> float:
    rng = random.Random(seed)
    if shifted:
        items = [(24, rng.randrange(80, 101)), (1, rng.randrange(5, 11))]
        items += [(24, rng.randrange(1, 31)) for _ in range(22)]
    else:
        items = [(rng.randrange(1, 25), rng.randrange(1, 101)) for _ in range(24)]
    opt = {0: 0}
    for weight, value in items:
        before = opt.copy()
        for used, payoff in before.items():
            new = used + weight
            if new <= 24:
                opt[new] = max(opt.get(new, 0), payoff + value)
    optimum = max(opt.values())

    def play(density: bool) -> int:
        weight = value = 0
        for w, v in sorted(
            items, key=lambda p: Fraction(p[1], p[0] if density else 1), reverse=True
        ):
            if weight + w <= 24:
                weight += w
                value += v
        require(0 < value <= optimum, "Infeasible packing")
        return value

    return (play(True) - play(False)) / optimum


def check(data: dict[str, Any]) -> dict[str, Any]:
    require(data["groups_per_study"] == COUNT, "Changed panel size")
    require(
        data["internal_reports"] == 2 and data["external_reports"] == 0, "Wrong replication count"
    )
    require(
        data["after_disagreement"] == "hold" and "nonpositive_gain" in data["reasons"],
        "Missing hold",
    )
    require(
        data["publisher_revoked"] == "withdrawn" and data["remaining"] == 0, "Missing withdrawal"
    )
    for label, method in (("ordinary", "value"), ("approved", "density")):
        run = data[label + "_run"]
        require(
            run["first"] == method and run["recommendation"] == {"rule": method},
            "Wrong recommendation",
        )
        require(run["exchange_attribution"] == (label == "approved"), "Wrong attribution")
        require(run["spent"] == {"dollars": 4}, "Discovery price mismatch")
    cost = 2 * COUNT * PRICE
    require(
        data["study_costs_usd"]
        == dict(publisher=cost, north=cost, east=cost, paired_final=2 * cost),
        "Study price mismatch",
    )
    results = {}
    for key, label, shifted in (
        ("publisher", "origin", False),
        ("north", "north-trial", False),
        ("east", "east-trial", True),
        ("uniform", "paired-final-uniform", False),
        ("one_large_item", "paired-final-one_large_item", True),
    ):
        groups = [f"{label}-{i}" for i in range(COUNT)]
        sample = [score(g, shifted) for g in groups]
        value = math.fsum(sample) / COUNT
        results[key] = value
        if key in ("publisher", "north", "east"):
            require(
                math.isclose(value, data[key + "_gain"], abs_tol=1e-12, rel_tol=0),
                "Study gain mismatch",
            )
            continue
        row = data["paired_final"][key]
        radius = math.sqrt(2 * math.log(80) / COUNT)
        for name, number in (
            ("gain", value),
            ("lower", max(-1, value - radius)),
            ("upper", min(1, value + radius)),
        ):
            require(
                math.isclose(number, row[name], abs_tol=1e-12, rel_tol=0), f"Final {name} mismatch"
            )
        cohort = json.dumps(["librsi.exchange.groups.v1", sorted(groups)], separators=(",", ":"))
        require(row["cohort"] == hashlib.sha256(cohort.encode()).hexdigest(), "Wrong panel")
        require(
            row["breaches"] == 0 and row["comparison_cost_usd"] == cost, "Wrong comparison data"
        )
        require(
            row["groups"] == COUNT
            and row["wins"] == sum(x > 0 for x in sample)
            and row["ties"] == sample.count(0)
            and row["losses"] == sum(x < 0 for x in sample),
            "Wrong win/loss data",
        )
    net = (
        min(results["north"], results["publisher"]) - math.sqrt(2 * math.log(80) / COUNT)
    ) * 2000 * 0.2 - cost
    require(
        math.isclose(net, data["net_scenario_usd"], rel_tol=0, abs_tol=1e-10),
        "Net scenario mismatch",
    )
    return results


if __name__ == "__main__":
    print(check(json.loads(Path(sys.argv[1]).read_bytes())))
