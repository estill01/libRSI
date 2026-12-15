"""Thread-safe accounting shared by nested experiments and reasoning adapters."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, fields
from decimal import Decimal, InvalidOperation, localcontext
from threading import RLock
from typing import Any

from .._metering import ACCOUNTING as _ACCOUNTING
from .._metering import available, display
from ..identity import digest
from ..runtime import ActionResult, RunBudget


class BudgetExceeded(RuntimeError):
    """An operation would exceed at least one ancestor's allowance."""


class Cancelled(BudgetExceeded):
    """An owner cancelled this investigation or one of its ancestors."""


def _number(name: str, value: float, *, count: bool = False) -> None:
    if type(value) not in (int, float) or (count and type(value) is not int):
        raise TypeError(f"{name} requires a {'count' if count else 'number'}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")


def _text(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("ledger identities must be nonempty strings")
    return name


_COUNTS = ("evaluations", "model_calls", "tokens")
_ADDITIVE = (*_COUNTS, "cost_usd", "compute_units")
_METERED = (*_ADDITIVE, "memory_mb")
_INVOKING: ContextVar[object | None] = ContextVar("ledger_invocation", default=None)


@dataclass(frozen=True)
class Budget:
    """Hard caps. A missing cap is unrestricted locally, never at an ancestor."""

    evaluations: int = 32
    model_calls: int | None = None
    tokens: int | None = None
    seconds: float | None = None
    max_cost_usd: float | None = None
    memory_mb: float | None = None
    compute_units: float | None = None

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if value is not None or field.name == "evaluations":
                _number(field.name, value, count=field.name in _COUNTS)

    def limits(self) -> dict[str, float]:
        """Return meter names used by the ledger, independent of the deadline."""
        return {
            name: value
            for name in _METERED
            if (value := getattr(self, "max_cost_usd" if name == "cost_usd" else name)) is not None
        }

    def runtime_budget(
        self, *, max_actions: int = 100, max_failures: int = 10, max_retries: int = 3
    ) -> RunBudget:
        """Project additive caps onto a native run. The ledger enforces peak and wall time."""
        limits = self.limits()
        limits.pop("memory_mb", None)
        return RunBudget(
            max_actions=max_actions,
            max_failures=max_failures,
            max_retries=max_retries,
            resource_limits=limits,
        )


def _amounts(
    *,
    evaluations: int = 0,
    model_calls: int = 0,
    tokens: int = 0,
    cost_usd: float = 0,
    compute_units: float = 0,
    memory_mb: float = 0,
) -> dict[str, Decimal]:
    amounts = dict(
        evaluations=evaluations,
        model_calls=model_calls,
        tokens=tokens,
        cost_usd=cost_usd,
        compute_units=compute_units,
        memory_mb=memory_mb,
    )
    for name, value in amounts.items():
        _number(name, value, count=name in _COUNTS)
    # Do not let repeated binary floating-point additions make 0.1 + 0.2 exceed 0.3.
    return {k: Decimal(str(v)) for k, v in amounts.items()}


def _report(amounts: Mapping[str, Decimal]) -> dict[str, int | float]:
    return {k: int(v) if k in _COUNTS else display(v) for k, v in amounts.items()}


class _Reservation:
    """A preauthorized upper bound. Unsettled reservations cost their full amount."""

    def __init__(
        self, ledger: Ledger, maximum: dict[str, Decimal], uncapped: tuple[str, ...]
    ) -> None:
        self._ledger = ledger
        self._maximum = maximum
        self._uncapped = uncapped
        self._closed = False

    def settle(self, **actual: Any) -> None:
        """Reconcile all meters once, including any actual overrun, before exiting."""
        with self._ledger._lock:
            if self._closed:
                raise ValueError("reservation already closed")
            usage = _amounts(**actual)
            self._closed = True
            self._ledger._apply(usage, refund=self._maximum)
            if any(usage[k] > self._maximum[k] for k in _METERED if k not in self._uncapped):
                # The provider broke its declared bound. Preserve the real bill.
                self._ledger._root.cancel()
                raise BudgetExceeded("actual usage exceeded the authorized reservation")


class Ledger:
    """A node in one shared accounting tree, with optional tighter local limits.

    Checks and updates are atomic across siblings. An operation ID identifies one
    physical computation across the whole tree. The first claimant owns its cost.
    Use reserve() for work whose exact bill is only available after execution.
    """

    def __init__(self, budget: Budget, *, clock: Callable[[], float] = time.monotonic) -> None:
        if not isinstance(budget, Budget):
            raise TypeError("ledger requires a Budget")
        self._budget: Budget | None = budget
        self._clock = clock
        self._started = clock()
        self._elapsed = 0.0
        self._lock = RLock()
        self._root = self
        self._parent: Ledger | None = None
        self._children: dict[str, Ledger] = {}
        self._seen: dict[str, dict[str, Decimal]] = {}
        self._total = _amounts()
        self._cancelled = False
        self._reserved_mb = Decimal(0)
        self._reservations = 0
        self._invocations: dict[object, tuple[dict[str, Decimal], set[int]]] | None = None

    @property
    def budget(self) -> Budget:
        """Nearest declared budget. Check remaining allowances for inherited caps."""
        return next(node._budget for node in self._ancestors() if node._budget is not None)

    def child(self, label: str, budget: Budget | None = None) -> Ledger:
        """Obtain a durable named subaccount. Reopening a label never resets its limits."""
        _text(label)
        with self._lock:
            child = self._children.get(label)
            if child is None:
                child = Ledger(self.budget if budget is None else budget, clock=self._clock)
                child._root, child._parent = self._root, self
                child._lock = self._lock
                child._budget = budget
                self._children[label] = child
            elif budget is not None and budget != child._budget:
                raise ValueError("a subaccount cannot change its budget")
            return child

    def _ancestors(self) -> Iterator[Ledger]:
        node: Ledger | None = self
        while node is not None:
            yield node
            node = node._parent

    def _duration(self) -> float:
        return self._elapsed + (self._clock() - self._started)

    @property
    def usage(self) -> dict[str, int | float]:
        """Snapshot inclusive usage, with elapsed wall time counted once."""
        with self._lock:
            return dict(_report(self._total), seconds=self._duration())

    def _invoice_snapshot(self) -> tuple[dict[str, int | float], dict[str, Decimal]]:
        """Read the display values and unrounded charges at the same instant."""
        with self._lock:
            return self.usage, self._total.copy()

    @contextmanager
    def _invocation_usage(self) -> Iterator[dict[str, int | float]]:
        """Observe final postings on a reused request account without changing its caps.

        The caller receives a populated report on exit only if there were
        attributable postings and every reservation closed within the call.
        The durable account retains all charges even if attribution fails.
        """
        key = object()
        charges: dict[str, Decimal] = {}
        pending: set[int] = set()
        usage: dict[str, int | float] = {}
        with self._lock:
            start = self._clock()
            if self._invocations is None:
                self._invocations = {}
            self._invocations[key] = charges, pending
        token = _INVOKING.set(key)
        try:
            yield usage
        finally:
            _INVOKING.reset(token)
            with self._lock:
                if self._invocations.pop(key, None) is not None and charges and not pending:
                    usage.update(_report(charges), seconds=self._clock() - start)

    def _observe_posting(
        self, amounts: dict[str, Decimal], reserve: bool, refund: dict[str, Decimal] | None
    ) -> None:
        # Called under the ledger lock and decimal context. An unscoped
        # worker might belong to any current caller of this same account.
        current = self._invocations
        assert current is not None
        key = _INVOKING.get()
        if key is None or key not in current:
            current.clear()
            return
        charges, pending = current[key]
        if reserve:
            pending.add(id(amounts))
            return
        if refund is not None:
            # Each reservation retains this exact maximum until settlement.
            if id(refund) not in pending:
                # The hold came from another context. Neither party can
                # attribute the settlement to its own call in isolation.
                current.clear()
                return
            pending.remove(id(refund))
        if not charges:
            charges.update(_amounts())
        for name in _ADDITIVE:
            charges[name] += amounts[name]
        charges["memory_mb"] = max(charges["memory_mb"], amounts["memory_mb"])

    def _remaining(self, meter: str) -> Decimal | None:
        with self._lock, localcontext(_ACCOUNTING):
            return min(
                (
                    Decimal(str(cap)) - node._total[meter]
                    for node in self._ancestors()
                    if node._budget and (cap := node._budget.limits().get(meter)) is not None
                ),
                default=None,
            )

    @property
    def remaining_evaluations(self) -> int:
        return max(0, int(self._remaining("evaluations") or 0))

    @property
    def remaining_tokens(self) -> int | None:
        remaining = self._remaining("tokens")
        return None if remaining is None else max(0, int(remaining))

    @property
    def remaining_model_calls(self) -> int | None:
        remaining = self._remaining("model_calls")
        return None if remaining is None else max(0, int(remaining))

    @property
    def remaining_cost_usd(self) -> float | None:
        remaining = self._remaining("cost_usd")
        return None if remaining is None else available(remaining)

    @property
    def remaining_compute_units(self) -> float | None:
        remaining = self._remaining("compute_units")
        return None if remaining is None else available(remaining)

    @property
    def remaining_seconds(self) -> float | None:
        with self._lock:
            return min(
                (
                    max(0.0, node._budget.seconds - node._duration())
                    for node in self._ancestors()
                    if node._budget and node._budget.seconds is not None
                ),
                default=None,
            )

    def cancel(self) -> None:
        """Cancel this branch cooperatively. Siblings can still run."""
        with self._lock:
            self._cancelled = True

    def check(self) -> None:
        """Check cancellation and wall time. Consumable caps are enforced on charge."""
        with self._lock:
            if any(node._cancelled for node in self._ancestors()):
                raise Cancelled("investigation cancelled")
            if self.remaining_seconds == 0:
                raise BudgetExceeded("seconds exhausted")

    def _apply(
        self,
        amounts: dict[str, Decimal],
        *,
        reserve: bool = False,
        refund: dict[str, Decimal] | None = None,
        incurred: bool = False,
    ) -> str | None:
        # Admission is atomic. Settlement is unconditional even when an owner
        # revoked authority or a provider returned after the deadline.
        excess = None
        with localcontext(_ACCOUNTING):
            if refund is None:
                if not incurred:
                    self.check()
                for node in self._ancestors():
                    if node._budget:
                        for meter, cap in node._budget.limits().items():
                            prior = (
                                node._reserved_mb if meter == "memory_mb" else node._total[meter]
                            )
                            if prior + amounts[meter] > Decimal(str(cap)):
                                if not incurred:
                                    raise BudgetExceeded(f"{meter} allowance exceeded")
                                excess = meter
            for node in self._ancestors():
                for key in _ADDITIVE:
                    node._total[key] += amounts[key] - (refund[key] if refund else 0)
                if refund:
                    node._reserved_mb -= refund["memory_mb"]
                if reserve:
                    node._reserved_mb += amounts["memory_mb"]
                else:
                    # Concurrent reservations are upper bounds, not observations.
                    node._total["memory_mb"] = max(node._total["memory_mb"], amounts["memory_mb"])
                if node._invocations:
                    node._observe_posting(amounts, reserve, refund)
        return excess

    def charge(
        self,
        *,
        evaluations: int = 0,
        model_calls: int = 0,
        tokens: int = 0,
        cost_usd: float = 0,
        compute_units: float = 0,
        memory_mb: float = 0,
        operation_id: str | None = None,
    ) -> bool:
        """Charge once before execution. False means this exact invoice already exists."""
        amounts = _amounts(
            evaluations=evaluations,
            model_calls=model_calls,
            tokens=tokens,
            cost_usd=cost_usd,
            compute_units=compute_units,
            memory_mb=memory_mb,
        )
        return self._invoice(operation_id, amounts, incurred=False)

    def account_usage(self, *, operation_id: str | None = None, **actual: Any) -> bool:
        """Post known, already-incurred usage, then signal any authority failure.

        This does not authorize execution. Supply a stable ID unless the caller
        owns a separate atomic receipt. Replaying the same bill returns False.
        An actual overrun stops the tree, including siblings. A late result
        within its bound does not extend the affected branch's authority.
        """
        return self._invoice(operation_id, _amounts(**actual), incurred=True)

    def _invoice(
        self, operation_id: str | None, amounts: dict[str, Decimal], *, incurred: bool
    ) -> bool:
        with self._lock:
            if operation_id is not None:
                existing = self._root._seen.get(_text(operation_id))
                if existing is not None:
                    if existing != amounts:
                        raise ValueError("one operation cannot report conflicting usage")
                    return False
            excess = self._apply(amounts, incurred=incurred)
            if operation_id is not None:
                self._root._seen[operation_id] = amounts
            if excess:
                self._root.cancel()
                raise BudgetExceeded(f"actual {excess} allowance exceeded")
            if incurred:
                self.check()
            return True

    def account_result(self, result: ActionResult) -> bool:
        """Import one native invoice. The legacy backend invocation count is separate."""
        amounts: dict[str, Any] = {}
        for key, value in result.resource_usage.items():
            if key == "calls":
                continue
            if key not in _METERED or (key in _COUNTS and not value.is_integer()):
                raise ValueError(f"unsupported resource usage for {key!r}")
            amounts[key] = int(Decimal(str(value))) if key in _COUNTS else value
        return self.account_usage(operation_id=result.action.root, **amounts)

    @contextmanager
    def reserve(self, *, uncapped: tuple[str, ...] = (), **maximum: Any) -> Iterator[_Reservation]:
        """Preauthorize maxima, then reconcile all reported meters in one settlement.

        A meter listed in uncapped can report usage without an advance estimate
        only if the entire ancestor path leaves it unrestricted.
        """
        if type(uncapped) is not tuple or any(
            key not in _METERED or key in maximum for key in uncapped
        ):
            raise ValueError("uncapped meters must be known and have no declared maximum")
        amounts = _amounts(**maximum)
        with self._lock:
            if any(self._remaining(key) is not None for key in uncapped):
                raise BudgetExceeded("operation needs per-call upper bounds under an active cap")
            self._apply(amounts, reserve=True)
            self._root._reservations += 1
        reservation = _Reservation(self, amounts, uncapped)
        try:
            yield reservation
        finally:
            with self._lock:
                if not reservation._closed:
                    self._apply(amounts, refund=amounts)
                    reservation._closed = True
                self._root._reservations -= 1

    def checkpoint(self) -> dict[str, Any]:
        """Produce a JSON checkpoint between operations. Suspended time is excluded."""
        with self._lock:
            if self is not self._root or self._reservations:
                raise RuntimeError("checkpoint a root ledger without outstanding reservations")
            nodes: list[dict[str, Any]] = []
            pending: list[tuple[Ledger, int | None, str]] = [(self, None, "root")]
            for node, parent, label in pending:
                index = len(nodes)
                nodes.append(
                    dict(
                        parent=parent,
                        label=label,
                        budget=asdict(node._budget) if node._budget else None,
                        elapsed=node._duration(),
                        cancelled=node._cancelled,
                        usage={k: str(v) for k, v in node._total.items()},
                    )
                )
                pending.extend((child, index, key) for key, child in node._children.items())
            body = dict(
                version=1, nodes=nodes, operations={k: _report(v) for k, v in self._seen.items()}
            )
            return {"body": body, "digest": digest(body)}

    @classmethod
    def resume(
        cls, document: Mapping[str, Any], *, clock: Callable[[], float] = time.monotonic
    ) -> Ledger:
        """Restore a trusted owner checkpoint and verify its version and content digest."""
        try:
            body = document["body"]
            if (
                type(body["version"]) is not int
                or body["version"] != 1
                or digest(body) != document["digest"]
                or not body["nodes"]
            ):
                raise ValueError("invalid resource checkpoint")
            nodes: list[Ledger] = []
            for row in body["nodes"]:
                budget = Budget(**row["budget"]) if row["budget"] is not None else None
                parent = row["parent"]
                if not nodes:
                    if budget is None or parent is not None or row["label"] != "root":
                        raise ValueError("invalid ledger root")
                    node = cls(budget, clock=clock)
                else:
                    if (
                        type(parent) is not int
                        or not 0 <= parent < len(nodes)
                        or row["label"] in nodes[parent]._children
                    ):
                        raise ValueError("invalid ledger ancestry")
                    node = nodes[parent].child(row["label"], budget)
                _number("elapsed", row["elapsed"])
                node._elapsed = row["elapsed"]
                node._cancelled = row["cancelled"]
                if (
                    type(node._cancelled) is not bool
                    or set(row["usage"]) != set(_METERED)
                    or any(type(raw) is not str for raw in row["usage"].values())
                ):
                    raise ValueError("invalid ledger meters or state")
                node._total = {key: Decimal(row["usage"][key]) for key in _METERED}
                for key, amount in node._total.items():
                    if (
                        not amount.is_finite()
                        or amount < 0
                        or (key in _COUNTS and amount != amount.to_integral_value())
                    ):
                        raise ValueError("invalid resource total")
                # An overrun is retained for audit, but must never regain authority.
                if (
                    budget
                    and not node._root._cancelled
                    and any(
                        node._total[k] > Decimal(str(limit)) for k, limit in budget.limits().items()
                    )
                ):
                    raise ValueError("uncancelled ledger exceeds its budget")
                nodes.append(node)
            root = nodes[0]
            for name, amounts in body["operations"].items():
                if not isinstance(amounts, Mapping) or set(amounts) != set(_METERED):
                    raise ValueError("incomplete operation invoice")
                root._seen[_text(name)] = _amounts(**amounts)
            # An inclusive amount cannot be less than its children or than
            # its named invoices. Anonymous charges can account for the rest.
            for node in nodes:
                node._verify_inclusive([child._total for child in node._children.values()])
            root._verify_inclusive(list(root._seen.values()))
            return root
        except (AttributeError, KeyError, TypeError, InvalidOperation) as error:
            raise ValueError("malformed resource checkpoint") from error

    def _verify_inclusive(self, rows: list[dict[str, Decimal]]) -> None:
        with localcontext(_ACCOUNTING):
            for key, total in self._total.items():
                values = (row[key] for row in rows)
                amount = max(values, default=Decimal(0)) if key == "memory_mb" else sum(values)
                if amount > total:
                    raise ValueError("inconsistent resource totals")
