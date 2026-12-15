"""Common decimal units for resource authorizations and persisted receipts."""

from __future__ import annotations

import math
from decimal import Context, Decimal

# The shortest decimals of finite binary64 inputs range from 5e-324 to
# 1.8e308. Keep the full span independent of host rounding modes and traps.
ACCOUNTING = Context(prec=768)


def number(value: float, label: str, *, preserve_float: bool = False) -> float:
    """Canonicalize a nonnegative meter without rounding distinct integer inputs together."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label} must be numeric")
    try:
        rounded = float(value)
    except OverflowError:
        raise ValueError(f"{label} must be finite and nonnegative") from None
    if not math.isfinite(rounded) or value < 0:
        raise ValueError(f"{label} must be finite and nonnegative")
    # The original record format writes normal amounts as JSON floats.
    if value > 2**53 and (isinstance(value, int) or not preserve_float):
        # A large JSON float is already integral. int(float) would switch
        # to the binary approximation instead of its stated decimal amount.
        return int(value) if isinstance(value, int) else int(Decimal(str(rounded)))
    return rounded


def display(value: Decimal) -> int | float:
    """Keep ordinary JSON numbers stable, including a named invoice's exact amount."""
    if value >= 2**53 and value == value.to_integral_value() and math.isfinite(float(value)):
        return int(value)
    return float(value)


def available(remaining: Decimal) -> float:
    """A host must be able to spend this amount without overshooting by rounding."""
    if remaining <= 0:
        return 0.0
    answer = display(remaining)
    if isinstance(answer, float) and Decimal(str(answer)) > remaining:
        return math.nextafter(answer, 0.0)
    return answer
