"""Bounded native history and a deliberately separate proposer-safe projection."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from ..comparison import CandidateAssessment
from ..identity import FrozenMap, thaw
from ..improvement import ImprovementResult
from ..reasoning import REASONING_ACTION_KIND, ReasoningResult, reasoning_result_from_action_result
from ..records import Metric, Observation, record_from_dict
from ..rsi import RSIResult
from ..runtime import ActionResult
from .learning_host import case_from_record
from .learning_reasoning import check_model_receipt, dispatch_marker, usage_scope
from .learning_records import (
    STAGE_BINDING,
    TaskMeasurement,
    binds_stage,
    bound_measurement,
    metric_binding,
)
from .learning_requests import proposal_request, reasoning_run, reflection_request
from .learning_results import LearningResult, LearningTerminal, learning_result
from .learning_store import LearningReader, LearningStore


def _metrics(policy: Mapping[str, Any]) -> tuple[Metric, ...]:
    entries = [policy["metric"]]
    for name in ("additional_objectives", "guardrails"):
        entries.extend(row[0] for row in policy.get(name, ()))
    metrics = []
    for entry in entries:
        metric = record_from_dict(thaw(entry))
        if not isinstance(metric, Metric):
            raise ValueError("learning history requires metric definitions")
        metrics.append(metric)
    return tuple(metrics)


def ordered_inputs(store: LearningStore) -> tuple[Observation, ...]:
    """Legacy order is unknown; new passes carry an explicit logical sequence."""
    rows: list[Observation] = []
    sequences: set[int] = set()
    ids = store.pass_ids
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate learning pass identity")
    for pass_id in ids:
        inputs = store.pass_input(pass_id)
        if (
            not isinstance(inputs, Observation)
            or inputs.kind != "learning.pass"
            or inputs.value["pass_id"] != pass_id
            or inputs.target_snapshot is None
            or inputs.target_snapshot.target != store.target
        ):
            raise ValueError("learning history input belongs to another pass or profile")
        sequence = inputs.value.get("sequence")
        version = inputs.value.get("learning_version")
        if version is not None and (type(version) is not int or version not in (2, 3)):
            raise ValueError("unsupported learning history version")
        if version is not None or "sequence" in inputs.value:
            if type(sequence) is not int or sequence <= 0 or sequence in sequences:
                raise ValueError("learning history sequence is invalid or ambiguous")
            sequences.add(sequence)
        rows.append(inputs)
    return tuple(
        sorted(rows, key=lambda item: (item.value.get("sequence", 0), item.value["pass_id"]))
    )


@dataclass(frozen=True)
class LearningAttempt:
    """Operator view; native results/operations can contain held-out material.

    Only ``feedback`` is intended for proposal context. Historical success never
    asserts that this revision is still active. Legacy missing costs are unknown.
    """

    inputs: Observation
    result: LearningResult | None
    proposal: ReasoningResult | None
    reflection: ReasoningResult | None
    operations: tuple[ActionResult, ...]
    measurements: tuple[Observation, ...]

    @property
    def pass_id(self) -> str:
        return self.inputs.value["pass_id"]

    @property
    def sequence(self) -> int | None:
        return self.inputs.value.get("sequence")

    @property
    def disposition(self) -> str:
        return "pending" if self.result is None else self.result.disposition

    def _reasoning_metadata(self, key: str) -> list[Any]:
        # Only the direct reflection and proposal calls own these charges.
        # Enclosing workflow actions can include the same work.
        return [
            op.metadata[key]
            for op in self.operations
            if op.action.kind == REASONING_ACTION_KIND and key in op.metadata
        ]

    def report(self) -> FrozenMap:
        """Read-only operator evidence. Never include this projection in proposals.

        ``planned_repeated_cases`` and its legacy alias ``repeated_cases`` count
        overlap of the requested panels. They cannot establish execution.
        See native pass evidence for saved comparisons and interrupted calls.
        """
        accounts = []
        consultations = self._reasoning_metadata("intelligence_receipt")
        index = 0
        for operation in self.operations:
            if operation.action.kind != REASONING_ACTION_KIND:
                continue
            recorded = "reasoning_usage" in operation.metadata
            accounts.append(
                dict(
                    request_root=operation.action.input_refs[0].root,
                    scope=usage_scope(operation),
                    calls=operation.resource_usage.get("calls"),
                    usage_index=index if recorded else None,
                )
            )
            index += int(recorded)
        native = self.result.native if self.result else None
        stages: list[dict[str, Any]] = []
        application = None
        review = None
        improvement = native.request.improvement if isinstance(native, RSIResult) else native
        if isinstance(improvement, ImprovementResult):
            for iteration in improvement.iterations:
                for assessment in iteration.selection.assessments:
                    stages.extend(_criteria("training", assessment))
        if isinstance(native, RSIResult):
            for gate in (native.governance.historical, native.governance.forward_shadow):
                if gate is not None:
                    stages.extend(_criteria(gate.stage, gate.assessment))
            if native.governance.independent_review is not None:
                review = native.governance.independent_review.reason
            application = native.application
        verification = application.verification if application else None
        if verification and verification.assessment:
            stages.extend(_criteria("verification", verification.assessment))
        configuration = self.inputs.value["configuration"]
        shadow = {row["root"] for row in self.inputs.value["shadow"]}
        planned = sum(row["root"] in shadow for row in self.inputs.value["verification"])
        return FrozenMap(
            {
                "pass_id": self.pass_id,
                "decision": self.disposition,
                "criteria": stages,
                "review": review,
                "verification_mode": configuration.get("verification_mode", "legacy"),
                "measurement_binding": STAGE_BINDING if binds_stage(self.inputs) else "legacy",
                "planned_repeated_cases": planned,
                "repeated_cases": planned,
                "verification": None if verification is None else verification.disposition,
                "reason": verification.reason if verification else review or self.disposition,
                "activation_requested": configuration["activate"],
                "active_changed": None
                if self.result is None
                else self.inputs.target_snapshot != self.result.strategy_after,
                "rolled_back": application is not None and application.rollback is not None,
                "reasoning_accounts": accounts,
                "reasoning_usage": self._reasoning_metadata("reasoning_usage"),
                "model_receipts": self._reasoning_metadata("model_receipt"),
                **({"intelligence_receipts": consultations} if consultations else {}),
                "historical_only": True,
            }
        )

    @property
    def feedback(self) -> Observation:
        """Training-only data and safe disposition codes; no terminal-tree dump."""
        baseline = self.inputs.target_snapshot
        assert baseline is not None
        configuration = self.inputs.value["configuration"]
        cases = {
            record_from_dict(thaw(value)).ref: case_from_record(
                cast(Observation, record_from_dict(thaw(value)))
            )
            for value in self.inputs.value["training"]
        }
        metrics = _metrics(configuration["policy"])
        trials = []
        for observation in self.measurements:
            case = cases[observation.source_refs[2]]
            snapshot = observation.target_snapshot
            assert snapshot is not None
            row = {
                "case_id": case.case_id,
                "case": case.payload,
                "configuration": snapshot.state,
                "strategy_root": snapshot.root,
                "measurement_root": observation.root,
                "status": "measured" if observation.kind == "learning.measurement" else "failed",
            }
            if observation.kind == "learning.measurement":
                row.update(output=observation.value["output"], value=observation.value["value"])
            # Error/review messages may quote held-out data. Never forward them.
            trials.append(row)
        refs = [self.inputs.ref]
        if self.result is not None:
            refs.append(self.result.native.ref)
        if self.proposal is not None:
            refs.append(self.proposal.ref)
        refs.extend(item.ref for item in self.measurements)
        return Observation(
            kind="learning.attempt-feedback",
            target_snapshot=baseline,
            value={
                "pass_id": self.pass_id,
                "sequence": self.sequence,
                "disposition": self.disposition,
                "adapter_id": configuration["adapter_id"],
                "proposer_id": configuration["proposer_id"],
                **(
                    metric_binding(metrics)
                    if len(metrics) > 1
                    else {"metric_root": metrics[0].root}
                ),
                "objective": configuration["policy"]["objective"],
                "baseline_configuration": baseline.state,
                "hypotheses": () if self.proposal is None else self.proposal.content["hypotheses"],
                "trials": trials,
                "failure_classes": sorted(
                    {item.failure.classification for item in self.operations if item.failure}
                ),
                "reasoning_usage": self._reasoning_metadata("reasoning_usage"),
                "historical_only": True,
            },
            source_refs=tuple(refs),
        )


def attempt(store: LearningReader, inputs: Observation) -> LearningAttempt:
    pass_id = inputs.value["pass_id"]
    baseline = inputs.target_snapshot
    assert baseline is not None
    native = store.cached(pass_id, "result")
    result = (
        None if native is None else learning_result(store, inputs, cast(LearningTerminal, native))
    )
    proposal = None
    reflection = None
    operations: list[ActionResult] = []
    # These are the existing facade's canonical bounded run identities, not a
    # new runtime registry. Missing native submission proves neither success nor
    # absence of a host effect interrupted before submission.
    for suffix in (
        "reflection",
        "ideas",
        "investigate",
        "improvement",
        "governance",
        "activation:application",
    ):
        state = store.runtime.resume(f"{pass_id}:{suffix}")
        if state is None:
            continue
        if state.run.run_id != f"{pass_id}:{suffix}" or state.run.target_snapshot != baseline:
            raise ValueError("learning operation belongs to another baseline")
        if suffix in {"ideas", "reflection"}:
            request = (
                reflection_request(inputs)
                if suffix == "reflection"
                else proposal_request(inputs, reflection)
            )
            if request is None or state.run != reasoning_run(request):
                raise ValueError("historical proposal run does not match its frozen inputs")
            for operation in state.results:
                check_model_receipt(operation, request)
                if "reasoning_usage_scope" in operation.metadata:
                    key, marker = dispatch_marker(inputs, operation.action, request.kind)
                    if store.cached(pass_id, key) != marker:
                        raise ValueError("reasoning account lacks its dispatch binding")
        operations.extend(state.results)
        if (
            suffix == "reflection"
            and state.results
            and state.results[-1].disposition == "succeeded"
        ):
            reflection = reasoning_result_from_action_result(state.results[-1])
            if reflection.request != reflection_request(inputs):
                raise ValueError("historical reflection belongs to another request")
        if suffix == "ideas" and state.results and state.results[-1].disposition == "succeeded":
            proposal = reasoning_result_from_action_result(state.results[-1])
            if proposal.request != proposal_request(inputs, reflection):
                raise ValueError("historical proposal belongs to another request")
    snapshots = {baseline.root: baseline}
    if proposal is not None:
        hypotheses = proposal.content["hypotheses"]
        maximum = inputs.value["configuration"]["policy"]["max_candidates"]
        if not 2 <= len(hypotheses) <= maximum:
            raise ValueError("historical proposal exceeds its candidate allowance")
        roots = set()
        for hypothesis in hypotheses:
            if set(hypothesis["causal_model"]) != {"configuration"}:
                raise ValueError("historical proposal must contain only configuration")
            snapshot = store.snapshot(hypothesis["causal_model"]["configuration"])
            if snapshot == baseline or snapshot.root in roots:
                raise ValueError("historical proposals must be distinct baseline revisions")
            roots.add(snapshot.root)
            snapshots[snapshot.root] = snapshot
    measurements = []
    ids = tuple(m.metric_id for m in _metrics(inputs.value["configuration"]["policy"]))
    for value in inputs.value["training"]:
        case = case_from_record(cast(Observation, record_from_dict(thaw(value))))
        for snapshot in snapshots.values():
            key = f"measure:training:{snapshot.root}:{case.record.root}"
            row = store.cached(pass_id, key)
            if row is None:
                continue
            row = bound_measurement(
                row,
                inputs=inputs,
                snapshot=snapshot,
                case=case.record,
                stage="training",
                adapter_id=inputs.value["configuration"]["adapter_id"],
                source="historical",
            )
            if row.kind == "learning.measurement":
                TaskMeasurement(row.value["output"], row.value["value"]).scores(ids)
            measurements.append(row)
    return LearningAttempt(
        inputs, result, proposal, reflection, tuple(operations), tuple(measurements)
    )


def history(store: LearningStore, *, limit: int = 2) -> tuple[LearningAttempt, ...]:
    if type(limit) is not int or limit < 0:
        raise ValueError("history limit must be a nonnegative integer")
    if limit == 0:
        return ()
    return tuple(attempt(store, inputs) for inputs in ordered_inputs(store)[-limit:])


def _criteria(stage: str, assessment: CandidateAssessment) -> list[dict[str, Any]]:
    batch = assessment.batch
    thresholds = {item.metric.metric_id: item.minimum_effect for item in batch.contract.objectives}
    thresholds.update(
        {item.metric.metric_id: -item.allowed_regression for item in batch.contract.guardrails}
    )
    rows = []
    for criterion in assessment.criteria:
        metric = criterion.metric_id
        scores: dict[str, dict[int, float]] = {"baseline": {}, "candidate": {}}
        for result in batch.results:
            for measurement in result.measurements:
                if measurement.metric == metric:
                    scores[result.trial.role][result.trial.index] = measurement.value
        direction = next(
            item.direction for item in batch.experiment.metrics if item.metric_id == metric
        )
        sign = 1 if direction == "increase" else -1
        deltas = [
            sign * (scores["candidate"][idx] - scores["baseline"][idx])
            for idx in sorted(scores["baseline"].keys() & scores["candidate"].keys())
        ]
        effect = criterion.favorable_effect
        rows.append(
            {
                "stage": stage,
                "candidate_root": batch.candidate.snapshot.root,
                "metric": metric,
                "baseline": criterion.baseline.estimate if criterion.baseline else None,
                "candidate": criterion.candidate.estimate if criterion.candidate else None,
                "method": effect.method if effect else None,
                "units": effect.sample_count if effect else 0,
                "effect_lower": effect.lower if effect else None,
                "effect_upper": effect.upper if effect else None,
                "threshold": thresholds[metric],
                "deltas": deltas,
                "wins": sum(x > 0 for x in deltas),
                "ties": deltas.count(0),
                "losses": sum(x < 0 for x in deltas),
                "decision": criterion.disposition,
                "reason": criterion.reason,
            }
        )
    return rows
