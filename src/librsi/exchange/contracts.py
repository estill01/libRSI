"""Small, non-executable records exchanged between separately operated hosts.

The wire representation is explicit. We do not serialize live discovery objects,
paths, adapters, credentials, examples, candidate parameters or evaluator rows.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import MISSING, dataclass, fields
from typing import TYPE_CHECKING, Any, Self

from ..discovery._journal import context
from ..identity import FrozenMap, digest, thaw

if TYPE_CHECKING:
    from ..sessions.metrics import Metric

type Data = Mapping[str, Any]
type Row = dict[str, Any]

BASES = ("recorded", "generated", "simulated")
TERMS = ("internal", "CC-BY-4.0", "CC0-1.0")
STAGES = ("diagnosis", "generation", "experiment", "persistence")
MAX_REPORTS = 128
MAX_TIME = 253402300799
SLUG = r"[a-z0-9][a-z0-9-]{0,62}"
SYMBOL = r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}"
FINGERPRINT = r"[0-9a-f]{64}"
DESTINATION = rf"exchange\.(private|public)\.{FINGERPRINT}"


def identifier(value: str, field: str = "identifier") -> str:
    if not isinstance(value, str) or not re.fullmatch(SLUG, value):
        raise ValueError(f"{field} requires a lowercase slug")
    return value


def symbol(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(SYMBOL, value):
        raise ValueError("expected a public label or version")
    return value


def text(value: str, limit: int) -> str:
    if (
        not isinstance(value, str)
        or not 0 < len(value) <= limit
        or not value.isprintable()
        or value != value.strip()
    ):
        raise ValueError(f"expected plain text of 1 to {limit} characters")
    return value


def fingerprint(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(FINGERPRINT, value):
        raise ValueError("expected a SHA-256 fingerprint")
    return value


def one_of(value: str, choices: Sequence[str]) -> str:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"expected one of {', '.join(choices)}")
    return value


def integer(value: int, low: int = 0, high: int = 10**9) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"expected an integer in [{low}, {high}]")
    return value


def number(value: float, low: float = -(10**12), high: float = 10**12) -> float:
    if type(value) not in (float, int) or not low <= value <= high or not math.isfinite(value):
        raise ValueError(f"expected a finite number in [{low}, {high}]")
    return float(value) if value else 0.0


def timestamp(value: int) -> int:
    return integer(value, 1, MAX_TIME)


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("repeated field in document")
    return result


def _reject(value: str) -> None:
    raise ValueError("invalid JSON number")


def decode(raw: bytes) -> Row:
    """Decode a bounded UTF-8 body, preserving unambiguous field names."""
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject)
    except (ValueError, RecursionError) as exc:
        raise ValueError("expected unambiguous UTF-8 JSON") from exc
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    return obj


@dataclass(frozen=True, slots=True)
class Record:
    def to_dict(self) -> Row:
        return {field.name: _plain(getattr(self, field.name)) for field in fields(self)}

    @classmethod
    def from_dict(cls, data: Data) -> Self:
        expected = {field.name: field for field in fields(cls)}
        if (
            not isinstance(data, Mapping)
            or any(key not in expected for key in data)
            or any(key not in data and field.default is MISSING for key, field in expected.items())
        ):
            raise ValueError(f"invalid fields for {cls.__name__}")
        return cls(**data)


def _plain(value: Any) -> Any:
    if isinstance(value, Record):
        return value.to_dict()
    if isinstance(value, tuple):
        return [_plain(el) for el in value]
    return thaw(value)


def nested[T: Record](kind: type[T], data: Any) -> T:
    return data if isinstance(data, kind) else kind.from_dict(data)


@dataclass(frozen=True, slots=True, kw_only=True)
class RegistryInfo(Record):
    """An audience cannot change from private to public in place."""

    id: str
    name: str
    visibility: str
    sample: bool = False

    def __post_init__(self) -> None:
        fingerprint(self.id)
        text(self.name, 80)
        one_of(self.visibility, ("private", "public"))
        if type(self.sample) is not bool:
            raise ValueError("invalid sample flag")

    @property
    def destination(self) -> str:
        return f"exchange.{self.visibility}.{self.id}"


def normalized_features(features: Data) -> Row:
    """JSON numbers such as 1 and 1.0 match. Keep booleans distinct."""
    return {
        k: int(v) if isinstance(v, float) and v.is_integer() else v for k, v in features.items()
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Workload(Record):
    """Decision-time features plus exact metric, baseline and version contracts."""

    family: str
    metric: str
    definition: str
    unit: str
    direction: str
    minimum: float
    maximum: float
    baseline: str
    dependencies: Mapping[str, str]
    features: Data

    def __post_init__(self) -> None:
        for key in (self.family, self.metric, self.baseline):
            symbol(key)
        fingerprint(self.definition)
        text(self.unit, 32)
        one_of(self.direction, ("maximize", "minimize"))
        object.__setattr__(self, "minimum", number(self.minimum))
        object.__setattr__(self, "maximum", number(self.maximum))
        if not 1e-12 <= self.span <= 10**12:
            raise ValueError("provide finite, increasing metric bounds")
        if not isinstance(self.dependencies, Mapping) or not 1 <= len(self.dependencies) <= 24:
            raise ValueError("pin 1 to 24 shared dependencies")
        if not isinstance(self.features, Mapping) or len(self.features) > 24:
            raise ValueError("provide up to 24 public decision-time features")
        for key, pin in self.dependencies.items():
            symbol(key)
            symbol(pin)
        object.__setattr__(self, "dependencies", FrozenMap(self.dependencies))
        for key, value in self.features.items():
            symbol(key)
            if isinstance(value, str):
                symbol(value)
            elif type(value) is not bool:
                number(value)
        object.__setattr__(self, "features", context(normalized_features(self.features)))

    @property
    def span(self) -> float:
        return self.maximum - self.minimum

    @classmethod
    def from_metric(
        cls,
        metric: Metric,
        *,
        family: str,
        baseline: str,
        dependencies: Mapping[str, str],
        features: Data,
    ) -> Self:
        if metric.bounds is None or metric.aggregation not in ("mean", "rate"):
            raise ValueError("use a bounded mean or rate to qualify paired gains")
        return cls(
            family=family,
            metric=metric.key,
            definition=metric.root,
            unit=metric.unit,
            direction=metric.direction,
            minimum=metric.bounds[0],
            maximum=metric.bounds[1],
            baseline=baseline,
            dependencies=dependencies,
            features=features,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Evidence(Record):
    """Contributor-reported aggregate over independent development groups.

    Positive gain always favors the method. Count every attempted group exactly
    once as either measured or failed. Breaches may overlap either count.
    Operating deltas are signed increases per use. Cost is total study spend.
    """

    cohort: str
    basis: str
    measured_at: int
    groups: int
    gain: float
    cost: float
    extra_cost: float
    latency_ms: float
    failures: int
    breaches: int
    uncertainty: float = 0.0

    def __post_init__(self) -> None:
        fingerprint(self.cohort)
        one_of(self.basis, BASES)
        timestamp(self.measured_at)
        integer(self.groups)
        integer(self.failures)
        integer(self.breaches, 0, self.groups + self.failures)
        if self.groups + self.failures == 0 or (not self.groups and self.gain != 0):
            raise ValueError("count all measured and failed groups")
        for key in ("gain", "extra_cost", "latency_ms"):
            object.__setattr__(self, key, number(getattr(self, key)))
        for key in ("cost", "uncertainty"):
            object.__setattr__(self, key, number(getattr(self, key), 0))

    def check(self, workload: Workload) -> None:
        if abs(self.gain) > workload.span or self.uncertainty > workload.span:
            raise ValueError("gain or uncertainty exceeds the declared range")

    @classmethod
    def from_pairs(
        cls,
        workload: Workload,
        pairs: Iterable[tuple[str, float, float]],
        *,
        measured_at: int,
        basis: str,
        cost: float,
        extra_cost: float,
        latency_ms: float,
        failures: int,
        breaches: int,
        uncertainty: float = 0.0,
    ) -> Self:
        """Reduce one (opaque group ID, baseline, candidate) per independent group locally."""
        groups: set[str] = set()
        sign = 1 if workload.direction == "maximize" else -1

        def differences() -> Iterable[float]:
            for group, baseline, candidate in pairs:
                if text(group, 256) in groups:
                    raise ValueError("aggregate repeated measurements within groups first")
                groups.add(group)
                yield sign * (
                    number(candidate, workload.minimum, workload.maximum)
                    - number(baseline, workload.minimum, workload.maximum)
                )

        total = math.fsum(differences())
        if not groups:
            raise ValueError("expected at least one measured pair")
        result = cls(
            cohort=cohort_root(groups),
            basis=basis,
            groups=len(groups),
            gain=bounded_mean(total, len(groups), workload.span),
            cost=cost,
            measured_at=measured_at,
            extra_cost=extra_cost,
            latency_ms=latency_ms,
            failures=failures,
            breaches=breaches,
            uncertainty=uncertainty,
        )
        result.check(workload)
        return result


def bounded_mean(total: float, n: int, span: float) -> float:
    """Only for per-group values already checked against the declared span."""
    return max(-span, min(span, total / n)) if n else 0.0


def cohort_root(groups: Iterable[str]) -> str:
    """IDs should already be opaque dataset commitments, never names or personal data."""
    return digest(["librsi.exchange.groups.v1", sorted(groups)])


@dataclass(frozen=True, slots=True, kw_only=True)
class Package(Record):
    destination: str
    name: str
    version: int
    title: str
    summary: str
    limitations: str
    terms: str
    method: str
    stage: str
    workload: Workload
    evidence: Evidence
    expires_at: int
    schema: int = 1

    def __post_init__(self) -> None:
        integer(self.schema, 1, 1)
        if not isinstance(self.destination, str) or not re.fullmatch(DESTINATION, self.destination):
            raise ValueError("specify the exact sharing audience")
        identifier(self.name, "package name")
        integer(self.version, 1)
        text(self.title, 96)
        text(self.summary, 768)
        text(self.limitations, 512)
        symbol(self.method)
        one_of(self.stage, STAGES)
        one_of(self.terms, TERMS)
        if self.terms == "internal" and self.destination.startswith("exchange.public."):
            raise ValueError("public distribution requires open terms")
        object.__setattr__(self, "workload", nested(Workload, self.workload))
        object.__setattr__(self, "evidence", nested(Evidence, self.evidence))
        self.evidence.check(self.workload)
        if self.method == self.workload.baseline:
            raise ValueError("the method and baseline must differ")
        if timestamp(self.expires_at) <= self.evidence.measured_at:
            raise ValueError("provide an expiry after the study")

    def comparison(self, organization: str) -> str:
        """Renaming or editing the description cannot erase a replication."""
        return digest(
            [
                "librsi.exchange.comparison.v1",
                self.destination,
                identifier(organization),
                self.method,
                self.stage,
                self.workload.to_dict(),
            ]
        )

    def root(self, publisher: str) -> str:
        return digest(["librsi.exchange.package.v1", identifier(publisher), self.to_dict()])


@dataclass(frozen=True, slots=True, kw_only=True)
class Replication(Record):
    """A signed-in contributor's aggregate for the exact same comparison."""

    actor: str
    organization: str
    evidence: Evidence
    submitted_at: int
    origin: str | None = None
    expires_at: int | None = None
    terms: str | None = None

    def __post_init__(self) -> None:
        identifier(self.actor)
        if self.origin is not None:
            fingerprint(self.origin)
            if (
                not self.terms
                or self.expires_at is None
                or timestamp(self.expires_at) <= timestamp(self.submitted_at)
            ):
                raise ValueError("missing original distribution terms")
            one_of(self.terms, TERMS)
        elif self.terms is not None or self.expires_at is not None:
            raise ValueError("missing original publication")
        identifier(self.organization)
        object.__setattr__(self, "evidence", nested(Evidence, self.evidence))
        if timestamp(self.submitted_at) < self.evidence.measured_at:
            raise ValueError("study cannot be in the future")


@dataclass(frozen=True, slots=True, kw_only=True)
class Release(Record):
    """An immutable publication and its current, separately attributed observations."""

    root: str
    publisher: str
    organization: str
    submitted_at: int
    state: str
    package: Package
    replications: tuple[Replication, ...] = ()
    retracted: int = 0

    def __post_init__(self) -> None:
        identifier(self.publisher)
        identifier(self.organization)
        one_of(self.state, ("pending", "published", "superseded"))
        package = nested(Package, self.package)
        object.__setattr__(self, "package", package)
        if not package.evidence.measured_at <= timestamp(self.submitted_at) < package.expires_at:
            raise ValueError("invalid submission time")
        if package.root(self.publisher) != self.root:
            raise ValueError("incorrect package fingerprint")
        if not isinstance(self.replications, (tuple, list)) or len(self.replications) > MAX_REPORTS:
            raise ValueError("invalid replication list")
        reports = tuple(nested(Replication, item) for item in self.replications)
        integer(self.retracted, 0, MAX_REPORTS - len(reports))
        cohorts = {package.evidence.cohort}
        organizations: set[str] = set()
        actors: set[str] = set()
        for item in reports:
            item.evidence.check(package.workload)
            direct = item.origin is None or item.origin == self.root
            internal = self.organization == item.organization
            # A revision can change its terms or expiry without extending an
            # earlier report. Only the named original can bind both fields.
            if item.origin == self.root and (
                item.terms != package.terms or item.expires_at != package.expires_at
            ):
                raise ValueError("replication differs from the original package")
            if direct and self.submitted_at > item.evidence.measured_at:
                raise ValueError("replication predates package submission")
            # A private sibling's report can follow an identical comparison
            # across the team, including a sibling's own later publication.
            if (
                (direct and self.state == "pending")
                or (internal or item.terms == "internal")
                and package.destination.startswith("exchange.public.")
                or item.actor == self.publisher
                and (direct or not internal)
                or item.actor in actors
                or not internal
                and item.organization in organizations
                or item.evidence.cohort in cohorts
                or item.submitted_at >= package.expires_at
            ):
                raise ValueError("invalid or repeated replication")
            actors.add(item.actor)
            organizations.add(item.organization)
            cohorts.add(item.evidence.cohort)
        object.__setattr__(self, "replications", reports)

    @property
    def external_reports(self) -> int:
        """Organizations distinct from the publisher, irrespective of outcome."""
        return sum(r.organization != self.organization for r in self.replications)
