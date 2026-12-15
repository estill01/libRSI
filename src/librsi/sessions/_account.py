"""Exact additive invoices, peak memory, and hard admission limits for sessions."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from decimal import Decimal, localcontext
from functools import wraps
from typing import Any

from ..identity import FrozenMap
from ..resources import BudgetExceeded, Cancelled
from ..resources.ledger import _ACCOUNTING

type Cost = Mapping[str, float]
type Record = dict[str, Any]
type Meters = dict[str, Decimal]
_COUNTERS = ("caps", "allowance", "mandatory", "spent", "reserved", "period_caps", "period_spent")
_PEAK = "memory_mb"
_ZERO = Decimal(0)


def accounting[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
    """Calculate quotes and balances with the same precision as the ledger."""

    @wraps(operation)
    def calculate(*args: P.args, **kwargs: P.kwargs) -> R:
        with localcontext(_ACCOUNTING):
            return operation(*args, **kwargs)

    return calculate


def label(value: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("supply a normalized nonempty identity")
    return value


def number(value: float, *, positive: bool = False) -> float:
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or value < 0
        or (positive and value == 0)
    ):
        raise ValueError("expected a finite nonnegative value or positive interval")
    return value


def future_tick(now: float, boundary: Decimal) -> float | None:
    """Round a future boundary up when the clock cannot represent the interval."""
    tick = float(boundary)
    if Decimal(str(tick)) < boundary or tick <= now:
        tick = math.nextafter(tick, math.inf)
    return tick if math.isfinite(tick) else None


def meters(values: Cost | None) -> Meters:
    if values is None:
        return {}
    if not isinstance(values, Mapping):
        raise TypeError("supply a mapping of resource amounts")
    result = {label(k): Decimal(str(number(v))) for k, v in values.items()}
    for k in ("evaluations", "model_calls", "tokens"):
        if k in result and result[k] != result[k].to_integral_value():
            raise ValueError(f"fractional count for {k}")
    return result


def amounts(values: Meters) -> dict[str, float]:
    return {k: int(v) if v == v.to_integral_value() else float(v) for k, v in values.items()}


def encode(account: Record) -> Record:
    # Keep decimal strings in SQLite, even when a binary float could not
    # distinguish the last paid increment from the preceding balance.
    return {**account, **{k: {m: str(v) for m, v in account[k].items()} for k in _COUNTERS}}


def decode(account: Record) -> Record:
    for k in _COUNTERS:
        account[k] = {m: Decimal(v) for m, v in account[k].items()}
    return account


def advance(account: Record, timestamp: float) -> None:
    """Roll period invoices forward without dropping any unresolved holds."""
    now = max(number(timestamp), account["now"])
    account["now"] = now
    if account["period_seconds"] is not None:
        elapsed = Decimal(str(now)) - Decimal(str(account["created_at"]))
        period = int(elapsed // Decimal(str(account["period_seconds"])))
        if period > account["period"]:
            account["period"] = period
            account["period_spent"] = dict.fromkeys(account["period_caps"], _ZERO)
    account["expired"] = account["expires_at"] is not None and now >= account["expires_at"]


def require(account: Record, stage: str | None = None) -> None:
    if account["status"] == "cancelled":
        raise Cancelled("session cancelled")
    if account["expired"]:
        raise BudgetExceeded("session grant expired")
    if account["status"] == "paused":
        raise BudgetExceeded("session paused pending explicit review")
    if account["status"] == "completed" and stage != "monitoring":
        raise BudgetExceeded("only monitoring may use a completed session")


def _room(account: Record, limit: str, spent: str = "spent") -> Meters:
    return {
        k: v
        - (_ZERO if k == _PEAK else account[spent].get(k, _ZERO))
        - account["reserved"].get(k, _ZERO)
        for k, v in account[limit].items()
    }


def _available(account: Record) -> Meters:
    result = _room(account, "allowance")
    for k, room in _room(account, "period_caps", "period_spent").items():
        result[k] = min(room, result.get(k, room))
    return result


def _spendable(account: Record) -> dict[str, float]:
    return amounts(
        {
            k: max(_ZERO, v - (account["mandatory"].get(k, _ZERO) if k != _PEAK else _ZERO))
            for k, v in _available(account).items()
        }
    )


def snapshot(account: Record) -> Record:
    body = {**account, **{k: amounts(account[k]) for k in _COUNTERS}}
    body["remaining"] = amounts({k: max(_ZERO, v) for k, v in _room(account, "caps").items()})
    body["available"] = _spendable(account)
    body["renews_at"] = None
    body["renewed_available"] = body["available"]
    if account["period_seconds"] is not None:
        due = Decimal(str(account["created_at"])) + (account["period"] + 1) * Decimal(
            str(account["period_seconds"])
        )
        renewal = future_tick(account["now"], due)
        if renewal is not None and (
            account["expires_at"] is None or renewal < account["expires_at"]
        ):
            body["renews_at"] = renewal
            body["renewed_available"] = _spendable({**account, "period_spent": {}})
    return FrozenMap(body).to_dict()


def _adjust(balance: Meters, delta: Meters, *, release: bool = False) -> None:
    for k, v in delta.items():
        balance[k] = balance.get(k, _ZERO) + (-v if release else v)


def hold(
    account: Record, quote: Meters, protect: Meters, final: bool, *, lifetime_hold: float = 0
) -> Meters:
    """Check the whole path before adding a single hold; consume audit credit only once."""
    mandatory = account["mandatory"]
    if "dollars" not in account["caps"] and any(
        cost.get("dollars", _ZERO) for cost in (quote, protect, mandatory)
    ):
        raise BudgetExceeded("paid work needs a lifetime dollar cap")
    credit = {k: min(limit, quote.get(k, _ZERO)) for k, limit in mandatory.items()} if final else {}
    if lifetime_hold:
        # Future exploration may span several periods. Keep its unspent
        # dollars within the approved allowance, independent of this slot's
        # per-meter limits and the mandatory audit/adoption credit.
        left = _room(account, "allowance").get("dollars", _ZERO)
        required = sum(v.get("dollars", _ZERO) for v in (quote, protect, mandatory))
        if required - credit.get("dollars", _ZERO) + Decimal(str(number(lifetime_hold))) > left:
            raise BudgetExceeded("dollars allowance cannot preserve the exploration reserve")
    for k, room in _available(account).items():
        action = quote.get(k, _ZERO)
        additional = protect.get(k, _ZERO)
        outstanding = mandatory.get(k, _ZERO) - credit.get(k, _ZERO)
        if k == _PEAK:
            # Simultaneous jobs share memory. Later checks may reuse it.
            peak = room + account["reserved"].get(k, _ZERO)
            insufficient = action > room or max(additional, outstanding) > peak
        else:
            insufficient = action + additional + outstanding > room
        if insufficient:
            raise BudgetExceeded(f"{k} allowance cannot fund this action and protected checks")
    _adjust(mandatory, credit, release=True)
    _adjust(account["reserved"], quote)
    return credit


def _close_prior_hold(account: Record, receipt: Record, actual: Meters) -> None:
    """Return unused pre-approval funding to lifetime headroom only.

    An increment is additional authority, exclusive of already held work.
    Reducing an older invoice cannot grant another action that difference.
    """
    for k in receipt.get("prior_holds", ()):
        maximum = Decimal(str(receipt["maximum"][k]))
        realized = _ZERO if k == _PEAK else actual.get(k, _ZERO)
        account["allowance"][k] -= max(_ZERO, maximum - realized)


def refund(account: Record, receipt: Record, *, rechecking: bool = False) -> None:
    _adjust(account["reserved"], meters(receipt["maximum"]), release=True)
    _adjust(account["mandatory"], meters(receipt["credit"]))
    if not rechecking:
        _close_prior_hold(account, receipt, {})


def invoice(account: Record, receipt: Record, actual: Meters, failed: bool) -> bool:
    """Always retain the full bill. A provider overrun revokes remaining authority."""
    quote = meters(receipt["maximum"])
    constrained = {"dollars", *account["caps"], *account["period_caps"]}
    overrun = any(actual.get(k, _ZERO) > quote.get(k, _ZERO) for k in constrained)
    _adjust(account["reserved"], quote, release=True)
    _close_prior_hold(account, receipt, actual)
    if failed or overrun:
        _adjust(account["mandatory"], meters(receipt["credit"]))
    for key in ("spent", "period_spent"):
        if key == "period_spent" and account["period"] != receipt["period"]:
            continue
        totals = account[key]
        for meter, value in actual.items():
            previous = totals.get(meter, _ZERO)
            totals[meter] = max(previous, value) if meter == _PEAK else previous + value
    return overrun


def increment_allowance(account: Record, increment: Meters) -> None:
    for k, v in increment.items():
        used = account["reserved"].get(k, _ZERO)
        if k != _PEAK:
            used += account["spent"].get(k, _ZERO)
        if k not in account["caps"] or used + v > account["caps"][k]:
            raise BudgetExceeded(f"{k} increment exceeds original authority")
        account["allowance"][k] = used + v
