"""Independent reviews must survive comparison, longitudinal checks and replay."""

from dataclasses import replace

import pytest

from librsi import record_from_dict
from librsi.comparison import (
    CandidateAssessment,
    CandidateReview,
    CandidateTrialBatch,
    ReviewPolicy,
    RiskPolicy,
)
from librsi.comparison import ComparativeSelectionPolicy as Selection
from librsi.longitudinal import Observation
from tests.block14_support import candidate_for, comparison_context, trial_batch


def _batch(*votes, candidate="first"):
    ctx = comparison_context()
    batch = trial_batch(ctx, candidate_for(ctx, candidate))
    return _reviewed(batch, votes)


def _reviewed(batch, votes):
    reviews = [
        CandidateReview(
            review_id=f"vote-{index}",
            reviewer_id=identity,
            candidate=batch.candidate,
            experiment=batch.experiment,
            evaluation=batch.evaluation,
            disposition=vote,
            findings=("Check the measurement protocol",),
            lineage=(batch.candidate.ref, batch.experiment.ref, batch.evaluation.ref),
        )
        for index, (identity, vote) in enumerate(votes)
    ]
    return CandidateTrialBatch.create(
        contract=batch.contract,
        candidate=batch.candidate,
        experiment=batch.experiment,
        results=batch.results,
        independent_reviews=reviews,
    )


OK = ("first", "accepted")
NO = ("second", "rejected")
SECOND = ("second", "accepted")


@pytest.mark.parametrize("votes,ok", [([], False), ([OK], True), ([NO], False), ([OK, NO], False)])
def test_disagreement_never_qualifies_for_reviewed_selection_or_renewal(votes, ok):
    batch = _batch(*votes)
    policy = RiskPolicy(policy_id="strict", require_independent_review=True)
    selection = Selection.select(
        selection_id="comparison", contract=batch.contract, batches=[batch], risk_policy=policy
    )
    assert bool(selection.selected) is ok
    assert record_from_dict(selection.to_dict()) == selection
    (assessment,) = selection.assessments
    assert assessment.disposition == ("accepted" if ok else "inconclusive")
    assert (
        Observation.from_assessment(assessment, context="test", observed_at=1).independent_review
        is ok
    )
    if NO in votes:
        assert "objections" in assessment.reasons[0]
        assert len(policy.review(batch.independent_reviews).objections) == 1


def test_required_roles_unique_quorum_and_veto():
    review = ReviewPolicy(
        minimum_acceptances=2,
        reviewer_roles={"first": "independent", "second": "compliance", "third": "independent"},
        required_roles=("compliance",),
        veto_roles=("compliance",),
    )
    risk = RiskPolicy(policy_id="regulated", review_policy=review)
    assert risk.require_independent_review and record_from_dict(risk.to_dict()) == risk
    missing = _batch(OK, ("third", "accepted"), ("unlisted", "accepted"))
    assert review.assess(missing.independent_reviews).missing_roles == ("compliance",)
    assert "compliance" in Selection.assess(missing, risk_policy=risk).reasons[0]
    duplicate = _batch(SECOND, SECOND, ("unlisted", "accepted"))
    assert Selection.assess(duplicate, risk_policy=risk).disposition == "inconclusive"
    assert Selection.assess(_batch(SECOND, OK), risk_policy=risk).disposition == "accepted"
    conflict = Selection.assess(_batch(OK, SECOND, NO), risk_policy=risk)
    assert conflict.disposition == "rejected" and "veto" in conflict.reasons[0]
    assert record_from_dict(conflict.to_dict()) == conflict
    with pytest.raises(ValueError, match="legacy"):
        replace(risk, review_version=1)
    with pytest.raises(ValueError, match="version"):
        replace(risk, review_version=True)
    with pytest.raises(ValueError, match="one exact"):
        review.assess(
            missing.independent_reviews + _batch(OK, candidate="other").independent_reviews
        )


def test_legacy_conflict_decodes_but_is_not_a_current_approval():
    from librsi.comparison.policy import _warn_legacy_conflict

    batch = _batch(OK, NO)
    risk = RiskPolicy(policy_id="strict", require_independent_review=True)
    _warn_legacy_conflict.cache_clear()
    with pytest.warns(FutureWarning, match="review_version=1") as warnings:
        old = Selection.assess(batch, risk_policy=replace(risk, review_version=1))
        assert Selection.assess(batch, risk_policy=old.risk_policy) == old
    assert len(warnings) == 1
    assert isinstance(old, CandidateAssessment) and old.disposition == "accepted"
    assert "review_version" not in old.risk_policy.to_dict()["data"]
    assert record_from_dict(old.to_dict()) == old
    assert not Observation.from_assessment(old, context="test", observed_at=1).independent_review
    assert Selection.assess(old.batch, risk_policy=risk).disposition == "inconclusive"
    stored = record_from_dict(RiskPolicy(policy_id="strict").to_dict())
    assert replace(stored, require_independent_review=True) == risk


@pytest.mark.slow
@pytest.mark.filterwarnings("ignore:Legacy review_version=1")
@pytest.mark.parametrize("dispute_stage", ["selection", "verification"])
def test_legacy_disagreement_cannot_authorize_a_new_effect_or_verify_one(dispute_stage):
    from librsi import (
        ApplicationRequest,
        ApplicationWorkflow,
        ImprovementCycleProposal,
        ImprovementRequest,
        RuntimeEngine,
        apply_improvement,
        improve,
        make_application_success,
        make_apply_action,
        make_cycle_result,
        make_verification_result,
        verification_from_result,
    )
    from tests.block15_support import (
        DeterministicCycleProvider,
        cycle_proposal,
        improvement_request,
    )
    from tests.block16_support import DeterministicApplicationTarget, application_registry

    context = comparison_context()
    prior = context.baseline_snapshot
    draft = improvement_request(context)
    request = ImprovementRequest.create(
        request_id=draft.request_id,
        operationalization=draft.operationalization,
        question=draft.question,
        initial_hypotheses=draft.initial_hypotheses,
        risk_policy=replace(draft.risk_policy, require_independent_review=True, review_version=1),
        budget=draft.budget,
    )

    class ReviewedProvider(DeterministicCycleProvider):
        def improve_cycle(self, action):
            original = cycle_proposal(action, context=context, accepted=True)
            votes = [OK, NO] if dispute_stage == "selection" else [OK]
            proposal = ImprovementCycleProposal.create(
                request=original.request,
                investigation=original.investigation,
                batches=[_reviewed(original.batches[0], votes)],
            )
            return make_cycle_result(action=action, proposal=proposal, resource_units=1)

    class DisputedVerification(DeterministicApplicationTarget):
        def verify(self, action):
            assessed = verification_from_result(super().verify(action)).assessment
            return make_verification_result(
                action=action,
                observed_snapshot=self.snapshot,
                batch=_reviewed(assessed.batch, [OK, NO]),
            )

    history = improve(request, provider=ReviewedProvider(context, (True,)), current_snapshot=prior)
    assert record_from_dict(history.to_dict()) == history
    target = DisputedVerification(prior)
    registry = application_registry(target)
    if dispute_stage == "selection":
        with pytest.raises(ValueError, match="objections"):
            apply_improvement(history, current_snapshot=prior, apply=True, registry=registry)
        assert not target.apply_calls
        from librsi.application.replay import replay_application_state

        workflow = ApplicationWorkflow(registry)
        draft = ApplicationRequest.create(
            application_id="historical", improvement=history, current_snapshot=prior, apply=True
        )
        for version in (1, 2):
            application = replace(draft, verification_version=version)
            initial = RuntimeEngine.start(application.canonical_run()).state
            action = make_apply_action(application)
            pending = RuntimeEngine.request(initial, action).state
            for prefix in (initial, pending):
                if version == 1:
                    assert replay_application_state(application, prefix)[0] == prefix
                with pytest.raises(ValueError, match="objections"):
                    workflow.resume(application, prefix, current_snapshot=prior)
            current = application.candidate.snapshot
            receipt = make_application_success(action=action, produced_snapshot=current)
            applied = RuntimeEngine.submit(pending, receipt).state
            if version == 1:
                # Existing effects need their original verification and rollback path.
                restored = workflow.resume(application, applied, current_snapshot=current)
                assert restored.progress.projection.application.produced_snapshot == current
                assert restored.progress.state.pending_actions
            else:
                with pytest.raises(ValueError, match="objections"):
                    workflow.resume(application, applied, current_snapshot=current)
        assert not target.apply_calls
        return
    result = apply_improvement(history, current_snapshot=prior, apply=True, registry=registry)
    assert result.disposition == "rolled-back" and target.snapshot == prior
    report = result.verification
    assert report.assessment.disposition == "accepted"
    assert report.disposition == "rejected" and "objections" in report.reason
    with pytest.raises(ValueError, match="assessment-derived"):
        replace(report, disposition="verified")
    past = replace(
        report,
        binding_version=1,
        disposition="verified",
        reason="; ".join(report.assessment.reasons),
    )
    assert record_from_dict(past.to_dict()) == past


@pytest.mark.parametrize(
    "kwargs",
    [
        {"minimum_acceptances": 0},
        {"reviewer_roles": "no"},
        {"minimum_acceptances": 2, "reviewer_roles": {"a": "one"}},
        {"reviewer_roles": {"a": "one", " a": "two"}},
        {"veto_roles": "one"},
        {"required_roles": ("unknown",)},
    ],
)
def test_review_configuration_rejects_ambiguous_or_unreachable_requirements(kwargs):
    with pytest.raises((ValueError, TypeError)):
        ReviewPolicy(**kwargs)


def test_invalid_review_parameters_fail_closed():
    with pytest.raises(TypeError):
        ReviewPolicy().assess([None])
    with pytest.raises(TypeError):
        RiskPolicy(policy_id="invalid", review_policy={})
    with pytest.raises(TypeError):
        RiskPolicy(policy_id="invalid", require_common_cohort=1)
