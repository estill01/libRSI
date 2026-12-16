"""Reconcile saved comparisons with exact learning measurements before display."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from ..application import (
    VERIFY_APPLICATION_ACTION_KIND,
    ApplicationVerification,
    verification_from_result,
    verification_input_from_action,
)
from ..comparison import CandidateAssessment, SelectionDecision
from ..facade.learning_history import LearningAttempt, _metrics
from ..facade.learning_inputs import _records
from ..facade.learning_records import TaskMeasurement, bound_measurement
from ..improvement import ImprovementResult
from ..investigation import InvestigationResult
from ..records import Observation, TargetSnapshot
from ..rsi import (
    FORWARD_SHADOW_ACTION_KIND,
    HISTORICAL_EVALUATION_ACTION_KIND,
    RSIResult,
    evaluation_command_from_action,
)
from ..runtime import ActionResult
from ._learning_reader import PassReader
from .contracts import Document, require

_GATES = {
    "historical": HISTORICAL_EVALUATION_ACTION_KIND,
    "forward-shadow": FORWARD_SHADOW_ACTION_KIND,
    "verification": VERIFY_APPLICATION_ACTION_KIND,
}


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
        self.incomplete: dict[str, Document] = {}
        self._pairs: dict[str, set[tuple[str, str]]] = {name: set() for name in _GATES}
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
        self._remaining()
        self.repeated_cases = len(self._pairs["forward-shadow"] & self._pairs["verification"])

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

    def _receipt(
        self, stage: str, key: str, snapshot: TargetSnapshot, case: Observation
    ) -> Observation:
        return bound_measurement(
            self.reader.cached(self.attempt.pass_id, key),
            inputs=self.attempt.inputs,
            snapshot=snapshot,
            case=case,
            adapter_id=self.config["adapter_id"],
            stage=stage,
            source="learning",
        )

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
        for trial in batch.results:
            snapshot = self.baseline if trial.trial.role == "baseline" else candidate
            case = rows[trial.trial.index]
            key = f"measure:{stage}:{snapshot.root}:{case.root}"
            record = self._receipt(stage, key, snapshot, case)
            require(record.kind == "learning.measurement", "Failed measurement in comparison")
            scores = self.values(record)
            require(
                len(trial.observations) == 1
                and trial.observations[0].source_refs == (trial.trial.ref, record.ref)
                and trial.observations[0].value == record.value["value"]
                and {m.metric: m.value for m in trial.measurements} == scores,
                "Comparison differs from measured results",
            )
            self.measurements.setdefault(stage, set()).add(key)
        if stage != "training":
            require(len(self.measurements[stage]) == 2 * len(rows), "Unpaired measurements")
            self._pairs[stage].update((candidate.root, case.root) for case in rows)

    def _gate_candidate(self, stage: str) -> TargetSnapshot:
        """Recover the actual pending or completed action when no assessment was saved."""
        suffix = "activation:application" if stage == "verification" else "governance"
        state = self.reader.runs[f"{self.attempt.pass_id}:{suffix}"]
        (action,) = (a for a in state.actions if a.kind == _GATES[stage])
        if stage == "verification":
            receipt = verification_input_from_action(action)
            request, baseline = receipt.request, receipt.prior_snapshot
            candidate = receipt.produced_snapshot
        else:
            command = evaluation_command_from_action(action)
            request, baseline = command.request, command.baseline
            candidate = command.candidate.snapshot
        require(
            request == state.run.intent
            and baseline == self.baseline
            and candidate.root in self.groups,
            "Different learning gate",
        )
        return candidate

    def _remaining(self) -> None:
        """Account for each durable slot once, including a failed or interrupted gate."""
        records = self.reader.state["passes"][self.attempt.pass_id]["records"]
        remaining = {key for key in records if key.startswith("measure:")}
        # attempt() already validated training calls, including proposals that
        # never reached screening. Completed gates were checked against trials.
        remaining.difference_update(
            f"measure:training:{root}:{case.root}" for root, case in self.training
        )
        for stage in _GATES:
            if stage not in self.measurements:
                keys = {k for k in remaining if k.startswith(f"measure:{stage}:")}
                if keys:
                    self._partial(stage, keys)
            remaining.difference_update(self.measurements.get(stage, ()))
        require(not remaining, "Unbound measurement in learning pass")
        verification = self.application.verification if self.application else None
        if (
            verification
            and verification.operational_failure
            and self.attempt.inputs.value.get("learning_version") == 3
        ):
            require(
                self.incomplete.get("verification", {}).get("failed") == 1,
                "Missing failed verification measurement",
            )

    def _legacy_failure(self, verification: ApplicationVerification) -> bool:
        """An early host saved an action failure separately from the adapter failure."""
        if self.attempt.inputs.value.get("learning_version") not in (None, 2):
            return False
        key = "action:" + verification.action.root
        prior = self.reader.cached(self.attempt.pass_id, key)
        recovered = self.reader.cached(self.attempt.pass_id, key + ":verification-v2")
        return (
            isinstance(prior, ActionResult)
            and prior.action == verification.action
            and prior.disposition == "failed"
            and prior.failure is not None
            and prior.failure == verification.operational_failure
            and not prior.output_refs
            and not prior.payload
            and isinstance(recovered, ActionResult)
            and verification_from_result(recovered) == verification
        )

    def _partial(self, stage: str, keys: set[str]) -> None:
        candidate = self._gate_candidate(stage)
        rows = self.cases[stage]
        # LearningHost.compare measures the complete baseline first. A failure
        # stops the comparison. Never turn a successful prefix into a verdict.
        saved: set[str] = set()
        failure = None
        for snapshot in (self.baseline, candidate):
            for case in rows:
                if len(saved) == len(keys):
                    break
                key = f"measure:{stage}:{snapshot.root}:{case.root}"
                require(key in keys and failure is None, "Invalid comparison prefix")
                row = self._receipt(stage, key, snapshot, case)
                saved.add(key)
                if row.kind == "learning.measurement-failure":
                    failure = row.value["message"]
                    require(isinstance(failure, str) and bool(failure), "Missing failure reason")
                else:
                    self.values(row)
                    if snapshot == candidate:
                        self._pairs[stage].add((candidate.root, case.root))
        verification = self.application.verification if self.application else None
        recovered = False
        if stage == "verification" and verification and failure is not None:
            recovered = self._legacy_failure(verification)
            require(
                recovered or verification.reason == failure.strip(),
                "Different verification failure",
            )
        self.measurements[stage] = saved
        failed = int(failure is not None)
        self.incomplete[stage] = dict(
            stage="incomplete-comparison",
            phase=stage,
            successful=len(saved) - failed,
            failed=failed,
            expected=len(rows) * 2,
        )
        if recovered:
            self.incomplete[stage]["reconciled"] = True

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
