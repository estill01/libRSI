"""Durable composition of native workflows for one frozen learning pass."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from ..application import (
    APPLY_CANDIDATE_ACTION_KIND,
    ROLLBACK_APPLICATION_ACTION_KIND,
    VERIFY_APPLICATION_ACTION_KIND,
    make_verification_result,
    verification_from_result,
    verification_input_from_action,
)
from ..application.replay import replay_application_state
from ..capabilities import CapabilityRegistry, CapabilityRoute, Reviewer
from ..comparison import CandidateTrialBatch
from ..improvement import (
    ImprovementCycleProposal,
    ImprovementRequest,
    ImprovementResult,
    ImprovementWorkflow,
    cycle_request_from_action,
    make_cycle_result,
)
from ..investigation import (
    INVESTIGATION_EXPERIMENT_ACTION_KIND,
    InvestigationRequest,
    InvestigationResult,
    InvestigationWorkflow,
)
from ..reasoning import REASONING_ACTION_KIND
from ..rsi import (
    FORWARD_SHADOW_ACTION_KIND,
    HISTORICAL_EVALUATION_ACTION_KIND,
    INDEPENDENT_REVIEW_ACTION_KIND,
    RSIRequest,
    RSIResult,
    RSIWorkflow,
    SelfChangePolicy,
    review_from_result,
)
from ..runtime import Action, ActionResult, RuntimeFailure, persist_transitions
from .learning_host import LearningHost
from .learning_store import LearningStore
from .learning_telemetry import clock, elapsed


def recorded_action(
    store: LearningStore,
    pass_id: str,
    action: Action,
    execute: Callable[[Action], ActionResult],
) -> ActionResult:
    key = f"action:{action.root}"
    cached = store.cached(pass_id, key)
    inputs = store.pass_input(pass_id)
    version = None if inputs is None else inputs.value.get("learning_version")
    verify = action.kind == VERIFY_APPLICATION_ACTION_KIND
    if cached is not None:
        if not isinstance(cached, ActionResult) or cached.action != action:
            raise ValueError("cached result does not answer the exact pending action")
        if not verify or (
            cached.disposition == "succeeded"
            and verification_from_result(cached).binding_version == 2
        ):
            return cached
        # Previous hosts cached generic failures before submission. Keep that
        # evidence intact and reconcile only at this exact live frontier.
        receipt = verification_input_from_action(action)
        if (
            inputs is None
            or version not in (None, 2)
            or store.pending_pass != pass_id
            or inputs.target_snapshot != receipt.prior_snapshot
            or store.active != receipt.produced_snapshot
        ):
            raise ValueError("cannot reconcile verification outside its original pending pass")
        if (
            cached.disposition == "failed"
            and cached.failure is not None
            and not cached.output_refs
            and not cached.payload
        ):
            failure = cached.failure
        elif cached.disposition == "succeeded":
            failure = RuntimeFailure(
                classification="execution", message="Pending verification lacks a receipt binding"
            )
        else:
            raise ValueError("unknown legacy verification outcome")
        recovered = make_verification_result(
            action=action, observed_snapshot=store.active, operational_failure=failure
        )
        recovery_key = key + ":verification-v2"
        recorded = store.cached(pass_id, recovery_key)
        if recorded is None:
            store.remember(pass_id, recovery_key, recovered)
        elif recorded != recovered:
            raise ValueError("reconciliation conflicts with the original verifier result")
        return recovered
    timed = version in (2, 3)
    started = clock()
    try:
        result = execute(action)
        if not isinstance(result, ActionResult) or result.action != action:
            raise ValueError("provider did not answer the exact pending action")
        if verify and verification_from_result(result).binding_version != 2:
            raise ValueError("verification requires a receipt-bound report")
    except Exception as error:
        # The adapters handle known measurement and reasoning failures.
        # Never cache a lost dispatch write as a reply from a provider.
        if action.kind in (
            REASONING_ACTION_KIND,
            VERIFY_APPLICATION_ACTION_KIND,
            APPLY_CANDIDATE_ACTION_KIND,
            ROLLBACK_APPLICATION_ACTION_KIND,
        ):
            raise
        result = ActionResult(
            action=action,
            disposition="failed",
            failure=RuntimeFailure(
                classification="execution",
                message=str(error) or type(error).__name__,
                retryable=False,
            ),
        )
    if timed:
        result = replace(
            result,
            metadata={
                **result.metadata,
                "learning_operation": elapsed(started, scope="host-action-inclusive"),
            },
        )
    store.remember(pass_id, key, result)
    return result


def investigate(host: LearningHost, request: InvestigationRequest) -> InvestigationResult:
    store = host.store
    workflow = InvestigationWorkflow()
    state = store.runtime.resume(request.canonical_run().run_id)
    update = workflow.start(request) if state is None else workflow.resume(request, state)
    while True:
        persist_transitions(store.runtime, update.transitions)
        progress = update.progress
        if progress.result is not None:
            return progress.result
        action = progress.state.pending_actions[0]
        result = recorded_action(
            store,
            host.pass_id,
            action,
            host.experiment if action.kind == INVESTIGATION_EXPERIMENT_ACTION_KIND else host.reason,
        )
        update = workflow.submit(progress, result)


def improve(
    host: LearningHost,
    request: ImprovementRequest,
    investigation: InvestigationResult,
    batches: tuple[CandidateTrialBatch, ...],
) -> ImprovementResult:
    store = host.store
    workflow = ImprovementWorkflow()
    state = store.runtime.resume(request.canonical_run().run_id)
    # Pre-v3 pending passes can have cached actions but no improvement
    # journal. They predate versioned allocation. The new encoding would
    # silently address a different verifier and miss its stored failure.
    legacy_pending = (
        state is None
        and host.inputs.value.get("learning_version") in (None, 2)
        and store.pending_pass == host.pass_id
    )
    if (
        (legacy_pending or (state is not None and state.run.intent != request.ref))
        and request.budget.allocation_version == 2
        and request.budget.max_iterations == 1
        and request.budget.max_retries == 0
        and request.budget.max_resource_units == 1
    ):
        # This pass has one zero-cost native submission with no retries.
        # The earlier encoding omitted the allocation version. Recreate
        # its lineage from these same inputs, never from a stored proposal.
        previous = ImprovementRequest.create(
            request_id=request.request_id,
            operationalization=request.operationalization,
            question=request.question,
            initial_hypotheses=request.initial_hypotheses,
            risk_policy=request.risk_policy,
            governance_requirement=request.governance_requirement,
            budget=replace(request.budget, allocation_version=1),
        )
        if legacy_pending or (state is not None and state.run == previous.canonical_run()):
            request = previous
    update = (
        workflow.start(request, current_snapshot=host.baseline)
        if state is None
        else workflow.resume(request, state, current_snapshot=host.baseline)
    )
    while True:
        persist_transitions(store.runtime, update.transitions)
        if update.progress.result is not None:
            return update.progress.result
        action = update.progress.state.pending_actions[0]
        # All external measurements are already durably recorded under LearningPolicy's
        # finite allowances. This native cycle submission performs no external work.
        result = recorded_action(
            store,
            host.pass_id,
            action,
            lambda item: make_cycle_result(
                action=item,
                proposal=ImprovementCycleProposal.create(
                    request=cycle_request_from_action(item),
                    investigation=investigation,
                    batches=batches,
                ),
                resource_units=0,
            ),
        )
        update = workflow.submit(update.progress, result, current_snapshot=host.baseline)


def recurse(host: LearningHost, request: RSIRequest, reviewer: Reviewer) -> RSIResult:
    store = host.store
    routes = (
        (HISTORICAL_EVALUATION_ACTION_KIND, "experimenter"),
        (FORWARD_SHADOW_ACTION_KIND, "experimenter"),
        (INDEPENDENT_REVIEW_ACTION_KIND, "reviewer"),
        (APPLY_CANDIDATE_ACTION_KIND, "applier"),
        (ROLLBACK_APPLICATION_ACTION_KIND, "applier"),
        (VERIFY_APPLICATION_ACTION_KIND, "verifier"),
    )

    class BoundReviewer:
        def review(self, action: Action) -> ActionResult:
            result = reviewer.review(action)
            if result.disposition == "succeeded":
                report = review_from_result(result)
                if report.review.reviewer_id != host.inputs.value["configuration"]["reviewer_id"]:
                    raise ValueError("review does not match the configured independent reviewer")
            return result

    registry = CapabilityRegistry(
        routes=tuple(
            CapabilityRoute(action_kind=kind, family=family, posture="automatic")
            for kind, family in routes
        ),
        implementations=(host, BoundReviewer()),
    )
    workflow = RSIWorkflow(registry)
    state = store.runtime.resume(request.canonical_run().run_id)
    prior = host.baseline
    application_state = None
    if state is not None and state.status == "completed" and request.activate:
        governance = SelfChangePolicy.governance_result(request, state)
        if governance.disposition == "accepted":
            approval = SelfChangePolicy.approval(request, governance)
            application_request = SelfChangePolicy.application_request(
                approval,
                current_snapshot=host.baseline,
            )
            application_state = store.runtime.resume(application_request.canonical_run().run_id)
            if application_state is not None:
                _, projection = replay_application_state(application_request, application_state)
                prior = (
                    projection.rollback.restored_snapshot
                    if projection.rollback is not None
                    else projection.application.produced_snapshot
                    if projection.application is not None
                    else host.baseline
                )
    # Rehydrate the exact recorded frontier. An in-flight local CAS is reconciled
    # below with its receipt and the actual profile, through native submission.
    update = (
        workflow.start(request, current_snapshot=prior)
        if state is None
        else workflow.resume(
            request, state, current_snapshot=prior, application_state=application_state
        )
    )
    while True:
        persist_transitions(store.runtime, update.transitions)
        progress = update.progress
        if progress.result is not None:
            return progress.result
        action = progress.state.pending_actions[0]
        if store.active != prior and action.kind not in {
            APPLY_CANDIDATE_ACTION_KIND,
            ROLLBACK_APPLICATION_ACTION_KIND,
        }:
            raise ValueError("active strategy drifted from the native workflow frontier")
        result = recorded_action(
            store,
            host.pass_id,
            action,
            lambda item: registry.execute(registry.resolve(item)),
        )
        current = store.active
        update = workflow.submit(
            progress,
            result,
            prior_snapshot=prior,
            current_snapshot=current,
            authority="automatic",
        )
        prior = current
