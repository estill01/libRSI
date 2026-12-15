"""Keep additive worker charges exact across a JSON round trip."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from .._metering import display
from ..resources import Budget, Ledger
from ..resources.ledger import _amounts

# Only these meters accumulate fractional charges. Counts are integers and
# peak memory takes a maximum. Binary64 inputs have at most 324 decimal places.
_FRACTIONAL = ("compute_units", "cost_usd")
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,308})(?:\.[0-9]{0,323}[1-9])?")


def snapshot(ledger: Ledger) -> tuple[dict[str, float], dict[str, str]]:
    """Provide the old numeric fields plus only the lost precision, if any."""
    usage, charges = ledger._invoice_snapshot()
    exact = {}
    for meter in _FRACTIONAL:
        amount = charges[meter]
        if amount != Decimal(str(usage[meter])):
            plain = format(amount, "f")
            exact[meter] = plain.rstrip("0").rstrip(".") if "." in plain else plain
    return usage, exact


def amounts(
    usage: Mapping[str, float], budget: Budget, exact: Mapping[str, str] | None
) -> tuple[dict[str, Decimal], bool]:
    """Validate the complete worker invoice and test the original attempt caps."""
    if set(usage) != set(Ledger(budget).usage):
        raise ValueError("a complete usage report is required")
    numeric: dict[str, Any] = dict(usage)
    seconds = numeric.pop("seconds")
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("invalid execution time")
    charges = _amounts(**numeric)
    if charges["evaluations"] < 1:
        raise ValueError("workers must charge the evaluation")
    if exact is not None:
        if not isinstance(exact, Mapping) or not exact:
            raise ValueError("expected exact worker charges")
        for meter, raw in exact.items():
            if meter not in _FRACTIONAL or type(raw) is not str or not _DECIMAL.fullmatch(raw):
                raise ValueError("invalid exact worker charge")
            value = Decimal(raw)
            if value == charges[meter] or display(value) != numeric[meter]:
                raise ValueError("exact worker charge disagrees with or duplicates the display")
            charges[meter] = value
    exceeded = budget.seconds is not None and seconds > budget.seconds
    return charges, exceeded or any(
        charges[k] > Decimal(str(limit)) for k, limit in budget.limits().items()
    )
