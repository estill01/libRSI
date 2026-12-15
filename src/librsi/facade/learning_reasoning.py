"""One durable bounded host reasoning call, shared by reflection and proposals."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import replace

from ..identity import FrozenMap, digest
from ..reasoning import (
    ReasoningBackend,
    ReasoningRequest,
    ReasoningResult,
    ReasoningResultValidator,
    make_reasoning_action,
    make_reasoning_action_result,
    make_reasoning_failure,
    reasoning_result_from_action_result,
)
from ..records import Outcome
from ..resources import BudgetExceeded, Cancelled, Ledger
from ..runtime import Action, ActionResult, RuntimeEngine, RuntimeFailure
from .learning_host import LearningHost
from .learning_requests import reasoning_run
from .learning_workflows import recorded_action


def check_model_receipt(operation: ActionResult, request: ReasoningRequest) -> None:
    """Check correlation and accidental drift. Metadata is not a signed invoice."""
    metadata = operation.metadata
    if "model_receipt" not in metadata and "model_receipt_root" not in metadata:
        return  # Plain backends and historical operations need no model receipt.
    receipt = metadata.get("model_receipt")
    if (
        not isinstance(receipt, Mapping)
        or receipt.get("schema") != "librsi.model-use/v1"
        or receipt.get("identity_format") != "sha256"
        or receipt.get("request_root") != request.root
        or receipt.get("role") != request.kind
        or receipt.get("usage") != metadata.get("reasoning_usage")
        or digest([operation.root, receipt]) != metadata.get("model_receipt_root")
    ):
        raise ValueError("model receipt does not match its reasoning call")


def reason(
    host: LearningHost, backend: ReasoningBackend, request: ReasoningRequest
) -> ReasoningResult | Outcome:
    run = reasoning_run(request)
    state = host.store.runtime.resume(run.run_id)
    if state is None:
        update = RuntimeEngine.start(run)
        assert update.transition is not None
        state = host.store.runtime.append(update.transition)
    if state.run != run:
        raise ValueError("reasoning run inputs have drifted")
    if state.status == "active" and not state.results:
        action = make_reasoning_action(
            run=run,
            action_id=request.request_id,
            request=request,
            budget_reservation={"calls": 1},
        )
        update = RuntimeEngine.request(state, action)
        assert update.transition is not None
        state = host.store.runtime.append(update.transition)
    if state.status == "waiting":
        action = state.pending_actions[0]

        def execute(item: Action) -> ActionResult:
            # The native run budgets backend invocations. Participating
            # backends meter all nested operations in a separate shared ledger.
            ledger = getattr(backend, "ledger", None)
            account = ledger.child(request.root) if isinstance(ledger, Ledger) else None
            # A scoped model session can be shared across concurrent decisions,
            # even identical requests. Its route invoice belongs to this call
            # alone. Never take a delta of a shared ledger or read a tail item.
            capture = getattr(type(backend), "_capture_model_receipt", None)
            receipts: list[FrozenMap] = []
            calls = 0
            try:
                if account is not None:
                    account.check()
                calls = 1
                scope = (
                    capture(backend, request, receipts.append)
                    if capture is not None
                    else nullcontext()
                )
                with scope:
                    proposal = backend.respond(request)
                if account is not None:
                    account.check()
                result = make_reasoning_action_result(
                    action=item, result=proposal, resource_usage={"calls": 1}
                )
                if request.kind == "hypothesis-generation":
                    hypotheses = proposal.content["hypotheses"]
                    if not 2 <= len(hypotheses) <= host.policy.max_candidates:
                        raise ValueError("proposal count exceeds the candidate allowance")
                    roots = set()
                    for hypothesis in hypotheses:
                        model = hypothesis["causal_model"]
                        if set(model) != {"configuration"}:
                            raise ValueError("strategy proposal must contain only configuration")
                        configuration = model["configuration"]
                        host.adapter.validate_configuration(configuration)
                        snapshot = host.store.snapshot(configuration)
                        if snapshot == host.baseline or snapshot.root in roots:
                            raise ValueError("proposals must be distinct revisions of the baseline")
                        roots.add(snapshot.root)
            except Exception as error:
                classification = "execution"
                if isinstance(error, Cancelled):
                    classification = "cancelled"
                elif isinstance(error, BudgetExceeded):
                    classification = "budget-exhausted"
                elif isinstance(error, (ValueError, TypeError, KeyError)):
                    classification = "invalid-result"
                result = make_reasoning_failure(
                    action=item,
                    resource_usage={"calls": calls},
                    failure=RuntimeFailure(
                        classification=classification,
                        # A disclosure check or a host validator can quote
                        # private material. Keep only the failure category.
                        message=f"Scoped reasoning failed ({classification})"
                        if capture is not None
                        else str(error) or type(error).__name__,
                        retryable=False,
                    ),
                )

            if receipts:
                (receipt,) = receipts
                metadata = {
                    **result.metadata,
                    "model_receipt": receipt,
                    "model_receipt_root": digest([result.root, receipt]),
                }
                if receipt["usage"] is not None:
                    metadata["reasoning_usage"] = receipt["usage"]
                return replace(result, metadata=metadata)
            if account is None:
                return result
            return replace(result, metadata={**result.metadata, "reasoning_usage": account.usage})

        result = recorded_action(host.store, host.pass_id, action, execute)
        check_model_receipt(result, request)
        ReasoningResultValidator().validate(state, result)
        update = RuntimeEngine.submit(state, result)
        assert update.transition is not None
        state = host.store.runtime.append(update.transition)
    if state.status == "failed":
        assert state.outcome is not None
        return state.outcome
    proposal = reasoning_result_from_action_result(state.results[-1])
    if state.status != "completed":
        update = RuntimeEngine.complete(
            state,
            Outcome(
                intent=request.ref,
                status="proposed",
                target_snapshot=host.baseline,
                conclusions=(
                    "Bounded strategy revisions proposed; acceptance remains unevaluated"
                    if request.kind == "hypothesis-generation"
                    else "Bounded reflection proposed; acceptance remains unevaluated",
                ),
                lineage=(proposal.ref,),
            ),
        )
        assert update.transition is not None
        host.store.runtime.append(update.transition)
    return proposal
