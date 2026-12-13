"""Evidence-based proposals for the native adaptive search selector.

Only measured development trajectories enter this memory. Proposals and their
historical forecasts need independent prospective evaluation before adoption.
"""

from __future__ import annotations

import json
import math
import os
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, variance
from tempfile import NamedTemporaryFile
from typing import Self

from ._strategy_evidence import (
    Data,
    Observation,
    TaskContext,
    check_stage,
    checked_selector,
    envelope,
    finite,
    name,
    observe,
    unpack,
)
from .identity import FrozenMap, canonical_json, digest
from .recursion import SelectorProblem
from .search import Trial
from .search.portfolio import Portfolio

__all__ = ["TaskContext", "StrategyMemory", "SelectorRevision"]


@dataclass(frozen=True, slots=True)
class SelectorRevision:
    """An immutable proposal. Utility forecasts refer to one future task."""

    context: TaskContext
    native_family: str
    initial: FrozenMap
    selector: FrozenMap
    training_ids: tuple[str, ...]
    expected_gain: float
    variance: float
    sample_count: int
    success_probability: float
    evidence: FrozenMap

    def __post_init__(self) -> None:
        if self.native_family != "":
            name(self.native_family)
        for key in ("selector", "initial"):
            object.__setattr__(self, key, checked_selector(getattr(self, key)))
        object.__setattr__(self, "training_ids", tuple(name(key) for key in self.training_ids))
        object.__setattr__(self, "evidence", FrozenMap(self.evidence))
        if (
            not isinstance(self.context, TaskContext)
            or len(set(self.training_ids)) != len(self.training_ids)
            or not self.training_ids
            or set(self.context.ids).intersection(self.training_ids)
            or type(self.sample_count) is not int
            or not 0 <= self.sample_count <= len(self.training_ids)
            or finite(self.variance) < 0
            or not 0 <= finite(self.success_probability) <= 1
        ):
            raise ValueError("invalid selector revision support or context")
        finite(self.expected_gain)

    @property
    def initial_root(self) -> str:
        return digest(self.initial)

    def compatible(
        self,
        problem: SelectorProblem,
        *,
        family: str = "general",
        version: str = "1",
        features: Data | None = None,
    ) -> bool:
        context = TaskContext.from_problem(
            problem, family=family, version=version, features=features
        )
        return self.context.relatedness(context) > 0 and set(context.ids).isdisjoint(
            self.training_ids
        )

    def to_dict(self) -> dict:
        return envelope(
            "selector-revision",
            dict(
                context=self.context.to_dict(),
                native_family=self.native_family,
                initial=self.initial,
                selector=self.selector,
                training_ids=self.training_ids,
                expected_gain=self.expected_gain,
                variance=self.variance,
                sample_count=self.sample_count,
                success_probability=self.success_probability,
                evidence=self.evidence,
            ),
        )

    @property
    def root(self) -> str:
        return self.to_dict()["root"]

    @classmethod
    def from_dict(cls, data: Data) -> Self:
        row = unpack(data, "selector-revision")
        row["context"] = TaskContext.from_dict(row["context"])
        revision = cls(**row)
        if revision.root != data["root"]:
            raise ValueError("inconsistent selector revision")
        return revision


def _forecast(
    rows: Sequence[Observation], method: str, incumbent: str
) -> tuple[float, float, int, float]:
    """Estimate task utility contrast, counting an independent task at most once.

    Compare equal numbers of attempts within a mixed run. For single-method
    searches compare complete invoices within a common predeclared trial cap.
    Combine unpaired samples by their means and sum of variances, without
    constructing arbitrary, outcome-dependent pairings.
    """
    if incumbent == method:
        return 0.0, 0.0, 0, 0.5
    paired = []
    groups: dict[int, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    for row in rows:
        gains: dict[str, list[float]] = defaultdict(list)
        for item in row.samples:
            gains[item["strategy"]].append(item["gain"])
        if method in gains and incumbent in gains:
            n = min(len(gains[method]), len(gains[incumbent]))
            paired.append(max(gains[method][:n]) - max(gains[incumbent][:n]))
        elif len(gains) == 1 and (method in gains or incumbent in gains):
            key = next(iter(gains))
            utility = max(gains[key]) - row.context.cost_weight * row.cost
            groups[row.context.trials][int(key == incumbent)].append(finite(utility))
    stats = []
    if paired:
        stats.append(
            (
                len(paired),
                fmean(paired),
                variance(paired) if len(paired) > 1 else 0.0,
                float(sum(x > 0 for x in paired)),
            )
        )
    for candidate, control in groups.values():
        count = min(len(candidate), len(control))
        if not count:
            continue
        spread = sum(variance(x) for x in (candidate, control) if len(x) > 1)
        control.sort()
        wins = sum(bisect_left(control, x) for x in candidate) / (len(candidate) * len(control))
        stats.append((count, fmean(candidate) - fmean(control), spread, count * wins))
    total = sum(n for n, _, _, _ in stats)
    mean = math.fsum(n * m for n, m, _, _ in stats) / (total or 1)
    spread = math.fsum((n - 1) * v + n * (m - mean) ** 2 for n, m, v, _ in stats) / max(
        1, total - 1
    )
    probability = (1 + math.fsum(w for _, _, _, w in stats)) / (total + 2)
    return mean, spread, total, probability


def _bounded(values: list[float]) -> list[float]:
    """Summarize all tasks without letting an arbitrary naming order erase failures."""
    n = len(values)
    if n <= 128:
        return values
    ordered = sorted(values)
    return [fmean(ordered[(i * n) // 128 : ((i + 1) * n) // 128]) for i in range(128)]


def _history(
    rows: Sequence[Observation], context: TaskContext, eligible: set[str]
) -> tuple[dict, dict]:
    """One bounded reward per method and task, with zeros for unsuccessful attempts."""
    history: dict[str, list[float]] = defaultdict(list)
    programs = {}
    for row in rows:
        values: dict[str, list[float]] = defaultdict(list)
        for item in row.samples:
            key = item["strategy"]
            if key in eligible or key in row.programs:
                values[key].append(item["reward"])
        discount = context.relatedness(row.context) * len(row.samples) / row.cost
        for key, samples in values.items():
            history[key].append(fmean(samples) * discount)
            if key in row.programs and any(samples):
                programs[key] = row.programs[key]
    # At most one proved hybrid enters a native portfolio's search menu.
    # Bound retained definitions as well as the priors themselves.
    useful = sorted(programs, key=lambda k: (-sum(history[k]) / (1 + len(history[k])), k))[:16]
    return (
        {k: _bounded(v) for k, v in history.items() if k in eligible or k in useful},
        {k: programs[k] for k in useful},
    )


class StrategyMemory:
    """An append-only set of completed development tasks, keyed by versioned identity."""

    def __init__(self) -> None:
        self._rows: dict[str, Observation] = {}
        self._fingerprints: set[str] = set()
        self._ids: set[str] = set()

    def __len__(self) -> int:
        return len(self._rows)

    @property
    def total_cost(self) -> float:
        return math.fsum(row.cost for row in self._rows.values())

    def _add(self, row: Observation) -> None:
        key = row.context.task_id
        if key in self._rows:
            if row.to_dict()["root"] != self._rows[key].to_dict()["root"]:
                raise ValueError("conflicting development history for the same task")
            return
        if not self._ids.isdisjoint(row.ids) or row.fingerprint in self._fingerprints:
            raise ValueError("duplicate or overlapping development evidence")
        self._rows[key] = row
        self._fingerprints.add(row.fingerprint)
        self._ids.update(row.ids)

    def observe(
        self,
        problem: SelectorProblem,
        trials: Sequence[Trial | Data],
        *,
        selector: Data | None = None,
        family: str = "general",
        version: str = "1",
        features: Data | None = None,
        cost: float | None = None,
        failed: bool = False,
        stage: str = "development",
        failed_strategy: str | None = None,
        evidence_ids: Sequence[str] = (),
        native_family: str = "",
    ) -> FrozenMap:
        """Learn from a task once. Cost counts all evaluations, including failed work."""
        check_stage({"stage": stage})
        context = TaskContext.from_problem(
            problem, family=family, version=version, features=features
        )
        row = observe(
            problem,
            context,
            trials,
            selector=selector,
            cost=cost,
            failed=failed,
            failed_strategy=failed_strategy,
            evidence_ids=evidence_ids,
            native_family=native_family,
        )
        self._add(row)
        return FrozenMap(row.to_dict())

    def propose(
        self,
        problem: SelectorProblem,
        *,
        initial: Data | None = None,
        family: str = "general",
        version: str = "1",
        features: Data | None = None,
        limit: int = 3,
        exclude: Sequence[str] = (),
        native_family: str = "",
    ) -> tuple[SelectorRevision, ...]:
        """Freeze transferable strategies without invoking the target evaluator."""
        if type(limit) is not int or limit < 0 or isinstance(exclude, str | bytes):
            raise ValueError("supply a nonnegative proposal limit and excluded task ids")
        target = TaskContext.from_problem(
            problem, family=family, version=version, features=features
        )
        blocked = set(target.ids).union(name(x) for x in exclude)
        rows = sorted(
            (
                r
                for r in self._rows.values()
                if blocked.isdisjoint(r.ids) and target.relatedness(r.context) > 0
            ),
            key=lambda r: (target.relatedness(r.context), r.context.task_id),
        )
        if len(rows) < 2 or not limit:
            return ()
        base = checked_selector(initial)
        incumbent = Portfolio(problem.space, "adaptive", {}, base, native_family)
        history, programs = _history(rows, target, set(incumbent.names))
        gains = {k: math.fsum(v) / (1 + len(v)) for k, v in history.items()}
        if not gains or max(gains.values()) <= 0:
            return ()
        control = incumbent.ranking([], problem.seed, [])[0][0]
        ids = tuple(sorted(key for row in rows for key in row.ids))
        attempts = sum(max(1, len(row.samples)) for row in rows)
        stalls = attempts - sum(item["reward"] > 0 for row in rows for item in row.samples)
        failed = sum(row.failed for row in rows)
        reliability = (len(rows) - failed) / (len(rows) + 1)
        lead = max(gains, key=lambda k: (gains[k], k))
        confidence = reliability * len(history[lead]) / (len(history[lead]) + 1)
        wins = [i + 1 for row in rows for i, item in enumerate(row.samples) if item["reward"] > 0]
        evidence = FrozenMap(
            dict(
                root=digest([r.to_dict()["root"] for r in rows]),
                tasks=len(rows),
                failed=failed,
                cost=math.fsum(row.cost for row in rows),
                attempts=attempts,
                non_improvements=stalls,
                incumbent=control,
                method_scores=gains,
            )
        )
        revisions: list[SelectorRevision] = []
        for share in (1.0, 0.5, 0.0):
            config = base.to_dict()
            config["history"][incumbent.context] = history
            config["programs"].update(programs)
            config["transfer"] = min(1.0, 0.5 + confidence * (0.5 + share))
            config["exploration"] = base["exploration"] * (1 - share * math.sqrt(confidence))
            config["patience"] = min(32, max(2, math.ceil(fmean(wins) + share * problem.trials)))
            config["diversity"] = min(1.0, stalls / attempts * (1 - share * confidence))
            candidate = Portfolio(problem.space, "adaptive", {}, config, native_family)
            method = candidate.ranking([], problem.seed, [])[0][0]
            mean, spread, support, p = _forecast(rows, method, control)
            revision = SelectorRevision(
                target,
                native_family,
                base,
                FrozenMap(config),
                ids,
                mean,
                spread,
                support,
                p,
                FrozenMap({**evidence, "method": method}),
            )
            if revision.selector != base and revision.selector not in [
                r.selector for r in revisions
            ]:
                revisions.append(revision)
            if len(revisions) >= limit:
                break
        return tuple(revisions)

    def to_dict(self) -> dict:
        return envelope(
            "strategy-memory",
            {"observations": [self._rows[key].to_dict() for key in sorted(self._rows)]},
        )

    @property
    def root(self) -> str:
        return self.to_dict()["root"]

    @classmethod
    def from_dict(cls, data: Data) -> Self:
        memory = cls()
        for item in unpack(data, "strategy-memory")["observations"]:
            memory._add(Observation.from_dict(item))
        if memory.root != data["root"]:
            raise ValueError("inconsistent strategy memory")
        return memory

    def save(self, path: str | Path) -> None:
        """Atomically replace a portable, content-checked snapshot."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=target.parent, delete_on_close=False
        ) as f:
            f.write(canonical_json(self.to_dict()))
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(f.name, target)
        if os.name == "posix":
            directory = os.open(target.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)

    @classmethod
    def load(cls, path: str | Path) -> Self:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
