"""Host-owned search bindings and evidence partitions for delegated sessions."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..experimental import EvidenceLedger
from ..experimental.evidence import _name
from ..identity import FrozenMap, digest, freeze, thaw
from ..representations import Environment, Procedure
from ..resources import Ledger
from ..search import Choice, Dimension, Proposal, SearchContext, Space, Strategy, Trial
from ..search.records import scores

type Config = Mapping[str, Any]
type Observed = Sequence[tuple[Config, Sequence[float]]]


@dataclass(frozen=True)
class Extension:
    """A versioned pure adapter. The host owns its implementation and isolation."""

    name: str
    dimension: Dimension
    default: Any
    version: str
    execute: Callable[[Any], Any]
    effects: tuple[str, ...] = ()
    origin: str = field(default="registered-host", kw_only=True)

    def __post_init__(self) -> None:
        _name(self.name)
        _name(self.version)
        _name(self.origin)
        if not callable(self.execute) or not isinstance(self.dimension, Dimension):
            raise ValueError("a registered extension needs an executable binding and dimension")
        if self.effects != ():
            raise ValueError("unapproved side effects in a proposed dimension")
        if self.dimension.when:
            raise ValueError("an extension must have an unconditional default")
        object.__setattr__(self, "default", freeze(self.dimension.normalize(self.default)))

    @classmethod
    def component(
        cls,
        name: str,
        original: Procedure,
        alternatives: Sequence[Procedure],
        *,
        environment: Environment | None = None,
    ) -> Extension:
        """Select an implementation by identity under the original signature."""
        programs = [original, *(original.substitute(program) for program in alternatives)]
        if any(p.capabilities for p in programs):
            raise ValueError("component substitutions require effect-free procedures")
        for program in programs:
            try:
                program._authorize(environment or Environment())
            except PermissionError as exc:
                raise ValueError("component requires a registered implementation") from exc
        registered = {p.root: p for p in programs}
        if len(registered) < 2:
            raise ValueError("component scope requires at least one alternative")
        return cls(
            name,
            Choice(tuple(registered)),
            original.root,
            digest(tuple(registered)),
            lambda key: registered[key].to_dict(),
            origin=f"substitution:{original.root}",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "dimension": self.dimension.to_dict(),
            "default": thaw(self.default),
            "version": self.version,
            "origin": self.origin,
            "effects": [],
        }


@dataclass(frozen=True)
class Scope:
    """Allow known expansions only. New fields always have pinned execution semantics."""

    space: Space | Mapping[str, Dimension | Sequence[Any]]
    extensions: Sequence[Extension] = ()
    protected: Sequence[str] = ()
    domain: Space = field(init=False)

    def __post_init__(self) -> None:
        original = self.space if isinstance(self.space, Space) else Space(self.space)
        if isinstance(self.protected, str):
            raise ValueError("supply protected field names as a sequence")
        protected = tuple(sorted({_name(key) for key in self.protected}))
        bindings = tuple(self.extensions)
        if any(not isinstance(item, Extension) for item in bindings):
            raise ValueError("all extensions require registered execution semantics")
        extra = {item.name: item.dimension for item in bindings}
        if len(extra) != len(bindings):
            raise ValueError("duplicate extension identity")
        if set(protected) & (original.keys() | extra.keys()):
            raise ValueError("a protected field is outside delegated scope")
        object.__setattr__(self, "space", original)
        object.__setattr__(self, "domain", original.extend(extra))
        object.__setattr__(self, "extensions", bindings)
        object.__setattr__(self, "protected", protected)

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        assert isinstance(self.space, Space)
        return {
            "version": 1,
            "space": self.space.to_dict(),
            "expanded": self.domain.to_dict(),
            "extensions": [e.to_dict() for e in self.extensions],
            "protected": list(self.protected),
        }

    def validate(self, config: Config) -> FrozenMap:
        if not isinstance(config, Mapping) or set(config) & set(self.protected):
            raise ValueError("expected an authorized configuration without protected fields")
        return self.domain.validate({**{e.name: e.default for e in self.extensions}, **config})

    def execute(self, config: Config) -> dict[str, Any]:
        """Materialize only trusted bindings. Outputs remain inert JSON for the host."""
        point = self.validate(config)
        resolved = point.to_dict()
        for ext in self.extensions:
            resolved[ext.name] = thaw(freeze(ext.execute(point[ext.name])))
        return resolved

    def freeze(self, configs: Sequence[Config | Proposal]) -> tuple[FrozenMap, ...]:
        allowed = {e.name: e.dimension.to_dict() for e in self.extensions}
        result = []
        for item in configs:
            if isinstance(item, Proposal):
                for name, dim in item.dimensions.items():
                    if (
                        name not in allowed
                        or not isinstance(dim, Dimension)
                        or digest(dim.to_dict()) != digest(allowed[name])
                    ):
                        raise ValueError("unregistered dimension or attempted replacement")
                item = item.config
            result.append(self.validate(item))
        if len({digest(config) for config in result}) != len(result):
            raise ValueError("duplicate candidate after resolving extension defaults")
        return tuple(result)

    def proposals(
        self,
        limit: int,
        *,
        exclude: Sequence[Config] = (),
        development: Observed = (),
        strategy: Strategy | None = None,
        ledger: Ledger | None = None,
        seed: int = 0,
    ) -> tuple[FrozenMap, ...]:
        """Generate frozen candidates. Providers only receive development observations."""
        if type(limit) is not int or limit < 0:
            raise ValueError("proposal limit must be a nonnegative integer")
        observed = tuple(
            Trial(self.validate(point), scores(values), "development", seed, 0.0, FrozenMap())
            for point, values in development
        )
        if len({len(t.scores) for t in observed}) > 1:
            raise ValueError("inconsistent development objectives")
        blocked = tuple(self.validate(point) for point in exclude)
        seen = {digest(point) for point in (*blocked, *(t.config for t in observed))}
        batch: list[FrozenMap] = []
        if strategy is None:
            # Enumerate the registered domain lazily. Unknown methods cannot
            # inject bindings or use the independent cohorts to choose points.
            for point in self.domain.grid():
                if len(batch) >= limit:
                    break
                if digest(point) not in seen:
                    batch.append(point)
            return tuple(batch)
        if ledger is None:
            raise ValueError("an external strategy requires the shared ledger")
        assert isinstance(self.space, Space)
        for attempt in range(limit):
            ledger.check()
            proposed = strategy.propose(
                SearchContext(
                    self.space,
                    observed,
                    seed + attempt,
                    ledger,
                    limit - len(batch),
                    (*blocked, *batch),
                    attempt,
                )
            )
            if proposed is None:
                break
            candidate = self.freeze((proposed,))[0]
            if digest(candidate) not in seen:
                seen.add(digest(candidate))
                batch.append(candidate)
        return tuple(batch)


@dataclass(frozen=True)
class Case:
    """A versioned source row. Keep direct outcomes separate from payloads."""

    case_id: str
    payload: Any
    entity: str | None = None
    ancestors: Sequence[str] = field(default=(), kw_only=True)
    time: int = field(default=0, kw_only=True)
    outcome_time: int | None = field(default=None, kw_only=True)
    synthetic: bool = field(default=False, kw_only=True)
    stratum: str = field(default="all", kw_only=True)

    def __post_init__(self) -> None:
        _name(self.case_id)
        _name(self.stratum)
        if self.entity is not None:
            _name(self.entity)
        if isinstance(self.ancestors, str) or not isinstance(self.ancestors, Sequence):
            raise ValueError("supply verifiable case ancestry")
        ancestors = tuple(sorted({_name(a) for a in self.ancestors}))
        if self.case_id in ancestors:
            raise ValueError("a case cannot be its own ancestor")
        if type(self.time) is not int or (
            self.outcome_time is not None
            and (type(self.outcome_time) is not int or self.outcome_time < self.time)
        ):
            raise ValueError("case and outcome timestamps must be ordered integers")
        if type(self.synthetic) is not bool:
            raise ValueError("declare whether a case is synthetic")
        object.__setattr__(self, "payload", freeze(self.payload))
        object.__setattr__(self, "ancestors", ancestors)

    @property
    def group(self) -> str:
        return self.case_id if self.entity is None else self.entity

    def _marks(self) -> set[str]:
        return {
            "id:" + digest(self.case_id),
            "payload:" + digest(self.payload),
            *("id:" + digest(a) for a in self.ancestors),
        }

    @property
    def root(self) -> str:
        return digest(vars(self))


@dataclass(frozen=True)
class Cohort:
    name: str
    cases: Sequence[Case]

    def __post_init__(self) -> None:
        _name(self.name)
        rows = tuple(self.cases)
        if not rows or any(not isinstance(item, Case) for item in rows):
            raise ValueError("a cohort needs identified cases")
        if len({c.case_id for c in rows}) != len(rows) or len(
            {digest(c.payload) for c in rows}
        ) != len(rows):
            raise ValueError("duplicate case identity or payload")
        object.__setattr__(self, "cases", rows)

    @property
    def groups(self) -> tuple[str, ...]:
        return tuple(row.group for row in self.cases)

    @property
    def root(self) -> str:
        return digest([self.name, [row.root for row in self.cases]])

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "root": self.root,
            "size": len(self.cases),
            "groups": len(set(self.groups)),
            "strata": dict(Counter(c.stratum for c in self.cases)),
            "synthetic": sum(c.synthetic for c in self.cases),
        }

    def rows(self, observations: Sequence[Config]) -> list[dict[str, Any]]:
        if not isinstance(observations, Sequence) or len(observations) != len(self.cases):
            raise ValueError("each case requires one observation in the declared order")
        tagged = []
        for case, measured in zip(self.cases, observations, strict=True):
            identity = {"_id": case.case_id, "_cluster": case.group, "_group": case.stratum}
            if not isinstance(measured, Mapping) or any(
                measured.get(k, v) != v for k, v in identity.items()
            ):
                raise ValueError("observation identity differs from its registered case")
            tagged.append({**measured, **identity})
        return tagged


@dataclass(frozen=True)
class Cohorts:
    development: Cohort
    confirmations: Sequence[Cohort]
    verifications: Sequence[Cohort]
    audits: Sequence[Cohort] = ()
    monitoring: Sequence[Cohort] = ()
    source: str = field(default="registered-v1", kw_only=True)
    seed: int = field(default=0, kw_only=True)
    stress: Sequence[Cohort] = field(default=(), kw_only=True)
    as_of: int | None = field(default=None, kw_only=True)
    provenance: Mapping[str, Any] = field(default_factory=FrozenMap, kw_only=True)
    # Private transitive exclusions for the next investigation. The existing
    # previous-manifest roots in provenance bind these without publishing the
    # per-case fingerprints or changing the public registration format.
    _prior: Mapping[str, Sequence[str]] = field(
        default_factory=FrozenMap, kw_only=True, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        _name(self.source)
        if type(self.seed) is not int or not isinstance(self.development, Cohort):
            raise ValueError("supply a development cohort and integer seed")
        for key in ("confirmations", "verifications", "audits", "monitoring", "stress"):
            batches = tuple(getattr(self, key))
            if not all(isinstance(c, Cohort) for c in batches):
                raise ValueError("supply registered cohorts")
            object.__setattr__(self, key, batches)
        object.__setattr__(self, "provenance", FrozenMap(self.provenance))
        object.__setattr__(self, "_prior", FrozenMap(self._prior))
        cutoff = max(c.time for c in self.development.cases) if self.as_of is None else self.as_of
        if type(cutoff) is not int or any(
            c.time > cutoff or (c.outcome_time is not None and c.outcome_time > cutoff)
            for c in self.development.cases
        ):
            raise ValueError("development cannot include a future case or outcome")
        object.__setattr__(self, "as_of", cutoff)
        for sequence in (self.confirmations, self.verifications, self.audits, self.monitoring):
            last = cutoff
            for cohort in sequence:
                if any(c.synthetic for c in cohort.cases):
                    raise ValueError("synthetic stress cases cannot establish real-world outcomes")
                if min(c.time for c in cohort.cases) < last:
                    raise ValueError("use a later independent cohort after development")
                last = max(c.time for c in cohort.cases)
        if any(not c.synthetic for cohort in self.stress for c in cohort.cases):
            raise ValueError("label generated stress cases as synthetic")
        self.reserve()

    @property
    def all(self) -> tuple[Cohort, ...]:
        return (
            self.development,
            *self.confirmations,
            *self.verifications,
            *self.audits,
            *self.monitoring,
            *self.stress,
        )

    def reserve(self, registry: EvidenceLedger | None = None) -> EvidenceLedger:
        """Build a digest-only registry usable for later sealing and exposure tracking."""
        if len({c.name for c in self.all}) != len(self.all):
            raise ValueError("cohort names must be unique")
        ledger = (
            EvidenceLedger() if registry is None else EvidenceLedger.from_dict(registry.to_dict())
        )
        owners: dict[str, tuple[str, str]] = {}
        blocked = set(self._prior.get("marks", ()))
        groups = set(self._prior.get("families", ()))
        for cohort in self.all:
            for case in cohort.cases:
                if self._prior and (digest(case.group) in groups or case._marks() & blocked):
                    raise ValueError("case ancestry, payload or entity overlaps prior exposure")
                owner = (cohort.name, case.group)
                for ancestor in (case.case_id, *case.ancestors):
                    if owners.setdefault(ancestor, owner) != owner:
                        raise ValueError("shared ancestor across independent groups or cohorts")
            ledger.reserve(
                cohort.name,
                cohort.cases,
                families=cohort.groups,
                protected=cohort is not self.development,
            )
        return ledger

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        provenance = thaw(self.provenance)
        # Do not publish even per-case fingerprints of transformed inputs.
        if "originals" in provenance:
            provenance["originals"] = digest(provenance["originals"])
        return {
            "version": 1,
            "source": self.source,
            "seed": self.seed,
            "as_of": self.as_of,
            "development": self.development.to_dict(),
            **{
                key: [c.to_dict() for c in getattr(self, key)]
                for key in ("confirmations", "verifications", "audits", "monitoring", "stress")
            },
            "provenance": provenance,
        }
