"""Deterministic relevance ranking and evidence-preserving consolidation."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean, stdev
from typing import Any

from ..identity import FrozenMap, canonical_json, digest
from ..records import RecordRef
from .records import Discovery, number, subset


def _terms(value: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", value.casefold()))


def _shape(value: Any, path: str = "") -> set[str]:
    if isinstance(value, Mapping):
        return {key for name, data in value.items() for key in _shape(data, f"{path}.{name}")}
    if isinstance(value, (tuple, list)):
        return {key for item in value for key in _shape(item, f"{path}[]")}
    return {f"{path}:{type(value).__name__}"}


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(len(a | b), 1)


def relevance(
    entry: Discovery,
    *,
    family: str,
    features: Mapping[str, Any],
    query: str,
    structure: Mapping[str, Any] | None,
    semantic_similarity: Callable[[str, str], float] | None,
) -> float:
    """Task concepts, exact conditions and compatible program shape inform reuse."""
    description = " ".join((entry.family, entry.kind, entry.description, *entry.features.keys()))
    text = 0.0
    if query:
        text = (
            _overlap(_terms(query), _terms(description))
            if semantic_similarity is None
            else number(semantic_similarity(query, description))
        )
    matching = sum(subset({key: value}, features) for key, value in entry.features.items())
    conditions = matching / max(len(features.keys() | entry.features.keys()), 1)
    shape = 0.0 if structure is None else _overlap(_shape(structure), _shape(entry.procedure))
    return (entry.family == family) + text + conditions + shape


@dataclass(frozen=True)
class Generalization:
    """Descriptive estimates in the caller's common gain units, not qualification."""

    procedure_id: str
    dependencies: FrozenMap
    common_features: FrozenMap
    families: tuple[str, ...]
    gains: tuple[float, ...]
    failures: FrozenMap
    unresolved: tuple[str, ...]
    sources: tuple[str, ...]
    overlapping: tuple[str, ...]

    @property
    def mean_gain(self) -> float | None:
        return fmean(self.gains) if self.gains else None

    @property
    def standard_error(self) -> float | None:
        return stdev(self.gains) / math.sqrt(len(self.gains)) if len(self.gains) > 1 else None


def _claim_evidence(
    refs: Iterable[RecordRef],
    support: Mapping[RecordRef, tuple[RecordRef, ...]],
    claimed: set[RecordRef],
) -> bool:
    """Add all visible supporting references and flag overlap with previous claims.

    An already claimed branch includes its ancestors. Traverse new branches
    even when one overlaps so another record cannot reuse the remaining inputs.
    Parent lineage describes what was replicated and supplies no measurements.
    """
    pending = list(refs)
    seen: set[RecordRef] = set()
    overlap = False
    while pending:
        ref = pending.pop()
        if ref in claimed:
            overlap = True
        elif ref not in seen:
            seen.add(ref)
            pending.extend(support.get(ref, ()))
    claimed.update(seen)
    return overlap


def consolidate(
    entries: Sequence[Discovery],
    *,
    measurements: Mapping[RecordRef, tuple[RecordRef, ...]] | None = None,
) -> tuple[Generalization, ...]:
    """Pool only matching implementations and dependency revisions.

    Count one outcome per independent run and evidence set. Keep overlapping
    evidence visible for inspection instead of increasing apparent sample size.
    """
    groups: dict[str, list[Discovery]] = defaultdict(list)
    support = dict(measurements or {})
    support.update((row.record.ref, row.evidence) for row in entries)
    for entry in entries:
        groups[digest((entry.procedure_id, entry.dependencies, entry.requirements))].append(entry)
    results = []
    for group in groups.values():
        runs = set()
        refs: set[RecordRef] = set()
        unique = []
        overlapping = []
        for row in group:
            run = (row.context, row.run_id)
            overlap = len(group) > 1 and _claim_evidence((row.record.ref,), support, refs)
            if run in runs or overlap:
                overlapping.append(row.root)
            else:
                unique.append(row)
            runs.add(run)
        successes = [row for row in unique if row.promising]
        common = {
            k: v
            for k, v in (successes[0].features.items() if successes else ())
            if all(
                k in row.features and canonical_json(row.features[k]) == canonical_json(v)
                for row in successes
            )
        }
        results.append(
            Generalization(
                procedure_id=group[0].procedure_id,
                dependencies=group[0].dependencies,
                common_features=FrozenMap(common),
                families=tuple(sorted({row.family for row in successes})),
                gains=tuple(row.gain for row in unique if row.gain is not None),
                failures=FrozenMap(
                    Counter(
                        row.failure or "nonpositive-gain"
                        for row in unique
                        if row.failure or (row.gain is not None and row.gain <= 0)
                    )
                ),
                unresolved=tuple(
                    row.root
                    for row in group
                    if row.failure is None
                    and (row.gain is None or (row.gain > 0 and not row.promising))
                ),
                sources=tuple(row.root for row in group),
                overlapping=tuple(overlapping),
            )
        )
    return tuple(results)
