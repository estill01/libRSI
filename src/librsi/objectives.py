"""Protected optimization objectives, independent of any search algorithm."""

from __future__ import annotations

import math
import operator
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from fractions import Fraction
from statistics import fmean
from typing import Any

from .experimental import paired_effect
from .identity import FrozenMap, digest

_NAME = r"[A-Za-z_][A-Za-z0-9_.-]*"
_RULE = re.compile(rf"({_NAME})\s*(>=|<=|==|<|>)\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?)")
_OP = {">=": operator.ge, "<=": operator.le, "==": operator.eq, "<": operator.lt, ">": operator.gt}


def _number(x: Any) -> float:
    if type(x) not in (float, int) or abs(x) > sys.float_info.max or not math.isfinite(x):
        raise ValueError("metrics must be finite numbers")
    # Keep the historical float format in its exact integer range. Outside
    # that range, dropping a single unit can silently pass a hard limit.
    if type(x) is int and abs(x) >= 2**53:
        return x
    return float(x)


def _threshold(text: str) -> float:
    approximate = _number(float(text))
    if not approximate:
        if any(c.isdecimal() and int(c) for c in text.lower().split("e")[0]):
            raise ValueError("constraint threshold loses precision, rescale the metric")
        return approximate
    exact = Decimal(text)
    if exact == int(exact):
        return _number(int(exact))
    if exact != Decimal(str(approximate)):
        raise ValueError("constraint threshold loses precision, rescale the metric")
    return approximate


def _units(value: float) -> Fraction:
    """Use the same decimal interpretation as the resource ledger and prices."""
    return Fraction(str(_number(value)))


def _reported(value: Fraction) -> float:
    if value.denominator == 1:
        return _number(value.numerator)
    try:
        displayed = _number(float(value))
    except OverflowError:
        raise ValueError("measurement outside the finite reporting range") from None
    if not displayed:
        raise ValueError("nonzero measurement below the finite reporting range, rescale the units")
    return displayed


def _score(rows: Sequence[FrozenMap], name: str) -> float:
    try:
        return fmean(row[name] for row in rows)
    except OverflowError:
        # The sum can overflow even though the mean fits in the input range.
        return float(_reported(sum((_units(row[name]) for row in rows), Fraction()) / len(rows)))


def _frequencies(counts: Sequence[int], size: int) -> tuple[int, ...]:
    """Copy finite occurrence counts. They never increase the number of independent units."""
    if (
        not isinstance(counts, Sequence)
        or isinstance(counts, (str, bytes, bytearray))
        or len(counts) != size
    ):
        raise ValueError("supply one positive frequency for each distinct case")
    snapshot = tuple(counts)
    if len(snapshot) != size or any(type(n) is not int or not 0 < n < 2**63 for n in snapshot):
        raise ValueError("each frequency must be a positive signed 64-bit integer")
    return snapshot


def _bound(effect: Mapping[str, Any], name: str) -> Fraction:
    """Older receipts and exactly representable bounds use the numeric field alone."""
    ratio = effect.get("ratios", {}).get(name)
    return Fraction(*ratio) if ratio is not None else _units(effect[name])


def _paired(gains: list[Fraction], *, alpha: float, comparisons: int) -> dict[str, Any]:
    """Keep the paired center exact, including through downstream pricing."""
    if len(gains) < 2:
        raise ValueError("supply at least two independent matched groups")
    center = sum(gains, Fraction()) / len(gains)
    residuals = [gain - center for gain in gains]
    # Student intervals are translation and scale equivariant. Compute the
    # radius on bounded residuals so a large common gain cannot hide spread.
    scale = max(map(abs, residuals)) or Fraction(1)
    fit = paired_effect([float(x / scale) for x in residuals], alpha=alpha, comparisons=comparisons)
    radius = (_units(fit.upper) - _units(fit.lower)) * scale / 2
    effect = dict(
        method=fit.method,
        n=fit.n,
        alpha=fit.alpha,
        wins=sum(x > 0 for x in gains),
        ties=gains.count(Fraction()),
        losses=sum(x < 0 for x in gains),
        deltas=[_reported(x) for x in gains],
    )
    ratios = {}
    for key, value in (("mean", center), ("lower", center - radius), ("upper", center + radius)):
        effect[key] = displayed = _reported(value)
        if _units(displayed) != value:
            ratios[key] = [value.numerator, value.denominator]
    if ratios:
        effect["ratios"] = ratios
    return effect


def _names(names: str | Sequence[str]) -> tuple[str, ...]:
    keys = (names,) if isinstance(names, str) else tuple(names)
    if any(not isinstance(k, str) or not re.fullmatch(_NAME, k) for k in keys):
        raise ValueError("invalid metric name")
    return keys


@dataclass(frozen=True)
class Objective:
    """Maximize the primary metric subject to protected criteria.

    Directions are in priority order, maximize then minimize. By default no
    secondary objective may regress. Hard constraints apply to every case.
    """

    maximize: str | Sequence[str] = ()
    minimize: str | Sequence[str] = ()
    constraints: Sequence[str] = ()
    minimum_effect: float = 1e-9
    description: str = ""
    priorities: Sequence[str] = ()
    alpha: float = 0.05

    def __post_init__(self) -> None:
        inc, dec = _names(self.maximize), _names(self.minimize)
        if not inc + dec or len(set(inc + dec)) != len(inc + dec):
            raise ValueError("specify distinct optimization metrics")
        priorities = _names(self.priorities) or inc + dec
        if sorted(priorities) != sorted(inc + dec):
            raise ValueError("priorities must order all objectives exactly once")
        if _number(self.minimum_effect) <= 0 or not 0 < _number(self.alpha) < 1:
            raise ValueError("positive minimum effect and alpha between zero and one required")
        if not isinstance(self.description, str):
            raise TypeError("objective description must be text")
        object.__setattr__(self, "maximize", inc)
        object.__setattr__(self, "minimize", dec)
        object.__setattr__(self, "priorities", priorities)
        object.__setattr__(self, "constraints", tuple(self.constraints))
        for _, _, limit in self.rules:
            _number(limit)

    @property
    def rules(self) -> tuple[tuple[str, str, float], ...]:
        result = []
        for text in self.constraints:
            match = _RULE.fullmatch(text.strip())
            if not match:
                raise ValueError("expected a metric, comparison and numeric threshold")
            result.append((match[1], match[2], _threshold(match[3])))
        return tuple(result)

    def direction(self, key: str) -> int:
        return 1 if key in self.maximize else -1

    @property
    def root(self) -> str:
        return digest(asdict(self))

    @classmethod
    def interpret(cls, goal: str | Objective) -> Objective:
        """Unstructured goals require the host to supply a scalar utility."""
        if isinstance(goal, cls):
            return goal
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("specify an objective")
        match = re.fullmatch(
            rf"(maximize|minimize|increase|reduce|decrease)\s+({_NAME})", goal.strip(), re.I
        )
        if match and match[1].lower() in ("minimize", "reduce", "decrease"):
            return cls(minimize=match[2], description=goal)
        return cls(maximize=match[2] if match else "utility", description=goal)

    def measure(self, result: Any) -> FrozenMap:
        if not isinstance(result, Mapping):
            result = {self.priorities[0]: result}
        fields = set(self.priorities) | {name for name, _, _ in self.rules}
        if not fields <= result.keys():
            raise ValueError(f"missing objective measurements {sorted(fields - result.keys())}")
        return FrozenMap({key: _number(result[key]) for key in fields})

    def violations(self, row: Mapping[str, float]) -> tuple[str, ...]:
        return tuple(
            name for name, op, limit in self.rules if not _OP[op](_units(row[name]), _units(limit))
        )

    def _rank(
        self,
        rows: Sequence[FrozenMap],
        groups: Sequence[str],
    ) -> tuple[Fraction, ...]:
        """Give each independent group one vote, retaining every individual hard veto."""
        if not rows or (groups and len(groups) != len(rows)):
            raise ValueError("incomplete development cohort")
        sizes = Counter(groups)
        n = len(sizes) or len(rows)
        values = tuple(
            self.direction(name)
            * sum(
                (
                    _units(row[name]) / (sizes[groups[i]] if groups else 1)
                    for i, row in enumerate(rows)
                ),
                Fraction(),
            )
            / n
            for name in self.priorities
        )
        if not self.constraints:
            return values
        return (-Fraction(sum(len(self.violations(row)) for row in rows)), *values)

    def scores(self, rows: Sequence[FrozenMap]) -> tuple[float, ...]:
        scores = tuple(_score(rows, k) * self.direction(k) for k in self.priorities)
        if not self.constraints:
            return scores
        # A feasible alternative dominates every infeasible one in selection.
        return (-float(sum(len(self.violations(row)) for row in rows)), *scores)

    def _request_mix(
        self,
        baseline: Sequence[FrozenMap],
        candidate: Sequence[FrozenMap],
        frequencies: Sequence[int],
        *,
        development: bool = False,
    ) -> dict[str, Any]:
        """An observed per-request veto, with no additional independent observations."""
        counts = _frequencies(frequencies, len(candidate))
        if len(baseline) != len(candidate) or not counts:
            raise ValueError("incomplete matched cohort")
        total = sum(counts)
        metrics = {}
        accepted = True
        for i, name in enumerate(self.priorities):
            old = new = Fraction()
            for a, b, n in zip(baseline, candidate, counts, strict=True):
                old += n * _units(a[name])
                new += n * _units(b[name])
            gain = self.direction(name) * (new - old) / total
            threshold = self.minimum_effect if not development and not i else 0
            passed = gain >= _units(threshold)
            accepted &= passed
            metrics[name] = dict(
                baseline=_reported(old / total),
                candidate=_reported(new / total),
                mean=_reported(gain),
                ratio=[gain.numerator, gain.denominator],
                threshold=threshold,
                accepted=passed,
            )
        return dict(requests=total, distinct=len(counts), metrics=metrics, accepted=accepted)

    def compare(
        self,
        baseline: Sequence[FrozenMap],
        candidate: Sequence[FrozenMap],
        *,
        comparisons: int = 1,
        groups: Sequence[str] = (),
        frequencies: Sequence[int] | None = None,
    ) -> dict[str, Any]:
        """Measure matched differences. Collapse correlated cases before inference."""
        if len(baseline) != len(candidate) or (groups and len(groups) != len(candidate)):
            raise ValueError("incomplete matched cohort")
        violated = sorted({name for row in candidate for name in self.violations(row)})
        accepted = not violated
        by_group: dict[str, list[int]] = {}
        for j in range(len(candidate)):
            by_group.setdefault(groups[j] if groups else str(j), []).append(j)
        metrics = {}
        for i, name in enumerate(self.priorities):
            direction = self.direction(name)
            deltas = []
            before = after = Fraction()
            for indices in by_group.values():
                old = new = Fraction()
                for j in indices:
                    old += _units(baseline[j][name])
                    new += _units(candidate[j][name])
                before += old / len(indices)
                after += new / len(indices)
                deltas.append(direction * (new - old) / len(indices))
            effect = _paired(
                deltas, alpha=self.alpha, comparisons=comparisons * len(self.priorities)
            )
            threshold = self.minimum_effect if i == 0 else 0
            accepted &= _bound(effect, "lower") >= _units(threshold)
            metrics[name] = {
                **effect,
                "baseline": _reported(before / len(deltas)),
                "candidate": _reported(after / len(deltas)),
                "threshold": threshold,
            }
        report: dict[str, Any] = {"accepted": accepted, "violations": violated, "metrics": metrics}
        if frequencies is not None:
            mix = self._request_mix(baseline, candidate, frequencies)
            report["request_mix"] = mix
            report["accepted"] = accepted and mix["accepted"]
        return report
