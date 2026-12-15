"""Optional, proposal-only next-step selection on an anonymous projection."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from ..intake import IntakeNeedsInformation
from ..reasoning import ReasoningRequest
from ..records import Observation
from ..resources import BudgetExceeded, Ledger
from ._goal_run import historical, usage
from ._goal_target import Prepared
from .contracts import Context, Document, Outcome

if TYPE_CHECKING:
    from ..providers.connections import Connections

_FOLLOW_UP = {
    "broaden-cases": "Add fresh cases from a wider range of conditions.",
    "audit-guardrails": "Check how the protected outcomes were measured.",
    "investigate-costs": "Compare the expected gains with implementation and operating costs.",
}


def _request(projection: Document) -> ReasoningRequest:
    public = Observation(kind="comparison.summary", value=projection)
    return ReasoningRequest(
        request_id=public.root,
        kind="reflection",
        input_refs=(public.ref,),
        lineage=(public.ref,),
        instruction=(
            "Suggest one follow-up for this completed comparison. Return one code in summary "
            f"from {', '.join(_FOLLOW_UP)}. Include one supporting observation. "
            "The first check is the objective and any others are protections. No deployment is authorized."
        ),
        context=projection,
    )


def authorize(book: Connections | None, preview: Document) -> None:
    if book is None:
        raise IntakeNeedsInformation(
            "Can you configure an authorized model connection or disable reflection?"
        )
    view = book.view()
    policy = view["policy"]
    if view["revision"] != preview["revision"] or policy["mode"] == "off":
        raise IntakeNeedsInformation(
            "Can you review current model settings or turn off reflection?"
        )
    # Allow for all checks and a three-digit pair count. No examples,
    # scores or user text are needed to check the size of the fixed envelope.
    template = _request(
        dict(
            decision="qualified",
            checks=[dict(result="inconclusive", pairs=128) for _ in preview["measurements"]],
        )
    )
    try:
        preview["model_check"] = book.preview_reasoning(template, revision=view["revision"])
    except BudgetExceeded:
        raise IntakeNeedsInformation(
            "Can you review the token and spending limits in Connections or turn off the suggestion?"
        ) from None
    except PermissionError:
        raise IntakeNeedsInformation(
            "No approved model fits this task. Can you check availability, role pins, context size, rate and preferences in Connections or turn off the suggestion?"
        ) from None
    preview["permissions"].append(
        "After measurement, share only the decision, check statuses and pair counts with the selected model. "
        "It may suggest a next step. Preview uses no model calls."
    )
    limits = preview["limits"]
    limits.update(
        compute_units=limits["compute_units"] + 2 * policy["calls"],
        tokens=policy["tokens"],
        model_calls=policy["calls"],
        cost_usd=policy["max_usd"],
    )


def suggest(
    ctx: Context,
    book: Connections,
    revision: str,
    ledger: Ledger,
    outcome: Outcome,
    plan: Prepared,
    allowed_choices: list[int],
) -> Outcome:
    projection = dict(
        decision=outcome.decision,
        checks=[
            dict(result=c["disposition"], pairs=c["pairs"])
            for c in outcome.evidence.get("criteria", ())
        ],
    )
    request = _request(projection)
    ctx.emit(
        "routing",
        "Request a follow-up suggestion",
        "Share only the decision, check statuses and pair counts. The measured outcome is fixed.",
        source="Connections",
        evidence={
            "schema": "librsi.model-request/v1",
            "status": "pending",
            "shared": projection,
            "revision": revision,
        },
    )
    stale = False

    def before_send() -> None:
        nonlocal stale
        ctx.checkpoint()
        if not plan.current():
            stale = True
            raise PermissionError("The comparison is no longer current")

    def approved() -> bool:
        try:
            return bool(book.view()["revision"] == revision)
        except Exception:
            # Failure to reread authority is not permission to publish.
            return False

    session = None
    advice = None
    try:
        session = book.session(
            ledger,
            revision=revision,
            disclosure=True,
            roles=("reflection",),
            allowed_choices=allowed_choices,
            before_send=before_send,
        )
        answer = session.respond(request)
        before_send()
        # Never display raw model text or use it to authorize subsequent work.
        if approved():
            advice = _FOLLOW_UP.get(answer.content["summary"])
    except (PermissionError, RuntimeError, BudgetExceeded, ValueError):
        pass
    finally:
        receipt = (
            session.receipts[-1]
            if session and session.receipts
            else {"schema": "librsi.model-request/v1", "status": "not_sent"}
        )
        if not approved():
            advice = None
            receipt["publication"] = "withheld"
        ctx.emit(
            "routing",
            "Model suggestion" if advice else "No usable model suggestion",
            advice or "The optional step was unavailable or returned no admissible suggestion.",
            evidence=receipt,
            source="Connections",
            usage=usage(ledger),
            disposition="proposed" if advice else "hold",
            limitation="Unverified suggestion only. No additional work or change is authorized.",
        )
    # Emitting a receipt is itself a cooperative pause boundary.
    if not approved():
        advice = None
        receipt["publication"] = "withheld"
    if stale or not plan.current():
        return historical(
            ctx,
            replace(
                outcome,
                usage=usage(ledger),
                evidence={**outcome.evidence, "model_proposal": None, "model_receipt": receipt},
            ),
        )
    return replace(
        outcome,
        usage=usage(ledger),
        evidence={**outcome.evidence, "model_proposal": advice, "model_receipt": receipt},
    )
