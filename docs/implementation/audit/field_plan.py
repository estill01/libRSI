"""Check a frozen field design against asymmetric limits without enrolling a site."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, replace
from math import gcd
from pathlib import Path
from typing import Any

from librsi.exchange.conditions import Feature, Plan
from librsi.exchange.contracts import Record, integer
from librsi.exchange.field import Design, Registration, project
from librsi.exchange.portable import Input
from librsi.identity import digest

type Cells = dict[tuple[str, str], tuple[int, int]]
type Row = dict[str, Any]
LIMIT = 4096


@dataclass(frozen=True, slots=True, kw_only=True)
class Limits(Record):
    """Favorable net increments and unavoidable charges in the original units."""

    gain: int
    loss: int
    study_floor: int = 0
    transfer_floor: int = 0

    def __post_init__(self) -> None:
        for value in (self.gain, self.loss, self.study_floor, self.transfer_floor):
            integer(value, 0, 10**12)


def rows(cells: Cells) -> list[Row]:
    return [
        dict(population=p, stratum=s, families=n, selected=k)
        for (p, s), (n, k) in sorted(cells.items())
    ]


def assess(plan: Plan, design: Design, limits: Limits, cells: Cells) -> Row:
    """An optimistic bound. The selected and held arms help different contrasts."""
    caps = project(plan, design, cells)
    if max(limits.gain, limits.loss) > plan.bound:
        raise ValueError("Scenario exceeds the existing increment bound")
    overhead = plan.screen_cost + limits.study_floor
    charge = overhead + limits.transfer_floor
    groups = []
    feasible = True
    gain, loss = limits.gain, limits.loss
    for item in caps:
        n, k = item.families, item.selected
        local = gain * k // max(n, 1) - overhead
        blanket = loss * (n - k) // max(n, 1) - overhead
        reasons = list(item.reasons)
        if charge > design.per_family:
            reasons.append("minimum_charge")
        if local < design.effect:
            reasons.append("selected_gain")
        if blanket < design.effect:
            reasons.append("held_loss")
        feasible &= not reasons
        groups.append(
            dict(
                projection=item.to_dict(),
                vs_local_ceiling=local,
                vs_blanket_ceiling=blanket,
                blockers=reasons,
            )
        )
    allocation = rows(cells)
    return dict(
        plan=plan.root,
        projection=digest(
            [
                "field.design.sensitivity.v1",
                plan.root,
                design.to_dict(),
                limits.to_dict(),
                allocation,
            ]
        ),
        any_mix_ceiling=gain * loss // max(1, gain + loss) - overhead,
        assignment_cost_floor=charge,
        reservation=sum(n for n, _ in cells.values()) * design.per_family,
        groups=groups,
        possible=feasible,
        authorized=False,
        scope=[],
    )


def first_size(plan: Plan, design: Design, limits: Limits, cells: Cells) -> Row | None:
    """Preserve the complete population, stratum and screen mix. Keep the budget fixed."""
    assess(plan, design, limits, cells)
    common = gcd(*(v for pair in cells.values() for v in pair))
    if not common:
        return None
    base = {key: (n // common, k // common) for key, (n, k) in cells.items()}
    size = sum(n for n, _ in base.values())
    for factor in range(1, LIMIT // size + 1):
        if size * factor * design.per_family > design.budget:
            break
        scaled = {key: (n * factor, k * factor) for key, (n, k) in base.items()}
        # The mix is fixed. Only support and statistical margins can improve with n.
        result = assess(plan, design, limits, scaled)
        if result["possible"]:
            return dict(
                families=size * factor,
                cells=rows(scaled),
                reservation=result["reservation"],
                projection=result["projection"],
            )
        if any(set(group["blockers"]) - {"power", "support"} for group in result["groups"]):
            break
    return None


def check_registration(study: Registration, limits: Limits, expected_projection: str) -> None:
    """Additional precondition in both host checks. Never grants access."""
    cells: Cells = {}
    for screen in study.screens:
        key = screen.family.population, screen.family.stratum
        n, k = cells.get(key, (0, 0))
        cells[key] = n + 1, k + screen.selected
    result = assess(study.plan, study.design, limits, cells)
    if result["projection"] != expected_projection or not result["possible"]:
        raise PermissionError("Field design changed or the recorded limits rule it out")


def scenario(raw: Row) -> Row:
    if not isinstance(raw, dict) or set(raw) != {"plan", "design", "limits", "cells"}:
        raise ValueError("Supply plan, design, limits and cells")
    plan = Plan.from_dict(raw["plan"])
    design = Design.from_dict(raw["design"])
    limits = Limits.from_dict(raw["limits"])
    cells: Cells = {}
    if not isinstance(raw["cells"], list):
        raise ValueError("Supply a list of population and stratum allocations")
    for item in raw["cells"]:
        if not isinstance(item, dict) or set(item) != {
            "population",
            "stratum",
            "families",
            "selected",
        }:
            raise ValueError("Invalid cell")
        key = item["population"], item["stratum"]
        if key in cells:
            raise ValueError("Duplicate cell")
        cells[key] = item["families"], item["selected"]
    result = assess(plan, design, limits, cells)
    result["first_size"] = first_size(plan, design, limits, cells)
    return result


def demo(*, sensitivity: bool = False) -> Row:
    """Reconstruct the public lookup plan without measuring or opening a panel."""
    plan = Plan(
        package="fc636e987efee3001be37d3474f5e1a4f2403c8c4bd62c2e1675a1ab29143f88",
        valuation=Input(type="int", unit="probe", definition="Net probes avoided per batch"),
        features=(
            Feature(
                name="queries",
                contract=Input(
                    type="int",
                    unit="query",
                    definition="Lookups against one sorted list of 64 distinct IDs",
                ),
                values=(1, 32),
                cut=32,
            ),
        ),
        training=tuple(digest(["generated-family", i]) for i in range(1000, 1128)),
        validation=tuple(digest(["generated-family", i]) for i in range(2000, 2128)),
        bound=128,
        min_families=32,
    )
    design = Design(
        populations=("pilot",),
        strata=("small",),
        alternatives=("binary",),
        horizon="One batch including setup, measurement and fallback",
        cutoff=1_700_000_100,
        per_family=66,
        budget=320 * 66,
        effect=55,
    )
    if sensitivity:
        design = replace(design, budget=LIMIT * 66, effect=30)
    return dict(
        plan=plan.to_dict(),
        design=design.to_dict(),
        limits=Limits(gain=126, loss=66, transfer_floor=66).to_dict(),
        cells=rows({("pilot", "small"): (320, 160)}),
    )


def unique(items: list[tuple[str, Any]]) -> Row:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Repeated field")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--demo", choices=["original", "sensitivity"], help="Write input JSON")
    action.add_argument("--check", type=Path, help="Check private design JSON without enrollment")
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(demo(sensitivity=args.demo == "sensitivity"), indent=2))
        return
    try:
        with args.check.open("rb") as stream:
            data = stream.read((2 << 20) + 1)
        if len(data) > 2 << 20:
            raise ValueError("Input exceeds 2 MiB")
        analysis = scenario(json.loads(data.decode("utf-8"), object_pairs_hook=unique))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(analysis, sort_keys=True, indent=2, allow_nan=False))
    if not analysis["possible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
