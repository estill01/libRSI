"""Reconcile saved comparisons with exact learning measurements before display."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from ..comparison import CandidateAssessment, SelectionDecision
from ..facade.learning_history import LearningAttempt, _metrics
from ..facade.learning_inputs import _records
from ..facade.learning_records import TaskMeasurement
from ..improvement import ImprovementResult
from ..investigation import InvestigationResult
from ..records import Observation, TargetSnapshot
from ..rsi import RSIResult
from ._learning_reader import PassReader
from .contracts import Document, require


class Proof:
    def __init__(self, reader: PassReader, key: str) -> None:
        self.reader = reader
        self.attempt: LearningAttempt = reader.inspect(key)
        inputs = self.attempt.inputs
        self.previous = reader.predecessor(inputs)
        self.config = inputs.value["configuration"]
        self.policy = self.config["policy"]
        self.metrics = _metrics(self.policy)
        self.ids = tuple(m.metric_id for m in self.metrics)
        self.cases = {
            name: _records(inputs, name) for name in ("training", "shadow", "verification")
        }
        for panel in self.cases.values():
            require(2 <= len(panel) <= 512, "Invalid panel size")
        self.cases["historical"] = self.cases["training"]
        self.cases["forward-shadow"] = self.cases["shadow"]
        assert inputs.target_snapshot is not None
        self.baseline = inputs.target_snapshot
        proposal = self.attempt.proposal
        self.candidates = [
            reader.snapshot(h["causal_model"]["configuration"])
            for h in (proposal.content["hypotheses"] if proposal else ())
        ]
        self.groups = {item.root: i for i, item in enumerate(self.candidates, 1)}
        self.training = {
            (r.target_snapshot.root, r.source_refs[2]): r
            for r in self.attempt.measurements
            if r.target_snapshot is not None
        }
        self.native = self.attempt.result.native if self.attempt.result else None
        self.rsi = self.native if isinstance(self.native, RSIResult) else None
        self.review = self.rsi.governance.independent_review if self.rsi else None
        self.application = self.rsi.application if self.rsi else None
        self.improvement = self.rsi.request.improvement if self.rsi else self.native
        self.investigation = (
            self.improvement.iterations[0].proposal.investigation
            if isinstance(self.improvement, ImprovementResult) and self.improvement.iterations
            else self.native
            if isinstance(self.native, InvestigationResult)
            else None
        )
        self.status: dict[str, str] = {}
        self.signals: dict[str, Document] = {}
        if self.investigation is not None:
            self._branches(self.investigation)
        self.measurements: dict[str, set[str]] = {}
        self.screen = reader.cached(key, "screening")
        if self.screen is not None:
            if (
                not isinstance(self.screen, SelectionDecision)
                or self.screen.selection_id != f"{key}:screen"
            ):
                raise ValueError("Different screening decision")
            for assessment in self.screen.assessments:
                self._batch("training", assessment)
        if isinstance(self.improvement, ImprovementResult):
            for iteration in self.improvement.iterations:
                require(
                    isinstance(self.screen, SelectionDecision)
                    and all(
                        item in self.screen.assessments for item in iteration.selection.assessments
                    ),
                    "Comparison differs from screening",
                )
        if self.rsi:
            for gate in (self.rsi.governance.historical, self.rsi.governance.forward_shadow):
                if gate:
                    self._batch(gate.stage, gate.assessment)
        verification = self.application.verification if self.application else None
        if verification and verification.assessment:
            self._batch("verification", verification.assessment)

    def _branches(self, investigation: InvestigationResult) -> None:
        proposal = self.attempt.proposal
        for branch in investigation.branches:
            snapshot = self.reader.snapshot(branch.hypothesis.causal_model["configuration"])
            require(
                proposal is not None
                and proposal.ref in branch.hypothesis.source_refs
                and snapshot.root in self.groups
                and snapshot.root not in self.status,
                "Branch lacks a proposal",
            )
            self.status[snapshot.root] = branch.status
            signals: Counter[str] = Counter()
            for evidence in branch.evidence:
                # An investigation may stop on a failed measurement. For each
                # completed evidence pair, check the exact before and after.
                before, after = evidence.lineage[-2:]
                bound = any(
                    left.ref == before
                    and right.ref == after
                    and left.value["value"] == evidence.data["baseline"]
                    and right.value["value"] == evidence.data["candidate"]
                    for case in self.cases["training"]
                    if (left := self.training.get((self.baseline.root, case.ref)))
                    and (right := self.training.get((snapshot.root, case.ref)))
                )
                require(bound, "Investigation evidence differs from saved measurements")
                signals[evidence.evidence_type] += 1
            self.signals[snapshot.root] = dict(
                retired_reason=branch.retired_reason,
                policy_score=branch.belief.confidence,
                support=signals["support"],
                counterexamples=signals["counterexample"],
                neutral=signals["null"],
                observations=len(branch.evidence),
            )

    def values(self, row: Observation) -> dict[str, float]:
        return dict(TaskMeasurement(row.value["output"], row.value["value"]).scores(self.ids))

    def _batch(self, stage: str, assessment: CandidateAssessment) -> None:
        batch = assessment.batch
        candidate = batch.candidate.snapshot
        rows = self.cases[stage]
        require(
            candidate.root in self.groups
            and batch.experiment.baseline_snapshot == self.baseline
            and tuple(batch.experiment.metrics) == self.metrics
            and len(batch.results) == len(rows) * 2,
            "Unexpected comparison cohort",
        )
        inputs = self.attempt.inputs
        for trial in batch.results:
            snapshot = self.baseline if trial.trial.role == "baseline" else candidate
            case = rows[trial.trial.index]
            key = f"measure:{stage}:{snapshot.root}:{case.root}"
            record = self.reader.cached(self.attempt.pass_id, key)
            if not isinstance(record, Observation) or record.kind != "learning.measurement":
                raise ValueError("Missing learning measurement")
            scores = self.values(record)
            require(
                record.target_snapshot == snapshot
                and record.source_refs == (inputs.ref, snapshot.ref, case.ref)
                and record.value["adapter_id"] == self.config["adapter_id"]
                and len(trial.observations) == 1
                and trial.observations[0].source_refs == (trial.trial.ref, record.ref)
                and trial.observations[0].value == record.value["value"]
                and {m.metric: m.value for m in trial.measurements} == scores,
                "Comparison differs from measured results",
            )
            self.measurements.setdefault(stage, set()).add(key)

    def training_scores(self, snapshot: TargetSnapshot) -> Iterable[Document]:
        """Do not silently drop failed cases from a claim about generalization."""
        rows = [r for r in self.attempt.measurements if r.target_snapshot == snapshot]
        samples = [self.values(r) for r in rows if r.kind == "learning.measurement"]
        for metric in self.metrics:
            series = [s[metric.metric_id] for s in samples]
            yield dict(
                mean=sum(series) / len(series) if series else None,
                successful=len(series),
                failed=len(rows) - len(series),
                expected=len(self.cases["training"]),
                strategy_root=snapshot.root,
                metric_root=metric.root,
            )
