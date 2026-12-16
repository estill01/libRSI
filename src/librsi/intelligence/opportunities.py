"""Admit external research leads to a host's ordinary measured trial ranking."""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Self

from ..identity import FrozenMap, _read_json, digest
from ..resources import AllocationPolicy
from ..tuning import Activity, ProfileReport, TrialDecision, TrialEstimate, prioritize
from ..tuning.activity import _Application, _label

__all__ = ["Grant", "Review", "Signal", "consider"]

_DEFAULT_POLICY = AllocationPolicy()
_SCHEMA = "librsi.research-signal/v1"
_FIELDS = {"schema", "issuer", "request_id", "kind", "topic", "basis", "issued_at", "expires_at"}
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}")
_SHA256 = re.compile(r"[a-f0-9]{64}")


def _root(value: str) -> None:
    if type(value) is not str or not _SHA256.fullmatch(value):
        raise ValueError("expected a lowercase SHA-256 digest")


def _timestamp(value: int) -> None:
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError("expected an integer Unix timestamp in seconds")


def _now(clock: Callable[[], float]) -> int:
    value = clock()
    if type(value) not in (int, float) or not 0 <= value < 2**53:
        raise ValueError("invalid host clock")
    return int(value)


@dataclass(frozen=True, slots=True)
class Signal:
    """A lead without commands or prices. The host authenticates this exact content.

    The topic is a public identifier. The basis pins the separately reviewed
    brief, claim, demand evidence or advice that motivated the request.
    """

    issuer: str
    request_id: str
    kind: Literal["advice", "commission", "demand", "replication"]
    topic: str
    basis: str
    issued_at: int
    expires_at: int

    def __post_init__(self) -> None:
        for name in (self.issuer, self.request_id, self.topic):
            if type(name) is not str or not _ID.fullmatch(name):
                raise ValueError("expected a bounded research signal identifier")
        if type(self.kind) is not str or self.kind not in (
            "advice",
            "commission",
            "demand",
            "replication",
        ):
            raise ValueError("unsupported research signal kind")
        _root(self.basis)
        _timestamp(self.issued_at)
        _timestamp(self.expires_at)
        if self.expires_at <= self.issued_at:
            raise ValueError("research signal needs a positive lifetime")

    def to_dict(self) -> dict[str, Any]:
        return {"schema": _SCHEMA, **asdict(self)}

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> Self:
        if not isinstance(row, Mapping) or len(row) != len(_FIELDS):
            raise ValueError("unexpected research signal fields")
        data = dict(row)
        if data.keys() != _FIELDS or data.pop("schema") != _SCHEMA:
            raise ValueError("unsupported research signal schema")
        return cls(**data)

    @classmethod
    def from_json(cls, text: str) -> Self:
        """Reject repeated keys before the representation is reduced to a mapping."""
        if type(text) is not str or len(text) > 4096:
            raise ValueError("expected a short JSON object")
        try:
            return cls.from_dict(_read_json(text))
        except RecursionError:
            raise ValueError("expected a flat JSON object") from None


@dataclass(frozen=True, slots=True)
class Grant:
    """Local approval to consider exactly one priced trial at a host revision."""

    signal_root: str
    estimate: TrialEstimate
    revision: str
    expires_at: int
    unit: str = "elapsed_ns"

    def __post_init__(self) -> None:
        _root(self.signal_root)
        if not isinstance(self.estimate, TrialEstimate):
            raise TypeError("a grant requires a host trial estimate")
        _timestamp(self.expires_at)
        _label(self.revision)
        _label(self.unit)

    @property
    def root(self) -> str:
        estimate = self.estimate
        return digest(
            dict(
                schema="librsi.research-grant/v1",
                signal_root=self.signal_root,
                plan=digest(estimate.trial.plan),
                next_cost=estimate.next_cost,
                remaining_gain_per_use=estimate.remaining_gain_per_use,
                depth=estimate.depth,
                returns=[asdict(row) for row in estimate.returns],
                revision=self.revision,
                expires_at=self.expires_at,
                unit=self.unit,
            )
        )


@dataclass(frozen=True, slots=True)
class Review:
    """Immutable screen plus an ordinary, guarded TrialDecision for the host."""

    decision: TrialDecision = field(repr=False)
    receipt: FrozenMap

    def __post_init__(self) -> None:
        if self.receipt["decision_root"] != self.decision.report["root"]:
            raise ValueError("request receipt differs from the native choice")

    @property
    def root(self) -> str:
        return digest(self.receipt)

    def to_dict(self) -> dict[str, Any]:
        """Private pre-dispatch receipt. Retain its root beside the decision."""
        return self.receipt.to_dict()

    def summary(self) -> FrozenMap:
        """Link request counts to the native trial state without making calls."""
        requests = self.receipt["requests"]
        body = dict(
            schema="librsi.research-review-summary/v1",
            review_root=self.root,
            local_alternative=self.receipt["local_alternative"],
            selected_kind=self.receipt["selected_kind"],
            admissions=dict(Counter(row["admission"] for row in requests)),
            decision=self.decision.summary(),
        )
        return FrozenMap({**body, "root": digest(body)})


def _validity(
    signal: Signal, expires_at: int, now: int, verify: Callable[[Signal], bool] | None
) -> str:
    if now < signal.issued_at:
        return "premature"
    if now >= expires_at:
        return "expired"
    if verify is None:
        return "unauthenticated"
    try:
        return "admitted" if verify(signal) is True else "unauthenticated"
    except Exception:
        # An offline owner may lack the issuer's current proof. Never
        # expose verifier exceptions in the receipt or block local leads.
        return "unavailable"


def _component(estimate: TrialEstimate) -> str:
    if not isinstance(estimate, TrialEstimate):
        raise TypeError("supply local trial estimates")
    return str(estimate.trial.plan["component"])


def consider(
    activity: Activity | ProfileReport,
    local: Sequence[TrialEstimate],
    *,
    available: float,
    current_revision: Callable[[], str],
    permitted: Sequence[str] = (),
    signals: Sequence[Signal] = (),
    grants: Sequence[Grant] = (),
    verify: Callable[[Signal], bool] | None = None,
    clock: Callable[[], float] = time.time,
    unit: str = "elapsed_ns",
    policy: AllocationPolicy = _DEFAULT_POLICY,
    focus: str = "auto",
    minimum_calls: int = 3,
    maximum_calls: int | None = None,
    reference: Activity | ProfileReport | None = None,
    application: _Application | None = None,
    minimum_time_coverage: float | None = None,
) -> Review:
    """Let approved requests add candidates to tuning.prioritize.

    The host supplies every trial, cost and experiment permission. The
    verifier must be a cheap local check of the issuer and the entire signal
    against the host's authenticated records. Change the revision on any
    withdrawal, price change or other material change in approval.

    No request can remove, reprice or replace a local option. Repeated
    inputs count once. Competing approved versions of the same ticket or
    component are held for the owner. Use review.decision.run() or give
    the decision to the ordinary Observatory opportunity adapter.
    """
    signals, grants = tuple(signals), tuple(grants)
    if any(type(s) is not Signal for s in signals) or any(type(g) is not Grant for g in grants):
        raise TypeError("supply reviewed grants and typed signals")
    if isinstance(permitted, str) or not isinstance(permitted, Sequence):
        raise TypeError("supply a sequence of permitted components")
    options = tuple(local)
    names = {_component(item) for item in options}
    pins = {g.signal_root: g for g in grants}
    if len(pins) != len(grants):
        raise ValueError("provide one grant per signal")
    registered = names | {_component(g.estimate) for g in grants}
    allowed = tuple(permitted)
    if any(type(n) is not str or n not in registered for n in allowed):
        raise ValueError("permit only registered components")
    permits = set(allowed)
    if len(permits) != len(allowed):
        raise ValueError("permit each registered component at most once")
    revision = _label(current_revision())
    now = _now(clock)
    unique = {s.root: s for s in signals}
    rows: dict[str, dict[str, Any]] = {}
    accepted: dict[str, str] = {}
    for root, signal in sorted(unique.items()):
        grant = pins.get(root)
        if grant is None:
            reason = "unapproved"
        elif grant.revision != revision:
            reason = "stale-grant"
        elif grant.unit != unit:
            reason = "unit-mismatch"
        elif _component(grant.estimate) in names:
            reason = "already-local"
        elif _component(grant.estimate) not in permits:
            reason = "not-permitted"
        else:
            reason = _validity(signal, min(signal.expires_at, grant.expires_at), now, verify)
            if reason == "admitted":
                accepted[root] = _component(grant.estimate)
        rows[root] = dict(
            signal_root=root,
            grant_root=grant.root if grant else None,
            kind=signal.kind,
            admission=reason,
            candidate=None,
            decision=None,
        )

    # Only authenticated, individually approved requests can conflict.
    tickets = Counter((unique[r].issuer, unique[r].request_id) for r in accepted)
    components = Counter(accepted.values())
    additions = {}
    for root, name in accepted.items():
        signal = unique[root]
        if tickets[signal.issuer, signal.request_id] > 1 or components[name] > 1:
            rows[root]["admission"] = "conflict"
        else:
            additions[name] = root

    # Only admitted requests affect the native decision identity.
    authority = digest([revision, [rows[r]["grant_root"] for r in additions.values()]])
    # Only the winner's proof is needed by a long-lived trial guard.
    selected: tuple[Signal, int] | None = None

    def guard() -> str:
        if current_revision() != revision:
            raise ValueError("host revision changed, review the requests again")
        if selected is not None:
            signal, expiry = selected
            at = _now(clock)
            if at < now or _validity(signal, expiry, at, verify) != "admitted":
                raise ValueError("research signal approval is no longer current")
            # The verifier may have observed a withdrawal or crossed expiry.
            after = _now(clock)
            if after < at or after >= expiry or current_revision() != revision:
                raise ValueError("research signal approval changed during verification")
        return authority

    decision = prioritize(
        activity,
        (*options, *(pins[r].estimate for r in additions.values())),
        available=available,
        current_revision=guard,
        permitted=[n for n in allowed if n in names or n in additions],
        reference=reference,
        application=application,
        policy=policy,
        unit=unit,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    plan = decision.investigation
    trials = decision.report["trials"]
    ordinals = {name: i for i, name in enumerate(trials, 1)}
    baseline = None
    if plan is not None:
        winner = additions.get(plan.lead.component)
        if winner is not None:
            selected = unique[winner], min(unique[winner].expires_at, pins[winner].expires_at)
        guard()
        # The native ranking retains exact economic ties and activity order.
        # Use that order without a second, possibly different observation.
        baseline = next(
            (
                ordinals[lead.component]
                for lead in (plan.lead, *plan.alternatives)
                if lead.component in names
            ),
            None,
        )
    for name, root in additions.items():
        rows[root].update(candidate=ordinals[name], decision=trials[name]["decision"])
    return Review(
        decision,
        FrozenMap(
            dict(
                schema="librsi.research-review/v1",
                assessed_at=now,
                decision_root=decision.report["root"],
                requests=list(rows.values()),
                local_alternative=baseline,
                selected=ordinals.get(decision.report["selected"]),
                selected_kind=selected[0].kind if selected else None,
            )
        ),
    )
