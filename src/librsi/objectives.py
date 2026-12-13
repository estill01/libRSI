"""Protected optimization objectives, independent of any search algorithm."""

from __future__ import annotations

import math
import operator
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from statistics import fmean
from typing import Any

from .experimental import paired_effect
from .identity import FrozenMap, digest

_NAME = r"[A-Za-z_][A-Za-z0-9_.-]*"
_RULE = re.compile(rf"({_NAME})\s*(>=|<=|==|<|>)\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?)")
_OP = {">=": operator.ge, "<=": operator.le, "==": operator.eq, "<": operator.lt, ">": operator.gt}


def _number(x: Any) -> float:
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError("metrics must be finite numbers")
    return float(x)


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
            result.append((match[1], match[2], float(match[3])))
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
        return tuple(name for name, op, limit in self.rules if not _OP[op](row[name], limit))

    def scores(self, rows: Sequence[FrozenMap]) -> tuple[float, ...]:
        scores = tuple(fmean(r[k] for r in rows) * self.direction(k) for k in self.priorities)
        if not self.constraints:
            return scores
        # A feasible alternative dominates every infeasible one in selection.
        return (-float(sum(len(self.violations(row)) for row in rows)), *scores)

    def compare(
        self,
        baseline: Sequence[FrozenMap],
        candidate: Sequence[FrozenMap],
        *,
        comparisons: int = 1,
        groups: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Measure matched differences. Collapse correlated cases before inference."""
        if len(baseline) != len(candidate) or (groups and len(groups) != len(candidate)):
            raise ValueError("incomplete matched cohort")
        violated = sorted({name for row in candidate for name in self.violations(row)})
        accepted = not violated
        metrics = {}
        for i, name in enumerate(self.priorities):
            by_group: dict[str, list[int]] = {}
            for j in range(len(candidate)):
                by_group.setdefault(groups[j] if groups else str(j), []).append(j)
            before = [fmean(baseline[j][name] for j in indices) for indices in by_group.values()]
            after = [fmean(candidate[j][name] for j in indices) for indices in by_group.values()]
            deltas = [self.direction(name) * (y - x) for x, y in zip(before, after, strict=True)]
            effect = paired_effect(
                deltas, alpha=self.alpha, comparisons=comparisons * len(self.priorities)
            )
            threshold = self.minimum_effect if i == 0 else 0
            accepted &= effect.lower >= threshold
            metrics[name] = {
                **effect.to_dict(),
                "baseline": fmean(before),
                "candidate": fmean(after),
                "deltas": deltas,
                "threshold": threshold,
            }
        return {"accepted": accepted, "violations": violated, "metrics": metrics}
