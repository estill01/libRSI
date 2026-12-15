"""Decide whether to fund recursion from matched, fully priced local pilots.

These records describe a fixed use horizon. They never establish permission to
run an experiment, access another dataset, change a selector or deploy a result.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import fsum
from statistics import fmean
from typing import Any

from .experimental import paired_effect
from .experimental.evidence import _name
from .experimental.statistics import _number
from .identity import FrozenMap, digest


@dataclass(frozen=True, slots=True)
class ReuseOutcome:
    """One arm on one independent stream. All values use the same utility unit.

    Changes are realized gains over no change, including zeros for declines and
    any losses before rollback. Evaluations include setup, failures and checks.
    Other cost is incremental to the evaluation tariff. Stress cost is an
    additional adverse price scenario, for example observed CPU consumption.
    """

    scope: str
    stream: str
    arm: str
    changes: Mapping[str, float]
    evaluations: int
    setup: int = 0
    other_cost: float = 0.0
    stress_cost: float = 0.0
    violations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value in (self.scope, self.stream, self.arm):
            _name(value)
        if not isinstance(self.changes, Mapping) or not self.changes:
            raise ValueError("expected realized changes for every job")
        changes = FrozenMap({_name(k): _number(v) for k, v in self.changes.items()})
        if (
            type(self.evaluations) is not int
            or type(self.setup) is not int
            or self.setup < 0
            or self.evaluations - self.setup < len(changes)
            or _number(self.other_cost) < 0
            or _number(self.stress_cost) < 0
        ):
            raise ValueError("invalid effort or missing job evaluations")
        if isinstance(self.violations, str):
            raise ValueError("identify each protected failure by job")
        bad = tuple(_name(k) for k in self.violations)
        if len(set(bad)) != len(bad) or not set(bad) <= changes.keys():
            raise ValueError("invalid protected failures")
        object.__setattr__(self, "changes", changes)
        object.__setattr__(self, "violations", tuple(sorted(bad)))

    def value(self, price: float, *, stress: bool = False) -> float:
        """Net per job after the entire measured stream invoice."""
        if _number(price) < 0:
            raise ValueError("negative evaluation price")
        jobs = len(self.changes)
        cost = price * self.evaluations + self.other_cost
        return _number(
            fsum(self.changes.values()) / jobs
            - cost / jobs
            - (self.stress_cost / jobs if stress else 0.0)
        )

    def _record(self) -> dict[str, Any]:
        return dict(
            scope=self.scope,
            stream=self.stream,
            arm=self.arm,
            changes=self.changes,
            violations=self.violations,
            evaluations=self.evaluations,
            setup=self.setup,
            other_cost=self.other_cost,
            stress_cost=self.stress_cost,
        )


@dataclass(frozen=True, slots=True)
class ReuseDecision:
    """A recommendation at a specific measured horizon, separate from authorization."""

    scope: str
    jobs: int
    streams: int
    evidence_root: str
    effects: FrozenMap
    violations: int
    reasons: tuple[str, ...]

    def supports(self, scope: str, *, jobs: int) -> bool:
        return type(jobs) is int and self.scope == scope and self.jobs == jobs and not self.reasons


def assess_reuse(
    outcomes: Sequence[ReuseOutcome],
    *,
    scope: str,
    assignments: Mapping[str, Sequence[str]],
    price: float,
    controls: tuple[str, ...] = (),
    settings: int = 1,
    alpha: float = 0.05,
    minimum_net: float = 0.0,
) -> ReuseDecision:
    """Compare to ordinary search, equal-effort reinvestment and doing nothing.

    Supply the *predeclared* stream roster and any other matched controls.
    Settings counts all planned horizons, regimes, generations and looks.
    Repeated jobs within a stream contribute only one paired observation.
    This fixed-sample Student analysis assumes independent stream means.
    """
    _name(scope)
    if (
        _number(price) < 0
        or _number(minimum_net) < 0
        or not 0 < _number(alpha) < 1
        or type(settings) is not int
        or settings < 1
    ):
        raise ValueError("invalid price, minimum or testing plan")
    if isinstance(controls, str):
        raise ValueError("supply a sequence of controls")
    arms = ("recursive", "original", "reinvest", *(_name(k) for k in controls))
    if len(set(arms)) != len(arms) or "unchanged" in arms:
        raise ValueError("duplicate or reserved control")
    if not isinstance(assignments, Mapping) or len(assignments) < 2:
        raise ValueError("need at least two independent streams")
    roster: dict[str, tuple[str, ...]] = {}
    seen: set[str] = set()
    for key, jobs in assignments.items():
        if isinstance(jobs, str) or not jobs:
            raise ValueError("supply job identities per stream")
        row = tuple(sorted(_name(job) for job in jobs))
        if len(row) != len(set(row)) or seen.intersection(row):
            raise ValueError("repeated job identity")
        seen.update(row)
        roster[_name(key)] = row
    horizons = {len(jobs) for jobs in roster.values()}
    if len(horizons) != 1:
        raise ValueError("a decision requires one common use horizon")

    panel: dict[str, dict[str, ReuseOutcome]] = {s: {} for s in sorted(roster)}
    for outcome in outcomes:
        if (
            not isinstance(outcome, ReuseOutcome)
            or outcome.scope != scope
            or (
                outcome.stream not in panel
                or outcome.arm not in arms
                or outcome.arm in panel[outcome.stream]
                or tuple(outcome.changes) != roster[outcome.stream]
            )
        ):
            raise ValueError("unregistered, duplicate or unmatched observation")
        panel[outcome.stream][outcome.arm] = outcome
    for matched in panel.values():
        if matched.keys() != set(arms):
            raise ValueError("incomplete control or assignment")
        recursive = matched["recursive"]
        if (
            matched["original"].evaluations != recursive.evaluations - recursive.setup
            or matched["original"].setup != 0
            or matched["reinvest"].setup != 0
            or any(matched[k].evaluations != recursive.evaluations for k in arms[2:])
        ):
            raise ValueError("original and reinvesting controls must match measured effort")

    comparisons = settings * len(arms)
    effects = {}
    reasons = []
    violations = sum(len(m["recursive"].violations) for m in panel.values())
    if violations:
        reasons.append("protected-loss")
    for control in (*arms[1:], "unchanged"):

        def contrasts(stress: bool, name: str = control) -> list[float]:
            return [
                m["recursive"].value(price, stress=stress)
                - (m[name].value(price, stress=stress) if name != "unchanged" else 0.0)
                for m in panel.values()
            ]

        estimate = paired_effect(contrasts(False), alpha=alpha, comparisons=comparisons)
        stressed = _number(fmean(contrasts(True)))
        effects[control] = dict(**estimate.to_dict(), stress=stressed)
        if _number(estimate.lower) <= minimum_net:
            reasons.append("insufficient-net-gain/" + control)
        elif stressed <= minimum_net:
            reasons.append("cost-risk/" + control)
    root = digest(
        dict(
            version=1,
            scope=scope,
            assignments=roster,
            price=price,
            alpha=alpha,
            settings=settings,
            minimum_net=minimum_net,
            arms=arms,
            outcomes=[m[k]._record() for m in panel.values() for k in arms],
        )
    )
    return ReuseDecision(
        scope, horizons.pop(), len(panel), root, FrozenMap(effects), violations, tuple(reasons)
    )
