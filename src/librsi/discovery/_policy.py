"""A fixed, auditable estimator over observed development decisions."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field, fields
from functools import cached_property
from random import Random
from statistics import fmean, stdev
from typing import Any, Self

from ..identity import FrozenMap, digest, thaw
from ..resources import BudgetExceeded, Ledger
from ._journal import Data, Row, context, pins
from .lineage import research_key
from .records import label, labels, number

_STAGES = ("diagnosis", "experiment", "generation", "persistence")
_STATUS = ("observed", "failed", "invalid", "censored", "rejected", "stopped")


def _options(alternatives: Mapping[str, float]) -> FrozenMap:
    if not alternatives:
        raise ValueError("record all available alternatives")
    return FrozenMap({label(k): number(v, positive=True) for k, v in alternatives.items()})


def _count(value: int, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("invalid observation count or horizon")
    return value


@dataclass(frozen=True)
class Feature:
    """A feature with a host-attested information boundary."""

    value: str | float | bool
    available_at: int
    source: str = "development"

    def __post_init__(self) -> None:
        _count(self.available_at)
        label(self.source)


@dataclass(frozen=True)
class Episode:
    """One choice and its actual development outcome in a declared common unit.

    Alternatives contain ex ante quotes. A rejected action has no outcome.
    The reward is a signed benefit before the declared research expenses.
    """

    run_id: str
    step: int
    family: str
    stage: str
    features: Data
    alternatives: Mapping[str, float]
    choice: str
    reward: float | None
    cost: float
    _: KW_ONLY
    status: str = "observed"
    probability: float | None = None
    delay: int = 0
    failure: str | None = None
    lineage: tuple[str, ...] = ()
    source: str = "development"
    uncertainty: float | None = None
    observation: Data = field(default_factory=FrozenMap)
    usage: Mapping[str, float] = field(default_factory=FrozenMap)
    reason: str = "registered"
    components: tuple[str, ...] = ()
    proxy: float | None = None
    direct: float | None = None

    def __post_init__(self) -> None:
        for k in (self.run_id, self.family, self.choice, self.reason):
            label(k)
        if self.source != "development" or self.stage not in _STAGES:
            raise ValueError(
                "only development decisions from registered research stages are eligible"
            )
        _count(self.step)
        _count(self.delay)
        object.__setattr__(self, "features", context(self.features))
        object.__setattr__(self, "observation", context(self.observation))
        object.__setattr__(self, "alternatives", _options(self.alternatives))
        object.__setattr__(self, "usage", _options(self.usage) if self.usage else FrozenMap())
        object.__setattr__(self, "lineage", labels(self.lineage))
        object.__setattr__(self, "components", labels(self.components))
        if self.choice not in self.alternatives or self.status not in _STATUS:
            raise ValueError("unknown action or outcome status")
        if self.failure is not None:
            label(self.failure)
        if self.status == "observed" and self.reward is None:
            raise ValueError("an observed outcome needs a development reward")
        if self.status not in ("observed", "failed") and self.reward is not None:
            raise ValueError("unobserved or invalid actions have no reward")
        if self.status == "rejected" and self.cost:
            raise ValueError("charge incurred work to its actual decision")
        if self.status == "observed" and self.failure is not None:
            raise ValueError("mark failures separately from observed success")
        object.__setattr__(self, "cost", number(self.cost, positive=True))
        for k in ("uncertainty", "probability", "reward", "proxy", "direct"):
            v = getattr(self, k)
            if v is not None:
                object.__setattr__(self, k, number(v, positive=k in ("cost", "uncertainty")))
        if self.probability is not None and not 0 < self.probability <= 1:
            raise ValueError("choice probability must be in (0, 1]")
        if (
            self.status == "failed"
            and self.reward is not None
            and (
                self.reward > 0 or self.failure in ("timeout", "TimeoutError", "invalid_execution")
            )
        ):
            raise ValueError("a failed decision cannot earn positive credit or score a timeout")
        if (self.proxy is None) != (self.direct is None) or (
            self.proxy is not None and (self.status != "observed" or self.stage != "experiment")
        ):
            raise ValueError("a proxy check requires paired direct development observations")

    @classmethod
    def from_trace(cls, *, step: int, features: Mapping[str, Feature], **decision: Any) -> Self:
        """Project only timestamped public inputs before constructing a training example."""
        eligible = {
            k: v.value
            for k, v in features.items()
            if v.source == "development" and v.available_at <= step
        }
        return cls(step=step, features=eligible, **decision)

    @property
    def ids(self) -> frozenset[str]:
        return frozenset((self.run_id, *self.lineage))

    @property
    def evidence_ids(self) -> frozenset[str]:
        """Both content-addressed references and declared ancestry identify this source."""
        return self.ids | {self.key, self.root}

    @property
    def key(self) -> str:
        return digest([self.run_id, self.step])

    def to_dict(self) -> Row:
        return {f.name: thaw(getattr(self, f.name)) for f in fields(self)}

    @cached_property
    def root(self) -> str:
        return digest(["research.episode.v1", self.to_dict()])


@dataclass(frozen=True)
class Recommendation:
    choice: str
    reason: str
    abstained: bool
    probability: float
    estimates: FrozenMap
    policy: str

    def to_dict(self) -> Row:
        return {f.name: thaw(getattr(self, f.name)) for f in fields(self)}


def _similarity(left: Data, right: Data) -> float:
    if left.keys() != right.keys():
        return 0.0
    scores = [1.0]
    for key, x in left.items():
        y = right[key]
        if type(x) in (int, float) and type(y) in (int, float):
            scores.append(1 - abs(x - y) / max(1, abs(x), abs(y)))
        elif type(x) is not type(y) or x != y:
            return 0.0
    return min(scores)


def _clusters(rows: Sequence[Episode]) -> dict[str, str]:
    """Merge related tasks transitively, even when a bridge appears last."""
    parents: dict[str, str] = {}

    def find(k: str) -> str:
        parents.setdefault(k, k)
        while parents[k] != k:
            parents[k] = parents[parents[k]]
            k = parents[k]
        return k

    for row in rows:
        # A manually declared source and its opaque session commitment
        # represent the same support, including across different panels.
        for ancestor in row.evidence_ids:
            parents[find(research_key(ancestor))] = find(row.run_id)
    return {row.run_id: find(row.run_id) for row in rows}


def _deduplicate(rows: Sequence[Episode]) -> tuple[Episode, ...]:
    distinct: dict[str, Episode] = {}
    for row in rows:
        if not isinstance(row, Episode):
            raise TypeError("training requires development episodes")
        if distinct.setdefault(row.key, row).root != row.root:
            raise ValueError("conflicting development decisions")
    if not distinct:
        raise ValueError("empty development history")
    return tuple(distinct.values())


def _reversed_proxy(row: Episode) -> bool:
    return row.proxy is not None and row.direct is not None and (row.proxy > 0) != (row.direct > 0)


@dataclass(frozen=True)
class ResearchPolicy:
    """An immutable development-only proposal, independent of the approval machinery."""

    episodes: tuple[Episode, ...]
    scope: str
    dependencies: Mapping[str, str]
    min_support: int = 2
    price: float = 0
    setup_cost: float = 0
    similarity: float = 0.8

    def __post_init__(self) -> None:
        object.__setattr__(self, "episodes", _deduplicate(self.episodes))
        object.__setattr__(self, "dependencies", pins(self.dependencies))
        label(self.scope)
        _count(self.min_support, 2)
        for key in ("setup_cost", "price", "similarity"):
            object.__setattr__(self, key, number(getattr(self, key), positive=True))
        if not 0 < self.similarity <= 1:
            raise ValueError("invalid similarity threshold")

    @classmethod
    def fit(
        cls,
        episodes: Sequence[Episode],
        *,
        scope: str,
        dependencies: Mapping[str, str],
        min_support: int = 2,
        price: float = 0,
        setup_cost: float = 0,
        similarity: float = 0.8,
        ledger: Ledger | None = None,
    ) -> Self:
        revision = cls(
            tuple(episodes), scope, dependencies, min_support, price, setup_cost, similarity
        )
        if ledger is not None:
            ledger.charge(compute_units=revision.setup_cost)
        return revision

    @cached_property
    def training_ids(self) -> tuple[str, ...]:
        return tuple(sorted({k for row in self.episodes for k in row.ids}))

    @cached_property
    def training_cost(self) -> float:
        return math.fsum([self.setup_cost, *(r.cost for r in self.episodes)])

    @cached_property
    def _cluster(self) -> dict[str, str]:
        return _clusters(self.episodes)

    def to_dict(self) -> Row:
        return dict(
            schema="research.policy.v1",
            episodes=[r.to_dict() for r in self.episodes],
            scope=self.scope,
            dependencies=dict(self.dependencies),
            min_support=self.min_support,
            price=self.price,
            setup_cost=self.setup_cost,
            similarity=self.similarity,
        )

    @classmethod
    def from_dict(cls, body: Data) -> Self:
        row = dict(body)
        if row.pop("schema", None) != "research.policy.v1":
            raise ValueError("unknown research policy")
        row["episodes"] = tuple(Episode(**r) for r in row["episodes"])
        return cls(**row)

    @cached_property
    def root(self) -> str:
        return digest(self.to_dict())

    def _estimate(self, rows: list[Episode], quote: float, horizon: int) -> Row:
        used = [r for r in rows if r.status not in ("rejected", "stopped")]
        samples: dict[str, list[float]] = defaultdict(list)
        widths = []
        retired = False
        for row in used:
            # A spot check is a safety veto, never independent validation.
            retired |= _reversed_proxy(row)
            if row.reward is not None:
                exposure = max(horizon - row.delay, 0)
                samples[self._cluster[row.run_id]].append(row.reward * exposure)
                widths.append((row.uncertainty or 0) * exposure)
        values = [fmean(group) for group in samples.values()]
        attempts = len(used)
        observations = len(widths)
        # Account for effort spent on abandoned and invalid attempts without
        # assigning them a performance score.
        spent = math.fsum(row.cost for row in used)
        cost = max(quote, spent / max(1, observations))
        result: Row = dict(
            support=len(values),
            attempts=attempts,
            missing=attempts - observations,
            failures=sum(r.status in ("failed", "invalid") for r in used),
            estimate=fmean(values) if values else None,
            uncertainty=None,
            score=None,
            cost=cost,
            historical_cost=spent,
            novel=not used,
            families=len({r.family for r in used}),
            components=sorted({r.components for r in used if r.components}),
            retired=retired,
            sources=sorted(r.root for r in used),
        )
        if len(values) >= self.min_support and not retired:
            error = stdev(values) / math.sqrt(len(values)) + fmean(widths)
            score = fmean(values) - error - self.price * cost
            if rows[0].stage in ("diagnosis", "experiment"):
                # For information purchases use conservative decision benefit
                # per paid unit, with free probes ordered by their benefit.
                score /= cost or 1
            result.update(uncertainty=error, score=score)
        return result

    def choose(
        self,
        *,
        stage: str,
        features: Data,
        alternatives: Mapping[str, float],
        fallback: str,
        budget: float,
        horizon: int = 1,
        exploration: float = 0,
        seed: int = 0,
        final: bool = False,
    ) -> Recommendation:
        """Rank only pre-authorized methods, deferring to direct checks at every final gate."""
        if stage not in _STAGES or not 0 <= number(exploration) <= 1:
            raise ValueError("invalid research stage or exploration probability")
        _count(horizon, 1)
        allowed = _options(alternatives)
        limit = number(budget, positive=True)
        ready = {k: q for k, q in allowed.items() if q <= limit}
        if fallback not in ready:
            raise BudgetExceeded("the authorized fallback is unavailable")
        before = context(features)
        if final:
            if any(row.choice == fallback and row.proxy is not None for row in self.episodes):
                raise ValueError("a final gate requires a direct, non-proxy fallback")
            return Recommendation(fallback, "direct_gate", True, 1, FrozenMap(), self.root)
        matches = [
            row
            for row in self.episodes
            if row.stage == stage
            and row.choice in ready
            and _similarity(before, row.features) >= self.similarity
        ]
        estimates = {
            k: self._estimate([r for r in matches if r.choice == k], q, horizon)
            for k, q in ready.items()
        }
        if estimates[fallback]["retired"]:
            raise ValueError("a retired proxy cannot serve as fallback")
        scored = {k: v["score"] for k, v in estimates.items() if v["score"] is not None}
        # Explicitly offered stopping forgoes both all future benefit and all spending.
        if "stop" in ready and ready["stop"] == 0:
            scored["stop"] = 0
        candidates = [k for k in scored if k != "stop"]
        if not candidates:
            return Recommendation(
                fallback, "insufficient_overlap", True, 1, FrozenMap(estimates), self.root
            )
        best = max(scored, key=lambda k: (scored[k], k == fallback, -ready[k]))
        if scored[best] <= 0 and best != "stop" and fallback not in scored:
            return Recommendation(
                fallback, "no_positive_evidence", True, 1, FrozenMap(estimates), self.root
            )
        pool = [k for k, v in estimates.items() if k != "stop" and not v["retired"]]
        explore = exploration if pool and best != "stop" else 0
        probabilities = {
            k: (1 - explore if k == best else 0) + (explore / len(pool) if k in pool else 0)
            for k in ready
        }
        action = best
        if explore:
            action = Random(seed).choices(tuple(ready), weights=tuple(probabilities.values()), k=1)[
                0
            ]
        return Recommendation(
            action,
            "contextual" if action == best else "exploration",
            False,
            probabilities[action],
            FrozenMap(estimates),
            self.root,
        )

    def transfer(
        self,
        *,
        stage: str,
        features: Data,
        alternatives: Mapping[str, float],
        fallback: str,
        budget: float,
    ) -> Recommendation:
        """A simple retrieval comparator. Reuse the closest single positive trial."""
        if stage not in _STAGES:
            raise ValueError("invalid research stage")
        before = context(features)
        limit = number(budget, positive=True)
        ready = {k for k, q in _options(alternatives).items() if q <= limit}
        if fallback not in ready:
            raise BudgetExceeded("the authorized fallback is unavailable")
        retired = {
            row.choice
            for row in self.episodes
            if row.stage == stage
            and _reversed_proxy(row)
            and _similarity(before, row.features) >= self.similarity
        }
        if fallback in retired:
            raise ValueError("a retired proxy cannot serve as fallback")
        wins = [
            (_similarity(before, row.features), row.reward, row.choice)
            for row in self.episodes
            if row.stage == stage
            and row.choice in ready
            and row.choice not in retired
            and row.status == "observed"
            and row.reward is not None
            and row.reward > 0
            and _similarity(before, row.features) >= self.similarity
        ]
        return Recommendation(
            max(wins)[2] if wins else fallback,
            "retrieval" if wins else "insufficient_overlap",
            not wins,
            1,
            FrozenMap(),
            self.root,
        )
