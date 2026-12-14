"""Public dependency traces for a host's instrumented executions.

Span IDs, conditions and artifacts are public aliases or opaque references.
Payloads, raw labels and provider messages are outside this transport.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field
from graphlib import TopologicalSorter
from typing import Any

from ..identity import FrozenMap, digest, thaw
from ..sessions.host import amounts, total
from ._journal import context


def _id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._:-]{0,255}", value):
        raise ValueError("use public opaque identifiers for trace fields")
    return value


def _seconds(value: float) -> None:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("expected finite nonnegative seconds")


@dataclass(frozen=True)
class Span:
    """A measured stage. Parents are observed prerequisites, including failed attempts."""

    span_id: str
    stage: str
    start: float
    duration: float
    _: KW_ONLY
    parents: tuple[str, ...] = ()
    inferred: tuple[str, ...] = ()
    condition: str = "always"
    result: str = "success"
    category: str | None = None
    retry_of: str | None = None
    receipt: str | None = None
    costs: Mapping[str, float] = field(default_factory=FrozenMap)
    artifacts: tuple[str, ...] = ()
    features: Mapping[str, Any] = field(default_factory=FrozenMap, repr=False)
    available_at: Mapping[str, float] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        for key in (self.span_id, self.stage, self.condition, *self.costs):
            _id(key)
        for optional in (self.receipt, self.retry_of, self.category):
            if optional is not None:
                _id(optional)
        if self.result not in (
            "success",
            "failure",
            "timeout",
            "skipped",
            "missing",
            "fallback",
            "abstain",
        ):
            raise ValueError("unknown public trace result")
        for v in (
            self.start,
            self.duration,
            self.start + self.duration,
            *self.available_at.values(),
        ):
            _seconds(v)
        for key in ("parents", "inferred", "artifacts"):
            object.__setattr__(self, key, tuple(sorted({_id(item) for item in getattr(self, key)})))
        if self.costs and not self.receipt:
            raise ValueError("a cost requires a receipt identity")
        object.__setattr__(self, "costs", amounts(self.costs))
        object.__setattr__(self, "features", FrozenMap(self.features))
        object.__setattr__(self, "available_at", FrozenMap(self.available_at))

    @property
    def observed(self) -> set[str]:
        return set(self.parents) | ({self.retry_of} if self.retry_of else set())

    def _project(self, allow: Sequence[str]) -> dict[str, Any]:
        known = {
            k: thaw(self.features[k])
            for k in sorted(set(allow) & self.features.keys())
            if self.available_at.get(k, math.inf) <= self.start
        }
        return dict(
            version=1,
            span_id=self.span_id,
            stage=self.stage,
            start=self.start,
            duration=self.duration,
            parents=list(self.parents),
            inferred=list(self.inferred),
            retry_of=self.retry_of,
            result=self.result,
            condition=self.condition,
            category=self.category,
            receipt=self.receipt,
            costs=dict(self.costs),
            artifacts=list(self.artifacts),
            features=context(known).to_dict(),
            available_at={k: self.available_at[k] for k in known},
        )


@dataclass(frozen=True)
class Trace:
    """A redacted DAG, charged once per receipt, with a measured critical path lower bound."""

    spans: Sequence[Span]
    allowed_features: Sequence[str] = ()
    role: str = "development"

    def __post_init__(self) -> None:
        if self.role not in ("development", "confirmation", "verification", "audit", "monitoring"):
            raise ValueError("unknown evidence role")
        if isinstance(self.allowed_features, str):
            raise ValueError("supply a sequence of feature identities")
        object.__setattr__(
            self, "allowed_features", tuple(sorted({_id(k) for k in self.allowed_features}))
        )
        object.__setattr__(self, "spans", tuple(sorted(self.spans, key=lambda s: s.span_id)))
        if not self.spans or len({s.span_id for s in self.spans}) != len(self.spans):
            raise ValueError("expected distinct execution spans")
        self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        by_id = {s.span_id: s for s in self.spans}
        graph = TopologicalSorter({k: sorted(s.observed & by_id.keys()) for k, s in by_id.items()})
        paths: dict[str, tuple[float, tuple[str, ...]]] = {}
        receipts: dict[str, Mapping[str, float]] = {}
        missing: set[str] = set()
        rows = []
        for key in graph.static_order():
            s = by_id[key]
            missing.update(s.observed - by_id.keys())
            if s.result == "missing":
                missing.add(key)
            if s.receipt and receipts.setdefault(s.receipt, s.costs) != s.costs:
                raise ValueError("conflicting duplicate receipt")
            prior = s.observed & by_id.keys()
            if any(by_id[p].start + by_id[p].duration > s.start + 1e-9 for p in prior):
                raise ValueError("observed prerequisite finished after dependent stage began")
            duration, nodes = max((paths[p] for p in prior), default=(0.0, ()))
            paths[key] = (duration + s.duration, (*nodes, key))
            rows.append(s._project(self.allowed_features if self.role == "development" else ()))
        critical, ids = max(paths.values())
        return dict(
            schema="discovery.trace.v1",
            role=self.role,
            spans=rows,
            critical_path=list(ids),
            duration=critical,
            elapsed=max(s.start + s.duration for s in self.spans)
            - min(s.start for s in self.spans),
            receipts={k: dict(v) for k, v in receipts.items()},
            costs=total(*receipts.values()),
            missing=sorted(missing),
            complete=not missing,
            uncertainty="missing spans, measured durations and receipts are lower bounds"
            if missing
            else None,
        )

    @property
    def root(self) -> str:
        return digest(self.to_dict())
