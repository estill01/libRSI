"""Local, replayable interpretation of pinned computational hypotheses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import InitVar, dataclass, field
from typing import Literal

from ...exchange.contracts import (
    Record,
    Release,
    Row,
    decode,
    fingerprint,
    nested,
    symbol,
    timestamp,
)
from ...exchange.portable import Fact, Knowledge, Publication, Receipt, evaluate, scoped
from ...identity import FrozenMap, canonical_json, digest
from ...records import RecordRef
from ...resources import Ledger

type Document = Knowledge | scoped.Claim
type Observations = Mapping[str, Fact] | scoped.Mapping
type Kind = Literal["portable", "attached", "published", "scoped"]
type Verdict = Literal[
    "supported", "refuted", "out_of_scope", "unresolved", "conflict", "stale", "forecast"
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Projection(Record):
    """Host-reviewed binding to a richer, separately retained representation."""

    schema: str
    source: str
    mapping: str
    document: str
    omissions: tuple[str, ...]

    def __post_init__(self) -> None:
        symbol(self.schema)
        for value in (self.source, self.mapping, self.document):
            fingerprint(value)
        if not isinstance(self.omissions, (tuple, list)) or len(self.omissions) > 64:
            raise ValueError("declare omitted semantics explicitly")
        object.__setattr__(self, "omissions", tuple(symbol(k) for k in self.omissions))


@dataclass(frozen=True, slots=True)
class Conclusion(Record):
    """One condition or result and the exact input names on which it depends."""

    id: str
    kind: str
    state: str
    inputs: tuple[str, ...]
    binding: str


@dataclass(frozen=True, slots=True)
class _Assessment:
    verdict: Verdict
    conclusions: tuple[Conclusion, ...]
    counterexamples: tuple[str, ...]
    missing: tuple[str, ...]
    conflicts: tuple[str, ...] = ()


def _portable(receipt: Receipt) -> _Assessment:
    # A single violated gate can outrank a missing fact in the native receipt.
    # Keep the witness but don't drop a candidate on incomplete premises.
    verdict: Verdict
    if receipt.verdict == "stale":
        verdict = "stale"
    elif receipt.issues or receipt.release_issues:
        verdict = "unresolved"
    elif receipt.has_forecast:
        verdict = "forecast"
    elif receipt.verdict == "inapplicable":
        verdict = "out_of_scope"
    elif receipt.verdict == "violated":
        verdict = "refuted"
    elif receipt.verdict == "clear":
        verdict = "supported"
    else:
        verdict = "unresolved"
    return _Assessment(
        verdict,
        tuple(Conclusion(f.id, f.kind, f.verdict, f.inputs, f.binding) for f in receipt.findings),
        tuple(
            f.id
            for f in receipt.findings
            if f.assurance == "computed" and f.verdict in ("violated", "inapplicable")
        ),
        tuple(k for k, v in receipt.issues.items() if v in ("missing", "unknown")),
    )


def _scoped(claim: scoped.Claim, inputs: scoped.Mapping, result: scoped.Evaluation) -> _Assessment:
    """Index dependencies of the existing calculation, without reinterpreting operators."""
    dependencies: dict[str, set[str]] = {}
    evidence = {}
    for step in result.trace:
        if step.node.op == "input":
            dependencies[step.id] = {step.id}
            evidence[step.id] = digest([item.to_dict() for item in step.observations])
        else:
            dependencies[step.id] = set().union(*(dependencies[n] for n in step.node.args))
    rows = []
    witnesses = []
    conditions = (*claim.assumptions, *claim.exceptions, *claim.failures)
    for condition, checked in zip(conditions, result.conditions, strict=True):
        names = tuple(sorted(dependencies[condition.node]))
        binding = digest(
            [result.claim, inputs.context, checked.to_dict(), [evidence[k] for k in names]]
        )
        key = f"{checked.role}:{checked.id}"
        rows.append(Conclusion(key, checked.role, checked.value, names, binding))
        if (
            (checked.role == "assumption" and checked.value == "false")
            or (checked.role == "exception" and checked.value == "true")
            or condition.id in result.failures
        ):
            witnesses.append(key)
    # A conflict anywhere or a triggered failure can change the scoped conclusion.
    rows.append(
        Conclusion(
            "conclusion", "requirement", result.conclusion, tuple(sorted(evidence)), result.id
        )
    )
    verdict: Verdict
    if result.conflicts:
        verdict = "conflict"
    elif result.unresolved:
        verdict = "unresolved"
    elif result.conclusion == "inapplicable":
        verdict = "out_of_scope"
    elif result.conclusion == "false":
        verdict = "refuted"
        witnesses.append("conclusion")
    elif result.conclusion == "true":
        verdict = "supported"
    else:
        verdict = "unresolved"
    return _Assessment(
        verdict, tuple(rows), tuple(witnesses), tuple(sorted(result.missing)), result.conflicts
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Understanding:
    """A local screen over one hypothesis revision. Construction always computes the result."""

    document: Document = field(repr=False)
    observations: InitVar[Observations]
    expected_root: str
    now: int
    dependencies: Mapping[str, str]
    subject: RecordRef | None
    projection: Projection | None
    release: InitVar[Release | None]
    publication: InitVar[Publication | None]
    prior: InitVar[Understanding | None]
    ledger: InitVar[Ledger | None]

    kind: Kind = field(init=False)
    receipt: Receipt | scoped.Evaluation = field(init=False, repr=False)
    publication_root: str | None = field(init=False)
    valid_until: int | None = field(init=False)
    previous: str | None = field(init=False)
    changed: tuple[str, ...] = field(init=False)
    _assessment: _Assessment = field(init=False, repr=False)

    def __post_init__(
        self,
        observations: Observations,
        release: Release | None,
        publication: Publication | None,
        prior: Understanding | None,
        ledger: Ledger | None,
    ) -> None:
        timestamp(self.now)
        if ledger is not None and not isinstance(ledger, Ledger):
            raise TypeError("require a local evaluation ledger")
        document = self.document
        if not isinstance(document, (Knowledge, scoped.Claim)):
            raise TypeError("expected a portable graph or a scoped claim")
        root = document.root if isinstance(document, Knowledge) else document.id
        if fingerprint(self.expected_root) != root:
            raise ValueError("computational document differs from the local pin")
        if self.subject is not None and (
            not isinstance(self.subject, RecordRef)
            or self.subject.record_type not in ("claim", "hypothesis")
        ):
            raise ValueError("link a native claim or hypothesis")
        if self.projection is not None and (
            not isinstance(self.projection, Projection) or self.projection.document != root
        ):
            raise ValueError("external mapping covers a different document")
        if not isinstance(self.dependencies, Mapping) or len(self.dependencies) > 24:
            raise ValueError("supply at most 24 version pins")
        pins = FrozenMap({symbol(k): symbol(v) for k, v in self.dependencies.items()})
        object.__setattr__(self, "dependencies", pins)
        if prior is not None and (
            not isinstance(prior, Understanding)
            or prior.expected_root != root
            or prior.subject != self.subject
            or prior.now > self.now
            or not prior.dependencies.keys() <= pins.keys()
            or (prior.projection is not None and self.projection is None)
            or (prior.publication_root is not None and publication is None)
        ):
            raise ValueError("require a preceding check on this hypothesis with all bindings")
        publication_root = None
        if publication is not None:
            if (
                not isinstance(publication, Publication)
                or not isinstance(release, Release)
                or not publication.matches(release, root)
                or publication.submitted_at > self.now
            ):
                raise ValueError("expected the current published document and matching release")
            publication_root = digest(publication.to_dict())
        kind: Kind
        receipt: Receipt | scoped.Evaluation
        deadlines: list[int] = []
        if isinstance(document, Knowledge):
            if not isinstance(observations, Mapping):
                raise TypeError("portable graphs require local facts")
            if release is not None and not isinstance(release, Release):
                raise TypeError("expected a complete release")
            kind = "published" if publication else "attached" if document.package else "portable"
            if ledger is not None:
                ledger.charge(evaluations=1)
            # Cache tolerance cannot extend a fact, package or replication lifetime.
            snapshot = {key: nested(Fact, fact) for key, fact in observations.items()}
            receipt = evaluate(document, snapshot, release=release, now=self.now)
            deadlines.extend(f.expires_at for f in snapshot.values() if f.expires_at is not None)
            if release is not None:
                deadlines.append(release.package.expires_at)
                deadlines.extend(
                    row.expires_at for row in release.replications if row.expires_at is not None
                )
            assessment = _portable(receipt)
        else:
            if release is not None or not isinstance(observations, scoped.Mapping):
                raise ValueError("scoped claims require a separate scoped mapping")
            kind = "scoped"
            if ledger is not None:
                ledger.charge(evaluations=1)
            receipt = scoped.evaluate(document, observations)
            assessment = _scoped(document, observations, receipt)
        if ledger is not None:
            ledger.check()
        object.__setattr__(self, "valid_until", min(deadlines, default=None))
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "receipt", receipt)
        object.__setattr__(self, "_assessment", assessment)
        object.__setattr__(self, "publication_root", publication_root)
        object.__setattr__(self, "previous", prior.root if prior is not None else None)
        changed: tuple[str, ...] = ()
        if prior is not None:
            invalidate = (
                prior.dependencies != pins
                or prior.publication_root != publication_root
                or prior.projection != self.projection
            )
            old = {c.id: c.binding for c in prior.conclusions}
            changed = tuple(
                sorted(c.id for c in self.conclusions if invalidate or old.get(c.id) != c.binding)
            )
        object.__setattr__(self, "changed", changed)

    @property
    def verdict(self) -> Verdict:
        return "unresolved" if self.omissions else self._assessment.verdict

    @property
    def omissions(self) -> tuple[str, ...]:
        return self.projection.omissions if self.projection else ()

    @property
    def conclusions(self) -> tuple[Conclusion, ...]:
        return self._assessment.conclusions

    @property
    def counterexamples(self) -> tuple[str, ...]:
        return self._assessment.counterexamples

    @property
    def missing(self) -> tuple[str, ...]:
        return self._assessment.missing

    @property
    def conflicts(self) -> tuple[str, ...]:
        return self._assessment.conflicts

    def questions(self) -> dict[str, tuple[str, ...]]:
        """List missing or contradictory inputs by number of affected conclusions."""
        impact = {
            name: tuple(c.id for c in self.conclusions if name in c.inputs)
            for name in (*self.missing, *self.conflicts)
        }
        return dict(sorted(impact.items(), key=lambda item: (-len(item[1]), item[0])))

    def excludes(self, requirement: str) -> bool:
        """Only a concrete violation of a host-designated necessary condition rules out a case."""
        if not any(c.id == requirement and c.kind == "requirement" for c in self.conclusions):
            raise ValueError("name a required constraint on this hypothesis")
        return self.verdict == "refuted" and requirement in self.counterexamples

    def to_dict(self) -> Row:
        """Private commitments and reasons. No raw measurements or executable content."""
        return dict(
            schema="librsi.understanding.v1",
            kind=self.kind,
            document=self.expected_root,
            subject=self.subject.to_dict() if self.subject else None,
            projection=self.projection.to_dict() if self.projection else None,
            receipt=self.receipt.root if isinstance(self.receipt, Receipt) else self.receipt.id,
            publication=self.publication_root,
            dependencies=dict(self.dependencies),
            now=self.now,
            previous=self.previous,
            changed=list(self.changed),
            verdict=self.verdict,
            missing=list(self.missing),
            conflicts=list(self.conflicts),
            counterexamples=list(self.counterexamples),
            conclusions=[c.to_dict() for c in self.conclusions],
        )

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    def matches(self, recorded: bytes) -> bool:
        """Compare a fresh local computation with a saved private assessment."""
        if type(recorded) is not bytes or len(recorded) > 1 << 20:
            return False
        try:
            return canonical_json(decode(recorded)) == canonical_json(self.to_dict())
        except (TypeError, ValueError, RecursionError, OverflowError):
            return False


def review(
    document: Document,
    observations: Observations,
    *,
    expected_root: str,
    now: int,
    dependencies: Mapping[str, str] | None = None,
    previous: Understanding | None = None,
    subject: RecordRef | None = None,
    projection: Projection | None = None,
    release: Release | None = None,
    publication: Publication | None = None,
    ledger: Ledger | None = None,
) -> Understanding:
    """Check a pinned hypothesis against local inputs, retaining exact change lineage."""
    return Understanding(
        document=document,
        observations=observations,
        expected_root=expected_root,
        now=now,
        dependencies={} if dependencies is None else dependencies,
        prior=previous,
        subject=subject,
        projection=projection,
        release=release,
        publication=publication,
        ledger=ledger,
    )
