"""Bind a qualified development proxy to a host's direct evaluator."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..evaluators import EvaluatorResult, _passes
from ..experimental import EvidenceLedger
from ..experimental.evidence import _case_identity
from ..identity import FrozenMap, digest
from ..resources import Ledger
from .contracts import Evaluator, Request, invoke


@dataclass(frozen=True, slots=True)
class CalibratedEvaluator:
    """Estimate one development metric and adjudicate with direct observations.

    All callbacks accept (output, case) and may request the ledger by keyword.
    The protected callback supplies direct measurements of constraints and
    secondary metrics during development. The direct callback supplies every
    measurement for assessments and monitoring.
    """

    result: EvaluatorResult
    signals: Evaluator
    direct: Evaluator
    protected: Evaluator | None = None

    def __post_init__(self) -> None:
        report = self.result
        if (
            not isinstance(report, EvaluatorResult)
            or report.disposition != "qualified"
            or report.proposed is None
            or report.proposed not in report.candidates
            or tuple(v.proxy for v in report.validation) != tuple(p.root for p in report.candidates)
            or report.improvement is None
            or not report.improvement.lower >= report.plan.minimum_gain
            or len(report.qualification) != 2
            or report.qualification[0].proxy != report.previous.root
            or report.qualification[1].proxy != report.proposed.root
            or not _passes(report.qualification[1], report.plan)
        ):
            raise ValueError("use a qualified calibration or bind the direct evaluator alone")
        registry = EvidenceLedger.from_dict(report.evidence)
        exposures = {(row.stage, row.recipient, row.purpose) for row in registry.exposures}
        report._require_plan()
        for stage, options in (
            ("validation", report.candidates),
            ("qualification", (report.previous, report.proposed)),
        ):
            if (
                stage not in report.evidence["seals"]
                or (stage, "external-reference", "assessment") not in exposures
            ):
                raise ValueError("missing sealed evaluator comparison")
            registry.seal(
                stage,
                candidates=[option.root for option in options],
                scorer=report.reference_roots[stage],
            )
        if (
            not callable(self.signals)
            or not callable(self.direct)
            or (self.protected is not None and not callable(self.protected))
        ):
            raise TypeError("bind callable signals, direct and optional protected evaluators")
        objective = report.plan.objective
        if self.protected is None and (len(objective.priorities) > 1 or objective.rules):
            raise ValueError("provide protected measurements for all constraints and other metrics")

    @property
    def root(self) -> str:
        return digest(self.result.to_dict())

    def validate(self, request: Request) -> None:
        """Reject changes of criteria and reference leakage before the first trial."""
        if request.objective.root != self.result.plan.objective.root:
            raise ValueError("calibration requires the same objective")
        if request.gepa and not request.gepa_payloads.isdisjoint(
            key for split in self.result.evidence["splits"].values() for key in split["payloads"]
        ):
            raise ValueError("GEPA examples overlap evaluator references")
        for cases in (
            request.development_evidence,
            request.validation,
            request.qualification,
            request.verification,
        ):
            if cases:
                self.validate_monitor(cases, request.group_key)

    def validate_monitor(self, cases: Sequence[Any], group_key: str | None) -> None:
        """Fence reference identities, payloads and declared families across stages."""
        splits = self.result.evidence["splits"].values()
        ids = {key for split in splits for key in split["ids"]}
        payloads = {key for split in splits for key in split["payloads"]}
        families = {key for split in splits for key in split["families"]}
        for case in cases:
            identity, payload = _case_identity(case)
            if identity in ids or payload in payloads or digest(case) in payloads:
                raise ValueError("target cases overlap evaluator references")
            if group_key is not None:
                if not isinstance(case, Mapping) or case.get(group_key) is None:
                    raise ValueError("all cases must provide the declared group key")
                if digest(case[group_key]) in families:
                    raise ValueError("target families overlap evaluator references")

    def __call__(self, output: Any, case: Any, *, ledger: Ledger) -> FrozenMap:
        return self.result.plan.objective.measure(invoke(self.direct, output, case, ledger))

    def development(self, output: Any, case: Any, *, ledger: Ledger) -> FrozenMap:
        direct = {} if self.protected is None else invoke(self.protected, output, case, ledger)
        return self.result.measure(
            plan=self.result.plan,
            signals=invoke(self.signals, output, case, ledger),
            direct=direct,
        )
