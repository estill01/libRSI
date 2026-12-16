"""Replay a host's paired observations using the native workload and gain conventions."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import mean
from typing import Literal

from ...discovery.knowledge import Catalog, Finding, _pack_parameters
from ...discovery.lineage import _RESEARCH, research_key
from ...discovery.records import labels
from ...exchange.contracts import (
    BASES,
    FINGERPRINT,
    STAGES,
    Evidence,
    Record,
    Workload,
    cohort_root,
    fingerprint,
    nested,
    number,
    one_of,
    symbol,
    text,
    timestamp,
)
from ...exchange.contributions import requirements
from ...identity import digest
from ..understanding import Understanding, capture
from ..understanding._findings import _comparison

type Verdict = Literal["positive", "negative", "mixed", "inconclusive", "failed"]


def pins(items: Sequence[str], limit: int = 32) -> tuple[str, ...]:
    if not isinstance(items, (list, tuple)) or len(items) > limit:
        raise ValueError("provide a bounded sequence of stable commitments")
    return labels(tuple(fingerprint(k) for k in items))


@dataclass(frozen=True, slots=True, kw_only=True)
class Pair(Record):
    """One attempted case under the registered control and intervention."""

    case: str
    family: str
    baseline: float | None = None
    candidate: float | None = None
    failure: str | None = None
    breach: bool = False
    ancestors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        fingerprint(self.case)
        fingerprint(self.family)
        object.__setattr__(self, "ancestors", pins(self.ancestors, 16))
        if type(self.breach) is not bool:
            raise ValueError("declare any constraint breach")
        if self.failure is None:
            if self.baseline is None or self.candidate is None:
                raise ValueError("complete both arms or explain the failure")
        else:
            symbol(self.failure)
            if self.baseline is not None and self.candidate is not None:
                raise ValueError("a completed pair cannot be recorded as a failed measurement")
        for key in ("baseline", "candidate"):
            value = getattr(self, key)
            if value is not None:
                object.__setattr__(self, key, number(value))

    @property
    def ids(self) -> frozenset[str]:
        return frozenset((self.case, self.family, *self.ancestors))


@dataclass(frozen=True, slots=True, kw_only=True)
class Comparison(Record):
    """A bounded development comparison. The owner supplies the uncertainty margin."""

    workload: Workload
    method: str
    stage: str
    pairs: tuple[Pair, ...]
    measured_at: int
    basis: str
    cost: float
    uncertainty: float | None
    uncertainty_method: str = "Owner-declared absolute margin"
    extra_cost: float = 0.0
    latency_ms: float = 0.0
    protocol: str | None = None
    control: str | None = None
    intervention: str | None = None

    def __post_init__(self) -> None:
        work = nested(Workload, self.workload)
        object.__setattr__(self, "workload", work)
        one_of(self.stage, STAGES)
        one_of(self.basis, BASES)
        timestamp(self.measured_at)
        if symbol(self.method) == work.baseline:
            raise ValueError("control and intervention must differ")
        for pin in (self.protocol, self.control, self.intervention):
            if pin is not None:
                fingerprint(pin)
        if self.control is not None and self.control == self.intervention:
            raise ValueError("control and intervention identities match")
        object.__setattr__(self, "cost", number(self.cost, 0))
        for name in ("extra_cost", "latency_ms"):
            object.__setattr__(self, name, number(getattr(self, name)))
        text(self.uncertainty_method, 512)
        if self.uncertainty is not None:
            object.__setattr__(self, "uncertainty", number(self.uncertainty, 0, work.span))
        if not isinstance(self.pairs, (list, tuple)) or not 1 <= len(self.pairs) <= 512:
            raise ValueError("provide between one and 512 paired attempts")
        rows = tuple(nested(Pair, row) for row in self.pairs)
        if len({p.case for p in rows}) != len(rows):
            raise ValueError("repeated case")
        families: dict[str, str] = {}
        for row in rows:
            for value in (row.baseline, row.candidate):
                if value is not None:
                    number(value, work.minimum, work.maximum)
            if any(families.setdefault(alias, row.family) != row.family for alias in row.ids):
                raise ValueError("related cases must belong to one family")
        object.__setattr__(self, "pairs", tuple(sorted(rows, key=lambda p: p.case)))
        if self.failure is None and self.uncertainty is None:
            raise ValueError("measured comparisons require an uncertainty margin")

    @property
    def root(self) -> str:
        return digest(["librsi.intelligence.comparison/v1", self.to_dict()])

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        aliases = {alias for p in self.pairs for alias in p.ids}
        aliases.update((self.root, cohort_root({p.family for p in self.pairs})))
        return tuple(sorted(aliases))

    @property
    def lineage(self) -> tuple[str, ...]:
        # A protected panel can have registered either the original label or
        # its content pin. Preserve both aliases without exporting raw labels.
        aliases = set(self.evidence_ids)
        aliases.update(_RESEARCH + alias for row in self.pairs for alias in row.ids)
        return tuple(sorted(aliases))

    @property
    def failure(self) -> str | None:
        if any(p.breach for p in self.pairs):
            return "constraint_breach"
        failures = {p.failure for p in self.pairs}
        if len(failures) == 1:
            return failures.pop()
        return "incomplete" if None in failures else "multiple_failures"

    @property
    def evidence(self) -> Evidence | None:
        """Average within families first. Never estimate on survivors only."""
        if self.failure is not None or self.uncertainty is None:
            return None
        # Preserve nominal decimal margins, including 0.4 - 0.3 == 0.1.
        # Convert only the final family-weighted estimate to the native wire type.
        groups: dict[str, list[Fraction]] = defaultdict(list)
        effects = self._effects()
        for row in self.pairs:
            groups[row.family].append(effects[row.case])
        estimate = float(mean(mean(values) for values in groups.values()))
        evidence = Evidence(
            groups=len(groups),
            cohort=cohort_root(groups),
            gain=max(-self.workload.span, min(estimate, self.workload.span)),
            measured_at=self.measured_at,
            basis=self.basis,
            cost=self.cost,
            extra_cost=self.extra_cost,
            latency_ms=self.latency_ms,
            failures=0,
            breaches=0,
            uncertainty=self.uncertainty,
        )
        evidence.check(self.workload)
        return evidence

    @property
    def gain(self) -> float | None:
        evidence = self.evidence
        return evidence.gain if evidence else None

    def _effects(self) -> dict[str, Fraction]:
        sign = 1 if self.workload.direction == "maximize" else -1
        return {
            row.case: sign * (Fraction(str(row.candidate)) - Fraction(str(row.baseline)))
            for row in self.pairs
            if row.candidate is not None and row.baseline is not None
        }

    @property
    def effects(self) -> dict[str, float]:
        return {case: float(value) for case, value in self._effects().items()}

    @property
    def verdict(self) -> Verdict:
        if self.failure is not None:
            if any(p.failure is None and not p.breach for p in self.pairs):
                return "mixed"
            return "failed"
        values = self.effects.values()
        if min(values) < 0 < max(values):
            return "mixed"
        e = self.evidence
        assert e is not None
        if e.gain > e.uncertainty:
            return "positive"
        if e.gain < -e.uncertainty:
            return "negative"
        return "inconclusive"

    def _measured_lineage(self, run_id: str) -> set[str]:
        run = _comparison(self.workload, self.stage, symbol(run_id))
        return {
            self.root,
            run,
            digest(["librsi.intelligence.measurement/v1", run, self.root]),
            *(research_key(k) for k in self.lineage),
        }

    def capture(
        self,
        catalog: Catalog,
        report: Understanding | None = None,
        *,
        run_id: str,
        operations: Sequence[str],
        lineage: Sequence[str] = (),
        parents: Sequence[str] = (),
        share_with: Sequence[str] = (),
        expires_at: int | None = None,
        disclose: bool = False,
        contribute: bool = False,
    ) -> Finding:
        """Use the ordinary native catalog, including original case aliases and grants."""
        parents = pins(parents)
        names = labels(lineage)
        # The same upstream evidence can be cited as a label or as its digest.
        # Keep canonical marks for both forms without persisting the label.
        inherited = {research_key(k) for k in names}
        inherited.update(_RESEARCH + k for k in names if re.fullmatch(FINGERPRINT, k))
        if report is None:
            recipients = labels(share_with)
            if recipients and (disclose is not True or contribute is not True):
                raise PermissionError("require separate disclosure and contribution permission")
            if not isinstance(operations, (tuple, list)) or not 1 <= len(operations) <= 64:
                raise ValueError("supply a bounded sequence of operation identifiers")
            ancestors = self._measured_lineage(run_id)
            ancestors.update(inherited)
            scope = requirements(self.workload, stage=self.stage)
            return catalog.capture(
                kind="optimization",
                family=self.workload.family,
                run_id=run_id,
                method=self.method,
                operations=tuple(symbol(k) for k in operations),
                parameters=_pack_parameters(parents),
                gain=self.gain,
                uncertainty=self.uncertainty if self.failure is None else None,
                cost=self.cost,
                features={**self.workload.features, **scope},
                dependencies=self.workload.dependencies,
                lineage=tuple(sorted(ancestors)),
                requirements=scope,
                status="observed" if self.failure is None else "failed",
                failure=self.failure,
                share_with=recipients,
                expires_at=expires_at,
            )
        return capture(
            catalog,
            report,
            workload=self.workload,
            method=self.method,
            stage=self.stage,
            run_id=run_id,
            operations=operations,
            lineage=tuple(inherited | set(self.lineage)),
            parents=parents,
            gain=self.gain,
            uncertainty=self.uncertainty if self.failure is None else None,
            failure=self.failure,
            cost=self.cost,
            comparison_root=self.root,
            share_with=share_with,
            expires_at=expires_at,
            disclose=disclose,
            contribute=contribute,
        )
