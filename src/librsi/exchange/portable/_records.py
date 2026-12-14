"""Strict, immutable wire records for portable screens and private receipts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from ...identity import FrozenMap, canonical_json, digest
from ..contracts import (
    Data,
    Record,
    RegistryInfo,
    Release,
    decode,
    fingerprint,
    integer,
    nested,
    one_of,
    symbol,
    text,
    timestamp,
)
from ._language import Program, Scalar, compile_graph, kind, operation, scalar

MAX_BYTES = 65536
MAX_INPUTS = 32
MAX_NODES = 128
MAX_CLAIMS = 32
KINDS = ("assumption", "exception", "requirement", "effect")
VERDICTS = ("clear", "inapplicable", "violated", "unresolved", "stale")


def _size(data: object, low: int, high: int) -> None:
    if not isinstance(data, Mapping) or not low <= len(data) <= high:
        raise ValueError(f"expected an object with {low} to {high} entries")


@dataclass(frozen=True, slots=True, kw_only=True)
class Input(Record):
    """A variable with a scoped, exact meaning. Units alone cannot bind it."""

    type: str
    unit: str
    definition: str

    def __post_init__(self) -> None:
        kind(self.type, self.unit)
        text(self.definition, 256)


def _graph(inputs: Data, nodes: Data) -> tuple[Data, Program]:
    _size(inputs, 1, MAX_INPUTS)
    _size(nodes, 1, MAX_NODES)
    return (
        {symbol(k): nested(Input, v).to_dict() for k, v in inputs.items()},
        {symbol(k): operation(v) for k, v in nodes.items()},
    )


def infer_units(inputs: Data, nodes: Data) -> dict[str, str]:
    """Type check a draft graph without asserting that its claims are complete."""
    return {k: t.unit for k, t in compile_graph(*_graph(inputs, nodes)).items()}


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact(Record):
    """A private observation or assumption attested by the local host."""

    value: Scalar | None
    unit: str
    definition: str
    revision: str
    status: str
    expires_at: int | None = None

    def __post_init__(self) -> None:
        text(self.unit, 65)
        text(self.definition, 256)
        symbol(self.revision)
        one_of(self.status, ("observed", "forecast", "disputed", "unknown"))
        if self.expires_at is not None:
            timestamp(self.expires_at)
        if self.value is not None:
            scalar(self.value)
        elif self.status in ("observed", "forecast"):
            raise ValueError("expected a value for an observation or forecast")


@dataclass(frozen=True, slots=True, kw_only=True)
class Claim(Record):
    id: str
    kind: str
    node: str
    statement: str

    def __post_init__(self) -> None:
        symbol(self.id)
        one_of(self.kind, KINDS)
        symbol(self.node)
        text(self.statement, 512)


@dataclass(frozen=True, slots=True, kw_only=True)
class Knowledge(Record):
    """Portable expression graph. Pin its root separately from the optional v1 package."""

    schema: int
    package: str | None
    version: int
    inputs: Data
    nodes: Program
    claims: tuple[Claim, ...]

    def __post_init__(self) -> None:
        integer(self.schema, 1, 1)
        if self.package is not None:
            fingerprint(self.package)
        integer(self.version, 1)
        if not isinstance(self.claims, (list, tuple)) or not 1 <= len(self.claims) <= MAX_CLAIMS:
            raise ValueError(f"expected 1 to {MAX_CLAIMS} claims")
        inputs, nodes = _graph(self.inputs, self.nodes)
        claims = tuple(nested(Claim, claim) for claim in self.claims)
        if len({c.id for c in claims}) != len(claims):
            raise ValueError("repeated claim id")
        if not any(c.kind == "requirement" for c in claims):
            raise ValueError("a screen needs at least one requirement")
        kinds = compile_graph(inputs, nodes)
        for claim in claims:
            if claim.node not in kinds or kinds[claim.node].boolean == (claim.kind == "effect"):
                raise ValueError(
                    "effects need integer outputs and other claims need Boolean outputs"
                )
        # Every name in a finite DAG that never contributes to another node
        # must itself be a claim target. This also catches disconnected inputs.
        used = {c.node for c in claims}
        used.update(a for expr in nodes.values() for a in expr[1:] if isinstance(a, str))
        if kinds.keys() - used:
            raise ValueError("unused input or node")
        object.__setattr__(self, "inputs", FrozenMap(inputs))
        object.__setattr__(self, "nodes", FrozenMap(nodes))
        object.__setattr__(self, "claims", claims)
        if len(self.to_bytes()) > MAX_BYTES:
            raise ValueError("portable graph exceeds size limit")

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.portable.v1", self.to_dict()])

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("expected a bounded UTF-8 document")
        return cls.from_dict(decode(raw))


@dataclass(frozen=True, slots=True, kw_only=True)
class Publication(Record):
    """One consistent snapshot of a graph, registry and its exact current parent."""

    registry: RegistryInfo
    release: Release
    knowledge: Knowledge
    state: str
    submitted_at: int

    def __post_init__(self) -> None:
        registry = nested(RegistryInfo, self.registry)
        release = nested(Release, self.release)
        knowledge = nested(Knowledge, self.knowledge)
        one_of(self.state, ("pending", "published"))
        if (
            registry.sample
            or registry.destination != release.package.destination
            or release.state != "published"
            or release.root != knowledge.package
            or not release.submitted_at <= timestamp(self.submitted_at) < release.package.expires_at
        ):
            raise ValueError("inconsistent portable publication")
        object.__setattr__(self, "registry", registry)
        object.__setattr__(self, "release", release)
        object.__setattr__(self, "knowledge", knowledge)

    @property
    def root(self) -> str:
        return self.knowledge.root

    def matches(self, release: Release, expected_root: str) -> bool:
        """Check a trusted graph pin and release including all current reports."""
        return self.state == "published" and self.root == expected_root and self.release == release


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding(Record):
    id: str
    kind: str
    node: str
    verdict: str
    assurance: str
    value: Scalar | None
    unit: str
    inputs: tuple[str, ...]
    binding: str

    def __post_init__(self) -> None:
        symbol(self.id)
        one_of(self.kind, KINDS)
        symbol(self.node)
        one_of(self.verdict, ("satisfied", "computed", *VERDICTS[1:]))
        one_of(self.assurance, ("forecast", "computed", "unresolved"))
        if (self.value is None) != (self.assurance == "unresolved"):
            raise ValueError("missing values require unresolved assurance")
        if self.value is not None:
            scalar(self.value)
            if type(self.value) is not (int if self.kind == "effect" else bool):
                raise ValueError("wrong type for claim result")
        text(self.unit, 265)
        if not isinstance(self.inputs, (tuple, list)) or len(self.inputs) > MAX_INPUTS:
            raise ValueError("invalid finding inputs")
        object.__setattr__(self, "inputs", tuple(symbol(k) for k in self.inputs))
        fingerprint(self.binding)


@dataclass(frozen=True, slots=True, kw_only=True)
class Receipt(Record):
    """Local derivation. Only a fresh replay can authenticate its computation."""

    knowledge: str
    package: str | None
    release: str | None
    verdict: str
    findings: tuple[Finding, ...]
    bindings: Mapping[str, str]
    issues: Mapping[str, str]
    release_issues: tuple[str, ...]

    def __post_init__(self) -> None:
        fingerprint(self.knowledge)
        if self.package is not None:
            fingerprint(self.package)
        if self.release is not None:
            fingerprint(self.release)
        if (self.package is None) != (self.release is None):
            raise ValueError("an anchored receipt requires the complete release digest")
        one_of(self.verdict, VERDICTS)
        if (
            not isinstance(self.findings, (list, tuple))
            or not 1 <= len(self.findings) <= MAX_CLAIMS
        ):
            raise ValueError("invalid receipt findings")
        findings = tuple(nested(Finding, row) for row in self.findings)
        _size(self.bindings, 1, MAX_NODES + MAX_INPUTS)
        _size(self.issues, 0, MAX_NODES + MAX_INPUTS)
        bound = {symbol(k): fingerprint(v) for k, v in self.bindings.items()}
        issues = {symbol(k): symbol(v) for k, v in self.issues.items()}
        if (
            len({row.id for row in findings}) != len(findings)
            or not issues.keys() <= bound.keys()
            or any(row.node not in bound or not set(row.inputs) <= bound.keys() for row in findings)
        ):
            raise ValueError("inconsistent receipt bindings")
        if not isinstance(self.release_issues, (tuple, list)) or len(self.release_issues) > 16:
            raise ValueError("invalid release issues")
        object.__setattr__(self, "findings", findings)
        object.__setattr__(self, "bindings", FrozenMap(bound))
        object.__setattr__(self, "issues", FrozenMap(issues))
        object.__setattr__(self, "release_issues", tuple(symbol(s) for s in self.release_issues))

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.portable.receipt.v1", self.to_dict()])

    @property
    def has_forecast(self) -> bool:
        return any(item.assurance == "forecast" for item in self.findings)

    def changed(self, previous: Receipt) -> tuple[str, ...]:
        """List added, removed or invalidated inputs and computations."""
        keys = self.bindings.keys() | previous.bindings.keys()
        return tuple(sorted(k for k in keys if self.bindings.get(k) != previous.bindings.get(k)))

    def changed_findings(self, previous: Receipt) -> tuple[str, ...]:
        """Include changes to scope, claim meaning and supporting release evidence."""
        old = {item.id: item.binding for item in previous.findings}
        new = {item.id: item.binding for item in self.findings}
        return tuple(sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k)))
