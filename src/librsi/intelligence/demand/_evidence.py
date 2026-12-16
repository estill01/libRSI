"""A narrow boundary for host-provided applicability checks.

The host owns consent, identity, input storage, transport, deduplication and
settlement. Nothing here selects a provider, runs a solver or retries a call.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import ClassVar

from ...identity import digest
from ..contracts import _expiry, _Message, _name, _names, _pin
from ..opportunities import _now, _timestamp
from ..understanding import Understanding
from ._leads import Check, Lead, Permit, _allowed
from ._needs import Demand


@dataclass(frozen=True, slots=True, kw_only=True)
class Request(_Message):
    """Exact approved projection. Context and inputs are opaque, host-issued handles."""

    schema: ClassVar[str] = "librsi.applicability-request/v1"
    request_id: str
    destination: str
    operation: str
    build: str
    context: str
    inputs: str
    sources: tuple[str, ...]
    issued_at: int
    expires_at: int

    def __post_init__(self) -> None:
        for label in (self.destination, self.operation):
            _name(label)
        for pin in (self.request_id, self.build, self.context, self.inputs):
            _pin(pin)
        if not self.sources:
            raise ValueError("identify the ordered leads under review")
        object.__setattr__(self, "sources", tuple(_pin(k) for k in _names(self.sources)))
        _timestamp(self.issued_at)
        _expiry(self.expires_at)
        if self.issued_at >= self.expires_at:
            raise ValueError("empty request lifetime")


@dataclass(frozen=True, slots=True, kw_only=True)
class Evidence(_Message):
    """A bounded service answer. Assumptions and uncertainty refer to retained records."""

    schema: ClassVar[str] = "librsi.applicability-evidence/v1"
    request: str
    build: str
    operation: str
    receipt: str
    assumptions: str | None
    uncertainty: str | None
    status: str
    verification: str
    gaps: tuple[str, ...]
    issued_at: int
    expires_at: int

    def __post_init__(self) -> None:
        for pin in (self.request, self.build, self.receipt):
            _pin(pin)
        for optional in (self.assumptions, self.uncertainty):
            if optional is not None:
                _pin(optional)
        _name(self.operation)
        if self.status not in (
            "hint",
            "supported",
            "refuted",
            "inapplicable",
            "conflict",
            "unresolved",
            "unsupported",
        ):
            raise ValueError("unknown applicability")
        if self.verification not in (
            "verified",
            "conditional",
            "unchecked",
            "failed",
            "unsupported",
        ):
            raise ValueError("unknown verification result")
        object.__setattr__(self, "gaps", _names(self.gaps))
        if self.status == "supported" and (self.gaps or self.assumptions is None):
            raise ValueError("support requires complete premises")
        _timestamp(self.issued_at)
        _expiry(self.expires_at)
        if self.issued_at >= self.expires_at:
            raise ValueError("empty evidence lifetime")


@dataclass(frozen=True, slots=True)
class Assessment:
    """Private link. Constructing or decoding one never authorizes its use."""

    demand: str
    request: Request
    evidence: Evidence

    def __post_init__(self) -> None:
        _pin(self.demand)
        req, reply = self.request, self.evidence
        if type(req) is not Request or type(reply) is not Evidence:
            raise TypeError("require a request and evidence")
        if (
            reply.request != req.root
            or reply.operation != req.operation
            or reply.build != req.build
            or not req.issued_at <= reply.issued_at < reply.expires_at <= req.expires_at
        ):
            raise ValueError("application evidence does not match the request")

    @property
    def root(self) -> str:
        return digest(["librsi.assessment/v1", self.demand, self.request.root, self.evidence.root])

    @classmethod
    def local(
        cls, demand: Demand, request: Request, result: Understanding, *, uncertainty: str | None
    ) -> Assessment:
        """Bind an ordinary native screen. A conditional result remains conditional."""
        if type(result) is not Understanding or (
            result.dependencies.get("request") != request.root
            or result.dependencies.get("demand") != demand.root
        ):
            raise ValueError("screen belongs to a different local question")
        status = {
            "out_of_scope": "inapplicable",
            "stale": "unresolved",
            "forecast": "unresolved",
        }.get(result.verdict, result.verdict)
        until = request.expires_at
        if result.valid_until is not None:
            until = min(until, int(result.valid_until))
        gaps = tuple(sorted(set((*result.missing, *result.conflicts, *result.omissions))))
        answer = Evidence(
            request=request.root,
            operation=request.operation,
            build=request.build,
            receipt=result.root,
            assumptions=digest(result.to_dict()["conclusions"]),
            uncertainty=uncertainty,
            status=status,
            verification="conditional",
            gaps=gaps,
            issued_at=result.now,
            expires_at=until,
        )
        return cls(demand.root, request, answer)


type Verify = Callable[[Request, Evidence], bool]
type Clock = Callable[[], float]


def _check(
    demand: Demand, leads: Sequence[Lead], request: Request, permit: Permit, now: int
) -> None:
    if (
        type(demand) is not Demand
        or type(request) is not Request
        or any(type(k) is not Lead for k in leads)
    ):
        raise TypeError("expected a local demand, leads and request")
    if request.sources != tuple(k.root for k in leads):
        raise ValueError("request must cover the exact ordered leads")
    if not request.issued_at <= now < request.expires_at or any(
        request.expires_at > k.expires_at for k in leads
    ):
        raise PermissionError("request is outside the authorized lifetime")
    if not all(_allowed(permit, Check(demand.root, "inspect", k.root)) for k in leads):
        raise PermissionError("lead unavailable")
    if not _allowed(permit, Check(demand.root, "assess", request.root, request.destination)):
        raise PermissionError("request is no longer authorized")


def prepare(
    demand: Demand,
    leads: Sequence[Lead],
    request: Request,
    *,
    permit: Permit,
    clock: Clock = time.time,
) -> bytes:
    """Produce the only bytes the host can send. Recheck at actual dispatch."""
    _check(demand, tuple(leads), request, permit, _now(clock))
    if not _allowed(permit, Check(demand.root, "disclose", request.root, request.destination)):
        raise PermissionError("request disclosure refused")
    if _now(clock) >= request.expires_at:
        raise PermissionError("request expired before dispatch")
    return request.encode()


def receive(
    demand: Demand,
    leads: Sequence[Lead],
    request: Request,
    raw: bytes,
    *,
    permit: Permit,
    verify: Verify,
    clock: Clock = time.time,
) -> Assessment:
    """Accept an asynchronous answer against the host's original request and current rights."""
    leads = tuple(leads)
    _check(demand, leads, request, permit, _now(clock))
    result = Assessment(demand.root, request, Evidence.from_json(raw))
    if verify(request, result.evidence) is not True:
        raise PermissionError("unverified service or receipt")
    _check(demand, leads, request, permit, _now(clock))
    if not result.evidence.issued_at <= _now(clock) < result.evidence.expires_at:
        raise PermissionError("answer is not current")
    return result


def assess(
    demand: Demand,
    leads: Sequence[Lead],
    request: Request,
    *,
    exchange: Callable[[bytes], bytes],
    permit: Permit,
    verify: Verify,
    clock: Clock = time.time,
) -> Assessment:
    """One host-mediated exchange. Idempotency and billable work stay with the host."""
    leads = tuple(leads)
    payload = prepare(demand, leads, request, permit=permit, clock=clock)
    return receive(
        demand, leads, request, exchange(payload), permit=permit, verify=verify, clock=clock
    )
