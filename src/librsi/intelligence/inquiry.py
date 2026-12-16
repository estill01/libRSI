"""Let an existing Discovery acquisition ask a registered intelligence route.

Sessions alone own selection, the reservation, dispatch and settlement.
The route supplies bytes, never a second ledger or adoption authority.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ..discovery.acquisition import Answer, Inquiry
from ..discovery.records import number
from ..identity import FrozenMap, digest
from ..reasoning import REASONING_KINDS
from ..resources.allocation import _price
from ..sessions import Sessions
from .contracts import Question, Reply, _name, _pin
from .dispatch import Consent, Route

__all__ = ["bind", "question", "settle_reply", "verify_reply"]

_SCHEMA = "librsi.intelligence.inquiry/v1"
type Data = dict[str, Any]
type Authorize = Callable[[Route, str], Consent | None]


def _cost(usage: Mapping[str, int | float]) -> dict[str, float]:
    return {"dollars" if k == "cost_usd" else k: v for k, v in usage.items()}


def _reference(content: Mapping[str, Any]) -> bool:
    return content.keys() == {"reference"} and bool(_name(content["reference"]))


@dataclass(frozen=True, slots=True)
class _Delivery:
    route: Route
    consent: Consent
    stage: str
    namespace: str
    authorize: Authorize
    check: Callable[[str], bool]
    clock: Callable[[], float]
    base: Inquiry

    @property
    def version(self) -> str:
        return digest(
            [
                _SCHEMA,
                self.namespace,
                self.stage,
                self.route.root,
                self.consent.root,
                self.base.to_dict(),
            ]
        )

    def revoked(self) -> bool:
        """Recheck status on every dispatch and reuse, even after restart."""
        try:
            current = self.authorize(self.route, self.stage)
            return not (
                type(current) is Consent
                and current == self.consent
                and number(self.clock(), positive=True) < self.base.expires_at
            )
        except Exception:
            return True

    def project(self, action_id: str, before: float) -> Question:
        if type(action_id) is not str or not action_id.startswith("question:"):
            raise ValueError("expected a native acquisition identity")
        _pin(action_id.removeprefix("question:"))
        if number(before, positive=True) > self.base.expires_at:
            raise ValueError("invalid session deadline")
        return Question(
            operation=digest([_SCHEMA, self.version, action_id]),
            stage=self.stage,
            contract=self.route.contract,
            sources=self.route.offer.sources,
            terms=self.route.terms,
            fields=self.base.fields,
            maximum=self.route.maximum,
            expires_at=int(before),
        )

    def vet(self, request: Question, reply: Reply, *, issued: float) -> Answer:
        """Once request and meters match, even a rejection carries the bill."""
        reply.bind(request)
        actual = _cost(reply.actual)

        def refuse(reason: str = "denied") -> Answer:
            return Answer(self.base.respondent, None, actual, reason)

        if (
            reply.status != "answered"
            or reply.expires_at != request.expires_at
            or any(_price(n) > _price(request.maximum[k]) for k, n in reply.actual.items())
        ):
            return refuse()
        try:
            now = number(self.clock(), positive=True)
            if not issued <= now < request.expires_at:
                return refuse("expired")
            if self.revoked():
                return refuse("revoked")
            reply.validate(request, check=_reference)
            ref = reply.content["reference"]
            if self.check(ref) is not True:
                return refuse()
            if self.revoked():
                return refuse("revoked")
            if not now <= number(self.clock(), positive=True) < request.expires_at:
                return refuse("expired")
        except Exception:
            return refuse()
        return Answer(self.base.respondent, ref, actual)

    def __call__(self, row: FrozenMap) -> Answer | None:
        # Native Inquiry has already reserved the full quote and called
        # SessionStore.dispatch. Only this projection reaches the source.
        if (
            row["source"] != self.base.source
            or row["version"] != self.version
            or row["kind"] != self.base.kind
            or digest(row["fields"]) != digest(self.base.fields)
        ):
            raise ValueError("question differs from the approved request")
        send = self.route.send
        # SessionStore alone adds measured local waiting to the invoice.
        zero = dict.fromkeys(_cost(self.route.maximum), 0)
        if not int(row["expires_at"]):
            return Answer(self.base.respondent, None, zero, "expired")
        request = self.project(row["id"], row["expires_at"])
        raw = request.encode()
        if send is None or self.revoked():
            return Answer(self.base.respondent, None, zero, "revoked")
        now = number(self.clock(), positive=True)
        if not self.base.available(now) or now >= request.expires_at:
            return Answer(self.base.respondent, None, zero, "expired")
        try:
            reply = Reply.from_json(send(raw))
            return self.vet(request, reply, issued=now)
        except Exception:
            # Unknown incurrence. Keep the full native reservation. Never
            # turn a missing, malformed or misdirected invoice into a zero.
            return None


class _BoundInquiry(Inquiry):
    """Retain native semantics while checking the binding and reference at reuse."""

    def __post_init__(self) -> None:
        super().__post_init__()
        delivery = self.handler
        if (
            type(delivery) is not _Delivery
            or self.revoked != delivery.revoked
            or digest(self.to_dict())
            != digest(
                dict(
                    delivery.base.to_dict(), version=delivery.version, handler=True, revocable=True
                )
            )
        ):
            raise ValueError("bind a fresh inquiry when changing terms")

    def usable(self, receipt: Data, now: float, *, operational: bool = False) -> bool:
        if not super().usable(receipt, now, operational=operational):
            return False
        delivery = self.handler
        assert type(delivery) is _Delivery
        # A fractional session deadline is rounded down on the wire.
        # Recheck the local handle even on an owner-attested late answer.
        try:
            expiry = min(
                int(receipt["request"]["valid_before"]), receipt["settled_at"] + self.retention
            )
            reference = _name(receipt["result"]["reference"])
            live = number(delivery.clock(), positive=True)
            return (
                now < expiry
                and receipt["settled_at"] <= live < expiry
                and _within(self, receipt)
                and delivery.check(reference) is True
                and not delivery.revoked()
                and live <= number(delivery.clock(), positive=True) < expiry
            )
        except Exception:
            return False


def _same_charge(reply: Reply, receipt: Data) -> bool:
    minimum = receipt.get("minimum", {})
    return minimum.keys() <= {"seconds"} and receipt["actual"] == {**_cost(reply.actual), **minimum}


def _within(inquiry: Inquiry, receipt: Data) -> bool:
    actual = receipt["actual"]
    minimum = receipt.get("minimum", {})
    return (
        minimum.keys() <= {"seconds"}
        and actual.keys() <= inquiry.maximum.keys()
        and actual.keys() - {"seconds"} == inquiry.maximum.keys() - {"seconds"}
        and all(_price(n) <= _price(inquiry.maximum[k]) for k, n in actual.items())
    )


def bind(
    route: Route,
    *,
    namespace: str,
    consent: Consent,
    authorize: Authorize,
    fields: Mapping[str, Any],
    check: Callable[[str], bool],
    retention: float,
    stage: str = "retrieval",
    permitted: bool = False,
    operational: bool = False,
    contains_answers: bool = False,
    clock: Callable[[], float] = time.time,
    wait_seconds: float | None = None,
) -> Inquiry:
    """Register a reference-only source with the ordinary Sessions controller.

    Use a stable, distinct namespace for each session store. Supply the
    session clock and cheap local authority and reference checks. The host
    controls the content each opaque identifier addresses. A change to
    that contract requires a new revision. No calls take place here.
    """
    if type(route) is not Route or type(consent) is not Consent or consent.route_root != route.root:
        raise ValueError("pin the exact route and consent")
    if _name(stage) not in route.stages or stage in REASONING_KINDS:
        raise ValueError("choose a registered reference stage")
    if not all(callable(fn) for fn in (authorize, check, clock)):
        raise TypeError("supply local authorization, reference checks and a clock")
    if type(permitted) is not bool:
        raise TypeError("permission must be explicit")
    maximum = _cost(route.maximum)
    if wait_seconds is not None:
        if number(wait_seconds) <= 0:
            raise ValueError("supply a positive wait limit")
        maximum["seconds"] = wait_seconds
    # Route.permissions includes every component of a combined service.
    allowed = (
        permitted
        and route.send is not None
        and not route.offer.blocked
        and route.permissions(stage) <= set(consent.permissions)
    )
    data: Data = dict(
        source=route.offer.name,
        kind="external",
        respondent=route.offer.name,
        maximum=maximum,
        expires_at=min(route.expires_at, consent.expires_at),
        retention=retention,
        allow=route.fields,
        fields=fields,
        permitted=allowed,
        operational=operational,
        contains_answers=contains_answers,
    )
    base = Inquiry(version=_SCHEMA, **data)
    delivery = _Delivery(route, consent, stage, _name(namespace), authorize, check, clock, base)
    # Validate the maximum-size wire form before a session reserves anything.
    delivery.project("question:" + "0" * 64, base.expires_at).encode()
    return _BoundInquiry(
        version=delivery.version, handler=delivery, revoked=delivery.revoked, **data
    )


def question(inquiry: Inquiry, receipt: Data) -> Question:
    """Reconstruct one dispatched question from the trusted session journal."""
    handler = inquiry.handler
    if (
        type(inquiry) is not _BoundInquiry
        or type(handler) is not _Delivery
        or receipt.get("stage") != "acquisition"
        or receipt.get("status") not in {"dispatched", "settled", "failed"}
        or "dispatched_at" not in receipt
        or receipt["maximum"] != inquiry.maximum
        or digest(receipt["request"]["inquiry"]) != digest(inquiry.to_dict())
        or digest(receipt["request"]["fields"]) != digest(inquiry.fields)
    ):
        raise ValueError("receipt differs from the registered source")
    return handler.project(receipt["action_id"], receipt["request"]["valid_before"])


def verify_reply(inquiry: Inquiry, receipt: Data, raw: bytes) -> None:
    """Check an accepted wire reply against its trusted settled session receipt.

    Historical comparison only. Ask inquiry.usable separately for live access.
    """
    request = question(inquiry, receipt)
    reply = Reply.from_json(raw)
    reply.validate(request, check=_reference)
    if (
        not inquiry.matches(receipt)
        or receipt["status"] != "settled"
        or receipt["overrun"]
        or receipt["result"]["disposition"] != "accepted"
        or not receipt["dispatched_at"] <= receipt["settled_at"] < request.expires_at
        or receipt["submission"] != receipt["invoice"]
        or reply.status != "answered"
        or reply.expires_at != request.expires_at
        or receipt["result"]["reference"] != reply.content["reference"]
        or not _within(inquiry, receipt)
        or not _same_charge(reply, receipt)
    ):
        raise ValueError("wire answer differs from the settled acquisition")


def settle_reply(session: Sessions, session_id: str, question_id: str, raw: bytes) -> Data:
    """Validate a delayed reply and settle its existing reservation once."""
    receipt = session.store.receipt(session_id, question_id)
    spec = session.host.discovery
    if not receipt or spec is None or receipt["stage"] != "acquisition":
        raise ValueError("unknown information acquisition")
    inquiry = spec.inquiries[receipt["request"]["method"]]
    request = question(inquiry, receipt)
    handler = inquiry.handler
    assert type(handler) is _Delivery
    if receipt["status"] == "settled":
        verify_reply(inquiry, receipt, raw)
        return session.report(session_id)
    reply = Reply.from_json(raw)
    if receipt["status"] == "failed":
        # No rejected content survives in the journal. Check the original
        # charge only. A resubmission cannot replace it or revive the handle.
        reply.bind(request)
        if not inquiry.matches(receipt) or not _same_charge(reply, receipt):
            raise ValueError("wire invoice differs from the rejected acquisition")
        return session.report(session_id)
    answer = handler.vet(request, reply, issued=receipt["dispatched_at"])
    return session.answer(
        session_id,
        question_id,
        source=inquiry.source,
        version=inquiry.version,
        respondent=answer.respondent,
        reference=answer.reference,
        disposition=answer.disposition,
        actual=answer.actual,
    )
