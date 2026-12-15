"""One explicitly authorized comparison for a native intake improvement action."""

from __future__ import annotations

import math
import operator
from _thread import LockType
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from statistics import fmean
from threading import Lock
from typing import Any, Literal

from ..comparison import CandidateTrialBatch
from ..evaluation import ExperimentEvaluator
from ..experimental import EvidenceLedger
from ..facade.learning_records import LearningCase
from ..identity import FrozenMap, digest
from ..improvement import (
    ImprovementCycleProposal,
    ImprovementRequest,
    cycle_request_from_action,
    make_cycle_failure,
    make_cycle_result,
)
from ..interventions import CandidateSnapshot, InterventionImplementationRequest, InterventionSpec
from ..investigation import (
    InvestigationBranch,
    InvestigationEvidenceBatch,
    investigate,
    investigation_experiment_request_from_action,
    make_investigation_experiment_result,
    make_investigation_observation_content,
)
from ..reasoning import ReasoningResult, make_reasoning_action_result, reasoning_request_from_action
from ..records import (
    DecisionRule,
    Evidence,
    Hypothesis,
    Measurement,
    Metric,
    Observation,
    TargetSnapshot,
)
from ..runtime import Action, ActionResult
from .records import IntakeContext, text

type Measure = Callable[[Mapping[str, Any], LearningCase], Mapping[str, float]]
_COMPARISONS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    ">=": operator.ge,
    ">": operator.gt,
}


def _means(rows: Sequence[FrozenMap]) -> FrozenMap:
    return FrozenMap({name: fmean(row[name] for row in rows) for name in rows[0]})


class _MissingMeasurement(Exception):
    """A failed or malformed host score. Keep callback details outside native records."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IntakeComparison:
    """A single-use ImprovementCycleProvider bound by the host after reviewing a plan.

    One resource unit means one configuration measured on one case. Development
    picks one challenger. Only that challenger and the baseline see qualification.
    """

    request: ImprovementRequest
    context: IntakeContext
    measure: Measure = field(repr=False)
    scorer_id: str
    development_cases: Sequence[LearningCase] = field(repr=False)
    qualification_cases: Sequence[LearningCase] = field(repr=False)
    group_key: str | None = None
    _evidence: EvidenceLedger = field(default_factory=EvidenceLedger, init=False, repr=False)
    _lock: LockType = field(default_factory=Lock, init=False, repr=False)
    _used: bool = field(default=False, init=False, repr=False, compare=False)
    _attempts: int = field(default=0, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if type(self.request) is not ImprovementRequest or type(self.context) is not IntakeContext:
            raise TypeError("bind the exact improvement request and host observation")
        if not callable(self.measure) or text(self.scorer_id, "scorer id") != self.scorer_id:
            raise ValueError("bind a versioned host measurement callback")
        request = self.request
        contract = request.contract
        if (
            request.apply
            or request.governance_requirement is None
            or request.budget.max_iterations != 1
            or request.budget.max_retries != 0
            or request.risk_policy.paired is None
            or request.risk_policy.require_independent_review
            or len(contract.objectives) != 1
        ):
            raise ValueError(
                "use a single proposal-only paired cycle without retries or reviewer actions"
            )
        objective = contract.objectives[0]
        current = next((i for i in self.context.metrics if i.metric == objective.metric), None)
        observed = request.question.context.get("observations")
        if not isinstance(observed, Mapping) or "metrics" not in observed:
            raise ValueError("the request must retain the original intake observations")
        if (
            request.baseline != self.context.snapshot
            or current is None
            or digest(current.to_dict()) not in {digest(item) for item in observed["metrics"]}
            or objective.minimum_effect < current.minimum_effect
            or contract.constraints != self.context.constraints
            or contract.guardrails != self.context.guardrails
            or contract.baseline.measurements
            != {
                objective.metric.metric_id: current.baseline,
                **self.context.guardrail_measurements,
            }
        ):
            raise ValueError("observation and protected intake criteria must still match")
        expected = self.context.alternatives
        proposed = {
            h.causal_model.get("alternative"): h.causal_model.get("configuration")
            for h in request.initial_hypotheses
        }
        if (
            len(proposed) != len(request.initial_hypotheses)
            or digest(proposed) != digest(expected)
            or digest(observed.get("alternatives", {})) != digest(expected)
        ):
            raise ValueError("hypotheses must name the exact registered alternatives")
        for stage in ("development", "qualification"):
            key = stage + "_cases"
            cases = tuple(getattr(self, key))
            if any(type(item) is not LearningCase for item in cases):
                raise TypeError("bind immutable LearningCase records")
            groups = self._groups(cases)
            if len(set(groups)) < max(2, request.risk_policy.minimum_valid_trials) or len(
                set(groups)
            ) != len(cases):
                raise ValueError(
                    "supply one case per independent group and enough groups for evaluation"
                )
            self._evidence.reserve(stage, cases, families=groups)
            object.__setattr__(self, key, cases)

    def _groups(self, cases: Sequence[LearningCase]) -> tuple[str, ...]:
        if self.group_key is None:
            return tuple(case.case_id for case in cases)
        groups = []
        for case in cases:
            group = case.payload.get(self.group_key)
            if type(group) is not str or not group.strip():
                raise ValueError("every case must supply a nonempty independent group id")
            groups.append(group)
        return tuple(groups)

    @property
    def evidence(self) -> FrozenMap:
        """Payload-free split fingerprints, precommitment and access history."""
        return FrozenMap(self._evidence.to_dict())

    @property
    def _metrics(self) -> tuple[Metric, ...]:
        contract = self.request.contract
        return (contract.objectives[0].metric, *(g.metric for g in contract.guardrails))

    @property
    def _maximum(self) -> int:
        return (len(self.context.alternatives) + 1) * len(self.development_cases) + 2 * len(
            self.qualification_cases
        )

    def resource_claim(self, action: Action) -> float:
        cycle = cycle_request_from_action(action)
        n = len(self.context.alternatives)
        if (
            cycle.improvement != self.request
            or action.attempt != 1
            or cycle.directive.iteration != 1
            or cycle.remaining_experiments < n + 1
        ):
            raise ValueError("this comparison is bound to one admitted initial improvement cycle")
        units = self._maximum
        if units > cycle.resource_units_per_attempt:
            raise ValueError("insufficient resource units for independent paired observations")
        return float(units)

    def _read(self, configuration: Mapping[str, Any], case: LearningCase) -> FrozenMap:
        if self._attempts >= self._maximum:
            raise RuntimeError("comparison exhausted its measurement allowance")
        object.__setattr__(self, "_attempts", self._attempts + 1)
        try:
            return self._measurement(self.measure(configuration, case))
        except Exception:
            raise _MissingMeasurement from None

    def _measurement(self, row: Mapping[str, float]) -> FrozenMap:
        if not isinstance(row, Mapping):
            raise ValueError("the scorer must report named measurements")
        values = {}
        for metric in self._metrics:
            value = row.get(metric.metric_id)
            if (
                value is None
                or type(value) not in {int, float}
                or not math.isfinite(value)
                or metric.unit in {"fraction", "probability"}
                and not 0 <= value <= 1
            ):
                raise ValueError("the scorer omitted or misreported a required measurement")
            values[metric.metric_id] = value
        return FrozenMap(values)

    def improve_cycle(self, action: Action) -> ActionResult:
        self.resource_claim(action)
        with self._lock:
            if self._used:
                raise RuntimeError(
                    "this comparison already started, preserve its result and use fresh evidence"
                )
            object.__setattr__(self, "_used", True)
        try:
            return self._compare(action)
        except _MissingMeasurement:
            return make_cycle_failure(
                action=action,
                message="Host measurement failed or omitted a required score",
                retryable=False,
                resource_units=self._attempts,
            )

    def _compare(self, action: Action) -> ActionResult:
        request = self.request
        self._evidence.expose("development", self.scorer_id, purpose="development")
        rows = [self._read(request.baseline.state, case) for case in self.development_cases]
        baseline = _means(rows)
        if baseline != request.contract.baseline.measurements:
            return make_cycle_failure(
                action=action,
                message="Measured development baseline differs from intake",
                retryable=False,
                resource_units=self._attempts,
            )
        host = _Screen(self, rows)
        n = len(request.initial_hypotheses)
        study = investigate(
            question=request.question,
            target_snapshot=request.baseline,
            investigation_id=request.request_id + ":development",
            initial_hypotheses=request.initial_hypotheses,
            max_hypotheses=n,
            max_experiments=n,
            max_redesigns_per_hypothesis=0,
            reasoner=host,
            experimenter=host,
        )
        candidates = [
            branch
            for branch in study.branches
            if branch.status == "supported" and branch.hypothesis.root in host.gains
        ]
        if not candidates:
            return make_cycle_failure(
                action=action,
                message="No supported development alternative for independent comparison",
                retryable=False,
                resource_units=self._attempts,
            )
        selected = min(
            candidates, key=lambda b: (-host.gains[b.hypothesis.root], b.hypothesis.root)
        )
        candidate = self._candidate(selected)
        batch = self._qualify(candidate)
        proposal = ImprovementCycleProposal.create(
            request=cycle_request_from_action(action), investigation=study, batches=(batch,)
        )
        return make_cycle_result(action=action, proposal=proposal, resource_units=self._attempts)

    def _candidate(self, branch: InvestigationBranch) -> CandidateSnapshot:
        hypothesis = branch.hypothesis
        config = self.context.alternatives[hypothesis.causal_model["alternative"]]
        before = self.request.baseline
        metric = self._metrics[0]
        intervention = InterventionSpec.create(
            intervention_id=self.request.request_id + ":choice",
            baseline=before,
            kind="configuration",
            specification=config,
            rationale=(hypothesis.statement,),
            supporting_refs=(hypothesis.ref,),
            evidence=tuple(e for e in branch.evidence if e.evidence_type == "support"),
            expected_effects={metric.metric_id: metric.direction},
            risks=("Development performance may not transfer to new cases",),
            constraints=self.request.contract.constraints,
            validation_plan={
                "independent_pairs": len(self.qualification_cases),
                "scorer": self.scorer_id,
            },
            rollback_expectations={"prior_snapshot": before.root},
        )
        return CandidateSnapshot.prepared(
            request=InterventionImplementationRequest.for_intervention(
                intervention, candidate_id=self.request.request_id + ":challenger"
            ),
            snapshot=TargetSnapshot(target=before.target, revision=digest(config), state=config),
        )

    def _qualify(self, candidate: CandidateSnapshot) -> CandidateTrialBatch:
        cases = self.qualification_cases
        before = self.request.baseline
        contract = self.request.contract
        goal = contract.objectives[0]
        scorer = digest((self.scorer_id, contract.root))
        seal = self._evidence.seal(
            "qualification", candidates=(before.root, candidate.snapshot.root), scorer=scorer
        )
        pairs = [
            {"pair_id": case.record.root, "cluster_id": digest(group)}
            for case, group in zip(cases, self._groups(cases), strict=True)
        ]
        evaluator = ExperimentEvaluator()
        experiment = evaluator.design(
            experiment_id=self.request.request_id + ":qualification",
            subject=Hypothesis(
                statement="The chosen alternative meets the independent criteria",
                target=before.target,
                lineage=(candidate.ref, contract.ref),
            ),
            kind="paired-qualification",
            metrics=self._metrics,
            decision_rules=(
                DecisionRule(
                    metric=goal.metric.ref,
                    kind="baseline_delta",
                    minimum_effect=goal.minimum_effect,
                    required_valid_trials=len(cases),
                ),
            ),
            baseline_snapshot=before,
            candidate_snapshot=candidate.snapshot,
            repetitions=len(cases),
            seeds=tuple(range(len(cases))),
            validity_requirements={"require_all_metrics": True, "pairs": pairs},
            inputs={"workload_id": digest(pairs), "scorer_id": scorer, "seal": seal},
        )
        self._evidence.expose("qualification", self.scorer_id, purpose="assessment")
        roles: tuple[Literal["baseline", "candidate"], ...] = ("baseline", "candidate")
        results = []
        for index, case in enumerate(cases):
            for role in roles:
                snapshot = before if role == "baseline" else candidate.snapshot
                trial = evaluator.prepare_trial(experiment, index=index, role=role)
                measured = self._read(snapshot.state, case)
                observation = Observation(
                    kind="intake.qualification",
                    target_snapshot=snapshot,
                    value=measured,
                    source_refs=(trial.ref, case.record.ref),
                )
                measurements = tuple(
                    Measurement(
                        metric=metric.metric_id,
                        metric_ref=metric.ref,
                        value=measured[metric.metric_id],
                        unit=metric.unit,
                        target_snapshot=snapshot,
                        observation_refs=(observation.ref,),
                    )
                    for metric in self._metrics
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
            contract=contract, candidate=candidate, experiment=experiment, results=results
        )


@dataclass
class _Screen:
    host: IntakeComparison
    before: Sequence[FrozenMap]
    gains: dict[str, float] = field(default_factory=dict)

    def reason(self, action: Action) -> ActionResult:
        task = reasoning_request_from_action(action)
        content = make_investigation_observation_content(
            task, measurements=tuple(metric.metric_id for metric in self.host._metrics)
        )
        return make_reasoning_action_result(
            action=action, result=ReasoningResult.propose(request=task, content=content)
        )

    def _change(self, before: FrozenMap, after: FrozenMap) -> tuple[float, bool]:
        contract = self.host.request.contract
        goal = contract.objectives[0]
        key = goal.metric.metric_id
        gain = (after[key] - before[key]) * (1 if goal.semantics == "maximize" else -1)
        passes = gain >= goal.minimum_effect
        for guard in contract.guardrails:
            item = guard.metric.metric_id
            if guard.semantics == "no-regression":
                change = (after[item] - before[item]) * (
                    1 if guard.metric.direction == "increase" else -1
                )
                passes &= change >= -guard.allowed_regression
            else:
                assert guard.operator and guard.threshold is not None
                passes &= _COMPARISONS[guard.operator](after[item], guard.threshold)
        return gain, passes

    def experiment(self, action: Action) -> ActionResult:
        request = investigation_experiment_request_from_action(action)
        hypothesis = request.branch.hypothesis
        config = self.host.context.alternatives[hypothesis.causal_model["alternative"]]
        cases = self.host.development_cases
        rows = [self.host._read(config, case) for case in cases]
        gain, eligible = self._change(_means(self.before), _means(rows))
        if eligible:
            self.gains[hypothesis.root] = gain
        evidence = []
        for case, before, after in zip(cases, self.before, rows, strict=True):
            _, passes = self._change(before, after)
            evidence.append(
                Evidence(
                    evidence_type="support" if passes else "counterexample",
                    data={
                        "baseline": before,
                        "candidate": after,
                        "scorer_id": self.host.scorer_id,
                        "case_root": case.record.root,
                    },
                    subject_refs=(hypothesis.ref,),
                    source_refs=(request.experiment.ref,),
                    target_snapshot=self.host.request.baseline,
                    weight=1,
                )
            )
        return make_investigation_experiment_result(
            action=action,
            batch=InvestigationEvidenceBatch.collected(request=request, evidence=evidence),
        )
