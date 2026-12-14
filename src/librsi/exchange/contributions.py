"""Prepare an explicitly authorized catalog aggregate without transmitting raw findings."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, Self

from ..discovery.contracts import MethodAdvice
from ..discovery.knowledge import Catalog, Finding
from ..discovery.lineage import research_key
from ..identity import canonical_json
from .contracts import (
    Evidence,
    Package,
    Record,
    Workload,
    bounded_mean,
    cohort_root,
    fingerprint,
    nested,
    normalized_features,
)
from .registry import Identity, Receipt


class Publisher(Protocol):
    def identity(self) -> Identity: ...
    def submit(self, package: Package, *, disclose: bool) -> Receipt: ...
    def withdraw(self, root: str, *, reason: str) -> Receipt: ...


def requirements(workload: Workload, *, stage: str) -> dict[str, str]:
    """Bind a catalog entry to one named comparison before collecting evidence."""
    pins = MethodAdvice.comparison(
        metric=workload.definition, baseline=workload.baseline, stage=stage
    )
    if pins.keys() & workload.features.keys():
        raise ValueError("reserved exchange feature")
    return pins


def _reduce(
    findings: Sequence[Finding],
    workload: Workload,
    stage: str,
    method: str,
    expires: int,
    *,
    measured_at: int,
    basis: str,
    extra_cost: float,
    latency_ms: float,
    breaches: int,
) -> Evidence:
    if not findings:
        raise ValueError("select at least one authorized development finding")
    identities: set[str] = set()
    gains, costs, uncertainty = [], [], []
    failed = 0
    first = findings[0].discovery
    pins = requirements(workload, stage=stage)
    public = canonical_json({**workload.features, **pins})
    operations = canonical_json(first.procedure)
    for item in findings:
        row = item.discovery
        aliases = {research_key(k) for k in item.ids}
        if (
            not identities.isdisjoint(aliases)
            or item.expires_at is None
            or item.expires_at < expires
            or row.family != workload.family
            or row.procedure.get("method") != method
            or canonical_json(row.procedure) != operations
            or row.kind != first.kind
            or row.dependencies != workload.dependencies
            or canonical_json(normalized_features(row.features)) != public
            or row.requirements != pins
            or row.cost is None
        ):
            raise ValueError(
                "require independent, current findings for the same procedure and comparison"
            )
        identities.update(aliases)
        costs.append(row.cost)
        if item.status == "observed" and row.gain is not None:
            if abs(row.gain) > workload.span or (row.uncertainty or 0) > workload.span:
                raise ValueError("outcome exceeds registered bounds")
            gains.append(row.gain)
            uncertainty.append(row.uncertainty or 0)
        else:
            failed += 1
    return Evidence(
        cohort=cohort_root(item.discovery.run_id for item in findings),
        measured_at=measured_at,
        basis=basis,
        groups=len(gains),
        gain=bounded_mean(math.fsum(gains), len(gains), workload.span),
        uncertainty=bounded_mean(math.fsum(uncertainty), len(gains), workload.span),
        failures=failed,
        breaches=breaches,
        cost=math.fsum(costs),
        extra_cost=extra_cost,
        latency_ms=latency_ms,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Contribution(Record):
    """Local publication receipt. Only package is sent. Keep the roots for retraction."""

    package: Package
    roots: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "package", nested(Package, self.package))
        if not isinstance(self.roots, (tuple, list)) or not self.roots:
            raise ValueError("expected a catalog manifest")
        object.__setattr__(self, "roots", tuple(fingerprint(k) for k in self.roots))

    @classmethod
    def prepare(
        cls,
        catalog: Catalog,
        roots: Sequence[str],
        *,
        destination: str,
        name: str,
        version: int,
        title: str,
        summary: str,
        limitations: str,
        terms: str,
        method: str,
        stage: str,
        workload: Workload,
        measured_at: int,
        basis: str,
        extra_cost: float,
        latency_ms: float,
        breaches: int,
        expires_at: int,
    ) -> Self:
        findings = catalog.shared(roots, destination=destination, require_independent=True)
        evidence = _reduce(
            findings,
            workload,
            stage,
            method,
            expires_at,
            measured_at=measured_at,
            basis=basis,
            extra_cost=extra_cost,
            latency_ms=latency_ms,
            breaches=breaches,
        )
        return cls(
            package=Package(
                destination=destination,
                name=name,
                version=version,
                title=title,
                summary=summary,
                limitations=limitations,
                terms=terms,
                method=method,
                stage=stage,
                workload=workload,
                evidence=evidence,
                expires_at=expires_at,
            ),
            roots=tuple(f.root for f in findings),
        )

    def _check(self, catalog: Catalog) -> None:
        p = self.package
        e = p.evidence
        observed = _reduce(
            catalog.shared(self.roots, destination=p.destination, require_independent=True),
            p.workload,
            p.stage,
            p.method,
            p.expires_at,
            measured_at=e.measured_at,
            basis=e.basis,
            extra_cost=e.extra_cost,
            latency_ms=e.latency_ms,
            breaches=e.breaches,
        )
        if observed != e:
            raise ValueError("catalog evidence mismatch")

    def submit(self, catalog: Catalog, access: Publisher, *, disclose: bool) -> Receipt:
        self._check(catalog)
        return access.submit(self.package, disclose=disclose)

    def reconcile(self, catalog: Catalog, access: Publisher, *, root: str) -> Receipt | None:
        """Explicitly propagate a local grant loss. Offline revocation cannot recall copies."""
        caller = access.identity()
        if (
            caller.registry.destination != self.package.destination
            or not caller.member
            or self.package.root(caller.member.actor) != root
        ):
            raise PermissionError("reconcile with the original publisher and release")
        try:
            self._check(catalog)
        except PermissionError:
            return access.withdraw(root, reason="Catalog authorization ended")
        except ValueError:
            # Newly recorded lineage can disprove the claimed independence.
            return access.withdraw(
                root, reason="Catalog evidence no longer supports this comparison"
            )
        return None
