"""Reduce an authorized common-panel comparison to one private family observation.

Before registration, commit the complete panel and the conversion from the
release metric to integer units of the plan's valuation. Use opaque group
identifiers consistent with other measurements of the same groups.

    panel = PairedPanel(
        groups=groups, workload=release.package.workload, valuation=plan.valuation,
        value_per_unit=100, horizon=design.horizon, basis="recorded",
    )
    family = Family(panel=panel.cohort, lineage=(*ancestors, panel.root), **enrollment)

After registering the roster, construct PairedComparison(study, panels) once.
Inside the authorized measurement callback, supply the measured arms for that
screen, including the incumbent and every feasible alternative even on holds.

    arms = [Arm(method=name, pairs=observations[name], cost=costs[name],
                breaches=breaches[name]) for name in measured_methods]
    observation = comparison.reduce(screen, arms, started_at=start, measured_at=end,
                                    study_cost=research_cost)

Keep the underlying observations and receipts privately for replay. This
arithmetic grants no access. The host verifies sampling, ancestry, consent,
source truth, units, attribution and actual charges. Never invoke measurements
from a settlement callback.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from ...identity import digest
from ..conditions import Local, Outcome
from ..contracts import (
    BASES,
    Record,
    Workload,
    cohort_root,
    integer,
    nested,
    number,
    one_of,
    symbol,
    text,
    timestamp,
)
from ..portable import Input
from ._records import Observation, Registration, Screen


def _groups(ids: tuple[str, ...], *, allow_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(ids, (tuple, list)) or (not ids and not allow_empty):
        raise ValueError("supply a list of group identifiers")
    result = tuple(sorted(text(g, 256) for g in ids))
    if len(set(result)) != len(result):
        raise ValueError("repeated group in the same panel or arm")
    return result


@dataclass(frozen=True, slots=True, kw_only=True)
class PairedPanel(Record):
    """One family horizon. Each group contributes once to the measured total.

    value_per_unit converts one unit of measured gain in a single group to
    integer units of the valuation. Zero compares costs alone. No projected
    use count or success probability enters the calculation.
    """

    groups: tuple[str, ...]
    workload: Workload
    valuation: Input
    value_per_unit: int
    horizon: str
    basis: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "groups", _groups(self.groups))
        object.__setattr__(self, "workload", nested(Workload, self.workload))
        object.__setattr__(self, "valuation", nested(Input, self.valuation))
        if self.valuation.type != "int":
            raise ValueError("use an integer valuation, including all costs")
        integer(self.value_per_unit, 0, 10**12)
        text(self.horizon, 256)
        one_of(self.basis, BASES)

    @property
    def cohort(self) -> str:
        """Use as Family.panel. Changing valuation cannot disguise the same group set."""
        return cohort_root(self.groups)

    @property
    def root(self) -> str:
        """Include in Family.lineage alongside the original ancestry."""
        return digest(["librsi.exchange.field.paired-panel.v1", self.to_dict()])


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm(Record):
    """Measured (group, metric) pairs. None means the group failed in this arm.

    Cost is the entire method's setup, operation, fallback and monitoring
    expense over the observed horizon, including failed attempts. Use the
    plan's valuation unit. Mark every group that breached a guard.
    """

    method: str
    pairs: tuple[tuple[str, float | None], ...]
    cost: int
    breaches: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        symbol(self.method)
        integer(self.cost, 0, 10**12)
        if not isinstance(self.pairs, (tuple, list)) or any(
            not isinstance(pair, (tuple, list)) or len(pair) != 2 for pair in self.pairs
        ):
            raise ValueError("supply (group, observed value or None) pairs")
        groups = _groups(tuple(g for g, _ in self.pairs))
        breaches = _groups(self.breaches, allow_empty=True)
        if not set(breaches).issubset(groups):
            raise ValueError("unknown group in breach record")
        values = {g: number(v) if v is not None else None for g, v in self.pairs}
        object.__setattr__(self, "pairs", tuple((g, values[g]) for g in groups))
        object.__setattr__(self, "breaches", breaches)


class PairedComparison:
    """Validate panel commitments once before opening, then reduce each family.

    This checks exact group IDs across the supplied roster. The host must
    separately exclude shared ancestry, relabeling and overlap with earlier
    studies that expose only whole-cohort digests.
    """

    def __init__(self, study: Registration, panels: Sequence[PairedPanel]) -> None:
        if study.release.root != study.plan.package:
            raise ValueError("the study plan must identify the exact release")
        if not study.screens or len(panels) != len(study.screens):
            raise ValueError("supply a panel for every registered family")
        self._study = study
        self._pin = study.root
        self._plan = study.plan.root
        self._workload = study.release.package.workload
        workload_pin = digest(self._workload.to_dict())
        self._assignments: dict[str, tuple[Screen, PairedPanel]] = {}
        by_panel = {s.family.panel: s for s in study.screens}
        seen: set[str] = set()
        for panel in panels:
            if not isinstance(panel, PairedPanel):
                raise ValueError("expected a paired panel")
            key = panel.cohort
            screen = by_panel.pop(key, None)
            if screen is None or not seen.isdisjoint(panel.groups):
                raise ValueError("unregistered, repeated or overlapping panel")
            seen.update(panel.groups)
            if (
                digest(panel.workload.to_dict()) != workload_pin
                or panel.valuation != study.plan.valuation
                or panel.horizon != study.design.horizon
            ):
                raise ValueError("changed workload, valuation or horizon")
            lineage = screen.family.lineage
            if len(lineage) < 2 or panel.root not in lineage:
                raise ValueError("bind the original ancestry and panel contract in the lineage")
            self._assignments[key] = screen, panel

    def reduce(
        self,
        screen: Screen,
        arms: Sequence[Arm],
        *,
        started_at: int,
        measured_at: int,
        study_cost: int,
        censor: str | None = None,
    ) -> Observation:
        """Compare measured totals without extrapolation or deletion of failed groups.

        Credit avoided incumbent expenses once, then deduct each challenger's
        own cost. Supply additional common research charges in study_cost. The
        ledger adds the prespecified screen cost. Never include either charge
        in an arm. Retain late, adverse and over-budget observations for review.
        """
        family = screen.family
        assignment = self._assignments.get(family.panel)
        if assignment is None or digest(assignment[0].to_dict()) != digest(screen.to_dict()):
            raise ValueError("expected the exact registered screen")
        if timestamp(started_at) < self._study.frozen_at:
            raise ValueError("measure after freezing the roster")
        panel = assignment[1]
        baseline = self._workload.baseline
        transfer = self._study.release.package.method
        local = self._study.design.alternatives
        required = {baseline, transfer, *(m for m in local if m not in family.infeasible)}
        if len(arms) != len(required) or any(not isinstance(arm, Arm) for arm in arms):
            raise ValueError("supply one arm per required method")
        slate = {arm.method: arm for arm in arms}
        if slate.keys() != required:
            raise ValueError("include the incumbent, transfer and every feasible local method")
        failures: set[str] = set()
        breaches: set[str] = set()
        totals: dict[str, Fraction | None] = {}
        for method, arm in slate.items():
            if tuple(g for g, _ in arm.pairs) != panel.groups:
                raise ValueError("match every registered group in each arm")
            breaches.update(arm.breaches)
            total = Fraction()
            complete = True
            for group, value in arm.pairs:
                if value is None:
                    failures.add(group)
                    complete = False
                else:
                    number(value, self._workload.minimum, self._workload.maximum)
                    total += Fraction(str(value))
            totals[method] = total if complete else None

        def benefit(method: str) -> int | None:
            incumbent, result = totals[baseline], totals[method]
            if incumbent is None or result is None:
                return None
            change = (
                result - incumbent if self._workload.direction == "maximize" else incumbent - result
            )
            amount = panel.value_per_unit * change + slate[baseline].cost
            if amount.denominator != 1:
                raise ValueError("the measured total requires a finer valuation unit")
            return int(amount)

        controls = []
        for method in local:
            feasible = method in slate
            gross = benefit(method) if feasible else None
            controls.append(
                Local(
                    method=method,
                    feasible=feasible,
                    net=gross - slate[method].cost if gross is not None else None,
                )
            )
        outcome = Outcome(
            plan=self._plan,
            family=family.family,
            lineage=family.lineage,
            facts=family.outcome_facts(self._study.plan),
            started_at=started_at,
            measured_at=measured_at,
            benefit=benefit(transfer),
            cost=slate[transfer].cost,
            alternatives=tuple(controls),
            failures=len(failures),
            breaches=len(breaches),
        )
        receipt = digest(
            [
                "librsi.exchange.field.paired-measurement.v1",
                self._pin,
                family.panel,
                [digest(slate[m].to_dict()) for m in sorted(slate)],
                outcome.to_dict(),
                study_cost,
                censor,
            ]
        )
        return Observation(
            registration=self._pin,
            panel=family.panel,
            receipt=receipt,
            basis=panel.basis,
            outcome=outcome,
            study_cost=study_cost,
            censor=censor,
        )
