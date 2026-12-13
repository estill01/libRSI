"""Fixed-sample power, simultaneous matched effects and scheduled interim looks."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from statistics import fmean, stdev
from typing import Any

from ..comparison import PairedDesign
from ..comparison.paired import _student_multiplier
from ..identity import digest
from .evidence import _name


def _number(value: float) -> float:
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("supply a finite, non-boolean value")
    return float(value)


@dataclass(frozen=True, slots=True)
class Effect:
    mean: float
    lower: float
    upper: float
    n: int
    wins: int
    ties: int
    losses: int
    alpha: float
    method: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def paired_effect(
    deltas: Sequence[float],
    *,
    alpha: float = 0.05,
    comparisons: int = 1,
    looks: int = 1,
    method: str = "student",
    bounds: tuple[float, float] | None = None,
) -> Effect:
    """Estimate signed gains on independent units after matching observations.

    Collapse repeated measurements to one mean per independent cluster first.
    Finite describes the full tested population. Student assumes normal cluster
    means. Hoeffding requires known bounds and independent sampling.
    """
    adjusted = PairedDesign(alpha=alpha, comparisons=comparisons, looks=looks).adjusted_alpha(1)
    values = tuple(_number(value) for value in deltas)
    n = len(values)
    if not n or method == "student" and n < 2:
        raise ValueError("supply matched differences on enough independent units")
    estimate = fmean(values)
    if bounds is not None:
        low, high = map(_number, bounds)
        if not low < high or min(values) < low or max(values) > high:
            raise ValueError("differences must respect their predeclared bounds")
    if method == "finite":
        lower = upper = estimate
    elif method == "student":
        radius = _student_multiplier(n - 1, adjusted, 2) * stdev(values) / math.sqrt(n)
        lower, upper = estimate - radius, estimate + radius
    elif method == "hoeffding" and bounds is not None:
        radius = (high - low) * math.sqrt(math.log(2 / adjusted) / (2 * n))
        lower, upper = max(low, estimate - radius), min(high, estimate + radius)
    else:
        raise ValueError("choose finite, student or hoeffding with known bounds")
    return Effect(
        estimate,
        lower,
        upper,
        n,
        sum(value > 0 for value in values),
        values.count(0.0),
        sum(value < 0 for value in values),
        adjusted,
        method,
    )


def paired_power(
    n: int, *, effect: float, sd: float, alpha: float = 0.05, comparisons: int = 1, looks: int = 1
) -> float:
    """Exact normal-theory power of a two-sided Student test on paired differences."""
    from scipy.stats import ncf, nct  # type: ignore[import-untyped]

    if type(n) is not int or n < 2 or _number(sd) <= 0:
        raise ValueError("power requires at least two units and a positive planned deviation")
    adjusted = PairedDesign(alpha=alpha, comparisons=comparisons, looks=looks).adjusted_alpha(1)
    critical = _student_multiplier(n - 1, adjusted, 2)
    shift = abs(_number(effect)) * math.sqrt(n) / sd
    result = float(nct.cdf(-critical, n - 1, shift) + nct.sf(critical, n - 1, shift))
    if not math.isfinite(result):
        # The tiny opposite tail can lose precision in the noncentral t CDF.
        # T² has an F(1, n-1, shift²) distribution, giving both tails at once.
        result = float(ncf.sf(critical * critical, 1, n - 1, shift * shift))
    if not math.isfinite(result):
        raise ArithmeticError("noncentral t power is outside numerical resolution")
    return min(1.0, result)


def sample_size(
    *,
    effect: float,
    sd: float,
    power: float = 0.8,
    alpha: float = 0.05,
    comparisons: int = 1,
    looks: int = 1,
    maximum: int = 10_000_000,
) -> int:
    """Smallest fixed sample reaching desired power at the adjusted per-look alpha."""
    if (
        not 0 < _number(power) < 1
        or _number(effect) == 0
        or type(maximum) is not int
        or maximum < 2
    ):
        raise ValueError("specify a nonzero effect, target power in (0,1) and a sufficient cap")

    def sufficient(n: int) -> bool:
        return (
            paired_power(n, effect=effect, sd=sd, alpha=alpha, comparisons=comparisons, looks=looks)
            >= power
        )

    lower, upper = 1, 2
    while not sufficient(upper):
        if upper == maximum:
            raise ValueError("target power exceeds the sample size cap")
        lower, upper = upper, min(maximum, upper * 2)
    while upper - lower > 1:
        midpoint = (lower + upper) // 2
        if sufficient(midpoint):
            upper = midpoint
        else:
            lower = midpoint
    return upper


@dataclass(frozen=True, slots=True)
class InterimLook:
    n: int
    disposition: str
    effects: tuple[tuple[str, Effect], ...]
    qualified: tuple[str, ...]


class SequentialStudy:
    """A fixed candidate family observed on new independent units at planned looks.

    Bonferroni over candidates and scheduled sample sizes bounds the probability
    of any erroneous interval at the supplied alpha. The bounded method permits
    correlated outcomes across competitors on the same unit. Stop on superiority,
    futility or exhaustion. A new candidate requires fresh independent evidence.
    """

    def __init__(
        self,
        *,
        candidates: Sequence[str],
        looks: Sequence[int],
        bounds: tuple[float, float],
        threshold: float = 0.0,
        alpha: float = 0.05,
    ):
        if (
            isinstance(candidates, str)
            or not candidates
            or len(set(candidates)) != len(candidates)
            or not looks
            or any(type(n) is not int or n <= 0 for n in looks)
            or tuple(sorted(set(looks))) != tuple(looks)
        ):
            raise ValueError("predeclare distinct candidates and increasing positive sample sizes")
        self._candidates = tuple(sorted(_name(item) for item in candidates))
        self._looks = tuple(looks)
        low, high = map(_number, bounds)
        self._bounds = (low, high)
        self._threshold = _number(threshold)
        if not low < self._threshold < high:
            raise ValueError("threshold must be inside the predeclared bounds")
        self._alpha = PairedDesign(alpha=alpha).alpha
        self._measurements: dict[str, dict[str, float]] = {}
        self._history: list[InterimLook] = []

    @property
    def history(self) -> tuple[InterimLook, ...]:
        return tuple(self._history)

    @property
    def stopped(self) -> bool:
        return bool(self._history and self._history[-1].disposition != "continue")

    def observe(self, unit_id: str, deltas: Mapping[str, float]) -> InterimLook | None:
        if self.stopped:
            raise RuntimeError("the sequential study has stopped")
        if _name(unit_id) in self._measurements or set(deltas) != set(self._candidates):
            raise ValueError("require a new unit with all and only predeclared candidates")
        values = {name: _number(value) for name, value in deltas.items()}
        if any(not self._bounds[0] <= value <= self._bounds[1] for value in values.values()):
            raise ValueError("measurement violates predeclared bounds")
        self._measurements[unit_id] = values
        count = len(self._measurements)
        if count not in self._looks:
            return None
        effects = tuple(
            (
                key,
                paired_effect(
                    [row[key] for row in self._measurements.values()],
                    method="hoeffding",
                    bounds=self._bounds,
                    alpha=self._alpha,
                    comparisons=len(self._candidates),
                    looks=len(self._looks),
                ),
            )
            for key in self._candidates
        )
        qualified = tuple(key for key, effect in effects if effect.lower > self._threshold)
        if qualified:
            disposition = "superior"
        elif all(effect.upper <= self._threshold for _, effect in effects):
            disposition = "futile"
        elif count == self._looks[-1]:
            disposition = "inconclusive"
        else:
            disposition = "continue"
        look = InterimLook(count, disposition, effects, qualified)
        self._history.append(look)
        return look

    def to_dict(self) -> dict[str, Any]:
        data = {
            "version": 1,
            "plan": {
                "candidates": self._candidates,
                "looks": self._looks,
                "bounds": self._bounds,
                "alpha": self._alpha,
                "threshold": self._threshold,
            },
            "units": [(unit, row.copy()) for unit, row in self._measurements.items()],
        }
        return {**data, "root": digest(data)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SequentialStudy:
        snapshot = dict(data)
        if snapshot.pop("root", None) != digest(snapshot) or snapshot.get("version") != 1:
            raise ValueError("invalid sequential study checkpoint")
        study = cls(**data["plan"])
        for unit, row in data["units"]:
            study.observe(unit, row)
        return study
