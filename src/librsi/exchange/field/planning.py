"""Check a proposed or frozen field design without authorizing access to outcomes."""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd
from typing import Any

from ...identity import digest
from ..conditions import Plan
from ..contracts import Record, integer
from ._analysis import project
from ._records import Design, Registration

__all__ = ["Limits", "assess", "check_registration", "first_size", "scenario"]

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
    if not isinstance(limits, Limits):
        raise TypeError("supply measured or proposed economic Limits")
    cells = dict(cells)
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
    cells = dict(cells)
    assess(plan, design, limits, cells)
    common = gcd(*(v for pair in cells.values() for v in pair))
    if not common:
        return None
    base = {key: (n // common, k // common) for key, (n, k) in cells.items()}
    size = sum(n for n, _ in base.values())
    # With the mix fixed, the attainable effect and assignment costs are
    # constant. Support only grows and the uncertainty/censoring penalties
    # cannot grow. Restrict the search to affordable multiples before using
    # that monotonicity. A larger unaffordable allocation must not hide an
    # earlier feasible one.
    low = 1
    high = LIMIT // size
    if design.per_family:
        high = min(high, design.budget // (size * design.per_family))
    best = None
    while low <= high:
        factor = (low + high) // 2
        scaled = {key: (n * factor, k * factor) for key, (n, k) in base.items()}
        result = assess(plan, design, limits, scaled)
        if result["possible"]:
            best = dict(
                families=size * factor,
                cells=rows(scaled),
                reservation=result["reservation"],
                projection=result["projection"],
            )
            high = factor - 1
        else:
            if any(set(group["blockers"]) - {"power", "support"} for group in result["groups"]):
                return None
            low = factor + 1
    return best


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
    """Assess a decoded design and search its affordable mix without enrollment."""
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
