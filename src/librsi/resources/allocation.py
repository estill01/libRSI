"""Economic stopping and allocation in a single, explicitly chosen utility unit."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

from .ledger import _number, _text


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
        return self.gain_per_use + self.saving_per_use if self.qualified else 0.0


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
        if not self.recent_uses:
            raise ValueError("usage history requires at least one equal-duration period")
        for uses in self.recent_uses:
            _number("uses", uses, count=True)
        if not all(isinstance(value, Return) for value in self.returns):
            raise TypeError("returns must be observed Return records")
        object.__setattr__(self, "recent_uses", tuple(self.recent_uses))
        object.__setattr__(self, "returns", tuple(self.returns))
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
        uses = self.periods * fmean(opportunity.recent_uses[-self.window :])
        history = opportunity.returns
        potential = opportunity.remaining_gain_per_use
        gain = (
            min(potential, fmean(sample.value for sample in history[-self.window :]))
            if history
            else self.initial_fraction * potential
        )
        net = gain * uses * self.depth_discount**opportunity.depth - opportunity.next_cost
        stalled = len(history) >= self.patience and all(
            sample.value <= 0 for sample in history[-self.patience :]
        )
        decision = (
            "stagnation" if stalled else "continue" if net > self.minimum_net else "low-value"
        )
        return ValueForecast(
            opportunity,
            uses,
            gain,
            net,
            math.fsum(item.investigation_cost for item in history),
            decision,
        )

    def choose(
        self, opportunities: Sequence[Opportunity], *, available: float
    ) -> ValueForecast | None:
        """Choose the affordable round with highest net value, or explicitly stop."""
        _number("available", available)
        eligible = (
            estimate
            for item in opportunities
            if item.next_cost <= available
            and (estimate := self.forecast(item)).decision == "continue"
        )
        return max(
            eligible,
            key=lambda item: (item.expected_net, -item.opportunity.next_cost),
            default=None,
        )
