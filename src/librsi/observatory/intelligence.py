"""Aggregate views of a host's selection, optional consultation and local test.

Nothing here asks for advice or approves a purchase, trial or change. An
application can publish each checkpoint on its existing investigation stream.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict, Unpack

from .contracts import Context, Costs, Document, canonical, evidence_map, label, require

if TYPE_CHECKING:
    from ..intelligence.dispatch import Consultation, LocalAssessment
    from ..intelligence.selection import Selection
    from ..intelligence.understanding import Understanding

SCHEMA = "librsi.intelligence-review/v1"
SOURCE = "librsi.intelligence"
_METERS = "cost_usd model_calls tokens compute_units evaluations"
_HISTORY = "attempts support missing failures estimate uncertainty score cost historical_cost"
_REASONS = ("cap:dollars", "cap:delay", "low_value", "insufficient_information")
# Keep the budget for each observation, even with many competing sources.
_PREVIEW = 8


class _Step(TypedDict):
    panel: str
    receipt: NotRequired[Consultation | None]
    review: NotRequired[Understanding | None]
    outcome: NotRequired[LocalAssessment | None]


def _numbers(data: Mapping[str, Any], fields: str) -> Document:
    values = {k: data[k] for k in fields.split() if k in data}
    require(
        all(v is None or type(v) in (int, float) for v in values.values()),
        "Expected numeric intelligence aggregates",
    )
    return values


def _reasons(row: Document) -> list[str]:
    offer = row["offer"]
    # Host vetoes can contain private text, including the same words as a
    # built-in reason. Never display them or interpret them as a price veto.
    blocks = offer["blocked"]
    reasons = [r for r in _REASONS if row["reasons"].count(r) > blocks.count(r)]
    if blocks:
        reasons.append("restricted")
    return reasons


def _alternative(rank: int | None, row: Document) -> Document:
    offer = row["offer"]
    terms = _numbers(offer, "cost verification implementation uncertainty risk delay")
    terms["gross"] = offer["benefit"]
    adjusted = _numbers(row, "total delay_cost benefit net")
    # An exact decimal comparison may distinguish identically displayed nets.
    # Show the original ratios. Never rerank them in the browser.
    ratios = {}
    for key in adjusted:
        if (ratio := row.get(key + "_ratio")) is not None:
            require(
                len(ratio) == 2 and all(type(n) is int for n in ratio) and ratio[1] > 0,
                "Invalid projected price",
            )
            ratios[key] = [str(n) for n in ratio]
    return dict(
        rank=rank,
        kind=offer["kind"],
        eligible=rank is not None,
        reasons=_reasons(row),
        **terms,
        **adjusted,
        ratios=ratios,
        history=_numbers(row["evidence"], _HISTORY) if row["evidence"] else None,
    )


def _choice(selection: Selection, panel: str) -> Document:
    from ..intelligence.selection import Selection

    require(type(selection) is Selection, "Supply a local intelligence selection")
    # Recompute eligibility, prices and ranking from the retained record.
    # This historical read never contacts the source or reopens a policy store.
    selection.validate()
    source = selection.to_dict()
    require(source["schema"] == "intelligence.selection.v1", "Unknown selection schema")
    estimates = source["estimates"]
    order = {name: i for i, name in enumerate(source["ranking"], start=1)}
    eligible = {k for k, row in estimates.items() if row["eligible"] is True}
    require(order.keys() == eligible | {"stop"}, "Incomplete selection ranking")
    choice, default = source["choice"], source["default"]
    policy = source["policy"]
    options: list[Document] = []
    for name, rank in order.items():
        if name != "stop" and (len(options) < _PREVIEW or name in (choice, default)):
            options.append(_alternative(rank, estimates[name]))
    blocked: Counter[str] = Counter()
    for name, row in estimates.items():
        if name not in eligible:
            blocked.update(_reasons(row))
            if len(options) < _PREVIEW:
                options.append(_alternative(None, row))
    return dict(
        schema=SCHEMA,
        panel=label(panel, maximum=192, required=True),
        selection_root=selection.root,
        reason=source["reason"],
        **_numbers(source, "available delay_price margin max_delay"),
        choice=order.get(choice),
        default=order.get(default),
        stop_rank=order["stop"],
        count=len(estimates),
        eligible=len(eligible),
        exclusions=dict(blocked),
        options=options,
        policy=dict(
            status=policy["status"], changed=policy["changed"], **_numbers(policy, "training_cost")
        ),
    )


def _project(
    selection: Selection,
    *,
    panel: str,
    receipt: Consultation | None = None,
    review: Understanding | None = None,
    outcome: LocalAssessment | None = None,
) -> Document:
    result = _choice(selection, panel)
    if receipt is not None:
        from ..intelligence.dispatch import Consultation

        require(
            type(receipt) is Consultation and receipt.selection.root == selection.root,
            "Consultation belongs to another selection",
        )
        result["consultation"] = dict(
            root=receipt.root,
            stage=receipt.stage,
            status=receipt.status,
            dispatched=receipt.dispatched,
            used=receipt.used,
            operation=receipt.operation,
            grant_root=receipt.grant_root,
            request_root=receipt.request_root,
            answer_root=receipt.answer_root,
            elapsed=receipt.elapsed,
            maximum=_numbers(receipt.maximum, _METERS),
            actual=_numbers(receipt.actual, _METERS) if receipt.actual is not None else None,
        )
    if review is not None:
        from ..intelligence.understanding import Understanding

        require(type(review) is Understanding, "Supply a local knowledge review")
        result["review"] = dict(
            root=review.root,
            previous=review.previous,
            kind=review.kind,
            verdict=review.verdict,
            conclusions=len(review.conclusions),
            missing=len(review.missing),
            counterexamples=len(review.counterexamples),
            conflicts=len(review.conflicts),
            omissions=len(review.omissions),
            changed=len(review.changed),
        )
    if outcome is not None:
        from ..intelligence.dispatch import LocalAssessment

        require(type(outcome) is LocalAssessment, "Supply a local assessment")
        outcome.validate(selection, receipt=receipt, review=review)
        result["assessment"] = dict(
            root=outcome.root,
            disposition=outcome.disposition,
            comparison_root=outcome.comparison_root,
            measured=outcome.measured,
            benefit=outcome.benefit,
            cost=outcome.cost,
            net=outcome.net,
            uncertainty=outcome.uncertainty,
        )
    # Exact price ratios can be long. Trim the preview to this event's
    # 16 KiB budget, keeping the decision and its counterfactual.
    options = result["options"]
    while options and len(canonical(result)) > 16384:
        if options[-1]["rank"] in (result["choice"], result["default"]) and options[-1]["eligible"]:
            break
        options.pop()
    return evidence_map(result)


def record_intelligence(
    context: Context, selection: Selection, *, usage: Costs | None = None, **step: Unpack[_Step]
) -> None:
    """Publish one host-approved checkpoint with optional cumulative usage.

    Supply panel, and the receipt, review and outcome available at this step.
    Keep original inputs for verify_intelligence. A later checkpoint may
    reference the same expense. Never add these snapshots together.
    """
    data = _project(selection, **step)
    if "assessment" in data:
        status = data["assessment"]["disposition"]
        subject = "Local decision"
    elif "review" in data:
        status = data["review"]["verdict"]
        subject = "Condition check"
    elif "consultation" in data:
        status = data["consultation"]["status"]
        subject = "Consultation"
    else:
        status = "selected" if data["choice"] else "stopped"
        subject = "Source selection"
    context.emit(
        "decision",
        f"{data['panel']} · {subject}",
        f"{subject} · {status.replace('_', ' ')}. {data['eligible']} of {data['count']} options eligible.",
        actor="Application",
        source=SOURCE,
        evidence=data,
        usage=usage,
        disposition=status,
        limitation="The host supplies estimates and outcomes. Advice and logical checks grant no authority to spend or deploy.",
    )


def verify_intelligence(
    evidence: Mapping[str, Any], selection: Selection, **step: Unpack[_Step]
) -> None:
    """Match the entire projection against the retained owner records.

    This does not authenticate the source, repeat the trial, check the
    underlying observations or establish that an earlier grant remains valid.
    """
    require(
        canonical(_project(selection, **step)) == canonical(evidence_map(evidence)),
        "Intelligence review differs from the supplied selection or evidence",
    )
