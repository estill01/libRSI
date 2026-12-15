"""Exact upper limits for a fixed investment under stationary use."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import ceil
from types import MappingProxyType

from .experimental.evidence import _name
from .identity import digest

type _Amount = int | float | Fraction | Decimal
type _Range = _Amount | tuple[_Amount | None, _Amount | None]


def _exact(value: _Amount) -> Fraction:
    if type(value) not in (int, float, Fraction, Decimal):
        raise ValueError("expected a finite amount")
    try:
        return Fraction(str(value))
    except ValueError:
        raise ValueError("expected a finite amount") from None


def _interval(value: _Range) -> tuple[Fraction | None, Fraction | None]:
    if not isinstance(value, tuple):
        exact = _exact(value)
        return exact, exact
    if len(value) != 2 or value == (None, None):
        raise ValueError("supply an amount or ordered pair of bounds")
    low = None if value[0] is None else _exact(value[0])
    high = None if value[1] is None else _exact(value[1])
    if low is not None and high is not None and low > high:
        raise ValueError("lower bound exceeds upper bound")
    return low, high


@dataclass(frozen=True, slots=True, init=False)
class ReuseBounds:
    """An option's one-time bill and recurring net gain over doing nothing.

    Both use the same value unit. Net per job excludes setup. Supply exact
    amounts or inclusive (low, high) pairs. None denotes an open end.
    Source identifies the receipt or assumptions behind the bounds.
    """

    source: str
    setup_cost: tuple[Fraction, Fraction | None]
    net_per_job: tuple[Fraction | None, Fraction | None]

    def __init__(self, *, source: str, setup_cost: _Range, net_per_job: _Range):
        setup = _interval(setup_cost)
        if setup[0] is None or setup[0] < 0:
            raise ValueError("supply a nonnegative setup cost floor")
        object.__setattr__(self, "source", _name(source))
        object.__setattr__(self, "setup_cost", setup)
        object.__setattr__(self, "net_per_job", _interval(net_per_job))

    def _record(self) -> dict:
        return {
            "source": self.source,
            "setup_cost": [None if x is None else str(x) for x in self.setup_cost],
            "net_per_job": [None if x is None else str(x) for x in self.net_per_job],
        }

    def _fits(self, jobs: int, net: Fraction, setup: Fraction, other: Fraction) -> bool:
        # A pilot's unallocated fees may cover setup, operations, or both.
        # Find whether any split gives a consistent bill and recurring value.
        low, high = self.setup_cost
        gain_low, gain_high = self.net_per_job
        smallest = max(setup, low)
        largest = setup + other
        if high is not None:
            largest = min(largest, high)
        if gain_low is not None:
            smallest = max(smallest, jobs * (gain_low - net))
        if gain_high is not None:
            largest = min(largest, jobs * (gain_high - net))
        return smallest <= largest


@dataclass(frozen=True, slots=True)
class ReuseCeiling:
    """A necessary condition for a gain. An open window confers no support."""

    scope: str
    jobs: int
    minimum_net: Fraction
    recursive: ReuseBounds
    alternatives: Mapping[str, ReuseBounds]
    upper_per_job: Mapping[str, Fraction]
    first_possible: int | None
    last_possible: int | None
    evidence_root: str

    @property
    def blockers(self) -> tuple[str, ...]:
        return tuple(k for k, value in self.upper_per_job.items() if value <= self.minimum_net)

    @property
    def ruled_out(self) -> bool:
        """True only when an alternative blocks the requested volume."""
        return bool(self.blockers)


def screen_reuse(
    *,
    scope: str,
    jobs: int,
    recursive: ReuseBounds,
    alternatives: Mapping[str, ReuseBounds],
    minimum_net: _Amount = 0,
) -> ReuseCeiling:
    """Rule out a proposed comparison before running any target or evaluator.

    Assume stationary recurring values. Favor recursion on every uncertain
    amount and include doing nothing at zero cost. The reported upper limits
    include setup amortized across the requested jobs. A positive limit only
    leaves an opportunity unresolved. No possible count means first_possible
    is None. A possible count with no upper limit has last_possible set to None.
    """
    _name(scope)
    margin = _exact(minimum_net)
    if type(jobs) is not int or jobs < 1 or margin < 0:
        raise ValueError("require a positive integer horizon and nonnegative minimum net")
    if not isinstance(alternatives, Mapping) or not alternatives:
        raise ValueError("name the available direct alternatives")
    if not isinstance(recursive, ReuseBounds) or recursive.net_per_job[1] is None:
        raise ValueError("supply an upper limit on recursive net per job")
    direct = {_name(name): option for name, option in alternatives.items()}
    if {"unchanged", "recursive"}.intersection(direct):
        raise ValueError("reserved alternative name")
    controls = {**direct, "unchanged": ReuseBounds(source="no change", setup_cost=0, net_per_job=0)}
    upper = {}
    first, last = 1, None
    for name, option in sorted(controls.items()):
        if not isinstance(option, ReuseBounds):
            raise ValueError("supply bounds for every alternative")
        fixed, gain = option.setup_cost[1], option.net_per_job[0]
        if fixed is None or gain is None:
            raise ValueError("each alternative needs a setup ceiling and net per job floor")
        extra = recursive.setup_cost[0] - fixed
        advantage = recursive.net_per_job[1] - gain
        upper[name] = advantage - extra / jobs
        # A strict win needs h * rate > extra. A cheaper setup can pay for a
        # short run even if its recurring terms become worse with more uses.
        rate = advantage - margin
        if rate > 0:
            first = max(first, extra // rate + 1)
        elif rate < 0:
            end = ceil(extra / rate) - 1
            last = end if last is None else min(last, end)
        elif extra >= 0:
            last = 0
    possible = last is None or first <= last
    root = digest(
        dict(
            schema="librsi.reuse-ceiling/v1",
            scope=scope,
            jobs=jobs,
            minimum_net=str(margin),
            recursive=recursive._record(),
            alternatives={name: option._record() for name, option in direct.items()},
        )
    )
    return ReuseCeiling(
        scope,
        jobs,
        margin,
        recursive,
        MappingProxyType(direct),
        MappingProxyType(upper),
        first if possible else None,
        last if possible else None,
        root,
    )
