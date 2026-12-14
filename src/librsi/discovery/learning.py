"""Research episode storage and independent qualification of proposed policy changes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._journal import Data, Row
from ._policy import Episode, Feature, Recommendation, ResearchPolicy
from ._research_control import Governance, ResearchTask
from .records import number

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .knowledge import Catalog

__all__ = [
    "Episode",
    "Feature",
    "Recommendation",
    "ResearchMemory",
    "ResearchPolicy",
    "ResearchTask",
    "comparison_metrics",
]


class ResearchMemory(Governance):
    """Keep learning examples separate from private assessment and approval events."""

    def episodes(self) -> tuple[Episode, ...]:
        with self._db() as db:
            return tuple(Episode(**row) for row in self._rows(db, "development").values())

    def record(
        self,
        episode: Episode,
        *,
        catalog: Catalog | None = None,
        dependencies: Mapping[str, str] | None = None,
    ) -> str:
        if not isinstance(episode, Episode):
            raise TypeError("expected a development episode")
        if catalog is not None and catalog.profile != self.profile:
            raise PermissionError("foreign discovery profile")
        with self._db(write=True) as db:
            if not episode.evidence_ids.isdisjoint(self._claimed(db)):
                raise ValueError("protected problem overlaps development")
            self._append(db, "development", episode.key, episode.to_dict())
        if catalog is not None:
            catalog.observe(episode, dependencies=dependencies or {})
        return episode.root


def comparison_metrics(
    report: Data, *, target: float, reuse: tuple[str, ...] = ("reuse", "transfer")
) -> Row:
    """Summarize direct matched comparisons without imputing a missing outcome.

    A missed opportunity and a wasted comparison are relative to measured
    controls only. The best unobserved method remains unknown.
    """
    number(target)
    arms = set(report["choices"][0])
    metrics: Row = {}
    for arm in sorted(arms):
        cost = 0.0
        hits = misses = censored = reused = 0
        gap = wasted = 0.0
        for choices, scores, quotes in zip(
            report["choices"], report["scores"], report["quotes"], strict=True
        ):
            paid = quotes[arm]
            cost += paid
            reused += int(choices[arm] in reuse)
            score = scores[arm]
            if score is None:
                censored += 1
                continue
            hits += int(score >= target)
            best = max(v for v in scores.values() if v is not None)
            gap += best - score
            misses += int(score < target <= best)
            if score < best:
                wasted += paid
        metrics[arm] = dict(
            trials=len(report["choices"]),
            censored=censored,
            hits=hits,
            missed=misses,
            reuse=reused,
            cost=cost,
            wasted=wasted,
            gap=gap,
            trials_per_hit=len(report["choices"]) / hits if hits else None,
            cost_per_hit=cost / hits if hits else None,
        )
    return metrics
