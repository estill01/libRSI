"""Translate consumer measurements into the existing workflow capability contracts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from statistics import fmean
from typing import Any, Literal

from ..application import (
    APPLY_CANDIDATE_ACTION_KIND,
    application_command_from_action,
    make_application_success,
    make_rollback_success,
    make_verification_result,
    rollback_input_from_action,
    verification_input_from_action,
    verification_inputs,
)
from ..comparison import CandidateTrialBatch
from ..errors import MeasurementStorageError
from ..evaluation import ExperimentEvaluator
from ..identity import digest, thaw
from ..intent import Baseline, EvaluationContract, Guardrail, Objective, StoppingRule
from ..interventions import CandidateSnapshot, InterventionImplementationRequest, InterventionSpec
from ..investigation import (
    INVESTIGATION_EXPERIMENT_ACTION_KIND,
    InvestigationEvidenceBatch,
    InvestigationResult,
    investigation_experiment_request_from_action,
    make_investigation_experiment_result,
    make_investigation_observation_content,
)
from ..reasoning import ReasoningResult, make_reasoning_action_result, reasoning_request_from_action
from ..records import (
    Constraint,
    DecisionRule,
    Evidence,
    Goal,
    Hypothesis,
    Measurement,
    Observation,
    TargetSnapshot,
    record_from_dict,
)
from ..rsi import evaluation_command_from_action, make_evaluation_result
from ..runtime import Action, ActionResult, RuntimeFailure
from .learning_records import (
    LearningAdapter,
    LearningCase,
    LearningPolicy,
    TaskMeasurement,
    bound_measurement,
    stage_fields,
)
from .learning_store import LearningStore
from .learning_telemetry import clock, elapsed


def case_from_record(record: Observation) -> LearningCase:
    if not isinstance(record, Observation) or record.kind != "learning.case":
        raise ValueError("expected an exact learning case")
    case = LearningCase(record.value["case_id"], record.value["payload"])
    if case.record != record:
        raise ValueError("learning case has unexpected data or lineage")
    return case


class _AdapterFailure(RuntimeError):
    """A failed measurement, distinct from an unknown store or execution state."""


class LearningHost:
    """Internal capability adapter; semantic acceptance remains in native policies."""

    def __init__(
        self,
        store: LearningStore,
        inputs: Observation,
        policy: LearningPolicy,
        adapter: LearningAdapter,
    ) -> None:
        self.store, self.inputs, self.policy, self.adapter = store, inputs, policy, adapter
        self.pass_id = inputs.value["pass_id"]
        assert inputs.target_snapshot is not None
        self.baseline = inputs.target_snapshot
        self.training = self._cases("training")
        self.shadow = self._cases("shadow")
        self.verification = self._cases("verification")

    def _cases(self, key: str) -> tuple[LearningCase, ...]:
        return tuple(
            case_from_record(record_from_dict(thaw(value)))  # type: ignore[arg-type]
            for value in self.inputs.value[key]
        )

    def measure(self, snapshot: TargetSnapshot, case: LearningCase, stage: str) -> Observation:
        key = f"measure:{stage}:{snapshot.root}:{case.record.root}"
        expected_refs = (self.inputs.ref, snapshot.ref, case.record.ref)
        cached = self.store.cached(self.pass_id, key)
        if cached is not None:
            cached = bound_measurement(
                cached,
                inputs=self.inputs,
                snapshot=snapshot,
                case=case.record,
                stage=stage,
                adapter_id=self.adapter.adapter_id,
                source="cached",
            )
            if cached.kind == "learning.measurement-failure":
                raise _AdapterFailure(cached.value["message"])
            self._scores(cached)
            return cached
        fields = stage_fields(self.inputs, stage)
        version = self.inputs.value.get("learning_version")
        started = clock()
        try:
            evaluate_stage = getattr(self.adapter, "evaluate_stage", None)
            measured = (
                evaluate_stage(snapshot.state, case, stage=stage)
                if callable(evaluate_stage) and version == 3
                else self.adapter.evaluate(snapshot.state, case)
            )
            if not isinstance(measured, TaskMeasurement):
                raise TypeError("learning adapter must return TaskMeasurement")
            measured.scores(self.policy.metric_ids)
        except MeasurementStorageError:
            # Unknown persistence state requires recovery, not a terminal
            # measurement failure or a change to the active configuration.
            raise
        except Exception as error:
            message = str(error) or type(error).__name__
            if version in (2, 3):
                operation = elapsed(started, scope="adapter-call")
                self.store.remember(
                    self.pass_id,
                    key,
                    Observation(
                        kind="learning.measurement-failure",
                        target_snapshot=snapshot,
                        source_refs=expected_refs,
                        value={
                            "adapter_id": self.adapter.adapter_id,
                            "message": message,
                            **fields,
                            **({"operation": operation} if version == 2 else {}),
                        },
                        metadata={"operation": operation} if version == 3 else {},
                    ),
                )
            if stage == "verification":
                raise _AdapterFailure(message) from error
            raise
        telemetry = (
            {"operation": elapsed(started, scope="adapter-call")} if version in (2, 3) else {}
        )
        observation = Observation(
            kind="learning.measurement",
            value={
                "output": measured.output,
                "value": measured.value,
                "adapter_id": self.adapter.adapter_id,
                **fields,
                **(telemetry if version == 2 else {}),
            },
            metadata=telemetry if version == 3 else {},
            target_snapshot=snapshot,
            source_refs=expected_refs,
        )
        self.store.remember(self.pass_id, key, observation)
        return observation

    def _scores(self, row: Observation) -> Mapping[str, float]:
        measured = TaskMeasurement(row.value["output"], row.value["value"])
        return measured.scores(self.policy.metric_ids)

    def contract(self) -> EvaluationContract:
        goal = Goal(statement=self.policy.objective, target=self.baseline.target)
        rows = [
            self._scores(self.measure(self.baseline, case, "training")) for case in self.training
        ]
        means = {key: fmean(row[key] for row in rows) for key in self.policy.metric_ids}
        constraints = []
        guardrails = []
        for metric, allowance in self.policy.guardrails:
            constraint = Constraint(
                statement=f"Limit regression in {metric.metric_id} to {allowance}",
                target=self.baseline.target,
            )
            constraints.append(constraint)
            guardrails.append(
                Guardrail.create(
                    guardrail_id=f"{self.pass_id}:protect:{metric.metric_id}",
                    metric=metric,
                    constraint=constraint,
                    semantics="no-regression",
                    allowed_regression=allowance,
                )
            )
        return EvaluationContract.create(
            contract_id=f"{self.pass_id}:objective",
            goal=goal,
            baseline=Baseline.create(snapshot=self.baseline, measurements=means),
            objectives=tuple(
                Objective.create(
                    objective_id=f"{self.pass_id}:score"
                    if index == 0
                    else f"{self.pass_id}:score:{metric.metric_id}",
                    metric=metric,
                    semantics="maximize" if metric.direction == "increase" else "minimize",
                    goal=goal,
                    minimum_effect=minimum,
                )
                for index, (metric, minimum) in enumerate(self.policy.objectives)
            ),
            constraints=constraints,
            guardrails=guardrails,
            stopping_rules=(
                StoppingRule(
                    rule_id="sufficient-improvement",
                    kind="criteria-sufficient",
                    condition="Stop after a candidate meets the measured criterion",
                ),
            ),
        )

    def reason(self, action: Action) -> ActionResult:
        request = reasoning_request_from_action(action)
        return make_reasoning_action_result(
            action=action,
            result=ReasoningResult.propose(
                request=request,
                content=make_investigation_observation_content(
                    request,
                    measurements=self.policy.metric_ids,
                ),
            ),
        )

    def experiment(self, action: Action) -> ActionResult:
        if action.kind != INVESTIGATION_EXPERIMENT_ACTION_KIND:
            command = evaluation_command_from_action(action)
            return make_evaluation_result(
                action=action,
                batch=self.compare(command.contract, command.candidate, command.stage),
            )
        request = investigation_experiment_request_from_action(action)
        hypothesis = request.branch.hypothesis
        candidate = self.store.snapshot(hypothesis.causal_model["configuration"])
        evidence = []
        for case in self.training:
            before = self.measure(self.baseline, case, "training")
            after = self.measure(candidate, case, "training")
            old, new = self._scores(before), self._scores(after)
            # Investigation identifies a signal worth testing. Comparative
            # selection must still meet every objective and guardrail jointly.
            favorable = any(
                new[m.metric_id] > old[m.metric_id]
                if m.direction == "increase"
                else new[m.metric_id] < old[m.metric_id]
                for m, _ in self.policy.objectives
            )
            tie = self.inputs.value.get("learning_version") == 3 and all(
                old[m.metric_id] == new[m.metric_id] for m, _ in self.policy.objectives
            )
            evidence.append(
                Evidence(
                    evidence_type="support" if favorable else "null" if tie else "counterexample",
                    data={
                        "case": case.case_id,
                        "baseline": before.value["value"],
                        "candidate": after.value["value"],
                    },
                    subject_refs=(hypothesis.ref,),
                    source_refs=(request.experiment.ref,),
                    lineage=(request.experiment.ref, before.ref, after.ref),
                    target_snapshot=self.baseline,
                    weight=0 if tie else 1,
                )
            )
        return make_investigation_experiment_result(
            action=action,
            batch=InvestigationEvidenceBatch.collected(request=request, evidence=evidence),
        )

    def candidates(self, investigation: InvestigationResult) -> tuple[CandidateSnapshot, ...]:
        candidates = []
        for branch in investigation.branches:
            if branch.status != "supported":
                continue
            snapshot = self.store.snapshot(branch.hypothesis.causal_model["configuration"])
            intervention = InterventionSpec.create(
                intervention_id=f"{self.pass_id}:{snapshot.root}",
                baseline=self.baseline,
                kind="strategy-configuration",
                specification=snapshot.state,
                rationale=(branch.hypothesis.statement,),
                supporting_refs=(branch.hypothesis.ref,),
                evidence=tuple(item for item in branch.evidence if item.evidence_type == "support"),
                expected_effects={m.metric_id: m.direction for m, _ in self.policy.objectives},
                risks=("A strategy may not generalize to held-out tasks",),
                constraints=(),
                validation_plan={"historical": True, "forward_shadow": True, "verify": True},
                rollback_expectations={"snapshot": self.baseline.root},
            )
            candidates.append(
                CandidateSnapshot.prepared(
                    request=InterventionImplementationRequest.for_intervention(
                        intervention,
                        candidate_id=f"{self.pass_id}:{snapshot.root}",
                    ),
                    snapshot=snapshot,
                )
            )
        return tuple(candidates)

    def compare(
        self,
        contract: EvaluationContract,
        candidate: CandidateSnapshot,
        stage: str,
        *,
        verification_action: Action | None = None,
    ) -> CandidateTrialBatch:
        cases: Sequence[LearningCase] = {
            "training": self.training,
            "historical": self.training,
            "forward-shadow": self.shadow,
            "verification": self.verification,
        }[stage]
        evaluator = ExperimentEvaluator()
        inputs = {} if verification_action is None else verification_inputs(verification_action)
        validity: dict[str, Any] = {"require_all_metrics": True}
        if self.policy.paired:
            inputs.update(
                workload_id=digest([case.record.root for case in cases]),
                scorer_id=digest([self.adapter.adapter_id, *[m.root for m in self.policy.metrics]]),
            )
            validity["pairs"] = [
                {
                    "pair_id": case.record.root,
                    "cluster_id": (
                        case.record.root
                        if self.policy.group_key is None
                        else digest(case.payload[self.policy.group_key])
                    ),
                }
                for case in cases
            ]
        experiment = evaluator.design(
            experiment_id=f"{self.pass_id}:{stage}:{candidate.snapshot.root}",
            subject=Hypothesis(
                statement="The proposed strategy improves the configured objective",
                target=self.baseline.target,
                lineage=(candidate.ref, contract.ref),
            ),
            kind="controlled-strategy-comparison",
            metrics=self.policy.metrics,
            decision_rules=tuple(
                DecisionRule(
                    metric=metric.ref,
                    kind="baseline_delta",
                    minimum_effect=minimum,
                    required_valid_trials=2,
                )
                for metric, minimum in self.policy.objectives
            ),
            baseline_snapshot=self.baseline,
            candidate_snapshot=candidate.snapshot,
            repetitions=len(cases),
            seeds=tuple(range(len(cases))),
            validity_requirements=validity,
            inputs=inputs,
        )
        results = []
        roles: tuple[Literal["baseline", "candidate"], ...] = ("baseline", "candidate")
        for role in roles:
            snapshot = self.baseline if role == "baseline" else candidate.snapshot
            for index, case in enumerate(cases):
                measured = self.measure(snapshot, case, stage)
                trial = evaluator.prepare_trial(experiment, index=index, role=role)
                observation = Observation(
                    kind="learning.trial",
                    value=measured.value["value"],
                    target_snapshot=snapshot,
                    source_refs=(trial.ref, measured.ref),
                )
                scores = self._scores(measured)
                measurements = tuple(
                    Measurement(
                        metric=metric.metric_id,
                        metric_ref=metric.ref,
                        value=scores[metric.metric_id],
                        unit=metric.unit,
                        target_snapshot=snapshot,
                        observation_refs=(observation.ref,),
                    )
                    for metric in self.policy.metrics
                )
                results.append(
                    evaluator.record_result(
                        experiment,
                        trial=trial,
                        disposition="valid",
                        observations=(observation,),
                        measurements=measurements,
                    )
                )
        return CandidateTrialBatch.create(
            contract=contract,
            candidate=candidate,
            experiment=experiment,
            results=results,
        )

    def apply(self, action: Action) -> ActionResult:
        if action.kind == APPLY_CANDIDATE_ACTION_KIND:
            command = application_command_from_action(action)
            if command.governance_authority is None:
                raise ValueError(
                    "adaptive strategy activation requires native self-change approval"
                )
            # Resumed actions may have reused every proposal and measurement.
            # Recheck the live host registration before changing the profile.
            state = command.candidate.snapshot.state
            guard = getattr(self.adapter, "_application_guard", None)
            with guard(state) if guard else nullcontext():
                self.adapter.validate_configuration(state)
                observed = self.store.apply_snapshot(
                    expected=command.prior_snapshot,
                    replacement=command.candidate.snapshot,
                    effect_root=action.root,
                )
            return make_application_success(action=action, produced_snapshot=observed)
        application, _ = rollback_input_from_action(action)
        restored = self.store.apply_snapshot(
            expected=application.produced_snapshot,
            replacement=application.prior_snapshot,
            effect_root=action.root,
        )
        return make_rollback_success(action=action, restored_snapshot=restored)

    def verify(self, action: Action) -> ActionResult:
        application = verification_input_from_action(action)
        command = application_command_from_action(application.action)
        observed = self.store.active
        if observed != application.produced_snapshot:
            raise ValueError("cannot verify a drifted applied strategy")
        actual = CandidateSnapshot.prepared(request=command.candidate.request, snapshot=observed)
        failure = None
        batch = None
        try:
            batch = self.compare(
                command.contract, actual, "verification", verification_action=action
            )
        except _AdapterFailure as error:
            failure = RuntimeFailure(
                classification="execution", message=str(error), retryable=False
            )
        if self.store.active != observed:
            raise ValueError("applied strategy changed during verification")
        return make_verification_result(
            action=action,
            observed_snapshot=observed,
            batch=batch,
            operational_failure=failure,
        )
