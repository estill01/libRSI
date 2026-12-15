"""Measure fresh cohorts and bridge finalists to native self-change governance."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import fmean
from typing import Any

from ..comparison import CandidateReview
from ..errors import MeasurementStorageError
from ..facade import AdaptiveLoop, LearningCase, LearningPolicy, LearningResult, TaskMeasurement
from ..identity import FrozenMap, digest
from ..local import LocalLearningStore
from ..reasoning import ReasoningRequest, ReasoningResult
from ..records import Metric
from ..resources import Ledger
from ..rsi import make_review_result, review_command_from_action
from ..runtime import Action, ActionResult
from .calibration import CalibratedEvaluator
from .contracts import Config, Evaluator, Request, invoke
from .journal import Journal


@dataclass
class Survey:
    request: Request
    journal: Journal
    evaluator: Evaluator

    adapter_id: str = field(init=False)

    def __post_init__(self) -> None:
        self.adapter_id = digest(
            [
                self.request.target.root,
                self.request.scorer,
                self.request.objective.root,
                self.request.calibration,
                *([digest(self.request.frequencies)] if self.request.frequencies else []),
            ]
        )

    def validate_configuration(self, configuration: Config) -> None:
        self.request.target.domain.validate(configuration)

    def sample(self, config: Config, case: Any, ledger: Ledger, *, development: bool) -> FrozenMap:
        """Execute a case after the case or selector journal durably authorizes it."""
        actual = self.request.target.execute(config, case, ledger)
        if development and isinstance(self.evaluator, CalibratedEvaluator):
            return self.evaluator.development(actual, case, ledger=ledger)
        return self.request.objective.measure(invoke(self.evaluator, actual, case, ledger))

    def measure(self, config: Config, case: Any, stage: str) -> FrozenMap:
        journal = self.journal
        key = digest([stage, config, case])
        row = journal.measurement(key)
        if row is None:
            account = journal.ledger.child(stage)
            if stage != "development":
                account.charge(evaluations=1, operation_id=digest(["batch", stage, config]))
            journal.issue(stage, key)
            row = self.sample(config, case, account, development=stage == "development")
            journal.record(key, row)
        return row

    def cohort(self, config: Config, stage: str) -> list[FrozenMap]:
        return [self.measure(config, case, stage) for case in getattr(self.request, stage)]

    def secondary_regresses(
        self, baseline: Sequence[FrozenMap], candidate: Sequence[FrozenMap]
    ) -> bool:
        """Screen directional point estimates on development observations only."""
        if self.journal.secondary_losses is None:
            return False
        goal = self.request.objective
        # A selector problem represents one independent development example.
        # The full cohort must give equal weight to the groups used in review.
        groups = self.request.groups(self.request.development) if len(candidate) > 1 else ()
        for name in goal.priorities[1:]:
            changes: dict[str | int, list[float]] = {}
            for i, (old, new) in enumerate(zip(baseline, candidate, strict=True)):
                key = groups[i] if groups else i
                changes.setdefault(key, []).append(new[name] - old[name])
            if goal.direction(name) * fmean(fmean(v) for v in changes.values()) < 0:
                return True
        return False

    def selector_scores(self, baseline: FrozenMap, candidate: FrozenMap) -> tuple[float, ...]:
        """The downstream selector earns no gain for a protected regression."""
        row = baseline if self.secondary_regresses([baseline], [candidate]) else candidate
        return self.request.objective.scores([row])

    def expose(self, stage: str, candidates: Sequence[Config]) -> None:
        ledger = self.journal.evidence
        ledger.seal(stage, candidates=[digest(c) for c in candidates], scorer=self.adapter_id)
        ledger.expose(stage, "independent-evaluator", purpose="assessment")
        self.journal.save()

    def compare(self, candidate: Config, stage: str) -> dict[str, Any]:
        baseline = self.journal.baseline
        self.expose(stage, [baseline, candidate])
        return self.request.objective.compare(
            self.cohort(baseline, stage),
            self.cohort(candidate, stage),
            groups=self.request.groups(getattr(self.request, stage)),
            frequencies=self.request.frequencies[stage] if self.request.frequencies else None,
        )

    def evaluate(self, configuration: Config, case: LearningCase) -> TaskMeasurement:
        # Ordinary tasks here are the saved development measurements.
        return self.evaluate_stage(configuration, case, stage="development")

    def evaluate_stage(
        self, configuration: Config, case: LearningCase, *, stage: str
    ) -> TaskMeasurement:
        row = self.measure(configuration, case.payload["input"], stage)
        goal = self.request.objective
        scores = {name: row[name] for name in goal.priorities}
        # An unmet absolute threshold can never be traded for a better mean.
        # A zero reference makes even one failing candidate case a regression.
        # Python mappings equate distinct search choices such as False and 0.
        if goal.constraints:
            scores[_PROTECTED] = (
                0
                if digest(configuration) == digest(self.journal.baseline)
                else int(bool(goal.violations(row)))
            )
        return TaskMeasurement(row, next(iter(scores.values())) if len(scores) == 1 else scores)

    def cases(self, stage: str) -> tuple[LearningCase, ...]:
        raw = getattr(self.request, stage)
        groups = self.request.groups(raw)
        return tuple(
            LearningCase(digest(row), {"input": row, **({"cluster": groups[i]} if groups else {})})
            for i, row in enumerate(raw)
        )


_PROTECTED = "protected:violations"
_REVIEWER = "independent-measurement-review-v1"


@dataclass(frozen=True)
class _Finalists:
    points: tuple[FrozenMap, ...]
    metric: Metric

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        return ReasoningResult.propose(
            request=request,
            content={
                "hypotheses": [
                    {
                        "statement": f"Test development finalist {digest(point)}",
                        "causal_model": {"configuration": point},
                        "predictions": [{self.metric.metric_id: self.metric.direction}],
                        "confidence": 0.5,
                    }
                    for point in self.points
                ]
            },
        )


@dataclass(frozen=True)
class _IndependentReview:
    """Run a fixed, non-tunable comparison on the sealed shadow cohort."""

    survey: Survey
    allowed: frozenset[str]

    def review(self, action: Action) -> ActionResult:
        command = review_command_from_action(action)
        config = command.candidate.snapshot.state
        request = self.survey.request
        rows = self.survey.cases("qualification")

        def measured(point: Config) -> list[FrozenMap]:
            samples = []
            for row in rows:
                key = digest(["forward-shadow", point, row.payload["input"]])
                value = self.survey.journal.measurement(key)
                if value is None:
                    raise MeasurementStorageError("missing sealed shadow measurement")
                samples.append(value)
            return samples

        allowed = digest(config) in self.allowed and command.candidate_author_id != _REVIEWER
        review = request.objective.compare(
            measured(self.survey.journal.baseline),
            measured(config),
            comparisons=len(self.allowed),
            groups=request.groups(request.qualification),
        )
        passed = allowed and command.evaluation.disposition == "passed" and review["accepted"]
        return make_review_result(
            action=action,
            review=CandidateReview(
                review_id=action.action_id + ":independent",
                reviewer_id=_REVIEWER,
                candidate=command.candidate,
                experiment=command.experiment,
                evaluation=command.evaluation,
                disposition="accepted" if passed else "rejected",
                findings=(
                    "Independent matched evidence meets the protected objective"
                    if passed
                    else "The sealed comparison did not meet the protected objective",
                ),
                lineage=(command.candidate.ref, command.experiment.ref, command.evaluation.ref),
            ),
        )


def govern(survey: Survey, points: tuple[FrozenMap, ...]) -> tuple[LearningResult, FrozenMap]:
    request = survey.request
    goal = request.objective
    journal = survey.journal
    assert request.automatic and len(points) == 2
    finalists = [journal.baseline, *points]
    survey.expose("qualification", finalists)
    if request.verification:
        survey.expose("verification", finalists)
    metrics = tuple(
        Metric(
            metric_id=k,
            direction="increase" if goal.direction(k) > 0 else "decrease",
            unit="score",
            role="objective",
        )
        for k in goal.priorities
    )
    guard = Metric(metric_id=_PROTECTED, direction="decrease", role="guardrail", unit="violations")
    sizes = [len(request.development), len(request.qualification), len(request.verification)]
    change_class = {
        "search-selector": "selection-policy",
        "search-strategy": "search-policy",
        "allocation": "resource-allocation",
        "experiment-design": "experiment-planner",
        "evaluator": "aggregation-policy",
    }.get(request.target.component or "", "reasoner")
    policy = LearningPolicy(
        objective=goal.description or f"Improve {metrics[0].metric_id} on {request.target.name}",
        metric=metrics[0],
        minimum_effect=goal.minimum_effect,
        paired=True,
        alpha=goal.alpha,
        additional_objectives=tuple((m, 0.0) for m in metrics[1:]),
        change_class=change_class,
        guardrails=((guard, 0.0),) if goal.constraints else (),
        objective_priorities=tuple(goal.priorities),
        group_key="cluster" if request.group_key else None,
        max_cases=max(sizes),
        max_feedback=sizes[0],
        max_candidates=2,
    )
    with LocalLearningStore(
        journal.directory / "native",
        profile_id=request.target.name,
        initial_configuration=journal.baseline,
        compress=True,
    ) as store:
        engine = AdaptiveLoop(
            store,
            adapter=survey,
            proposer=_Finalists(points, metrics[0]),
            proposer_id="search:" + digest(points),
            reviewer_id=_REVIEWER,
            policy=policy,
            reviewer=_IndependentReview(survey, frozenset(digest(p) for p in points)),
        )
        for example in survey.cases("development"):
            engine.run_task(example)
        result = engine.learn(
            journal.run_id,
            shadow_cases=survey.cases("qualification"),
            verification_cases=survey.cases("verification") or None,
            activate=True,
        )
        if result is None:
            raise RuntimeError("frozen development evidence did not reach the native gate")
        return result, engine.history(limit=1)[0].report()
