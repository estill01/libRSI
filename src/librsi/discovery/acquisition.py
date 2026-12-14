"""Account-backed external information requests and revocable references.

The host keeps content in its own controlled data store. Only allowlisted
outbound fields, non-secret opaque references and inclusive invoices go into
the session database. A reference is an identifier, never a bearer credential.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field
from queue import Empty, SimpleQueue
from threading import TIMEOUT_MAX, Thread
from time import monotonic
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from ..sessions.execution import UncertainCharge
from ..sessions.host import Cost, amounts, total
from ..sessions.store import SessionStore
from .records import label, labels, number

if TYPE_CHECKING:
    from ..sessions.controller import Sessions
    from ..sessions.execution import Actions
    from ..sessions.rounds import Investigation

type Data = dict[str, Any]


@dataclass(frozen=True)
class Answer:
    respondent: str
    reference: str | None
    actual: Cost
    disposition: str = "accepted"

    def __post_init__(self) -> None:
        label(self.respondent)
        object.__setattr__(self, "actual", amounts(self.actual))
        if self.disposition not in {
            "accepted",
            "denied",
            "cancelled",
            "revoked",
            "disputed",
            "expired",
        }:
            raise ValueError("unsupported answer disposition")
        if self.disposition == "accepted":
            if (
                not self.reference
                or len(label(self.reference)) > 256
                or any(c.isspace() for c in self.reference)
            ):
                raise ValueError("return a short opaque answer reference")
        elif self.reference is not None:
            raise ValueError("an unusable answer cannot include a reference")


@dataclass(frozen=True)
class Snapshot:
    """Offline, versioned, read-only document or dataset reference adapter."""

    respondent: str
    records: Mapping[str, str]
    actual: Cost = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        label(self.respondent)
        object.__setattr__(
            self, "records", FrozenMap({label(k): label(v) for k, v in self.records.items()})
        )
        object.__setattr__(self, "actual", amounts(self.actual))

    @property
    def version(self) -> str:
        return digest(self.records)

    def __call__(self, question: FrozenMap) -> Answer:
        if question["version"] != self.version:
            raise ValueError("snapshot changed")
        reference = self.records.get(question["fields"].get("document"))
        return Answer(
            self.respondent, reference, self.actual, "accepted" if reference else "denied"
        )


@dataclass(frozen=True)
class Inquiry:
    source: str
    version: str
    kind: str
    _: KW_ONLY
    respondent: str
    maximum: Cost
    expires_at: float
    retention: float
    fields: Mapping[str, Any] = field(default_factory=FrozenMap)
    allow: tuple[str, ...] = ()
    permitted: bool = False
    operational: bool = False
    contains_answers: bool = False
    handler: Callable[[FrozenMap], Answer | None] | None = None
    revoked: Callable[[], bool] | None = None

    def __post_init__(self) -> None:
        for name in (self.source, self.version, self.respondent):
            label(name)
        if self.kind not in {
            "expert",
            "adjudication",
            "dataset",
            "document",
            "external",
            "preference",
        }:
            raise ValueError("unsupported information channel")
        if number(self.retention) <= 0 or number(self.expires_at) <= 0:
            raise ValueError("supply positive request deadlines and retention")
        if any(
            type(val) is not bool
            for val in (self.permitted, self.operational, self.contains_answers)
        ):
            raise TypeError("permissions require explicit boolean flags")
        if any(fn is not None and not callable(fn) for fn in (self.handler, self.revoked)):
            raise TypeError("use a host-owned handler and revocation check")
        if isinstance(self.handler, Snapshot) and (
            self.handler.version != self.version or self.handler.respondent != self.respondent
        ):
            raise ValueError("pin the authorized snapshot and respondent")
        allow = labels(self.allow)
        if set(allow) - self.fields.keys():
            raise ValueError("missing declared request fields")
        selected = {k: self.fields[k] for k in allow}
        if any(
            type(v) not in (int, float, bool, str) or len(str(v)) > 1024 for v in selected.values()
        ):
            raise ValueError("only short public scalar fields can leave the host")
        object.__setattr__(self, "fields", FrozenMap(selected))
        object.__setattr__(self, "allow", allow)
        object.__setattr__(self, "maximum", amounts(self.maximum))

    def to_dict(self) -> Data:
        return FrozenMap(
            dict(
                source=self.source,
                version=self.version,
                kind=self.kind,
                respondent=self.respondent,
                maximum=self.maximum,
                expires_at=self.expires_at,
                retention=self.retention,
                allow=self.allow,
                content_root=digest(self.fields),
                permitted=self.permitted,
                operational=self.operational,
                contains_answers=self.contains_answers,
                handler=self.handler is not None,
                revocable=self.revoked is not None,
            )
        ).to_dict()

    def available(self, now: float) -> bool:
        if not self.permitted or self.contains_answers or number(now) >= self.expires_at:
            return False
        if self.revoked is None:
            return True
        try:
            return self.revoked() is False
        except Exception:
            # An unreachable rights authority cannot renew a source. Never
            # pass provider errors through a decision or a shareable report.
            return False

    def matches(self, receipt: Data) -> bool:
        """Check the identity of a host-issued final reply, including rejections.

        The digest catches mismatched evidence. A trusted host must supply the
        receipt from its own journal, not from the party proposing a change.
        """
        if (
            receipt.get("status") not in ("settled", "failed")
            or receipt.get("stage") != "acquisition"
        ):
            return False
        body = dict(receipt)
        root = body.pop("answer_root", None)
        try:
            return bool(
                root
                and root == digest(body)
                and receipt["invoice"]
                == digest([receipt["actual"], receipt["result"], receipt["status"] == "failed"])
                and receipt["request"]["inquiry"] == self.to_dict()
                and receipt["request"]["fields"] == dict(self.fields)
                and receipt["result"]["respondent"] == self.respondent
            )
        except (KeyError, TypeError, ValueError):
            return False

    def usable(self, receipt: Data, now: float, *, operational: bool = False) -> bool:
        """Recheck the receipt, exact release and current rights even on cache hits."""
        return bool(
            self.matches(receipt)
            and receipt["status"] == "settled"
            and not receipt["overrun"]
            and receipt["invoice"] == receipt["submission"]
            and receipt["result"].get("disposition") == "accepted"
            and receipt["result"]["reference"]
            and receipt["dispatched_at"]
            <= receipt["settled_at"]
            <= now
            < receipt["request"]["valid_before"]
            and now < receipt["settled_at"] + self.retention
            and self.available(now)
            and (not operational or self.operational)
        )


def settle(
    store: SessionStore,
    sid: str,
    question_id: str,
    *,
    source: str,
    version: str,
    answer: Answer,
    inquiries: Mapping[str, Inquiry],
) -> Data:
    receipt = store.receipt(sid, question_id)
    if not receipt or receipt["stage"] != "acquisition":
        raise ValueError("unknown acquisition request")
    grant = receipt["request"]["inquiry"]
    if (grant["source"], grant["version"], grant["respondent"]) != (
        source,
        version,
        answer.respondent,
    ):
        raise PermissionError("answer is not bound to the approved source and respondent")
    current = inquiries.get(receipt["request"].get("method"))
    if current is None or current.to_dict() != grant:
        raise PermissionError("the question no longer matches its approved inquiry")
    if answer.disposition == "disputed":
        return store._dispute(sid, question_id, answer.actual)
    # Replays must not depend on the availability of the rights service.
    available = (
        answer.disposition == "accepted"
        and receipt["status"] == "dispatched"
        and current.available(store.clock())
    )
    return store._settle(
        sid,
        question_id,
        dict(answer.actual),
        result={
            "respondent": answer.respondent,
            "disposition": answer.disposition,
            "reference": answer.reference,
        },
        failed=answer.disposition != "accepted",
        answer_available=available,
    )


def _deliver(
    handler: Callable[[FrozenMap], Answer | None], question: FrozenMap, deadline: float
) -> Answer | None:
    """Bound local waiting. Only the host can cancel or bill a remote effect.

    The delivery worker has no access to the session store. Once the caller
    stops waiting, a late result must be reconciled using the original ID.
    """
    result: SimpleQueue[Answer | None | BaseException] = SimpleQueue()

    def deliver() -> None:
        try:
            if monotonic() >= deadline:
                result.put(None)
                return
            result.put(handler(question))
        except BaseException as exc:
            result.put(exc)

    Thread(target=deliver, name="librsi-question", daemon=True).start()
    try:
        delivered = result.get(timeout=max(0.0, min(TIMEOUT_MAX, deadline - monotonic())))
    except Empty:
        return None
    if isinstance(delivered, BaseException):
        raise delivered
    return delivered


def request(run: Investigation, token: Data, row: Data, grant: Inquiry) -> Data:
    """Deliver once. Timeouts and deferred answers leave the reservation open."""
    store, sid = run.store, run.session_id
    key = row["question_id"]
    expiry = grant.expires_at
    if token["expires_at"] is not None:
        expiry = min(expiry, token["expires_at"])
    receipt = store.receipt(sid, key)
    if receipt is None or receipt["status"] == "released":
        if not grant.available(token["now"]):
            return {"status": "revoked", "actual": {}}
        store.reserve(
            sid,
            key,
            grant.maximum,
            stage="acquisition",
            request={
                "plan": run.plan.root,
                "inquiry": grant.to_dict(),
                "valid_before": expiry,
                "method": row["method"],
                "fields": dict(grant.fields),
                **({"probe_round": row["index"] + 1} if row["strategy"] == "probe" else {}),
            },
            revision=token["revision"],
            lease=run.lease,
            protect=total(row["quote"], run._checks(row)),
            lifetime_hold=row.get("exploration", {}).get("held", 0),
        )
    elif receipt["status"] in ("settled", "failed"):
        return receipt
    if not store.dispatch(sid, key, revision=token["revision"], lease=run.lease):
        raise UncertainCharge(key)
    question = FrozenMap(
        dict(
            id=key,
            source=grant.source,
            version=grant.version,
            kind=grant.kind,
            fields=grant.fields,
            expires_at=expiry,
        )
    )
    answer: Answer | None
    now = run.clock()
    wait = min(expiry - now, grant.maximum.get("seconds", expiry - now))
    if not grant.available(now) or wait <= 0:
        answer = Answer(grant.respondent, None, {"dollars": 0}, "revoked")
    elif grant.handler:
        started = monotonic()
        try:
            answer = _deliver(grant.handler, question, started + wait)
        except Exception as exc:
            raise UncertainCharge(key) from exc
        finally:
            if "seconds" in grant.maximum:
                store._record_minimum(sid, key, {"seconds": min(wait, monotonic() - started)})
    else:
        answer = None
    if not isinstance(answer, Answer):
        raise UncertainCharge(key)
    result = settle(
        store,
        sid,
        key,
        source=grant.source,
        version=grant.version,
        answer=answer,
        inquiries={row["method"]: grant},
    )
    if result["status"] == "dispatched":
        raise UncertainCharge(key)
    return result


def acquire(run: Investigation, token: Data, row: Data) -> None:
    """Settle one selected acquisition before its associated development run."""
    assert run.host.discovery is not None
    grant = run.host.discovery.inquiries[row["method"]]
    receipt = request(run, token, row, grant)
    cost = receipt["actual"].get("dollars", 0)
    row["acquisition_cost"] = cost
    if row["strategy"] == "probe":
        row["probe_cost"] = total({"dollars": row["probe_cost"]}, {"dollars": cost})["dollars"]
    if not grant.usable(receipt, run.clock()):
        reject(row)
    run.save(token)


def reject(row: Data) -> None:
    row["search"] = {"error": "information_unavailable", "qualified": False}
    row["search_action"] = row["question_id"]
    row["development_cost"] = row["acquisition_cost"]


def reference(run: Actions, row: Data, *, operational: bool) -> FrozenMap | None:
    """Return only an in-scope pointer for the host executor of this candidate."""
    if "question_id" not in row:
        return None
    spec = run.host.discovery
    assert spec is not None
    grant = spec.inquiries[row["method"]]
    receipt = run.store.receipt(run.session_id, row["question_id"])
    if not receipt or not grant.usable(receipt, run.store.clock(), operational=operational):
        raise PermissionError("the required information is not available for this operation")
    return FrozenMap(
        dict(source=grant.source, version=grant.version, reference=receipt["result"]["reference"])
    )


def outstanding(receipts: Sequence[Data], now: float) -> list[Data]:
    return [
        dict(
            id=row["action_id"],
            source=grant["source"],
            kind=grant["kind"],
            expires_at=expiry,
            status="expired"
            if expiry <= now
            else ("disputed" if row.get("disputes") else row["status"]),
        )
        for row in receipts
        if row["stage"] == "acquisition" and row["status"] in ("reserved", "dispatched")
        for grant in (row["request"]["inquiry"],)
        for expiry in (row["request"].get("valid_before", grant["expires_at"]),)
    ]


def export_grant(controller: Sessions, sid: str, report: Data) -> Data | None:
    """Bind a source-dependent handoff to current rights without exporting data."""
    token, plan = controller._open(sid)
    state = token["state"]
    idx = state["best"]
    if (
        idx is None
        or digest(state["rounds"][idx]["config"]) != digest(report["recommended"])
        or plan.root != report["plan_root"]
    ):
        raise ValueError("the proposed recommendation changed")
    selected = state["rounds"][idx]
    if "question_id" not in selected:
        return None
    spec = controller.host.discovery
    assert spec is not None
    grant = spec.inquiries[selected["method"]]
    receipt = controller.store.receipt(sid, selected["question_id"])
    if not receipt:
        raise ValueError("missing information invoice")
    return {
        "available": grant.usable(receipt, controller.clock(), operational=True),
        "version_root": digest([grant.source, grant.version]),
        "invoice_root": receipt["invoice"],
        "valid_before": min(
            receipt["request"]["valid_before"], receipt["settled_at"] + grant.retention
        ),
        "requires_live_recheck": True,
    }
