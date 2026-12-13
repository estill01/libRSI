from __future__ import annotations

from dataclasses import replace
from itertools import permutations

import pytest

from librsi.comparison import CandidateReview, CandidateTrialBatch, ComparativeSelectionPolicy
from librsi.longitudinal import EffectivenessPolicy, Observation
from tests.block14_support import candidate_for, comparison_context, trial_batch


def approval(tick: int) -> Observation:
    return Observation(
        f"run-{tick}", "build", "production", tick, "accepted", independent_review=True
    )


def rejection(tick: int) -> Observation:
    return replace(approval(tick), disposition="rejected")


def decide(*rows: Observation, **options):
    policy = options.pop("policy", EffectivenessPolicy(10))
    state = {
        "subject": "build",
        "context": "production",
        "status": "active",
        "now": 10,
        "since": 0,
    }
    return policy.assess(rows, **(state | options))


def test_inconclusive_and_unreviewed_results_never_renew_expiring_evidence():
    history = (
        approval(1),
        replace(approval(8), disposition="inconclusive"),
        replace(approval(9), independent_review=False),
    )
    active = decide(*history)
    assert active.action == "retain" and active.status == "active"
    assert not active.requalify and active.next_review_at == 11
    expired = decide(*history, now=11)
    assert expired.action == "deactivate" and expired.status == "inactive"
    assert expired.requalify and expired.expired_ids == ("run-1",)
    assert expired.reason == "insufficient_reviewed_evidence"
    assert decide(approval(1), now=11).reason == "evidence_expired"
    assert decide().reason == "no_current_evidence"


@pytest.mark.parametrize("change", [{"stale": True}, {"context": "other"}])
def test_drift_is_a_barrier_even_if_the_prior_configuration_returns(change):
    drift = replace(approval(3), **change)
    stale = decide(approval(2), drift)
    assert stale.stale_ids == ("run-2", "run-3")
    assert stale.reason == "context_invalidated" and stale.requalify
    assert stale.action == "deactivate"
    same_tick = replace(approval(3), evidence_id="another")
    assert decide(approval(2), drift, same_tick).action == "deactivate"
    renewed = decide(approval(2), drift, approval(4), status="inactive", since=3)
    assert renewed.prior_ids == ("run-2",) and renewed.stale_ids == ("run-3",)
    assert renewed.evidence_ids == ("run-4",)
    assert renewed.action == "reactivate" and not renewed.requalify


def test_safety_failure_wins_over_simultaneous_approval_in_every_order():
    harm = replace(approval(5), evidence_id="incident", protected_failure=True)
    history = (approval(4), approval(5), harm)
    first = decide(*history)
    assert first.reason == "protected_failure" and first.action == "deactivate"
    assert first.failure_ids == ("incident",) and not first.confirmation_ids
    assert all(decide(*order) == first for order in permutations(history))
    assert first.to_dict()["evidence_ids"] == ["run-4", "incident", "run-5"]
    assert decide(*history, now=11).input_digest != first.input_digest


def test_rejections_retire_until_enough_fresh_reviewed_measurements_accumulate():
    policy = EffectivenessPolicy(10, retire_after=2, confirmations=2)
    history = (rejection(2), approval(3), rejection(4))
    one = decide(*history[:1], policy=policy)
    assert one.action == "deactivate" and one.reason == "rejected"
    retired = decide(*history, status="inactive", since=2, policy=policy)
    assert retired.action == "retire" and retired.status == "retired"
    assert retired.failure_ids == ("run-2", "run-4")
    assert decide(*history, status="retired", policy=policy).action == "retain"
    at_transition = decide(approval(4), approval(5), status="retired", since=4, policy=policy)
    assert at_transition.action == "retain" and at_transition.confirmation_ids == ("run-5",)
    recovered = decide(*history, approval(5), approval(7), status="retired", since=4, policy=policy)
    assert recovered.failure_ids == ()
    assert recovered.confirmation_ids == ("run-5", "run-7")
    assert recovered.reason == "requalified" and recovered.action == "reactivate"
    assert recovered.status == "active"
    later = decide(*history, approval(5), approval(7), rejection(9), policy=policy)
    assert later.action == "deactivate" and later.failure_ids == ("run-9",)


def test_assessment_adapter_uses_exact_evaluation_guardrails_and_reviews():
    context = comparison_context()
    candidate = candidate_for(context, "revision")
    batch = trial_batch(context, candidate)

    def observe(rows):
        assessment = ComparativeSelectionPolicy.assess(rows, risk_policy=context.risk_policy)
        return Observation.from_assessment(assessment, context="operating", observed_at=1)

    bare = observe(batch)
    assert bare.subject == candidate.snapshot.root
    assert bare.evidence_id == batch.evaluation.root
    assert bare.disposition == "accepted" and not bare.independent_review
    review = CandidateReview(
        review_id="second-review",
        reviewer_id="reviewer",
        candidate=candidate,
        experiment=batch.experiment,
        evaluation=batch.evaluation,
        disposition="accepted",
        findings=("Confirmed comparison.",),
        lineage=(candidate.ref, batch.experiment.ref, batch.evaluation.ref),
    )
    reviewed = observe(
        CandidateTrialBatch.create(
            contract=batch.contract,
            candidate=candidate,
            experiment=batch.experiment,
            results=batch.results,
            independent_reviews=(review,),
        )
    )
    assert reviewed == replace(bare, independent_review=True)
    harm = observe(trial_batch(context, candidate, candidate_rows=((80.0, 12.0, 2.2),) * 3))
    assert harm.protected_failure and harm.disposition == "rejected"


@pytest.mark.parametrize(
    "options",
    [
        {"subject": "other"},
        {"context": ""},
        {"now": 1},
        {"since": 11},
        {"since": False},
        {"status": "unknown"},
    ],
)
def test_invalid_state_or_evidence_scope_is_rejected(options):
    with pytest.raises(ValueError):
        decide(approval(2), **options)


@pytest.mark.parametrize(
    "options",
    [
        {"evidence_id": " "},
        {"context": " leading"},
        {"disposition": "beneficial"},
        {"protected_failure": 1},
        {"observed_at": 7.0},
        {"independent_review": "yes"},
    ],
)
def test_observation_fields_are_strict(options):
    with pytest.raises(ValueError):
        replace(approval(3), **options)


def test_no_double_counting_or_coercion():
    with pytest.raises(ValueError, match="duplicate"):
        decide(approval(2), replace(approval(3), evidence_id="run-2"))
    with pytest.raises(TypeError):
        decide(None)
    with pytest.raises(TypeError):
        Observation.from_assessment(None, context="x", observed_at=0)
    for field in ("max_age", "retire_after", "confirmations"):
        with pytest.raises(ValueError):
            replace(EffectivenessPolicy(2), **{field: 0})
