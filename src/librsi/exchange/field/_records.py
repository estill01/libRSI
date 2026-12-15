"""Private commitments for a one-shot evaluation of an existing condition."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ...identity import FrozenMap, digest
from ..conditions import Outcome, Plan
from ..contracts import (
    BASES,
    Data,
    Record,
    Release,
    fingerprint,
    identifier,
    integer,
    nested,
    number,
    one_of,
    symbol,
    text,
    timestamp,
)
from ..portable import Fact
from ..portable._records import MAX_INPUTS


def _labels(items: tuple[str, ...], maximum: int) -> tuple[str, ...]:
    if not isinstance(items, (tuple, list)) or not 1 <= len(items) <= maximum:
        raise ValueError(f"expected 1 through {maximum} labels")
    names = tuple(sorted(symbol(item) for item in items))
    if len(names) != len(set(names)):
        raise ValueError("repeated label")
    return names


@dataclass(frozen=True, slots=True, kw_only=True)
class Design(Record):
    """Every target population must support each of the declared disjoint strata."""

    populations: tuple[str, ...]
    strata: tuple[str, ...]
    alternatives: tuple[str, ...]
    horizon: str
    cutoff: int
    effect: int
    per_family: int
    budget: int
    power: float = 0.8
    max_censored: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "populations", _labels(self.populations, 16))
        object.__setattr__(self, "strata", _labels(self.strata, 16))
        object.__setattr__(self, "alternatives", _labels(self.alternatives, 32))
        text(self.horizon, 256)
        timestamp(self.cutoff)
        integer(self.effect, 1, 10**12)
        integer(self.per_family, 0, 10**12)
        integer(self.budget, 0, 10**18)
        number(self.power, 0.5, 0.999999)
        integer(self.max_censored, 0, 4096)


@dataclass(frozen=True, slots=True, kw_only=True)
class Family(Record):
    """One independent unit with frozen inputs for the entire compiled graph."""

    family: str
    host: str
    panel: str
    lineage: tuple[str, ...]
    consent: str
    holdout: str
    population: str
    stratum: str
    facts: Data
    infeasible: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        identifier(self.host)
        symbol(self.population)
        symbol(self.stratum)
        if not isinstance(self.lineage, (list, tuple)) or not 1 <= len(self.lineage) <= 32:
            raise ValueError("supply one to 32 family ancestors")
        object.__setattr__(self, "lineage", tuple(sorted(fingerprint(v) for v in self.lineage)))
        for value in self.identities:
            fingerprint(value)
        if len(set(self.identities)) != len(self.identities):
            raise ValueError("expected distinct family, lineage, panel and receipt identities")
        if not isinstance(self.facts, Mapping) or len(self.facts) > MAX_INPUTS:
            raise ValueError(f"supply at most {MAX_INPUTS} portable inputs")
        facts = {symbol(k): nested(Fact, v).to_dict() for k, v in self.facts.items()}
        if not isinstance(self.infeasible, Mapping) or len(self.infeasible) > 32:
            raise ValueError("record each infeasible alternative and its reason")
        excuses = {symbol(k): text(v, 256) for k, v in self.infeasible.items()}
        object.__setattr__(self, "facts", FrozenMap(facts))
        object.__setattr__(self, "infeasible", FrozenMap(excuses))

    @property
    def identities(self) -> tuple[str, ...]:
        return (self.family, self.panel, self.consent, self.holdout, *self.lineage)

    def outcome_facts(self, plan: Plan) -> Data:
        """Project only the prespecified features, preserving any missing inputs."""
        return FrozenMap(
            {f.name: self.facts[f.name] for f in plan.features if f.name in self.facts}
        )


@dataclass(frozen=True, slots=True)
class Screen(Record):
    family: Family
    receipt: str
    verdict: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "family", nested(Family, self.family))
        fingerprint(self.receipt)
        one_of(
            self.verdict, ("clear", "forecast", "inapplicable", "stale", "violated", "unresolved")
        )

    @property
    def selected(self) -> bool:
        return self.verdict == "clear"


@dataclass(frozen=True, slots=True)
class Registration(Record):
    frozen_at: int
    release: Release
    plan: Plan
    original_report: str
    graph: str
    design: Design
    screens: tuple[Screen, ...]

    def __post_init__(self) -> None:
        timestamp(self.frozen_at)
        fingerprint(self.original_report)
        fingerprint(self.graph)
        object.__setattr__(self, "release", nested(Release, self.release))
        object.__setattr__(self, "plan", nested(Plan, self.plan))
        object.__setattr__(self, "design", nested(Design, self.design))
        object.__setattr__(self, "screens", tuple(nested(Screen, s) for s in self.screens))

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.field.registration.v1", self.to_dict()])


@dataclass(frozen=True, slots=True, kw_only=True)
class Clearance(Record):
    """Evidence returned by the host's live access check on the entire registration."""

    registration: str
    authorization: str
    expires_at: int
    compatibility: str | None = None
    reviewer: str | None = None

    def __post_init__(self) -> None:
        fingerprint(self.registration)
        fingerprint(self.authorization)
        if self.registration in (self.authorization, self.compatibility):
            raise ValueError("a registration cannot authorize or review itself")
        timestamp(self.expires_at)
        if self.compatibility is not None:
            fingerprint(self.compatibility)
            if self.reviewer is None or self.compatibility == self.authorization:
                raise ValueError("supply a separate compatibility review and reviewer")
            identifier(self.reviewer)
        elif self.reviewer is not None:
            raise ValueError("missing compatibility review")


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation(Record):
    """One common-panel outcome, even when censored, failed or held."""

    registration: str
    panel: str
    receipt: str
    basis: str
    outcome: Outcome
    study_cost: int
    censor: str | None = None

    def __post_init__(self) -> None:
        fingerprint(self.registration)
        fingerprint(self.panel)
        fingerprint(self.receipt)
        one_of(self.basis, BASES)
        object.__setattr__(self, "outcome", nested(Outcome, self.outcome))
        integer(self.study_cost, 0, 10**12)
        if self.censor is not None:
            text(self.censor, 256)
