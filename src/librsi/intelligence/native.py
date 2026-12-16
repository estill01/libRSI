"""Bind one private consultation to an AdaptiveLoop action without publishing its inputs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..discovery.records import number
from ..identity import FrozenMap, digest
from ..reasoning import ReasoningRequest
from ..resources.allocation import _price
from ..runtime import ActionResult
from ._assessment import STATUSES, Consultation
from .contracts import _meters, _pin
from .selection import _KINDS, Selection

__all__ = ["verify_consultation"]

_SCHEMA = "librsi.intelligence-use/v1"
_PINS = ("request_root", "selection_root", "consultation_root", "operation")
_OPTIONAL = ("question_root", "grant_root", "answer_root")
_FIELDS = frozenset(
    (
        "schema",
        "stage",
        "kind",
        "reason",
        "count",
        "eligible",
        "status",
        "dispatched",
        "used",
        "maximum",
        "actual",
        "elapsed",
        *_PINS,
        *_OPTIONAL,
    )
)
_STOPS = {"learned_stop", "no_eligible_offer", "low_value", "insufficient_information"}


def _summary(request: ReasoningRequest, receipt: object) -> FrozenMap:
    """Project only the receipt produced by this exact invocation."""
    if type(receipt) is not Consultation or type(receipt.selection) is not Selection:
        raise ValueError("expected an owner consultation")
    # Consultation already reconstructs and checks the immutable selection.
    plan = receipt.selection
    row = FrozenMap(
        dict(
            schema=_SCHEMA,
            stage=receipt.stage,
            request_root=request.root,
            selection_root=plan.root,
            consultation_root=receipt.root,
            operation=receipt.operation,
            question_root=receipt.request_root,
            grant_root=receipt.grant_root,
            answer_root=receipt.answer_root,
            kind=None if plan.choice is None else plan.estimates[plan.choice]["offer"]["kind"],
            count=len(plan.estimates),
            eligible=len(plan.ranking) - 1,
            reason=plan.reason,
            status=receipt.status,
            dispatched=receipt.dispatched,
            used=receipt.used,
            maximum=receipt.maximum,
            actual=receipt.actual,
            elapsed=receipt.elapsed,
        )
    )
    _validate(row, request)
    return row


def _validate(row: Mapping[str, Any], request: ReasoningRequest) -> None:
    # Check every published field even when the digest was recomputed locally.
    if row.keys() != _FIELDS:
        raise ValueError("unexpected intelligence receipt fields")
    for key in _PINS:
        _pin(row[key])
    for key in _OPTIONAL:
        if row[key] is not None:
            _pin(row[key])
    number(row["elapsed"], positive=True)
    maximum = _meters(row["maximum"])
    status = row["status"]
    sent = row["dispatched"]
    stopped = row["kind"] is None
    if (
        row["schema"] != _SCHEMA
        or row["stage"] != request.kind
        or row["request_root"] != request.root
        or type(row["count"]) is not int
        or type(row["eligible"]) is not int
        or not 0 <= row["eligible"] <= row["count"]
        or type(sent) is not bool
        or status not in STATUSES
        or row["used"] is not (status == "answered")
        or (sent and (stopped or not row["question_root"] or not row["grant_root"]))
        or (
            not sent
            and (row["answer_root"] or status in {"answered", "abstained", "overrun", "uncertain"})
        )
        or (
            stopped
            and (
                row["reason"] not in _STOPS
                or any(maximum.values())
                or row["question_root"]
                or row["grant_root"]
            )
        )
        or (
            not stopped
            and (
                row["kind"] not in _KINDS
                or not row["eligible"]
                or row["reason"] not in {"expected_net_benefit", "learned"}
            )
        )
    ):
        raise ValueError("unbound intelligence receipt")
    actual = row["actual"]
    if actual is None:
        if status != "uncertain":
            raise ValueError("missing intelligence charge")
    elif (
        _meters(actual).keys() != maximum.keys()
        or status == "uncertain"
        or (sent and not row["answer_root"])
        or (not sent and any(actual.values()))
        or any(_price(actual[key]) > _price(maximum[key]) for key in maximum)
        != (status == "overrun")
    ):
        raise ValueError("invalid intelligence charge")


def _covered(row: Mapping[str, Any], usage: Mapping[str, Any]) -> bool:
    """A reported invoice and any retained hold belong inside the host's account."""
    if row["dispatched"] and not usage:
        return False
    charged = row["actual"] if row["actual"] is not None else row["maximum"]
    return all(_price(amount) <= _price(usage.get(key, 0)) for key, amount in charged.items())


def _binding(action: ActionResult, row: Mapping[str, Any]) -> str:
    return digest(
        [
            action.root,
            row,
            action.metadata.get("reasoning_usage_scope"),
            action.metadata.get("reasoning_usage"),
        ]
    )


def verify_consultation(
    action: ActionResult, request: ReasoningRequest, *, receipt: Consultation | None = None
) -> None:
    """Check an action against its request and optionally the owner's retained receipt.

    The binding detects substitution against a trusted history. It cannot
    authenticate a remote bill or establish a benefit from the answer.
    """
    metadata = action.metadata
    row = metadata.get("intelligence_receipt")
    usage = metadata.get("reasoning_usage")
    if (
        not isinstance(row, Mapping)
        or "intelligence_incomplete" in metadata
        or ("reasoning_usage" in metadata and (not isinstance(usage, Mapping) or not usage))
        or not action.action.input_refs
        or action.action.input_refs[0] != request.ref
        or action.resource_usage.get("calls") != 1
        or "model_receipt" in metadata
        or "model_receipt_root" in metadata
        or metadata.get("reasoning_usage_scope") != ("invocation" if usage else "unattributed")
        or _binding(action, row) != metadata.get("intelligence_receipt_root")
    ):
        raise ValueError("intelligence receipt does not match its reasoning call")
    _validate(row, request)
    if usage:
        _meters({k: v for k, v in usage.items() if k not in ("memory_mb", "seconds")})
        for key in ("memory_mb", "seconds"):
            number(usage.get(key, 0), positive=True)
    if action.disposition == "succeeded" and (not row["used"] or not _covered(row, usage or {})):
        raise ValueError("intelligence receipt does not support a proposal")
    if receipt is not None and digest(_summary(request, receipt)) != digest(row):
        raise ValueError("intelligence receipt differs from owner record")
