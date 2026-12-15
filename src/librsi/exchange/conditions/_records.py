"""Private study contracts for learning one transferable applicability condition."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import prod
from typing import TYPE_CHECKING

from ...identity import FrozenMap, digest
from ..contracts import Data, Record, fingerprint, integer, nested, number, symbol, timestamp
from ..portable import Fact, Input

if TYPE_CHECKING:
    from ..recipient import Candidate, Decision

MAX_FAMILIES = 4096
MAX_CELLS = 8
LIMIT = 10**12


def _ids(values: tuple[str, ...], limit: int) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)) or not 1 <= len(values) <= limit:
        raise ValueError(f"expected 1 through {limit} identifiers")
    names = tuple(sorted(fingerprint(v) for v in values))
    if len(set(names)) != len(names):
        raise ValueError("repeated identifier")
    return names


@dataclass(frozen=True, slots=True, kw_only=True)
class Feature(Record):
    """One host-defined finite domain and one candidate cut, fixed before outcomes."""

    name: str
    contract: Input
    values: tuple[int | bool, ...]
    cut: int | None = None

    def __post_init__(self) -> None:
        symbol(self.name)
        contract = nested(Input, self.contract)
        object.__setattr__(self, "contract", contract)
        if not isinstance(self.values, (list, tuple)) or not 2 <= len(self.values) <= MAX_CELLS:
            raise ValueError("declare a finite context domain")
        if contract.type == "bool":
            if (
                self.cut is not None
                or len(self.values) != 2
                or any(type(v) is not bool for v in self.values)
            ):
                raise ValueError("Boolean domains require false and true without a cut")
        else:
            for value in self.values:
                integer(value, -LIMIT, LIMIT)
            if self.cut is None or not min(self.values) < integer(self.cut, -LIMIT, LIMIT) <= max(
                self.values
            ):
                raise ValueError("an integer cut must separate the prespecified values")
        if len(set(self.values)) != len(self.values):
            raise ValueError("repeated context value")
        object.__setattr__(self, "values", tuple(sorted(self.values)))

    def upper(self, value: int | bool) -> bool:
        return value is True if self.cut is None else value >= self.cut


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan(Record):
    """Pin a release, valuation, complete family rosters and the allowed search."""

    package: str
    valuation: Input
    features: tuple[Feature, ...]
    training: tuple[str, ...]
    validation: tuple[str, ...]
    bound: int
    base_root: str | None = None
    minimum: int = 0
    screen_cost: int = 0
    min_families: int = 12
    max_unmapped: int = 0
    max_shift_ppm: int = 200_000
    alpha: float = 0.05

    def __post_init__(self) -> None:
        fingerprint(self.package)
        if self.base_root is not None:
            fingerprint(self.base_root)
        valuation = nested(Input, self.valuation)
        if valuation.type != "int":
            raise ValueError("use a signed integer valuation unit")
        integer(self.bound, 1, LIMIT)
        integer(self.minimum, 0, self.bound - 1)
        integer(self.screen_cost, 0, self.bound)
        integer(self.min_families, 2, MAX_FAMILIES)
        integer(self.max_unmapped, 0, MAX_FAMILIES)
        integer(self.max_shift_ppm, 0, 1_000_000)
        number(self.alpha, 1e-9, 0.05)
        if not isinstance(self.features, (tuple, list)) or not 1 <= len(self.features) <= 3:
            raise ValueError("prespecify one to three features")
        features = tuple(nested(Feature, f) for f in self.features)
        if len({f.name for f in features}) != len(features):
            raise ValueError("repeated feature")
        if prod(len(f.values) for f in features) > MAX_CELLS:
            raise ValueError("at most eight joint contexts")
        training = _ids(self.training, MAX_FAMILIES)
        validation = _ids(self.validation, MAX_FAMILIES)
        if set(training) & set(validation):
            raise ValueError("training and validation families must be disjoint")
        object.__setattr__(self, "valuation", valuation)
        object.__setattr__(self, "features", tuple(sorted(features, key=lambda f: f.name)))
        object.__setattr__(self, "training", training)
        object.__setattr__(self, "validation", validation)

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.conditions.plan.v1", self.to_dict()])


@dataclass(frozen=True, slots=True, kw_only=True)
class Local(Record):
    """Net benefit against unchanged operation over the same horizon, after costs."""

    method: str
    feasible: bool
    net: int | None

    def __post_init__(self) -> None:
        symbol(self.method)
        if type(self.feasible) is not bool:
            raise ValueError("mark feasibility explicitly")
        if self.net is not None:
            integer(self.net, -LIMIT, LIMIT)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome(Record):
    """One independent family on the prespecified aggregate comparison."""

    plan: str
    family: str
    lineage: tuple[str, ...]
    facts: Data
    started_at: int
    measured_at: int
    benefit: int | None
    cost: int
    alternatives: tuple[Local, ...]
    failures: int = 0
    breaches: int = 0

    def __post_init__(self) -> None:
        fingerprint(self.plan)
        fingerprint(self.family)
        lineage = _ids(self.lineage, 32)
        if self.family in lineage:
            raise ValueError("identify the family and its ancestors separately")
        if timestamp(self.started_at) > timestamp(self.measured_at):
            raise ValueError("record context before measuring outcomes")
        if self.benefit is not None:
            integer(self.benefit, -LIMIT, LIMIT)
        integer(self.cost, 0, LIMIT)
        integer(self.failures)
        integer(self.breaches)
        if not isinstance(self.alternatives, (list, tuple)) or len(self.alternatives) > 32:
            raise ValueError("at most 32 local alternatives")
        local = tuple(nested(Local, a) for a in self.alternatives)
        if len({a.method for a in local}) != len(local):
            raise ValueError("repeated local alternative")
        if not isinstance(self.facts, Mapping) or len(self.facts) > 3:
            raise ValueError("supply only prespecified facts")
        facts = {symbol(k): nested(Fact, v).to_dict() for k, v in self.facts.items()}
        object.__setattr__(self, "facts", FrozenMap(facts))
        object.__setattr__(self, "lineage", lineage)
        object.__setattr__(self, "alternatives", tuple(sorted(local, key=lambda a: a.method)))

    @property
    def best_local(self) -> int | None:
        """Doing nothing remains feasible, with zero incremental value."""
        net = 0
        for option in self.alternatives:
            if option.feasible:
                if option.net is None:
                    return None
                net = max(net, option.net)
        return net

    @property
    def increment(self) -> int | None:
        comparator = self.best_local
        if self.benefit is None or comparator is None or self.failures:
            return None
        return self.benefit - self.cost - comparator

    @property
    def increment_ceiling(self) -> int | None:
        """Known feasible controls bound the increment even when others are missing."""
        if self.benefit is None:
            return None
        known = (o.net for o in self.alternatives if o.feasible and o.net is not None)
        return self.benefit - self.cost - max(0, max(known, default=0))

    def _outside_bound(self, bound: int) -> bool:
        # A missing comparator can only reduce the increment. An upper violation
        # needs the whole slate, while a lower violation can already be certain.
        ceiling = self.increment_ceiling
        return ceiling is not None and (
            ceiling < -bound or (ceiling > bound and self.best_local is not None)
        )


def from_decision(
    plan: Plan,
    decision: Decision,
    candidate: Candidate,
    *,
    family: str,
    lineage: tuple[str, ...],
    measured_at: int,
    benefit: int | None,
    cost: int,
    local_net: Mapping[str, int | None],
    failures: int = 0,
    breaches: int = 0,
) -> Outcome:
    """Bind common-horizon measurements to the original candidate and feasible slate.

    The host measures all methods independently. Projected option values cannot
    substitute for a missing comparison. A missing feasible net stays unknown.
    """
    options = [
        option
        for option in decision.options
        if option.kind == "trial" and option.package == plan.package
    ]
    if (
        len(options) != 1
        or candidate.package != plan.package
        or candidate.expected_root != candidate.knowledge.root
        or plan.base_root != candidate.expected_root
        or options[0].candidate != candidate.root
    ):
        raise ValueError("candidate does not match the screened decision and plan")
    if any(candidate.knowledge.inputs.get(f.name) != f.contract.to_dict() for f in plan.features):
        raise ValueError("study feature differs from the original graph contract")
    local: list[Local] = []
    for option in decision.options:
        if option.kind == "local":
            if option.method is None:
                raise ValueError("unnamed local alternative")
            if "already_tested" in option.reasons:
                raise ValueError("rescreen an ambiguous historical local alternative")
            local.append(
                Local(
                    method=option.method,
                    feasible=option.feasible_local,
                    net=local_net.get(option.method),
                )
            )
    if not local_net.keys() <= {a.method for a in local if a.feasible}:
        raise ValueError("supply observations only for feasible local methods")
    ancestors = _ids(lineage, 32)
    if decision.root not in ancestors:
        ancestors += (decision.root,)
    facts = {f.name: candidate.facts[f.name] for f in plan.features if f.name in candidate.facts}
    return Outcome(
        plan=plan.root,
        family=family,
        lineage=ancestors,
        facts=facts,
        started_at=decision.screened_at,
        measured_at=measured_at,
        benefit=benefit,
        cost=cost,
        alternatives=tuple(local),
        failures=failures,
        breaches=breaches,
    )
