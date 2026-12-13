"""Proposal-only ports. Optimizers receive development observations exclusively."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from numbers import Real as Number
from typing import TYPE_CHECKING, Any, Protocol

from ..identity import FrozenMap, digest, thaw
from .space import Dimension, Space

if TYPE_CHECKING:
    from ..resources import Ledger


def scores(values: Sequence[float]) -> tuple[float, ...]:
    items = tuple(values)
    if not items or any(
        isinstance(x, bool) or not isinstance(x, Number) or not math.isfinite(x) for x in items
    ):
        raise ValueError("development scores must be nonempty finite numeric vectors")
    return tuple(map(float, items))


@dataclass(frozen=True)
class Proposal:
    """Host permission is required for introducing previously absent dimensions."""

    config: Mapping[str, Any]
    dimensions: Mapping[str, Dimension] = field(default_factory=dict)
    provenance: Mapping[str, Any] = field(default_factory=FrozenMap)


@dataclass(frozen=True)
class Trial:
    config: FrozenMap
    scores: tuple[float, ...]
    strategy: str
    seed: int
    reward: float
    forecast: FrozenMap
    dimensions: FrozenMap = field(default_factory=FrozenMap)
    provenance: FrozenMap = field(default_factory=FrozenMap)

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": thaw(self.config),
            "scores": list(self.scores),
            "strategy": self.strategy,
            "seed": self.seed,
            "reward": self.reward,
            "forecast": thaw(self.forecast),
            "dimensions": thaw(self.dimensions),
            "provenance": thaw(self.provenance),
        }


def pareto(trials: Sequence[Trial]) -> tuple[Trial, ...]:
    """Preserve equal-score alternatives. All components are already maximized."""

    def dominates(left: Trial, right: Trial) -> bool:
        return left.scores != right.scores and all(
            a >= b for a, b in zip(left.scores, right.scores, strict=True)
        )

    if len({len(t.scores) for t in trials}) > 1:
        raise ValueError("Pareto ranking requires equal score dimensions")
    front: list[Trial] = []
    for trial in trials:
        if not any(dominates(previous, trial) for previous in front):
            front = [previous for previous in front if not dominates(trial, previous)]
            front.append(trial)
    return tuple(front)


@dataclass(frozen=True)
class SearchContext:
    space: Space
    trials: tuple[Trial, ...]
    seed: int
    ledger: Ledger
    remaining: int
    excluded: tuple[FrozenMap, ...] = ()
    attempt: int = 0

    @property
    def best(self) -> Trial | None:
        return max(self.trials, key=lambda t: t.scores, default=None)

    @property
    def seen(self) -> tuple[FrozenMap, ...]:
        return self.excluded + tuple(t.config for t in self.trials)


class Strategy(Protocol):
    """Reconstruct search state from trials, private seed and pending exclusions."""

    def propose(self, context: SearchContext) -> Mapping[str, Any] | Proposal | None:
        """Abstain using None. A proposal never accepts itself."""
        ...


@dataclass(frozen=True, init=False)
class SearchResult:
    trials: tuple[Trial, ...]
    _selector: FrozenMap
    stop_reason: str
    space: Space

    def __init__(
        self, trials: tuple[Trial, ...], selector: Mapping[str, Any], stop_reason: str, space: Space
    ):
        object.__setattr__(self, "trials", tuple(trials))
        object.__setattr__(self, "_selector", FrozenMap(selector))
        object.__setattr__(self, "stop_reason", stop_reason)
        object.__setattr__(self, "space", space)

    @property
    def selector(self) -> dict[str, Any]:
        """A portable working copy. Mutating the copy cannot rewrite the trial history."""
        return self._selector.to_dict()

    @property
    def front(self) -> tuple[Trial, ...]:
        return pareto(self.trials)

    @property
    def best(self) -> Trial | None:
        """A lexicographic convenience projection. The full tradeoff is in front."""
        return max(self.trials, key=lambda trial: trial.scores, default=None)

    @property
    def strategies(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(t.strategy for t in self.trials))

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "trials": [trial.to_dict() for trial in self.trials],
            "selector": self.selector,
            "stop_reason": self.stop_reason,
            "space": self.space.to_dict(),
        }
