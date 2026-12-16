"""Seal the original measurement, interpretation and executable checks together."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import InitVar, dataclass, field
from typing import ClassVar, Self

from ...discovery.knowledge import Finding, _pack_parameters
from ...discovery.lineage import research_key, source_fingerprints
from ...exchange.contracts import Release, Row, Workload, decode, fingerprint, symbol
from ...exchange.contributions import requirements
from ...exchange.portable import Knowledge, Publication, scoped
from ...identity import FrozenMap, canonical_json, digest
from ...records import Claim, Hypothesis, deserialize_record, serialize_record
from ...resources import Ledger
from ...sessions.metrics import Metric
from ..understanding import Understanding
from ..understanding._findings import _comparison
from ..understanding._review import Document, Observations
from ._checks import Subject, inputs, recompute, snapshot
from ._explanation import Explanation
from ._measurement import Comparison, Verdict, pins

MAX_BYTES = 2 << 20


def _link(
    finding: Finding, c: Comparison, report: Understanding | None, dependencies: tuple[str, ...]
) -> tuple[str, ...]:
    """Check capture bindings, including the ancestry outside Discovery.root."""
    w, row = c.workload, finding.discovery
    features = requirements(w, stage=c.stage)
    run = _comparison(w, c.stage, symbol(row.run_id))
    ids = set(c.evidence_ids)
    if report is None:
        mandatory = c._measured_lineage(row.run_id)
    else:
        mandatory = {
            c.root,
            report.root,
            run,
            digest(["librsi.development-evidence.v1", report.root, c.root]),
            *(research_key(k) for k in c.lineage),
        }
        if report.previous is not None:
            mandatory.add(report.previous)
        if report.projection is not None:
            mandatory.add(report.projection.source)
    procedure = row.procedure
    operations = procedure.get("operations")
    if (
        not mandatory.issubset(finding.lineage)
        or row.kind != "optimization"
        or row.family != w.family
        or row.dependencies != w.dependencies
        or (report is not None and report.dependencies != w.dependencies)
        or row.requirements != features
        or canonical_json(row.features) != canonical_json({**w.features, **features})
        or set(procedure) != {"method", "operations", "parameters"}
        or procedure["method"] != c.method
        or procedure["parameters"] not in ({}, _pack_parameters(dependencies))
        or (row.share_with and procedure["parameters"] != _pack_parameters(dependencies))
        or not isinstance(operations, tuple)
        or not 1 <= len(operations) <= 64
        or row.failure != c.failure
        or row.gain != c.gain
        or row.cost != c.cost
        or row.uncertainty != (c.uncertainty if c.failure is None else None)
        or finding.status != Finding(row, "observed" if c.failure is None else "failed").status
        or (row.share_with and finding.expires_at is None)
    ):
        raise ValueError("finding is not bound to this exact comparison and review")
    for name in operations:
        symbol(name)
    # Shared calculation rules alone do not make two empirical cohorts identical.
    # Preserve all additional case aliases and native ancestors supplied by the host.
    ids.update((finding.root, run))
    for alias in finding.parents - mandatory:
        ids.add(source_fingerprints(research_key(alias))[0])
    return pins(tuple(ids), 8192)


def _claims(c: Comparison, report: Understanding | None, explanation: Explanation) -> FrozenMap:
    effects = c.effects
    return FrozenMap(
        dict(
            observation=dict(
                basis=c.basis,
                verdict=c.verdict,
                gain=c.gain,
                unit=c.workload.unit,
                uncertainty=c.uncertainty if c.failure is None else None,
                comparison=c.root,
                method="paired-family-mean/v1",
                families=len({p.family for p in c.pairs}),
                adverse=sorted(k for k, v in effects.items() if v < 0),
                breaches=[p.case for p in c.pairs if p.breach],
                failures={p.case: p.failure for p in c.pairs if p.failure is not None},
                study_cost_usd=c.cost,
                operating_delta_usd=c.extra_cost,
                latency_delta_ms=c.latency_ms,
            ),
            implication=None
            if report is None
            else dict(
                scope="local-inputs",
                kind=report.kind,
                review=report.root,
                verdict=report.verdict,
                checked=report.verdict in ("supported", "refuted"),
                omissions=report.omissions,
                counterexamples=report.counterexamples,
                eliminated_by=explanation.eliminated_by,
            ),
            generalization=(
                dict(status="conjecture", statement=explanation.generalization)
                if explanation.generalization
                else None
            ),
            prediction=(
                dict(status="forecast", **explanation.prediction.to_dict())
                if explanation.prediction
                else None
            ),
        )
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Product:
    """A private, reproducible development record. Sharing requires separate authority."""

    schema: ClassVar[str] = "librsi.intelligence.product/v1"
    finding: Finding = field(repr=False)
    comparison: Comparison = field(repr=False)
    explanation: Explanation = field(repr=False)
    document: Document | None = field(repr=False)
    subject: Subject | None = field(repr=False)
    metric: Metric | None = field(repr=False)
    dependencies: tuple[str, ...]
    previous: str | None
    _frames: tuple[FrozenMap, ...] = field(repr=False)
    ledger: InitVar[Ledger | None] = None
    history: tuple[Understanding, ...] = field(init=False, repr=False)
    claims: FrozenMap = field(init=False, repr=False)
    evidence_ids: tuple[str, ...] = field(init=False, repr=False)
    root: str = field(init=False)

    def __post_init__(self, ledger: Ledger | None) -> None:
        if ledger is not None and not isinstance(ledger, Ledger):
            raise TypeError("require a local evaluation ledger")
        if (
            not isinstance(self.finding, Finding)
            or not isinstance(self.comparison, Comparison)
            or not isinstance(self.explanation, Explanation)
            or (
                self.document is not None
                and not isinstance(self.document, (Knowledge, scoped.Claim))
            )
            or not isinstance(self._frames, tuple)
            or len(self._frames) > 16
            or bool(self._frames) != (self.document is not None)
            or any(not isinstance(f, FrozenMap) for f in self._frames)
        ):
            raise ValueError("require a native comparison and bounded review history")
        object.__setattr__(self, "dependencies", pins(self.dependencies))
        if (self.previous is not None) != (len(self._frames) > 1) or (
            self.previous is not None and self.previous not in self.dependencies
        ):
            raise ValueError("revised knowledge needs its preceding product dependency")
        if self.subject is not None and (
            not isinstance(self.subject, (Claim, Hypothesis))
            or self.subject.statement != self.explanation.hypothesis
            or self.subject.metadata
        ):
            raise ValueError("supply the exact hypothesis or claim without private metadata")
        w = self.workload
        if self.metric is not None and (
            not isinstance(self.metric, Metric)
            or Workload.from_metric(
                self.metric,
                family=w.family,
                baseline=w.baseline,
                dependencies=w.dependencies,
                features=w.features,
            )
            != w
        ):
            raise ValueError("metric definition disagrees with registered workload")
        history: tuple[Understanding, ...] = ()
        if self.document is not None:
            history = recompute(self.document, self.subject, self._frames, ledger)
        elif ledger is not None:
            ledger.charge(evaluations=1)
        object.__setattr__(self, "history", history)
        gate = self.explanation.eliminated_by
        if gate is not None and (
            self.subject is None or self.report is None or not self.report.excludes(gate)
        ):
            raise ValueError("elimination requires a bound subject and refuted necessary condition")
        object.__setattr__(
            self,
            "evidence_ids",
            _link(self.finding, self.comparison, self.report, self.dependencies),
        )
        object.__setattr__(self, "claims", _claims(self.comparison, self.report, self.explanation))
        data = self.to_dict()
        if len(canonical_json(data).encode()) > MAX_BYTES:
            raise ValueError("product exceeds the portable size limit")
        object.__setattr__(self, "root", digest(data))
        if ledger is not None:
            ledger.check()

    @property
    def workload(self) -> Workload:
        return self.comparison.workload

    @property
    def stage(self) -> str:
        return self.comparison.stage

    @property
    def report(self) -> Understanding | None:
        return self.history[-1] if self.history else None

    @property
    def verdict(self) -> Verdict:
        return self.comparison.verdict

    @property
    def observations(self) -> Observations | None:
        if self.document is None:
            return None
        return inputs(self.document, self._frames[-1]["observations"].to_dict())

    def follows(self, previous: Product) -> bool:
        """Check the exact predecessor and its historical assessments when both are present."""
        return (
            isinstance(previous, Product)
            and self.previous == previous.root
            and self.report is not None
            and previous.report is not None
            and self.report.previous == previous.report.root
            and canonical_json(self._frames[:-1]) == canonical_json(previous._frames)
        )

    @property
    def representation(self) -> str:
        if self.document is None:
            return "observation"
        return "scoped" if isinstance(self.document, scoped.Claim) else "portable"

    def to_dict(self) -> Row:
        return dict(
            schema=self.schema,
            finding=self.finding.to_dict(),
            comparison=self.comparison.to_dict(),
            metric=self.metric.to_dict() if self.metric is not None else None,
            explanation=self.explanation.to_dict(),
            claims=self.claims.to_dict(),
            representation=self.representation,
            document=self.document.to_dict() if self.document is not None else None,
            checks=[f.to_dict() for f in self._frames],
            subject=serialize_record(self.subject) if self.subject is not None else None,
            dependencies=list(self.dependencies),
            previous=self.previous,
            evidence_ids=list(self.evidence_ids),
        )

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    @classmethod
    def from_bytes(
        cls,
        raw: bytes,
        *,
        expected_root: str,
        namespace: str = scoped.DEFAULT_NAMESPACE,
        ledger: Ledger | None = None,
    ) -> Self:
        """Require an independent content pin. Recompute summaries before accepting."""
        fingerprint(expected_root)
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("require bounded UTF-8 bytes")
        if ledger is not None:
            if not isinstance(ledger, Ledger):
                raise TypeError("require a local evaluation ledger")
            ledger.check()
        try:
            body = decode(raw)
            if body.get("schema") != cls.schema or digest(body) != expected_root:
                raise ValueError("unexpected product identity or schema")
            frames = body["checks"]
            if not isinstance(frames, list) or len(frames) > 16:
                raise ValueError("invalid review history")
            subject = deserialize_record(body["subject"]) if body["subject"] is not None else None
            if subject is not None and not isinstance(subject, (Claim, Hypothesis)):
                raise ValueError("unexpected subject")
            document: Document | None
            if body["representation"] == "observation":
                document = None
            elif body["representation"] == "portable":
                document = Knowledge.from_dict(body["document"])
            elif body["representation"] == "scoped":
                document = scoped.Claim.from_dict(body["document"], namespace=namespace)
            else:
                raise ValueError("unsupported representation")
            product = cls(
                finding=Finding.from_dict(body["finding"]),
                comparison=Comparison.from_dict(body["comparison"]),
                metric=Metric.from_dict(body["metric"]) if body["metric"] is not None else None,
                explanation=Explanation.from_dict(body["explanation"]),
                document=document,
                subject=subject,
                dependencies=body["dependencies"],
                previous=body["previous"],
                _frames=tuple(FrozenMap(f) for f in frames),
                ledger=ledger,
            )
            if product.root != expected_root:
                raise ValueError("recomputed product differs from the pinned record")
            return product
        except (
            TypeError,
            ValueError,
            LookupError,
            AttributeError,
            RecursionError,
            OverflowError,
        ) as exc:
            raise ValueError("invalid or unreproducible knowledge product") from exc

    def replay(self, *, ledger: Ledger | None = None) -> bool:
        """Repeat the stored historical calculations independently of live services."""
        ns = (
            self.document.namespace
            if isinstance(self.document, scoped.Claim)
            else scoped.DEFAULT_NAMESPACE
        )
        return (
            Product.from_bytes(
                self.to_bytes(), expected_root=self.root, namespace=ns, ledger=ledger
            ).root
            == self.root
        )


def produce(
    finding: Finding,
    report: Understanding | None = None,
    *,
    comparison: Comparison,
    explanation: Explanation,
    workload: Workload | None = None,
    stage: str | None = None,
    observations: Observations | None = None,
    dependencies: Sequence[str] = (),
    previous: Product | None = None,
    subject: Subject | None = None,
    metric: Metric | None = None,
    release: Release | None = None,
    publication: Publication | None = None,
    ledger: Ledger | None = None,
) -> Product:
    """Join a native result with its original, independently recomputable evidence."""
    if (
        not isinstance(comparison, Comparison)
        or not isinstance(explanation, Explanation)
        or (stage is not None and comparison.stage != stage)
        or (
            workload is not None
            and (
                not isinstance(workload, Workload)
                or canonical_json(comparison.workload.to_dict())
                != canonical_json(workload.to_dict())
            )
        )
    ):
        raise ValueError("require the recorded comparison stage and workload")
    frames: tuple[FrozenMap, ...] = ()
    upstream = set(pins(dependencies))
    if report is None:
        if any(value is not None for value in (observations, release, publication, previous)):
            raise ValueError("measurement-only findings have no computational assessment")
    else:
        if not isinstance(report, Understanding) or observations is None:
            raise ValueError("replay requires the recorded assessment and exact inputs")
        if previous is not None:
            if (
                not isinstance(previous, Product)
                or previous.report is None
                or previous.report.root != report.previous
            ):
                raise ValueError("previous product does not match review history")
            upstream.add(previous.root)
            frames = previous._frames
            if subject is None:
                subject = previous.subject
        if report.subject is not None and subject is None:
            record = Hypothesis if report.subject.record_type == "hypothesis" else Claim
            subject = record(statement=explanation.hypothesis)
        frames = (*frames, snapshot(report, observations, release, publication))
    return Product(
        finding=finding,
        comparison=comparison,
        explanation=explanation,
        document=report.document if report is not None else None,
        subject=subject,
        metric=metric,
        dependencies=tuple(sorted(upstream)),
        previous=previous.root if previous else None,
        _frames=frames,
        ledger=ledger,
    )
