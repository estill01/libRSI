"""Research episode storage and independent qualification of proposed policy changes."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from ..identity import canonical_json
from ._journal import Data, Row
from ._policy import Episode, Feature, Recommendation, ResearchPolicy
from ._research_control import Governance, ResearchTask
from .lineage import research_key, research_marks
from .records import number

if TYPE_CHECKING:
    from collections.abc import Mapping

    from ..sessions.inputs import Cohort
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
        root = self._record(episode, catalog=catalog, dependencies=dependencies)
        if root is None:
            raise ValueError("protected problem overlaps development")
        return root

    def _record(
        self,
        episode: Episode,
        *,
        catalog: Catalog | None,
        dependencies: Mapping[str, str] | None,
        cohort: Cohort | None = None,
        legacy: Episode | None = None,
    ) -> str | None:
        """Withhold overlapping evidence without blocking an already paid session."""
        if not isinstance(episode, Episode):
            raise TypeError("expected a development episode")
        if catalog is not None and catalog.profile != self.profile:
            raise PermissionError("foreign discovery profile")
        original = legacy or episode
        if cohort is not None:
            marks = research_marks(cohort)
            episode = replace(episode, lineage=tuple(marks.union(episode.lineage)))
        keys = {research_key(k) for k in episode.evidence_ids}
        if catalog is not None and (self.path is None or self.path != catalog.path):
            # Independently bound stores can have their own protected panels.
            with catalog._db() as db:
                if not catalog._claimed(db).isdisjoint(keys):
                    return None
        with self._db(write=True) as db:
            if not self._claimed(db).isdisjoint(keys):
                return None
            try:
                self._append(db, "development", episode.key, episode.to_dict())
            except ValueError:
                # A crash between the former writer's append and the session
                # checkpoint may retry a row that only identified its cohort.
                # Keep its original identity and attach the missing marks to
                # future exclusion checks. All other conflicts still fail.
                previous = self._rows(db, "development").get(episode.key)
                if cohort is None or canonical_json(previous) != canonical_json(original.to_dict()):
                    raise
                self._append(db, "development_lineage", episode.key, {"ids": sorted(marks)})
                episode = original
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
