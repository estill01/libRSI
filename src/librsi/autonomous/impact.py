"""Precommitted local checks against a baseline and strong fixed alternatives."""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from ..experimental.evidence import _name
from ..identity import FrozenMap, digest
from ..objectives import Objective, _bound, _reported, _units
from ..search import Space

if TYPE_CHECKING:
    from .qualification import Survey

type Row = dict[str, Any]


def _amount(value: int | float) -> Fraction:
    if (
        type(value) not in (int, float)
        or value < 0
        or value > sys.float_info.max
        or not math.isfinite(value)
    ):
        raise ValueError("supply finite nonnegative rates and costs")
    return Fraction(str(value))


@dataclass(frozen=True, slots=True, kw_only=True)
class ImpactPolicy:
    """Require an additional, successful comparison before making a recommendation.

    Prices use the same currency as ledger cost_usd. A use means one independent
    group at its mean workload. Each panel is a separate possible future.
    """

    uses: int
    value_per_unit: float
    compute_unit_cost: float
    controls: Mapping[str, Mapping[str, Any]] = field(default_factory=FrozenMap)
    panels: tuple[tuple[str, int], ...] = ()
    cost_per_second: float = 0.0
    setup_cost: float = 0.0
    per_use_cost: float = 0.0
    minimum_net: float = 0.0
    max_case_loss: float | None = None

    def __post_init__(self) -> None:
        if type(self.uses) is not int or not 0 < self.uses <= (1 << 63) - 1:
            raise ValueError("specify a positive use horizon")
        if not _amount(self.value_per_unit):
            raise ValueError("specify a positive unit value")
        for cost in (
            self.compute_unit_cost,
            self.cost_per_second,
            self.setup_cost,
            self.per_use_cost,
            self.minimum_net,
        ):
            _amount(cost)
        if self.max_case_loss is not None:
            _amount(self.max_case_loss)
        if not isinstance(self.controls, Mapping) or len(self.controls) > 32:
            raise ValueError("supply at most 32 fixed control configurations")
        for label, control in self.controls.items():
            if _name(label) in ("baseline", "candidate") or not isinstance(control, Mapping):
                raise ValueError("provide named configurations other than baseline and candidate")
        object.__setattr__(self, "controls", FrozenMap(self.controls))
        partition = tuple((_name(k), size) for k, size in self.panels)
        if len(dict(partition)) != len(partition) or any(
            type(n) is not int or n < 2 for _, n in partition
        ):
            raise ValueError("provide distinct panels with at least two cases in each")
        object.__setattr__(self, "panels", partition)

    def to_dict(self) -> Row:
        return dict(
            schema="librsi.impact/v1",
            uses=self.uses,
            value_per_unit=self.value_per_unit,
            compute_unit_cost=self.compute_unit_cost,
            panels=[list(pair) for pair in self.panels],
            controls=FrozenMap(self.controls).to_dict(),
            cost_per_second=self.cost_per_second,
            setup_cost=self.setup_cost,
            per_use_cost=self.per_use_cost,
            minimum_net=self.minimum_net,
            max_case_loss=self.max_case_loss,
        )

    @property
    def arms(self) -> int:
        """Upper bound before coalescing a winner identical to a fixed strategy."""
        return 2 + len(self.controls)

    def bind(self, domain: Space, size: int, groups: Sequence[str]) -> ImpactPolicy:
        panels = self.panels or (("all", size),)
        if size < 2 or sum(n for _, n in panels) != size:
            raise ValueError("supply fresh verification cases matching all declared panels")
        if groups:
            first = 0
            seen: set[str] = set()
            for _, n in panels:
                names = set(groups[first : first + n])
                if len(names) < 2 or seen.intersection(names):
                    raise ValueError("each impact panel needs two or more disjoint groups")
                first += n
                seen.update(names)
        controls = {key: domain.validate(v) for key, v in self.controls.items()}
        if len({digest(c) for c in controls.values()}) != len(controls):
            raise ValueError("fixed controls must have distinct settings")
        return replace(self, panels=panels, controls=controls)

    def _invoice(
        self, usage: Mapping[str, float], charges: Mapping[str, Decimal]
    ) -> dict[str, Fraction]:
        return {
            "reported": Fraction(charges["cost_usd"]),
            "compute": _amount(self.compute_unit_cost) * Fraction(charges["compute_units"]),
            "elapsed": _amount(self.cost_per_second) * _amount(usage["seconds"]),
            "other": _amount(self.setup_cost),
        }

    def _project(self, cost: Fraction, effect: Row) -> Row:
        def contribution(bound: str) -> Fraction:
            return _bound(effect, bound) * _amount(self.value_per_unit) - _amount(self.per_use_cost)

        lower = contribution("lower")
        threshold = cost + _amount(self.minimum_net)
        return dict(
            uses=self.uses,
            net=_reported(self.uses * contribution("mean") - cost),
            lower=_reported(self.uses * lower - cost),
            upper=_reported(self.uses * contribution("upper") - cost),
            first_passing_use=threshold // lower + 1 if lower > 0 else None,
            clears_net=self.uses * lower > threshold,
        )


def _pilot_usage(pilot: Mapping[str, Any]) -> Mapping[str, Any]:
    """Only an actual final local ledger can be carried into a later invoice."""
    if not isinstance(pilot, Mapping):
        raise ValueError("missing local pilot usage")
    usage = pilot.get("resource_usage")
    if (
        set(pilot) != {"plan_root", "decision_root", "state", "resource_usage"}
        or pilot["state"] not in ("completed", "aborted")
        or any(
            type(pilot[name]) is not str or not re.fullmatch("[0-9a-f]{64}", pilot[name])
            for name in ("plan_root", "decision_root")
        )
        or not isinstance(usage, Mapping)
        or set(usage)
        != {
            "evaluations",
            "compute_units",
            "cost_usd",
            "seconds",
            "model_calls",
            "tokens",
            "memory_mb",
        }
        or type(usage["evaluations"]) is not int
        or not 0 <= usage["evaluations"] <= 64
        or _amount(usage["compute_units"]).denominator != 1
        or any(_amount(usage[k]) for k in ("cost_usd", "tokens", "model_calls", "memory_mb"))
        or pilot["state"] == "completed"
        and (not usage["compute_units"] or not usage["evaluations"] or usage["evaluations"] % 2)
    ):
        raise ValueError("invalid local pilot usage")
    _amount(usage["seconds"])
    return usage


def _pilot_charge(pilot: Mapping[str, Any] | None, policy: ImpactPolicy) -> Fraction:
    """Price the independent local sampling account once, without a second setup fee."""
    if pilot is None:
        return Fraction()
    usage = _pilot_usage(pilot)
    return _amount(policy.compute_unit_cost) * _amount(usage["compute_units"]) + _amount(
        policy.cost_per_second
    ) * _amount(usage["seconds"])


def _prior_seconds(main: int | float, pilot: Mapping[str, Any] | None) -> Fraction:
    """A host clock includes both sampling and the subsequent main study."""
    return _amount(main) + (
        _amount(pilot["resource_usage"]["seconds"]) if pilot is not None else Fraction()
    )


def verify_impact(survey: Survey, candidate: FrozenMap, policy: ImpactPolicy) -> Row:
    """Expose the final groups once to the sealed comparison, without reranking."""
    request = survey.request
    journal = survey.journal
    goal = request.objective
    cases = request.verification
    groups = request.groups(cases)
    primary = goal.priorities[0]
    controls = {"baseline": journal.baseline, **policy.controls}
    fixed = {label: FrozenMap(config) for label, config in controls.items()}
    settings = {digest(c): c for c in (*fixed.values(), candidate)}
    survey.expose("verification", list(settings.values()))
    # Holding an arm fixed while the machine warms up can favor the last arm.
    # Rotate a reproducible starting order within each panel.
    order = sorted(settings, key=lambda k: digest([request.seed, k]))
    samples: dict[str, list[FrozenMap]] = {k: [] for k in settings}
    i = 0
    for _, size in policy.panels:
        for offset in range(size):
            first = offset % len(order)
            for key in (*order[first:], *order[:first]):
                samples[key].append(survey.measure(settings[key], cases[i], "verification"))
            i += 1

    ledger = journal.ledger
    ledger.check()
    usage, charges = ledger._invoice_snapshot()
    bill = policy._invoice(usage, charges)
    pilot = journal.state.get("pilot_work")
    if pilot is not None:
        bill["pilot"] = _pilot_charge(pilot, policy)
    charge = sum(bill.values(), Fraction())
    results, reasons = _comparisons(
        goal,
        policy,
        charge,
        samples[digest(candidate)],
        {name: samples[digest(value)] for name, value in fixed.items()},
        groups,
        request.frequencies["verification"] if request.frequencies else None,
    )

    terms = policy.to_dict()
    result = dict(
        schema="librsi.impact-result/v1" if pilot is None else "librsi.impact-result/v2",
        **({"pilot": pilot} if pilot is not None else {}),
        policy=terms,
        candidate=candidate,
        baseline=journal.baseline,
        metric=primary,
        direction=goal.direction(primary),
        observed_root=digest([request.identity, settings, samples]),
        charged_through_measurement=usage,
        costs={k: _reported(v) for k, v in bill.items()},
        total_cost=_reported(charge),
        panels=results,
        reasons=reasons,
        accepted=not reasons,
        configurations=len(settings),
    )
    # A replay must be able to reconstruct a strict break-even decision even
    # when multiple invoices together carry more digits than one float.
    ratios = {
        name: [amount.numerator, amount.denominator]
        for name, amount in {**bill, "total": charge}.items()
        if _units(_reported(amount)) != amount
    }
    if ratios:
        result["cost_ratios"] = ratios
    ledger.check()
    return dict(result, root=digest(result))


def _comparisons(
    goal: Objective,
    policy: ImpactPolicy,
    charge: Fraction,
    candidate: Sequence[FrozenMap],
    references: Mapping[str, Sequence[FrozenMap]],
    groups: Sequence[str],
    frequencies: Sequence[int] | None,
) -> tuple[Row, list[dict[str, str]]]:
    """Apply the same fixed comparison family to native and later serving observations."""
    count = sum(n for _, n in policy.panels)
    if (
        len(candidate) != count
        or not references
        or any(len(v) != count for v in references.values())
        or groups
        and len(groups) != count
        or frequencies is not None
        and len(frequencies) != count
    ):
        raise ValueError("incomplete impact comparison")
    primary = goal.priorities[0]
    reasons: list[dict[str, str]] = []
    results: Row = {}
    comparisons = len(references) * len(policy.panels)
    cursor = 0
    for panel, count in policy.panels:
        part = slice(cursor, cursor + count)
        cursor += count
        chosen = candidate[part]
        paired: Row = {}
        for label, rows in references.items():
            reference = rows[part]
            contrast = goal.compare(
                reference,
                chosen,
                comparisons=comparisons,
                groups=groups[part],
                frequencies=frequencies[part] if frequencies is not None else None,
            )
            projection = policy._project(charge, contrast["metrics"][primary])
            worst = min(
                goal.direction(primary) * (_units(y[primary]) - _units(x[primary]))
                for x, y in zip(reference, chosen, strict=True)
            )
            rejected = []
            violated = sorted({k for row in reference for k in goal.violations(row)})
            if violated:
                rejected.append("invalid-control")
            if not contrast["accepted"]:
                if "request_mix" in contrast and not contrast["request_mix"]["accepted"]:
                    rejected.append("request-mix")
                if contrast["violations"]:
                    rejected.append("constraint")
                elif any(
                    _bound(metric, "lower") < _units(metric["threshold"])
                    for metric in contrast["metrics"].values()
                ):
                    rejected.append("insufficient-effect")
            if policy.max_case_loss is not None and -worst > _amount(policy.max_case_loss):
                rejected.append("case-loss")
            if not projection["clears_net"]:
                rejected.append("net")
            reasons.extend(dict(panel=panel, control=label, reason=issue) for issue in rejected)
            paired[label] = dict(
                comparison=contrast,
                worst_gain=_reported(worst),
                projection=projection,
                control_violations=violated,
            )
        results[panel] = paired
    return results, reasons
