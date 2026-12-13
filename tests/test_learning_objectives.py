"""Objective vectors through admission, Pareto screening and the real change workflow."""

from dataclasses import replace

import pytest

from librsi import (
    AdaptiveLoop,
    ConcurrentAdaptiveLoop,
    LearningPolicy,
    LocalConcurrentLearningStore,
    LocalLearningStore,
    Metric,
    TaskMeasurement,
)

from .test_adaptive_loop import SHADOW, TRAIN, Ideas, Proposer, Reviewer, case

QUALITY = Metric(metric_id="quality", direction="increase")
COST = Metric(metric_id="cost", direction="decrease", unit="operations")
COVERAGE = Metric(metric_id="coverage", role="guardrail", direction="increase")
POLICY = LearningPolicy(
    objective="Improve quality while reducing effort and retaining coverage",
    metric=QUALITY,
    minimum_effect=1,
    additional_objectives=((COST, 1),),
    guardrails=((COVERAGE, 0),),
)
VERIFY = (case("verify-a", 60, 66), case("verify-b", 80, 85))


class VectorAdapter(Ideas):
    adapter_id = "vectors-v1"

    def evaluate(self, configuration, case):
        offsets = tuple(configuration["offsets"])
        self.calls.append((offsets, case.case_id))
        quality, cost = {(1,): (1, 10), (3, 4): (6, 8), (4,): (4, 6)}[offsets]
        loses = case.case_id.startswith("verify") and offsets == (4,)
        return TaskMeasurement(
            {"offsets": offsets}, {"quality": quality, "cost": cost, "coverage": 0 if loses else 1}
        )


def engine(store, policy=POLICY):
    loop = (
        ConcurrentAdaptiveLoop if isinstance(store, LocalConcurrentLearningStore) else AdaptiveLoop
    )
    return loop(
        store,
        adapter=VectorAdapter(),
        proposer=Proposer(),
        proposer_id="ideas-v1",
        reviewer=Reviewer(),
        reviewer_id="reviewer-v1",
        policy=policy,
    )


def test_vector_contract_validation_and_durable_concurrent_admission(tmp_path):
    for changes in (
        {"additional_objectives": ((QUALITY, 0),)},
        {"additional_objectives": ((COVERAGE, 1),)},
        {"guardrails": ((COVERAGE, -1),)},
        {"objective_priorities": ("cost",)},
        {"objective_priorities": ("cost", "coverage")},
    ):
        with pytest.raises(ValueError):
            replace(POLICY, **changes)
    with pytest.raises(ValueError, match="finite"):
        TaskMeasurement({}, {"quality": 1, "cost": float("nan")})
    with pytest.raises(TypeError, match="numeric"):
        TaskMeasurement({}, {"coverage": True})
    with LocalConcurrentLearningStore(
        tmp_path, profile_id="concurrent", initial_configuration={"offsets": [1]}
    ) as store:
        measured = engine(store).run_task(TRAIN[0])
        assert measured.value["metric_roots"] == {m.metric_id: m.root for m in POLICY.metrics}
        admission = store.admit_task(TRAIN[1], adapter_id="vectors-v1", metric=POLICY.metrics)
        with pytest.raises(ValueError, match="every configured metric"):
            store.complete_task(admission, TaskMeasurement({}, {"quality": 9, "cost": 5}))
    with LocalConcurrentLearningStore(tmp_path, profile_id="concurrent") as store:
        assert engine(store).run_task(TRAIN[0]) == measured
        changed = replace(POLICY, additional_objectives=((replace(COST, unit="seconds"), 1),))
        with pytest.raises(ValueError, match="scoring"):
            engine(store, changed).run_task(TRAIN[0])


@pytest.mark.slow
@pytest.mark.parametrize(
    "order,expected",
    [
        ((), "pareto"),
        (("quality", "cost"), "verified"),
        (("cost", "quality"), "rolled-back"),
    ],
)
def test_pareto_preserves_tradeoffs_and_verification_checks_guardrails(tmp_path, order, expected):
    policy = replace(POLICY, objective_priorities=order)
    with LocalLearningStore(
        tmp_path, profile_id="vector", initial_configuration={"offsets": [1]}
    ) as store:
        run = engine(store, policy)
        baseline = store.active
        for item in TRAIN:
            run.run_task(item)
        args = {"shadow_cases": SHADOW, "verification_cases": VERIFY, "activate": True}
        result = run.learn("pass", **args)
        assert result.disposition == expected
        screening = store.cached("pass", "screening")
        assert screening.disposition == "pareto"
        assert len(screening.selected) == 2
        assert screening.contract.baseline.measurements == {"quality": 1, "cost": 10, "coverage": 1}
        assert [m.metric_id for m in screening.assessments[0].batch.experiment.metrics] == [
            "quality",
            "cost",
            "coverage",
        ]
        if expected == "pareto":
            assert len(result.native.handoff.selection.selected) == 2
            assert not run.reviewer.calls
        elif expected == "rolled-back":
            verification = result.native.application.verification
            assert verification.assessment.criteria[-1].metric_id == "coverage"
            assert verification.assessment.criteria[-1].disposition == "failed"
        assert store.active.state["offsets"] == ((3, 4) if expected == "verified" else (1,))
        assert result.adopted == (store.active != baseline)
        assert store.pending_pass is None
        feedback = run.history()[0].feedback.value
        assert set(feedback["metric_roots"]) == set(policy.metric_ids)
        assert "verify-a" not in str(feedback)
        with pytest.raises(ValueError, match="different configuration"):
            engine(store, replace(policy, guardrails=((COVERAGE, 0.1),))).learn("pass", **args)
