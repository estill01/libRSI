"""A single group definition for development, frozen finalists and the frontier."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Any

from ..errors import MeasurementStorageError
from ..identity import FrozenMap, digest
from ..objectives import _units
from ..search import Trial
from .contracts import Config
from .qualification import Survey


@dataclass
class Development:
    """Keep search feedback numeric and seal precise order before exposing fresh data."""

    survey: Survey
    initial: Sequence[FrozenMap]
    mix: dict[str, dict[str, Any]] = field(default_factory=dict, init=False)
    groups: tuple[str, ...] = field(init=False)
    exact: dict[str, tuple[Fraction, ...]] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        request = self.survey.request
        self.groups = request.groups(request.development)

    def score(self, config: Config, rows: Sequence[FrozenMap]) -> tuple[float, ...]:
        goal = self.survey.request.objective
        if "development_v2" not in self.survey.journal.state:
            return goal.scores(rows)
        rank = goal._rank(rows, self.groups)
        key = digest(config)
        self.exact[key] = rank
        counts = self.survey.request.frequencies
        if counts and key != digest(self.survey.journal.baseline):
            self.mix[key] = goal._request_mix(
                self.initial, rows, counts["development"], development=True
            )
        return tuple(map(float, rank))

    def regresses(
        self, config: Config, baseline: Sequence[FrozenMap], candidate: Sequence[FrozenMap]
    ) -> bool:
        if not self.exact:
            return self.survey.secondary_regresses(baseline, candidate)
        if (mix := self.mix.get(digest(config))) and not mix["accepted"]:
            return True
        goal = self.survey.request.objective
        first = 1 + int(bool(goal.constraints))
        old = self.exact[digest(self.survey.journal.baseline)]
        new = self.exact[digest(config)]
        return any(b > c for b, c in zip(old[first:], new[first:], strict=True))

    def record(self, trial: Trial) -> dict[str, Any]:
        report = trial.to_dict()
        journal = self.survey.journal
        if "development_v2" not in journal.state:
            return report
        identity = digest(trial.config)
        if identity not in self.exact:
            # The optimizer may have checkpointed a trial before process exit.
            # Reconstruct only from the matching paid samples, never by dispatch.
            rows = []
            for case in self.survey.request.development:
                row = journal.measurement(digest(["development", trial.config, case]))
                if row is None:
                    raise MeasurementStorageError("missing development score observation")
                rows.append(row)
            self.score(trial.config, rows)
        if identity in self.mix:
            report["request_mix"] = self.mix[identity]
        rank = self.exact[identity]
        if tuple(map(float, rank)) != trial.scores:
            raise MeasurementStorageError("search scores differ from paid development measurements")
        if any(_units(x) != r for x, r in zip(trial.scores, rank, strict=True)):
            report["score_ratios"] = [[v.numerator, v.denominator] for v in rank]
        return report


def ordinal(
    trials: Sequence[Trial], reports: Sequence[dict[str, Any]], *, constrained: bool
) -> Sequence[Trial]:
    """Preserve every comparison and tie in exact order, including Pareto dominance.

    These temporary ordinals are for finalist selection only. The search history
    and the public experiments retain the metric scores in their original units.
    """
    if not any("score_ratios" in report for report in reports):
        return trials
    ranks = [
        tuple(Fraction(*pair) for pair in r["score_ratios"])
        if "score_ratios" in r
        else tuple(map(_units, t.scores))
        for t, r in zip(trials, reports, strict=True)
    ]
    orders = [
        {v: float(i) for i, v in enumerate(sorted(set(column)))}
        for column in zip(*ranks, strict=True)
    ]
    return [
        replace(
            t,
            scores=tuple(
                # The first coordinate counts hard violations. Its literal zero
                # is the eligibility gate even if every trial failed a condition.
                t.scores[0] if constrained and i == 0 else table[v]
                for i, (table, v) in enumerate(zip(orders, rank, strict=True))
            ),
        )
        for t, rank in zip(trials, ranks, strict=True)
    ]
