"""Recipient-only objectives and evidence. No service, inference or publication."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any

from ...discovery.diagnosis import Observation
from ...identity import FrozenMap, digest
from ...objectives import Objective, _reported, _units
from ...tuning.activity import Opportunity
from ..contracts import _name, _names, _pin


@dataclass(frozen=True, slots=True, kw_only=True)
class Target:
    """One private owner, revision, objective and planning period.

    The primary metric is measured per independent case. The horizon counts
    future uses. All route prices and gains cover this entire horizon.
    """

    owner: str
    purpose: str
    revision: str
    baseline: str
    objective: Objective
    desired: float
    unit: str
    horizon: int
    currency: str
    topic: str
    requires: tuple[str, ...] = ()
    origin: str = "declared"
    criterion: str | None = None

    def __post_init__(self) -> None:
        for label in (self.owner, self.purpose, self.unit, self.currency, self.topic):
            _name(label)
        for pin in (self.revision, self.baseline):
            _pin(pin)
        if not isinstance(self.objective, Objective):
            raise TypeError("supply the owner's Objective")
        _units(self.desired)
        if self.origin not in ("declared", "observed", "inferred"):
            raise ValueError("specify the origin of the objective")
        if self.criterion is not None:
            _pin(self.criterion)
        if type(self.horizon) is not int or not 0 < self.horizon < 2**53:
            raise ValueError("supply a positive number of future uses")
        object.__setattr__(self, "requires", tuple(sorted(_names(self.requires))))

    @property
    def root(self) -> str:
        return digest({"schema": "librsi.target-demand/v1", **asdict(self)})


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class MeanWindow:
    """One private development window, when the host keeps only a sum and count.

    The host binds the admitted measurement to its source revision and the
    exact target. The mean is total / (scale * samples) in the target unit.
    Missing coverage or failure information leaves an open evidence need.
    """

    target: str
    source: str
    metric: str
    unit: str
    total: int
    samples: int
    scale: int = 1
    complete: bool = False
    failures: int | None = None
    role: str = "development"

    def __post_init__(self) -> None:
        _pin(self.target)
        _pin(self.source)
        _name(self.metric)
        _name(self.unit)
        if self.role != "development" or type(self.complete) is not bool:
            raise ValueError("supply a development window and explicit coverage")
        if type(self.total) is not int or abs(self.total) >= 2**53:
            raise ValueError("supply a bounded integer total")
        if any(type(n) is not int or not 0 < n < 2**53 for n in (self.samples, self.scale)):
            raise ValueError("supply a positive sample count and scale")
        if self.failures is not None and (
            type(self.failures) is not int or not 0 <= self.failures <= self.samples
        ):
            raise ValueError("failure count outside the window")

    @property
    def root(self) -> str:
        return digest({"schema": "librsi.mean-window/v1", **asdict(self)})


@dataclass(frozen=True, slots=True)
class Requirement:
    """One private question suggested by a gap. Never a disclosure projection."""

    demand: str
    kind: str
    subject: str

    @property
    def root(self) -> str:
        return digest(["librsi.requirement/v1", self.demand, self.kind, self.subject])


@dataclass(frozen=True, slots=True)
class Demand:
    """Local gap analysis. Neither the record nor its hash is a public interest."""

    target: Target
    status: str
    observed: float | None
    gap: float | None
    guards: tuple[str, ...]
    missing: tuple[str, ...]
    support: int
    evidence: str | None
    minimum_support: int
    explore: bool

    @property
    def requirements(self) -> tuple[Requirement, ...]:
        """Expose repair, evidence and method needs separately, in priority order."""
        pin = self.root
        rows = [Requirement(pin, "repair", reason) for reason in self.guards]
        rows.extend(Requirement(pin, "evidence", key) for key in self.missing)
        metric = self.target.objective.priorities[0]
        if self.status == "shortfall":
            rows.append(Requirement(pin, "method", metric))
        elif self.explore:
            rows.append(Requirement(pin, "investigation", metric))
        return tuple(rows)

    def to_dict(self) -> dict[str, Any]:
        return {"schema": "librsi.demand/v1", **asdict(self), "target": self.target.root}

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def _activity(opportunity: Opportunity, metric: str) -> Fraction:
    # Named totals are inclusive. A recursive entry is not another customer.
    key = {"time": "elapsed_ns", "work": "work", "errors": "failed"}.get(opportunity.focus)
    calls = opportunity.outer_calls
    if key is None or key != metric or calls < 1:
        raise ValueError("match the primary metric to an additive activity signal")
    if key == "failed" and opportunity.observed.get("recursive_calls", 0):
        raise ValueError("supply outer-call failures separately")
    return Fraction(opportunity.observed[key], calls)


def derive(
    target: Target,
    observations: Sequence[Observation] = (),
    *,
    opportunity: Opportunity | None = None,
    mean: MeanWindow | None = None,
    minimum_support: int = 1,
    explore: bool = False,
) -> Demand:
    """Describe a shortfall, hard failure, satisfied goal or open question.

    Choose one source of evidence. A meter total supports one observed
    window, regardless of its sample count. An explicit search without
    observations has no measured benefit.
    """
    if type(target) is not Target:
        raise TypeError("supply one private target")
    if type(minimum_support) is not int or minimum_support < 1 or type(explore) is not bool:
        raise ValueError("declare positive support and an explicit exploration choice")
    objective = target.objective
    metric = objective.priorities[0]
    direction = objective.direction(metric)
    needed = set(objective.priorities) | {name for name, _, _ in objective.rules}
    guards: set[str] = set()
    missing: set[str] = set()
    value: Fraction | None = None
    pin = None
    rows = tuple(observations)
    if opportunity is not None:
        if type(opportunity) is not Opportunity or rows or mean is not None:
            raise ValueError("choose one measurement source")
        support = opportunity.outer_calls
        value = _activity(opportunity, metric)
        pin = digest(
            [
                opportunity.evidence_root,
                opportunity.component,
                opportunity.observed,
                opportunity.focus,
                opportunity.dropped,
            ]
        )
        if opportunity.dropped:
            missing.add("dropped")
    elif mean is not None:
        if rows:
            raise ValueError("choose one measurement source")
        if type(mean) is not MeanWindow or (mean.target, mean.metric, mean.unit) != (
            target.root,
            metric,
            target.unit,
        ):
            raise ValueError("match the meter window to this target, metric and unit")
        support = 1
        pin = mean.root
        value = Fraction(mean.total, mean.samples * mean.scale)
        if not mean.complete:
            missing.add("coverage")
        if mean.failures is None:
            missing.add("outcome:failure")
        elif mean.failures:
            guards.add("failure")
    elif rows:
        if any(type(o) is not Observation or o.role != "development" for o in rows):
            raise TypeError("supply development observations")
        if len({o.case for o in rows}) != len(rows):
            raise ValueError("duplicate development case")
        rows = tuple(sorted(rows, key=lambda o: o.case))
        support = len({o.group for o in rows})
        pin = digest([o.to_dict() for o in rows])
        for row in rows:
            missing.update(needed - row.scores.keys())
            if row.failure is True:
                guards.add("failure")
            if row.failure is None:
                missing.add("outcome:failure")
            if all(name in row.scores for name, _, _ in objective.rules):
                guards.update(objective.violations(row.scores))
        if not missing.intersection(needed):
            ranked = objective._rank([FrozenMap(o.scores) for o in rows], [o.group for o in rows])
            value = direction * ranked[int(bool(objective.constraints))]
    else:
        support = 0
    if opportunity is not None or mean is not None:
        missing.update(needed - {metric})
        # An average cannot establish a per-case constraint, even on the same metric.
        if objective.rules:
            missing.add("case_constraints")
    if support < minimum_support:
        missing.add("support")
    gap = None if value is None else max(Fraction(), direction * (_units(target.desired) - value))
    if guards:
        status = "repair"
    elif missing:
        status = "explore" if explore and not support else "unresolved"
    elif gap and gap >= _units(objective.minimum_effect):
        status = "shortfall"
    else:
        status = "explore" if explore else "satisfied"
    return Demand(
        target,
        status,
        None if value is None else _reported(value),
        None if gap is None else _reported(gap),
        tuple(sorted(guards)),
        tuple(sorted(missing)),
        support,
        pin,
        minimum_support,
        explore,
    )
