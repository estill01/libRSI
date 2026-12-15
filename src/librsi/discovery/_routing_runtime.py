"""One host-bound, thread-safe execution path for frozen routing policies."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
from threading import Lock
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from ..identity import FrozenMap, digest, freeze
from ..resources import Budget, BudgetExceeded, Cancelled, Ledger
from ._routing_policy import Expert, Router, Row
from .records import label, labels, number

_ACTIVE = ContextVar("routing_active", default=False)


@dataclass(frozen=True, slots=True)
class Request:
    case: str
    features: Row
    payload: Row = field(default_factory=FrozenMap)
    group: str = "unknown"
    cluster: str | None = None

    def __post_init__(self) -> None:
        label(self.case)
        label(self.group)
        if self.cluster is not None:
            label(self.cluster)
        object.__setattr__(self, "features", FrozenMap(self.features))
        object.__setattr__(self, "payload", FrozenMap(self.payload))

    @property
    def root(self) -> str:
        return digest([self.case, self.features, self.payload, self.group, self.cluster])


@dataclass(frozen=True, slots=True)
class Reply:
    """A completed human response requires an explicit attestation from its host."""

    value: Any
    age: float | None = None
    confirmed: bool = False

    def __post_init__(self) -> None:
        if self.age is not None:
            number(self.age, positive=True)
        if type(self.confirmed) is not bool:
            raise ValueError("invalid human attestation")
        object.__setattr__(self, "value", freeze(self.value))


@dataclass(frozen=True, slots=True)
class Decision:
    case: str
    request: str
    policy: str
    requested: str | None
    route: str | None
    unsupported: bool
    confidence: float | None
    status: str
    output: Any
    attempts: tuple[FrozenMap, ...]
    usage: FrozenMap

    @property
    def served(self) -> bool:
        return self.status == "answer"

    @property
    def fallback(self) -> bool:
        return self.unsupported or self.route != self.requested

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap({k: getattr(self, k) for k in self.__slots__}).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


class HumanBudget:
    """Fixed human effort allocations shared across runtimes and concurrent requests."""

    def __init__(self, seconds: float) -> None:
        self._limit = Decimal(str(number(seconds, positive=True)))
        self._spent = Decimal(0)
        self._lock = Lock()

    @property
    def seconds(self) -> float:
        with self._lock:
            return float(self._spent)

    def _charge(self, effort: Decimal, request: Decimal, limit: Decimal) -> None:
        with self._lock:
            if self._spent + effort > self._limit or request + effort > limit:
                raise BudgetExceeded("human effort exhausted")
            self._spent += effort


type Binding = Callable[[Expert, FrozenMap, Ledger], Reply]
type Check = Callable[[FrozenMap, Any, Ledger], bool]
type Admission = Callable[[Expert, Ledger], AbstractContextManager[None]]


class Runtime:
    """Trusted bindings are keyed by full expert root and versioned check name.

    Invoices are fixed per attempt. Extra variable work must use the supplied
    ledger. The host must enforce external deadlines and authenticate receipts.
    An optional admission context may reserve variable costs before dispatch.
    Its entry must not perform the operation. If entry fails, the fixed invoice
    is released. Once admitted, an interruption retains the fixed charge.
    """

    def __init__(
        self,
        ledger: Ledger,
        bindings: Mapping[str, Binding],
        *,
        checks: Mapping[str, Check] | None = None,
        required: Sequence[str] = (),
        budget: Budget | None = None,
        humans: HumanBudget | None = None,
        human_seconds: float = 0,
        admission: Admission | None = None,
    ) -> None:
        self.ledger = ledger
        self.bindings = MappingProxyType(dict(bindings))
        self.checks = MappingProxyType(dict(checks or {}))
        self.required = labels(required)
        self.budget = budget
        self.humans = humans or HumanBudget(0)
        self.human_seconds = Decimal(str(number(human_seconds, positive=True)))
        self.admission = admission

    def run_many(
        self, policy: Router, requests: Sequence[Request], *, workers: int = 1
    ) -> tuple[Decision, ...]:
        if _ACTIVE.get() or type(workers) is not int or not 1 <= workers <= 128:
            raise ValueError("specify a bounded, nonrecursive worker pool")
        labels(tuple(r.case for r in requests))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return tuple(pool.map(lambda req: self.run(policy, req), requests))

    def run(self, policy: Router, request: Request) -> Decision:
        if _ACTIVE.get():
            raise RuntimeError("recursive dispatch is not permitted")
        active = _ACTIVE.set(True)
        try:
            local = self.ledger.child("route-" + uuid4().hex, self.budget)
            return _Run(self, policy, request, local).execute()
        finally:
            _ACTIVE.reset(active)


@dataclass
class _Run:
    host: Runtime
    policy: Router
    request: Request
    ledger: Ledger
    human: Decimal = Decimal(0)
    attempts: list[dict[str, Any]] = field(default_factory=list)

    @contextmanager
    def pay(self, expert: Expert):
        invoice: dict[str, Any] = dict(expert.invoice)
        human = Decimal(str(invoice.pop("human_seconds", 0)))
        # This reservation holds peak memory for the full provider operation.
        with self.ledger.reserve(**invoice) as work, ExitStack() as reservations:
            try:
                if self.host.admission is not None:
                    reservations.enter_context(self.host.admission(expert, self.ledger))
                self.host.humans._charge(human, self.human, self.host.human_seconds)
            except BaseException as exc:
                # No binding has run. In particular an exhausted variable
                # allowance is not a dispatched model call.
                work.settle()
                if isinstance(exc, Exception) and not isinstance(exc, BudgetExceeded):
                    # Admission failures have no authority to try a fallback.
                    raise Cancelled("route admission failed") from exc
                raise
            self.human += human
            yield

    def attempt(self, expert: Expert, trace: dict[str, Any]) -> tuple[str, Any]:
        mandatory = set(self.policy.mandatory) | set(self.host.required) | set(expert.checks)
        binding = self.host.bindings.get(expert.root)
        if expert.kind != "abstain" and binding is None:
            return "unavailable", None
        if not mandatory <= self.host.checks.keys():
            return "missing-check", None
        payload = FrozenMap(self.request.payload)
        # Protect minimum verification capacity from retries and sibling calls.
        with self.ledger.reserve(compute_units=len(mandatory)) as checks:
            executed = 0
            try:
                with self.pay(expert):
                    trace["charged"] = True
                    self.ledger.check()
                    if expert.kind == "abstain":
                        return "abstained", None
                    assert binding is not None
                    reply = binding(expert, payload, self.ledger)
                    self.ledger.check()
                    if not isinstance(reply, Reply):
                        return "malformed", None
                    if expert.ttl is not None and (reply.age is None or reply.age > expert.ttl):
                        return "stale", None
                    if expert.kind == "human" and not reply.confirmed:
                        return "escalated", None
                    if reply.value is None:
                        return "malformed", None
                    for name in sorted(mandatory):
                        self.ledger.check()
                        executed += 1
                        if self.host.checks[name](payload, reply.value, self.ledger) is not True:
                            return "failed-check", None
                        trace["verified"].append(name)
                    self.ledger.check()
                    return (
                        "clarification" if expert.kind == "clarification" else "answer"
                    ), reply.value
            finally:
                checks.settle(compute_units=executed)

    def execute(self) -> Decision:
        route = requested = None
        confidence = None
        unsupported = False
        output = None
        status = "unavailable"
        trace: dict[str, Any] | None = None
        policy_root = self.policy.root
        request_root = self.request.root
        try:
            dispatch: dict[str, Any] = dict(self.policy.dispatch)
            self.ledger.charge(**dispatch)
            requested, confidence, unsupported = self.policy.select(self.request.features)
            for route in dict.fromkeys((requested, self.policy.fallback)):
                expert = self.policy.expert(route)
                for retry in range(expert.retries + 1):
                    self.ledger.check()
                    trace = dict(
                        route=route, expert=expert.root, retry=retry, charged=False, verified=[]
                    )
                    self.attempts.append(trace)
                    try:
                        status, output = self.attempt(expert, trace)
                    except BudgetExceeded:
                        raise
                    except Exception as exc:
                        status, output = "error", None
                        trace["failure"] = type(exc).__name__
                    trace["status"] = status
                    if status != "error":
                        break
                if status not in ("stale", "unavailable", "malformed", "error"):
                    break
            self.ledger.check()
        except BudgetExceeded as exc:
            status = "cancelled" if isinstance(exc, Cancelled) else "limit"
            output = None
            if trace is not None:
                trace["status"] = status
        usage = FrozenMap({**self.ledger.usage, "human_seconds": float(self.human)})
        return Decision(
            self.request.case,
            request_root,
            policy_root,
            requested,
            route,
            unsupported,
            confidence if route == requested else None,
            status,
            output,
            tuple(FrozenMap(t) for t in self.attempts),
            usage,
        )
