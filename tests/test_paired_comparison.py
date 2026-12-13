"""Matched effects and risk controls through the production selection path."""

from dataclasses import replace
from math import log, sqrt

import pytest

from librsi import (
    CandidateTrialBatch,
    DecisionRule,
    EvaluationContract,
    ExperimentEvaluator,
    Guardrail,
    Hypothesis,
    Measurement,
    Objective,
    Observation,
    record_from_dict,
)
from librsi.comparison import ComparativeSelectionPolicy as Policy
from librsi.comparison import PairedDesign, RiskPolicy
from tests.block14_support import candidate_for, comparison_context, trial_batch


def _batch(
    before,
    after,
    *,
    pairs=None,
    invalid=(),
    candidate_id="a",
    target=False,
    guard=False,
    inputs=None,
):
    context = comparison_context()
    metric = context.energy_metric
    objective = context.contract.objectives[1]
    guardrails: tuple[Guardrail, ...] = ()
    if target:
        metric = replace(metric, direction="target")
        objective = Objective.create(
            objective_id="target",
            metric=metric,
            semantics="target",
            goal=context.contract.goal,
            target_value=5,
            tolerance=1,
        )
    if guard:
        guardrails = (
            Guardrail.create(
                guardrail_id="energy-limit",
                metric=replace(metric, role="guardrail"),
                semantics="no-regression",
                constraint=context.constraint,
            ),
        )
    contract = EvaluationContract.create(
        contract_id="energy",
        goal=context.contract.goal,
        baseline=context.contract.baseline,
        objectives=(objective,),
        constraints=(context.constraint,) if guard else (),
        guardrails=guardrails,
        stopping_rules=context.contract.stopping_rules,
    )
    candidate = candidate_for(context, candidate_id)
    evaluator = ExperimentEvaluator()
    if pairs is None:
        pairs = [{"pair_id": str(i)} for i in range(len(before))]
    spec = evaluator.design(
        experiment_id="paired-run",
        subject=Hypothesis(statement="Reduce energy", target=context.target),
        kind="matched",
        metrics=(metric,),
        decision_rules=(
            DecisionRule(metric=metric.ref, kind="threshold", operator=">=", threshold=0),
        ),
        baseline_snapshot=context.baseline_snapshot,
        candidate_snapshot=candidate.snapshot,
        repetitions=len(before),
        inputs=inputs,
        validity_requirements={"pairs": pairs},
    )
    results = []
    for role, snapshot, samples in (
        ("baseline", context.baseline_snapshot, before),
        ("candidate", candidate.snapshot, after),
    ):
        for i, value in enumerate(samples):
            trial = evaluator.prepare_trial(
                spec, index=i, role="baseline" if role == "baseline" else "candidate"
            )
            if (role, i) in invalid:
                results.append(
                    evaluator.record_result(
                        spec, trial=trial, disposition="invalid", reason="missing"
                    )
                )
                continue
            observed = Observation(
                kind="energy", value=value, target_snapshot=snapshot, source_refs=(trial.ref,)
            )
            measured = Measurement(
                metric=metric.metric_id,
                metric_ref=metric.ref,
                unit=metric.unit,
                value=value,
                observation_refs=(observed.ref,),
                target_snapshot=snapshot,
            )
            results.append(
                evaluator.record_result(
                    spec,
                    trial=trial,
                    disposition="valid",
                    observations=(observed,),
                    measurements=(measured,),
                )
            )
    return CandidateTrialBatch.create(
        contract=contract, candidate=candidate, experiment=spec, results=results
    )


def _risk(**change):
    return RiskPolicy(policy_id="matched", paired=PairedDesign(**change))


def _effect(batch, **change):
    return Policy.assess(batch, risk_policy=_risk(**change)).criteria[0].favorable_effect


@pytest.mark.parametrize("method", ["standard-error", "bootstrap", "finite"])
def test_constant_gain_preserves_matching_and_replays(method):
    batch = _batch([1, 5, 9], [0, 4, 8])
    decision = Policy.select(
        selection_id="matched",
        contract=batch.contract,
        batches=[batch],
        risk_policy=_risk(method=method),
    )
    assert decision.disposition == "selected"
    criterion = decision.assessments[0].criteria[0]
    effect = criterion.favorable_effect
    assert effect is not None
    assert (effect.estimate, effect.lower, effect.upper) == (1, 1, 1)
    assert effect.sample_count == 3 and effect.method == "paired-" + method
    if method != "finite":
        assert criterion.candidate is not None and criterion.baseline is not None
        assert criterion.candidate.upper > criterion.baseline.lower
    assert record_from_dict(decision.to_dict()) == decision
    with pytest.raises(ValueError, match="exact policy-derived"):
        replace(decision.assessments[0], disposition="rejected")


def test_one_fixed_comparison_does_not_support_a_sampled_inference():
    batch = _batch([1], [0])
    risk = replace(_risk(method="finite"), minimum_valid_trials=1)
    assert Policy.assess(batch, risk_policy=risk).disposition == "accepted"
    assert (
        Policy.assess(batch, risk_policy=replace(risk, paired=PairedDesign())).disposition
        == "inconclusive"
    )


def test_repeated_samples_and_related_pairs_do_not_inflate_precision_or_weight():
    pairs = [
        {"pair_id": "a", "cluster_id": "first", "sample_id": "run-1"},
        {"pair_id": "a", "cluster_id": "first", "sample_id": "run-2"},
        {"pair_id": "b", "cluster_id": "first"},
        {"pair_id": "c", "cluster_id": "second"},
    ]
    batch = _batch([6, 2, 2, 1], [0] * 4, pairs=pairs)
    # A = 4, B = 2. The first cluster has mean 3 and the second has mean 1.
    effect = _effect(batch)
    assert (effect.sample_count, effect.estimate) == (2, 2)
    assert effect.lower == pytest.approx(2 - 12.706204736)
    risk = replace(_risk(), minimum_valid_trials=3)
    assert Policy.assess(batch, risk_policy=risk).disposition == "inconclusive"
    assert batch.results[0].trial.data["sample_id"] == "run-1"
    assert batch.results[-1].trial.data["sample_id"] == "0"


def test_only_complete_pairs_contribute_even_with_one_invalid_arm():
    batch = _batch([1, 100, 3], [0, 0, 0], invalid=[("candidate", 1)])
    risk = replace(_risk(), maximum_invalid_fraction=0.34)
    effect = Policy.assess(batch, risk_policy=risk).criteria[0].favorable_effect
    assert effect is not None
    assert (effect.estimate, effect.sample_count) == (2, 2)
    assert _effect(batch) is None
    assert _effect(batch, method="finite") is None


def test_binary_interval_allows_zero_variance_without_false_certainty():
    batch = _batch([1, 1, 1], [0, 0, 0])
    effect = _effect(batch, binary_metrics=("energy_kwh",))
    assert effect.method == "paired-binary-hoeffding"
    assert effect.upper == effect.estimate == 1
    assert effect.lower == pytest.approx(1 - 2 * sqrt(log(40) / 6))
    assert effect.lower < 0
    with pytest.raises(ValueError, match="zero or one"):
        _effect(_batch([1, 2], [0, 0]), binary_metrics=("energy_kwh",))
    with pytest.raises(ValueError, match="evaluation contract"):
        _effect(batch, binary_metrics=("absent",))


def test_bootstrap_is_seeded_and_rejects_underresolved_tails():
    batch = _batch([4, 6, 9, 12, 18], [3, 2, 1, 0, 1])
    a = _effect(batch, method="bootstrap", seed=42)
    assert a.lower < a.estimate < a.upper
    assert _effect(batch, method="bootstrap", seed=42) == a
    with pytest.raises(ValueError, match="resamples"):
        _effect(batch, method="bootstrap", resamples=100, looks=10)


def test_comparisons_and_looks_spend_one_predeclared_error_budget():
    batch = _batch([4, 5, 6], [1, 1, 1])
    fixed = _effect(batch)
    assert fixed.lower == pytest.approx(4 - 4.30265273 / sqrt(3))
    adjusted = _effect(batch, comparisons=2, looks=3, look=2)
    assert adjusted.lower < fixed.lower and adjusted.upper > fixed.upper
    assert PairedDesign(comparisons=2, looks=3).adjusted_alpha(4) == pytest.approx(0.05 / 24)
    other = _batch([4, 5, 6], [1, 1, 1], candidate_id="b")
    kwargs = dict(selection_id="multiple", contract=batch.contract, batches=[batch, other])
    with pytest.raises(ValueError, match="predeclared comparisons"):
        Policy.select(**kwargs, risk_policy=_risk())
    assert Policy.select(**kwargs, risk_policy=_risk(comparisons=2)).disposition == "none-accepted"
    kwargs["batches"][1] = _batch([4, 5], [1, 1], candidate_id="b")
    with pytest.raises(ValueError, match="same assignments"):
        Policy.select(**kwargs, risk_policy=_risk(comparisons=2))


def test_pairing_is_explicit_on_both_experiment_and_selection():
    context = comparison_context()
    original = trial_batch(context, candidate_for(context, "ordinary"))
    with pytest.raises(ValueError, match="together"):
        Policy.assess(original, risk_policy=_risk())
    with pytest.raises(ValueError, match="together"):
        Policy.assess(_batch([2, 4], [1, 1]), risk_policy=context.risk_policy)
    legacy = context.risk_policy.to_dict()
    assert "paired" not in legacy["data"]
    assert record_from_dict(legacy) == context.risk_policy
    legacy["data"]["paired"] = None
    assert record_from_dict(legacy) == context.risk_policy


@pytest.mark.parametrize(
    "pairs",
    [
        [{"pair_id": "a"}],
        [{"pair_id": "a"}, {"pair_id": "a"}],
        [{"pair_id": "a"}, {"pair_id": "b", "extra": "x"}],
        [{"pair_id": "a"}, {"pair_id": "a", "sample_id": "1", "cluster_id": "other"}],
        [{"pair_id": "a"}, {"pair_id": ""}],
    ],
)
def test_invalid_design_cannot_enter_an_experiment(pairs):
    with pytest.raises(ValueError):
        _batch([2, 4], [1, 1], pairs=pairs)


@pytest.mark.parametrize(
    "settings",
    [
        {"method": "unknown"},
        {"alpha": 1},
        {"alpha": 0},
        {"resamples": 0},
        {"resamples": 100001},
        {"seed": True},
        {"look": 2},
        {"looks": 0},
        {"binary_metrics": "untyped"},
        {"binary_metrics": ("a", "a")},
    ],
)
def test_unusable_risk_configuration_is_rejected(settings):
    with pytest.raises((TypeError, ValueError)):
        PairedDesign(**settings)


def test_target_and_guardrail_use_the_same_matched_assignments():
    target = _batch([1, 9], [5, 5], target=True)
    assessment = Policy.assess(target, risk_policy=_risk())
    assert assessment.disposition == "accepted"
    effect = assessment.criteria[0].favorable_effect
    assert effect is not None and effect.estimate == 4
    guarded = _batch([1, 5, 9], [0, 4, 8], guard=True)
    reviewed = Policy.assess(guarded, risk_policy=replace(_risk(), require_independent_review=True))
    assert reviewed.disposition == "inconclusive"
    assert all(x.disposition == "passed" for x in reviewed.criteria)
    assert reviewed.criteria[0].favorable_effect == reviewed.criteria[1].favorable_effect


def test_cohort_rejects_baseline_drift_and_workload_or_scorer_changes():
    manifest = {"workload_id": "tasks-v1", "scorer_id": "score-v2"}
    first = _batch([4, 14, 24, 34], [1, 11, 21, 31], inputs=manifest)
    risk = replace(_risk(comparisons=2), require_common_cohort=True)
    observed = Policy.assess(first, risk_policy=risk)
    assert observed.criteria[0].favorable_effect.lower == 3.0

    def select(base, inputs, invalid=()):
        other = _batch(base, [0, 10, 20, 30], inputs=inputs, candidate_id="b", invalid=invalid)
        return Policy.select(
            selection_id="select", contract=first.contract, batches=[first, other], risk_policy=risk
        )

    matched = select([4, 14, 24, 34], manifest)
    assert record_from_dict(matched.to_dict()) == matched
    with pytest.raises(ValueError, match="measured baselines"):
        select([4, 14, 24, 37], manifest)
    with pytest.raises(ValueError, match="common cohort"):
        select([4, 14, 24, 34], manifest, invalid=(("candidate", 0),))
    for key in manifest:
        with pytest.raises(ValueError, match="common cohort"):
            select([4, 14, 24, 34], dict(manifest, **{key: "changed"}))
    with pytest.raises(ValueError, match="workload_id"):
        Policy.assess(_batch([4, 4], [0, 0]), risk_policy=risk)


def test_independent_intervals_can_also_require_matching_baselines():
    context = comparison_context()
    policy = replace(context.risk_policy, require_common_cohort=True)

    def batch(name, ids):
        return trial_batch(
            context,
            candidate_for(context, name),
            inputs={"workload_id": "x", "scorer_id": "y", "case_ids": ids},
        )

    ids = ["a", "b", "c"]
    first, other = batch("first", ids), batch("second", ids)
    assert Policy.select(
        selection_id="common", contract=context.contract, batches=[first, other], risk_policy=policy
    ).selected
    with pytest.raises(ValueError, match="unique case_ids"):
        Policy.assess(batch("bad", ["x", "x", "z"]), risk_policy=policy)


@pytest.mark.parametrize("before", [[3, 5, 7], [3, 5, 7, 9]])
def test_student_v1_preserves_old_bytes_while_scipy_has_matching_inference(before):
    batch = _batch(before, [1] * len(before))
    old = _risk(student_version=1)
    legacy = Policy.assess(batch, risk_policy=old)
    actual = Policy.assess(batch, risk_policy=_risk())
    assert legacy.criteria[0].favorable_effect.lower == pytest.approx(
        actual.criteria[0].favorable_effect.lower
    )
    assert "student_version" not in old.paired.to_dict()["data"]
    assert record_from_dict(legacy.to_dict()) == legacy
    with pytest.raises(ValueError, match="Student version"):
        _risk(student_version=3)
