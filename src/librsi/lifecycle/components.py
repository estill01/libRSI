"""Develop lower-cost substitutions by measuring controlled component deletions."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Any

from ..components import ComponentObservation, Direction, analyze_components, component_plan
from ..identity import FrozenMap, digest
from ..resources import BudgetExceeded, Ledger


@dataclass(frozen=True)
class Simplification:
    """Descriptive ablation evidence for proposals awaiting separate qualification."""

    analysis: FrozenMap
    candidates: tuple[FrozenMap, ...]
    trials: tuple[FrozenMap, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "analysis": self.analysis.to_dict(),
            "candidates": [row.to_dict() for row in self.candidates],
            "trials": [row.to_dict() for row in self.trials],
        }


def investigate_components(
    configuration: Mapping[str, Any],
    *,
    components: Sequence[str],
    cases: Sequence[Mapping[str, Any]],
    evaluate: Callable[[FrozenMap, FrozenMap], tuple[float, bool]],
    ledger: Ledger,
    direction: Direction = "increase",
    costs: Mapping[str, float] | None = None,
    tolerance: float = 0.0,
    exhaustive: bool = False,
) -> Simplification:
    """Measure all single and paired deletions or all bounded subsets.

    The host specifies which keys can be removed. Other keys stay fixed.
    Quality and cost remain separate so cheaper alternatives with a loss
    outside the declared tolerance cannot advance on cost alone.
    """
    config = FrozenMap(configuration)
    design = component_plan(components, exhaustive=exhaustive)
    if not set(components) <= config.keys():
        raise ValueError("component missing from configuration")
    samples = tuple(FrozenMap(case) for case in cases)
    if not samples or len({digest(case) for case in samples}) != len(samples):
        raise ValueError("distinct cases required")
    prices = {key: 1.0 for key in components} if costs is None else dict(costs)
    if set(prices) != set(components) or any(
        type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in prices.values()
    ):
        raise ValueError("provide a nonnegative cost per component")
    if (
        type(tolerance) not in (float, int)
        or not math.isfinite(tolerance)
        or tolerance < 0
        or direction not in ("increase", "decrease")
    ):
        raise ValueError("invalid comparison policy")
    account = ledger.child("ablation")
    rows = []
    trials = []
    candidates = []
    sign = 1 if direction == "increase" else -1
    reference = None
    for enabled in design:
        removed = set(components).difference(enabled)
        alternative = FrozenMap({k: v for k, v in config.items() if k not in removed})
        outcomes = []
        for case in samples:
            account.charge(evaluations=1)
            value, admissible = evaluate(alternative, case)
            account.check()
            row = ComponentObservation(digest(case), enabled, value, admissible)
            outcomes.append(row)
            trials.append(
                FrozenMap(
                    {
                        "case": row.sample_id,
                        "enabled": row.enabled,
                        "value": row.value,
                        "admissible": row.admissible,
                    }
                )
            )
        rows.extend(outcomes)
        score = fmean(row.value for row in outcomes)
        if not removed:
            reference = score
            continue
        assert reference is not None
        gain = sign * (score - reference)
        saving = math.fsum(prices[key] for key in removed)
        if (
            alternative
            and all(row.admissible for row in outcomes)
            and gain >= -tolerance
            and (gain > 0 or saving > 0)
        ):
            candidates.append(
                FrozenMap(
                    {
                        "configuration": alternative,
                        "removed": sorted(removed),
                        "quality_gain": gain,
                        "cost_saving": saving,
                    }
                )
            )
    analysis = analyze_components(
        rows, components=components, direction=direction, tolerance=tolerance
    )
    candidates.sort(key=lambda item: (-item["cost_saving"], -item["quality_gain"], item["removed"]))
    return Simplification(analysis, tuple(candidates), tuple(trials))


def _interaction_report(
    request: FrozenMap, bindings: FrozenMap, trials: Sequence[ComponentObservation]
) -> FrozenMap:
    """Derive the same complete paired comparison on first write and recovery."""
    names = tuple(bindings)
    cases = request["cases"]
    if (
        len(names) != 2
        or names != tuple(request["adoptions"])
        or len(cases) != len(set(cases))
        or {row.sample_id for row in trials} != set(cases)
    ):
        raise ValueError("invalid adoption interaction design")
    analysis = analyze_components(trials, components=names, direction=request["direction"])
    # Rollback evidence is narrower than a negative interaction. Both originals
    # and each independent change must be admissible on the entire matched panel.
    failures = (
        tuple(row.sample_id for row in trials if row.enabled == names and not row.admissible)
        if all(row.admissible for row in trials if row.enabled != names)
        else ()
    )
    body = {
        "request": request,
        "bindings": bindings,
        "analysis": analysis,
        "protected_failures": failures,
        "trials": tuple(
            dict(sample_id=r.sample_id, enabled=r.enabled, value=r.value, admissible=r.admissible)
            for r in trials
        ),
    }
    return FrozenMap({**body, "root": digest(["librsi.lifecycle.interaction.v1", body])})


def _measure_interaction(
    request: FrozenMap,
    bindings: FrozenMap,
    *,
    samples: tuple[FrozenMap, ...],
    evaluate: Callable[[FrozenMap, FrozenMap], tuple[float, bool]],
    guard: Callable[[], None],
    ledger: Ledger,
) -> FrozenMap:
    """Substitute the actual pre-adoption configurations in both control arms."""
    design = component_plan(bindings, exhaustive=True)
    account = ledger.child("adoption-interaction")
    if account.remaining_evaluations < len(design) * len(samples):
        raise BudgetExceeded("insufficient evaluations for a complete paired interaction")
    trials = []
    for enabled in design:
        pair = FrozenMap(
            {
                name: pin["configuration" if name in enabled else "baseline"]
                for name, pin in bindings.items()
            }
        )
        for key, case in zip(request["cases"], samples, strict=True):
            guard()
            account.charge(evaluations=1)
            value, admissible = evaluate(pair, case)
            account.check()
            trials.append(ComponentObservation(key, enabled, value, admissible))
    return _interaction_report(request, bindings, trials)
