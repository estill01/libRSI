"""Economic stopping and allocation in a single, explicitly chosen utility unit."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal, localcontext
from fractions import Fraction

from .._metering import ACCOUNTING
from .ledger import _number, _text


def _price(value: float) -> Fraction:
    """Compare finite host numbers in their stated decimal units."""
    return Fraction(value) if isinstance(value, int) else Fraction(str(value))


def _display(value: Fraction) -> float:
    try:
        amount = float(value)
    except OverflowError:
        raise ValueError("forecast exceeds the finite reporting range, rescale the units") from None
    if value.denominator == 1 and abs(value.numerator) >= 2**53:
        return value.numerator
    return amount


def _discount(rate: Decimal, depth: int) -> Fraction:
    """Bound work for very deep forecasts without rounding a benefit upward."""
    if not depth or rate == 1:
        return Fraction(1)
    # Never materialize a denominator exponential in the precision of depth.
    # The directed products are exact until a power exceeds the accounting
    # context. Even three maximum finite factors cannot rescue an underflow.
    with localcontext(ACCOUNTING, rounding=ROUND_FLOOR, Emin=-1536):
        result = Decimal(1)
        while depth:
            if not rate:
                return Fraction()
            if depth & 1:
                result *= rate
            depth >>= 1
            if depth:
                rate *= rate
    return Fraction(result)


@dataclass(frozen=True)
class Return:
    """Marginal outcome of one search round, including unsuccessful work.

    Positive values of saving_per_use mean cheaper operation. Independently
    qualifying an equivalent, cheaper procedure is valuable even at zero gain.
    """

    gain_per_use: float
    saving_per_use: float
    investigation_cost: float
    qualified: bool

    def __post_init__(self) -> None:
        for value in (self.gain_per_use, self.saving_per_use):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("per-use changes require finite numbers")
        _number("investigation cost", self.investigation_cost)
        if type(self.qualified) is not bool:
            raise TypeError("qualification must be explicit")

    @property
    def value(self) -> float:
        return _display(self._net)

    @property
    def _net(self) -> Fraction:
        if not self.qualified:
            return Fraction()
        return _price(self.gain_per_use) + _price(self.saving_per_use)

    @property
    def _loss(self) -> Fraction:
        if not self.qualified:
            return Fraction()
        return -_price(min(0, self.gain_per_use)) - _price(min(0, self.saving_per_use))


@dataclass(frozen=True)
class Opportunity:
    """One affordable next step for one strategy at a particular recursive depth."""

    target: str
    strategy: str
    recent_uses: tuple[int, ...]
    returns: tuple[Return, ...]
    next_cost: float
    remaining_gain_per_use: float
    depth: int = 0

    def __post_init__(self) -> None:
        _text(self.target)
        _text(self.strategy)
        # Validation and forecasting must see the same observations, even
        # when a caller supplies a one-pass iterable.
        object.__setattr__(self, "recent_uses", tuple(self.recent_uses))
        object.__setattr__(self, "returns", tuple(self.returns))
        if not self.recent_uses:
            raise ValueError("usage history requires at least one equal-duration period")
        for uses in self.recent_uses:
            _number("uses", uses, count=True)
        if not all(isinstance(value, Return) for value in self.returns):
            raise TypeError("returns must be observed Return records")
        _number("remaining gain", self.remaining_gain_per_use)
        _number("next cost", self.next_cost)
        _number("depth", self.depth, count=True)


@dataclass(frozen=True)
class ValueForecast:
    opportunity: Opportunity
    future_uses: float
    marginal_gain_per_use: float
    expected_net: float
    historical_cost: float
    decision: str


@dataclass(frozen=True)
class AllocationPolicy:
    """Recompute after every round. Sunk costs are reported, never charged twice.

    Gain and savings must be in compatible utility units. A recursive target
    uses downstream gains per invocation, including changes in search cost.
    The depth discount represents the chance that a gain survives each level.
    """

    periods: int = 1
    window: int = 4
    patience: int = 3
    depth_discount: float = 1.0
    minimum_net: float = 0.0
    initial_fraction: float = 0.1

    def __post_init__(self) -> None:
        for count in (self.periods, self.window, self.patience):
            _number("window", count, count=True)
            if count == 0:
                raise ValueError("forecast windows must be positive")
        for rate in (self.depth_discount, self.initial_fraction):
            _number("fraction", rate)
            if rate > 1:
                raise ValueError("fractions must be at most one")
        _number("minimum net", self.minimum_net)

    def forecast(self, opportunity: Opportunity) -> ValueForecast:
        """Estimate benefit from recent marginal gains, bounded by remaining headroom."""
        return self._estimate(opportunity)[0]

    def _estimate(
        self, opportunity: Opportunity, *, measured_cap: Fraction | None = None
    ) -> tuple[ValueForecast, Fraction]:
        traffic = opportunity.recent_uses[-self.window :]
        uses = Fraction(self.periods * sum(traffic), len(traffic))
        history = opportunity.returns
        recent = history[-self.window :]
        potential = _price(opportunity.remaining_gain_per_use)
        if measured_cap is not None:
            # A trial can measure a total over multiple calls. Keep its per-use
            # limit as a ratio so multiplying by traffic recovers the actual total.
            if _display(measured_cap) != opportunity.remaining_gain_per_use or measured_cap < 0:
                raise ValueError("measured cap differs from the declared opportunity")
            potential = measured_cap
        if recent:
            gain = min(potential, sum((r._net for r in recent), Fraction()) / len(recent))
            loss = sum((r._loss for r in recent), Fraction()) / len(recent)
        else:
            gain = _price(self.initial_fraction) * potential
            loss = Fraction()
        # The headroom caps net improvement per use. Only the positive
        # component is contingent on the gain surviving another level.
        discount = _discount(Decimal(str(self.depth_discount)), opportunity.depth)
        net = ((gain + loss) * discount - loss) * uses - _price(opportunity.next_cost)
        stalled = len(history) >= self.patience and all(
            sample._net <= 0 for sample in history[-self.patience :]
        )
        # Underflow cannot justify spending on an unreportable gain.
        shown = _display(net)
        enough = shown > 0 and net > _price(self.minimum_net)
        decision = "stagnation" if stalled else "continue" if enough else "low-value"
        estimate = ValueForecast(
            opportunity,
            _display(uses),
            _display(gain),
            shown,
            _display(sum((_price(item.investigation_cost) for item in history), Fraction())),
            decision,
        )
        return estimate, net

    def choose(
        self, opportunities: Sequence[Opportunity], *, available: float
    ) -> ValueForecast | None:
        """Choose the affordable round with highest net value, or explicitly stop."""
        _number("available", available)
        funds = _price(available)
        best = None
        ranking = None
        for item in opportunities:
            cost = _price(item.next_cost)
            if cost > funds:
                continue
            estimate, net = self._estimate(item)
            if estimate.decision == "continue" and (ranking is None or (net, -cost) > ranking):
                ranking = (net, -cost)
                best = estimate
        return best
