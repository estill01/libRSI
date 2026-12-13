"""Controlled contrasts of composable interventions on the same observations.

The host operates the experimental system. This module plans enabled sets,
pairs outcomes, and describes effects. It grants no application authority.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations
from statistics import fmean
from typing import Literal

from .identity import FrozenMap, digest

__all__ = ["ComponentObservation", "analyze_components", "component_plan"]

Configuration = tuple[str, ...]
Direction = Literal["increase", "decrease"]


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("identifiers must be nonempty strings")
    return value


def _names(values: Iterable[str]) -> Configuration:
    if isinstance(values, str):
        raise ValueError("provide a collection of identifiers")
    items = tuple(_name(v) for v in values)
    if len(set(items)) != len(items):
        raise ValueError("component identifiers must be distinct")
    return tuple(sorted(items))


def _finite(value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected a finite, non-boolean measurement")
    return float(value)


def _design(
    components: Iterable[str], focal: Iterable[str] | None
) -> tuple[Configuration, Configuration]:
    all_ids = _names(components)
    focus = all_ids if focal is None else _names(focal)
    if not focus or not set(focus) <= set(all_ids):
        raise ValueError("choose one or more focal components from the design")
    return all_ids, focus


def _pairs(all_ids: Configuration, focus: Configuration) -> Iterable[tuple[str, str]]:
    selected = set(focus)
    return ((a, b) for a, b in combinations(all_ids, 2) if a in selected or b in selected)


def component_plan(
    components: Iterable[str], *, focal: Iterable[str] | None = None, exhaustive: bool = False
) -> tuple[Configuration, ...]:
    """Return enabled sets, full first, for single and paired removals.

    With a focal subset, only pairs touching that subset are required. Request
    an exhaustive design for exact minimal sets. Its size is exponential.
    """
    all_ids, focus = _design(components, focal)
    if type(exhaustive) is not bool:
        raise ValueError("exhaustive must be a boolean")
    if exhaustive:
        if len(all_ids) > 12:
            raise ValueError("an exhaustive plan exceeds 4096 configurations")
        return tuple(
            combo for k in range(len(all_ids), -1, -1) for combo in combinations(all_ids, k)
        )
    return (
        all_ids,
        *(tuple(c for c in all_ids if c != i) for i in all_ids),
        *(tuple(c for c in all_ids if c != i and c != j) for i, j in _pairs(all_ids, focus)),
    )


@dataclass(frozen=True, slots=True)
class ComponentObservation:
    """One measured configuration. Use a distinct sample_id for each matched repeat."""

    sample_id: str
    enabled: Configuration
    value: float
    admissible: bool = True
    conditions: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _name(self.sample_id)
        object.__setattr__(self, "enabled", _names(self.enabled))
        object.__setattr__(self, "value", _finite(self.value))
        if type(self.admissible) is not bool:
            raise ValueError("supply a boolean admissibility decision")
        conditions = {_name(k): _name(v) for k, v in self.conditions.items()}
        object.__setattr__(self, "conditions", FrozenMap(conditions))


def _minimal(
    passing: set[Configuration], tested: set[Configuration], complete: bool
) -> tuple[list[Configuration], list[Configuration]]:
    # With interactions, failure of every single deletion need not imply
    # minimality. A pair of deletions may restore the objective.
    verified, unverified = [], []
    smallest: list[frozenset[str]] = []
    for config in sorted(passing, key=lambda x: (len(x), x)):
        keep = frozenset(config)
        if any(other < keep for other in smallest):
            continue
        smallest.append(keep)
        if complete or (
            2 ** len(config) <= len(tested)
            and all(sub in tested for k in range(len(config)) for sub in combinations(config, k))
        ):
            verified.append(config)
        else:
            unverified.append(config)
    return verified, unverified


def _analyze(
    rows: list[dict[Configuration, ComponentObservation]],
    full: Configuration,
    focus: Configuration,
    sign: int,
    tolerance: float,
    threshold: float | None,
) -> dict:
    tested = set(rows[0])
    complete = len(tested) == 2 ** len(full)
    means = {c: fmean(row[c].value for row in rows) for c in tested}
    safe = {c for c in tested if all(row[c].admissible for row in rows)}
    minimum = means[full] if threshold is None else threshold
    sufficient = {c for c in safe if sign * (means[c] - minimum) >= -tolerance}
    minimal, unverified = _minimal(sufficient, tested, complete)
    without = {name: tuple(c for c in full if c != name) for name in full}
    effects = {}
    for name in focus:
        removed = without[name]
        delta = [sign * (row[full].value - row[removed].value) for row in rows]
        effects[name] = {
            "effect": fmean(delta),
            "benefited": sum(v > tolerance for v in delta),
            "harmed": sum(v < -tolerance for v in delta),
            "without": means[removed],
            "without_admissible": removed in safe,
            "redundant": full in safe
            and removed in safe
            and all(abs(v) <= tolerance for v in delta),
        }

    interactions = []
    for a, b in _pairs(full, focus):
        neither = tuple(c for c in without[a] if c != b)
        # Replacing a by b compares only-b to only-a in the same background.
        substitutes = []
        for original, replacement in ((a, b), (b, a)):
            source, target = without[replacement], without[original]
            if (
                source in safe
                and target in safe
                and sign * (means[source] - means[neither]) > tolerance
                and all(sign * (r[target].value - r[source].value) >= -tolerance for r in rows)
            ):
                substitutes.append({"replace": original, "with": replacement})
        interactions.append(
            {
                "components": [a, b],
                "effect": sign
                * fmean(
                    (r[full].value - r[without[a]].value) - (r[without[b]].value - r[neither].value)
                    for r in rows
                ),
                "all_admissible": {full, without[a], without[b], neither} <= safe,
                "substitutions": substitutes,
            }
        )
    return {
        "samples": len(rows),
        "full": means[full],
        "full_admissible": full in safe,
        "effects": effects,
        "interactions": interactions,
        "threshold": minimum,
        "minimal_sufficient": minimal,
        "unverified_minima": unverified,
    }


def analyze_components(
    observations: Iterable[ComponentObservation],
    *,
    components: Iterable[str],
    focal: Iterable[str] | None = None,
    direction: Direction = "increase",
    tolerance: float = 0.0,
    threshold: float | None = None,
) -> FrozenMap:
    """Analyze a paired design, overall and separately within each condition.

    Positive effects favor inclusion in either direction. Sufficiency requires
    every sample admissible and a mean at least as favorable as the threshold
    (default: the full configuration's mean) within the specified tolerance.
    This is a descriptive contrast, not a statistical significance test.
    """
    full, focus = _design(components, focal)
    tolerance = _finite(tolerance)
    if threshold is not None:
        threshold = _finite(threshold)
    if tolerance < 0 or direction not in ("increase", "decrease"):
        raise ValueError("choose a metric direction and a nonnegative tolerance")
    design = set(component_plan(full, focal=focus))
    matrix: dict[str, dict[Configuration, ComponentObservation]] = {}
    conditions: dict[str, Mapping[str, str]] = {}
    universe = set(full)
    for cell in observations:
        if not set(cell.enabled) <= universe:
            raise ValueError("measurement contains an unknown component")
        row = matrix.setdefault(cell.sample_id, {})
        if cell.enabled in row:
            raise ValueError("duplicate observation for one sample and configuration")
        if conditions.setdefault(cell.sample_id, cell.conditions) != cell.conditions:
            raise ValueError("conditions changed within an observation pair")
        row[cell.enabled] = cell
    if not matrix:
        raise ValueError("at least one matched sample is required")
    ids = sorted(matrix)
    tested = set(matrix[ids[0]])
    if not design <= tested or any(row.keys() != tested for row in matrix.values()):
        raise ValueError("incomplete paired intervention design")
    axes = set(conditions[ids[0]])
    if any(c.keys() != axes for c in conditions.values()):
        raise ValueError("label every sample on the same condition axes")
    groups: dict[str, dict[str, list[str]]] = {axis: {} for axis in sorted(axes)}
    for sample in ids:
        for axis, label in conditions[sample].items():
            groups[axis].setdefault(label, []).append(sample)

    def summary(keys: list[str]) -> dict:
        return _analyze(
            [matrix[k] for k in keys],
            full,
            focus,
            1 if direction == "increase" else -1,
            tolerance,
            threshold,
        )

    fingerprint = digest(
        [
            [
                k,
                conditions[k],
                [[s, matrix[k][s].value, matrix[k][s].admissible] for s in sorted(tested)],
            ]
            for k in ids
        ]
    )
    return FrozenMap(
        {
            "measurements_digest": fingerprint,
            "components": full,
            "focal": focus,
            "direction": direction,
            "tolerance": tolerance,
            "configurations": len(tested),
            "exhaustive": len(tested) == 2 ** len(full),
            "overall": summary(ids),
            "by_condition": {
                axis: {label: summary(keys) for label, keys in labels.items()}
                for axis, labels in groups.items()
            },
        }
    )
