"""Simultaneous bounds for a fixed paired sample of independent clusters."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction

from ..experimental.statistics import _number


def difference(a: float, b: float, factor: float = 1.0) -> float:
    # Avoid inheriting the caller's precision when rechecking a saved decision.
    with localcontext(prec=700):
        return _number(float(Decimal(str(a)) - Decimal(str(factor)) * Decimal(str(b))))


def fraction(gain: float, baseline: float) -> float:
    with localcontext(prec=700):
        return _number(float(Decimal(str(gain)) / Decimal(str(baseline))))


@dataclass(frozen=True, slots=True)
class Estimate:
    value: float
    lower: float | None
    upper: float | None
    exact: Fraction | None = None

    @classmethod
    def census(cls, value: Fraction) -> Estimate:
        point = _number(float(value))
        return cls(point, point, point, value)

    def interval(self) -> list[float | None]:
        return [self.lower, self.upper]

    def meets(self, floor: float = 0.0) -> bool:
        return self.lower is not None and self.lower >= floor

    def excludes(self, floor: float = 0.0) -> bool:
        return self.upper is not None and self.upper < floor


@dataclass(frozen=True, slots=True)
class Estimator:
    """Fixed cluster sizes, event-weighted statistics, arbitrary dependence within clusters.

    The bounded differences coefficient for a cluster of size k is k/N.
    For the quantile inversion apply Hoeffding to cluster CDFs at the true
    quantile and its left limit. This also covers tied, discrete latencies.
    """

    aggregation: str
    bounds: tuple[float, float] | None
    alpha: float
    counts: tuple[int, ...]
    census: bool

    @property
    def effective_n(self) -> float:
        return sum(self.counts) ** 2 / sum(k * k for k in self.counts)

    @property
    def epsilon(self) -> float:
        return math.sqrt((math.log(2) - math.log(self.alpha)) / (2 * self.effective_n))

    @property
    def method(self) -> str:
        if self.census:
            return "finite-census"
        return (
            "cluster-quantile-hoeffding"
            if self.aggregation == "p95"
            else "paired-cluster-hoeffding"
        )

    @staticmethod
    def _statistic(aggregation: str, values: Sequence[float]) -> Fraction:
        n = len(values)
        if aggregation == "p95":
            return Fraction(str(sorted(values)[(95 * n - 1) // 100]))
        if aggregation == "rate":
            return Fraction(int(sum(values)), n)
        with localcontext(prec=700):
            return Fraction(sum(Decimal(str(x)) for x in values)) / n

    @staticmethod
    def point(aggregation: str, values: Sequence[float]) -> float:
        return float(Estimator._statistic(aggregation, values))

    def estimate(self, values: Sequence[float]) -> Estimate:
        if self.census:
            return Estimate.census(self._statistic(self.aggregation, values))
        point = self.point(self.aggregation, values)
        if len(self.counts) < 2:
            return Estimate(point, None, None)
        if self.aggregation == "p95":
            ordered = sorted(values)
            left = math.ceil((0.95 - self.epsilon) * len(values))
            right = math.ceil((0.95 + self.epsilon) * len(values))
            low, high = self.bounds or (None, None)
            return Estimate(
                point,
                ordered[left - 1] if left >= 1 else low,
                ordered[right - 1] if right <= len(values) else high,
            )
        if self.bounds is None:
            return Estimate(point, None, None)
        low, high = self.bounds
        radius = (high - low) * self.epsilon
        return Estimate(point, max(low, point - radius), min(high, point + radius))

    def contrast(
        self, candidate: Estimate, baseline: Estimate, sign: int, factor: float = 1.0
    ) -> Estimate:
        """Bound sign * (candidate - factor * baseline), retaining baseline uncertainty."""
        if self.census:
            assert candidate.exact is not None and baseline.exact is not None
            return Estimate.census(
                sign * (candidate.exact - Fraction(str(factor)) * baseline.exact)
            )
        point = sign * difference(candidate.value, baseline.value, factor)

        # Project simultaneous marginal intervals. In particular a p95
        # difference is a difference of quantiles, not a quantile of deltas.
        def endpoint(direction: int) -> float | None:
            a = candidate.lower if direction * sign > 0 else candidate.upper
            b = baseline.upper if direction * sign * factor > 0 else baseline.lower
            return None if a is None or b is None else sign * difference(a, b, factor)

        low, high = endpoint(1), endpoint(-1)
        if (
            self.aggregation != "p95"
            and self.bounds is not None
            and low is not None
            and high is not None
        ):
            # Each event contributes one matched contrast. Both signs are
            # covered by the two-sided allocation for this fixed look.
            radius = (1 + abs(factor)) * (self.bounds[1] - self.bounds[0]) * self.epsilon
            low, high = max(low, point - radius), min(high, point + radius)
        return Estimate(point, low, high)
