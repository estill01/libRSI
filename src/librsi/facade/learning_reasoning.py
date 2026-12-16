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
from ..records import Observation, Outcome
from ..resources import BudgetExceeded, Cancelled, Ledger
from ..runtime import Action, ActionResult, RuntimeEngine, RuntimeFailure
from .learning_host import LearningHost
from .learning_requests import reasoning_run
from .learning_workflows import recorded_action


def dispatch_marker(inputs: Observation, action: Action, role: str) -> tuple[str, Observation]:
    """A durable intent names the exact pass and action. It cannot prove a send."""
    return f"reasoning-dispatch:{action.root}", Observation(
        kind="learning.reasoning-dispatch",
        target_snapshot=inputs.target_snapshot,
        source_refs=(inputs.ref, action.ref, action.input_refs[0]),
        value={"role": role},
    )


def usage_scope(operation: ActionResult) -> str:
    """Identify the owner of a saved debit without changing historical feedback."""
    metadata = operation.metadata
    scope = metadata.get("reasoning_usage_scope")
    if scope is None:
        if "model_receipt" in metadata:
            return "model-receipt"
        return "legacy-account" if "reasoning_usage" in metadata else "unreported"
    if (
        scope not in ("invocation", "unattributed", "interrupted")
        or "model_receipt" in metadata
        or (scope == "invocation") != ("reasoning_usage" in metadata)
        or (
            scope == "interrupted"
            and (operation.disposition != "failed" or "calls" in operation.resource_usage)
        )
    ):
        raise ValueError("invalid reasoning usage scope")
    return scope


def check_model_receipt(operation: ActionResult, request: ReasoningRequest) -> None:
    """Check correlation and accidental drift. Metadata is not a signed invoice."""
    usage_scope(operation)
    metadata = operation.metadata
    if "intelligence_incomplete" in metadata and (
        metadata["intelligence_incomplete"] is not True
        or operation.disposition != "failed"
        or operation.resource_usage.get("calls") != 1
        or metadata.get("reasoning_usage_scope") not in ("invocation", "unattributed")
        or any(k in metadata for k in ("model_receipt", "intelligence_receipt"))
    ):
        raise ValueError("invalid incomplete consultation")
    if "intelligence_receipt" in metadata or "intelligence_receipt_root" in metadata:
        from ..intelligence.native import verify_consultation

        verify_consultation(operation, request)
        return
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
    for completed in state.results:
        check_model_receipt(completed, request)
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
        key, dispatch = dispatch_marker(host.inputs, action, request.kind)
        marker = host.store.cached(host.pass_id, key)
        if marker is not None and marker != dispatch:
            raise ValueError("metered dispatch belongs to different reasoning inputs")
        interrupted: BaseException | None = None

        def execute(item: Action) -> ActionResult:
            nonlocal interrupted
            # recorded_action returns a cached result before reaching here.
            # A marker alone cannot prove whether the provider ran.
            if marker is not None:
                failure = make_reasoning_failure(
                    action=item,
                    failure=RuntimeFailure(
                        classification="execution",
                        message="Unsettled reasoning dispatch. Reconcile with the host before further work.",
                        retryable=False,
                    ),
                )
                return replace(failure, metadata={"reasoning_usage_scope": "interrupted"})
            # The native run budgets backend invocations. Participating
            # backends meter all nested operations in a separate shared ledger.
            ledger = getattr(backend, "ledger", None)
            account = ledger.child(request.root) if isinstance(ledger, Ledger) else None
            # A scoped model session can be shared across concurrent decisions,
            # even identical requests. Its route invoice belongs to this call
            # alone. Never take a delta of a shared ledger or read a tail item.
            capture = getattr(type(backend), "_capture_model_receipt", None)
            advise = getattr(type(backend), "_capture_intelligence", None)
            metered = account is not None or capture is not None or advise is not None
            if metered:
                host.store.remember(host.pass_id, key, dispatch)
            receipts: list[FrozenMap] = []
            consultations: list[FrozenMap] = []
            received = False

            def receive(value: object) -> None:
                from ..intelligence.native import _summary

                nonlocal received
                if not calls or received:
                    consultations.clear()
                    raise ValueError("expected a single consultation")
                received = True
                consultations.append(_summary(request, value))

            usage: dict[str, int | float] = {}
            calls = 0
            try:
                if account is not None:
                    account.check()
                if advise is not None:
                    if capture is not None or account is None:
                        raise ValueError("a consultation needs one scoped account")
                    scope = advise(backend, request, receive)
                elif capture is not None:
                    scope = capture(backend, request, receipts.append)
                else:
                    scope = nullcontext()
                monitor = account._invocation_usage() if account else nullcontext(usage)
                with scope, monitor as usage:
                    calls = 1
                    proposal = backend.respond(request)
                if advise is not None:
                    from ..intelligence.native import _covered

                    if (
                        not consultations
                        or not consultations[0]["used"]
                        or not _covered(consultations[0], usage)
                    ):
                        raise ValueError("no usable, metered consultation")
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
            except BaseException as error:
                if not isinstance(error, Exception):
                    if not metered:
                        raise
                    # A cooperative hard interruption can still preserve the
                    # observed charges. Re-raise after caching the failure.
                    interrupted = error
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
                        if metered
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
            if not calls or (consultations and not consultations[0]["dispatched"] and not usage):
                # A refused preflight or an unsent consultation with a
                # confirmed zero invoice has no provider debit. Do not read
                # previous spend on this named account as a new debit.
                usage = dict.fromkeys(account.usage, 0)
            result = replace(
                result,
                metadata={
                    **result.metadata,
                    "reasoning_usage_scope": "invocation" if usage else "unattributed",
                    **({"reasoning_usage": usage} if usage else {}),
                    **(
                        {"intelligence_incomplete": True}
                        if advise is not None and calls and not consultations
                        else {}
                    ),
                },
            )
            if consultations:
                from ..intelligence.native import _binding

                (advice,) = consultations
                result = replace(
                    result,
                    metadata={
                        **result.metadata,
                        "intelligence_receipt": advice,
                        "intelligence_receipt_root": _binding(result, advice),
                    },
                )
            return result

        result = recorded_action(host.store, host.pass_id, action, execute)
        if interrupted is not None:
            raise interrupted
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
