"""Outcome-free feasibility checks for a single prespecified two-value study."""

from __future__ import annotations

from dataclasses import dataclass

from ..contracts import Record, integer
from ._fit import _radius
from ._records import Plan


@dataclass(frozen=True, slots=True)
class PhaseCapacity(Record):
    """Minimum independent families on each side. None means even the full roster falls short."""

    total: int
    upper_count: int | None
    minimum_inside: int | None
    minimum_outside: int | None

    def _range(self, upper: bool) -> tuple[int, int] | None:
        """Closed interval of possible upper-value counts for one fixed direction."""
        inside, outside = self.minimum_inside, self.minimum_outside
        if inside is None or outside is None:
            return None
        low, high = (inside, self.total - outside) if upper else (outside, self.total - inside)
        if self.upper_count is not None:
            low, high = max(low, self.upper_count), min(high, self.upper_count)
        return (low, high) if low <= high else None


@dataclass(frozen=True, slots=True)
class Capacity(Record):
    """An arithmetic ceiling, without using any observed outcomes or choosing a rule."""

    plan: str
    gain: int
    loss: int
    training: PhaseCapacity
    validation: PhaseCapacity
    possible_sides: tuple[bool, ...]

    @property
    def possible(self) -> bool:
        return bool(self.possible_sides)


def _minimum(plan: Plan, total: int, effect: int, *, inside: bool) -> int | None:
    # With every observation at the favorable endpoint, this is the best
    # attainable arm bound. The outside arm uses the negative of its upper bound.
    # Both arms must cover the cost of screening the *whole* roster. Strictly
    # positive separate margins also guarantee a strictly positive contrast.
    low, high = plan.min_families, total + 1
    while low < high:
        count = (low + high) // 2
        margin = effect - _radius(plan, count)
        if margin * count > total * plan.screen_cost and (
            not inside or margin - plan.screen_cost > plan.minimum
        ):
            high = count
        else:
            low = count + 1
    return low if low <= total else None


def _aligned(first: PhaseCapacity, last: PhaseCapacity, upper: bool, shift: int) -> bool:
    development, validation = first._range(upper), last._range(upper)
    if development is None or validation is None:
        return False
    # The two empirical frequencies differ by |a/n - b/m|. The actual
    # validation rounds this distance up to ppm, so compare in integers.
    n, m = first.total, last.total
    tolerance = shift * n * m // 1_000_000
    for a in range(development[0], development[1] + 1):
        low = -((tolerance - a * m) // n)
        high = (a * m + tolerance) // n
        if max(low, validation[0]) <= min(high, validation[1]):
            return True
    return False


def capacity(
    plan: Plan,
    *,
    training_upper: int | None = None,
    validation_upper: int | None = None,
    gain: int | None = None,
    loss: int | None = None,
) -> Capacity:
    """Could a complete two-value plan ever qualify under the proposed magnitudes?

    The defaults place all increments at +bound on one side and -bound on
    the other. Supply smaller nonnegative gain and loss magnitudes to test a
    scenario. Optional counts refer to the higher declared value, regardless
    of which side would be selected. This never opens a holdout or runs a fit.
    """
    if len(plan.features) != 1 or len(plan.features[0].values) != 2 or plan.max_unmapped:
        raise ValueError("use one two-value feature and require complete mappings")
    positive = plan.bound if gain is None else integer(gain, 0, plan.bound)
    negative = plan.bound if loss is None else integer(loss, 0, plan.bound)

    def phase(total: int, count: int | None) -> PhaseCapacity:
        return PhaseCapacity(
            total,
            None if count is None else integer(count, 0, total),
            _minimum(plan, total, positive, inside=True),
            _minimum(plan, total, negative, inside=False),
        )

    first = phase(len(plan.training), training_upper)
    last = phase(len(plan.validation), validation_upper)
    directions = tuple(
        upper for upper in (False, True) if _aligned(first, last, upper, plan.max_shift_ppm)
    )
    return Capacity(plan.root, positive, negative, first, last, directions)
