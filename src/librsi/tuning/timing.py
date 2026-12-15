"""Use comparable local wall clocks as conservative floors, never as outcome evidence."""

from __future__ import annotations

import re
import sqlite3
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from math import ceil
from time import perf_counter_ns
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest

if TYPE_CHECKING:
    from ..autonomous import Result
    from .study import Trial


_SCHEMA = "librsi.trial-timing/v1"
_HEX = re.compile("[a-f0-9]{64}")


def _startup() -> tuple[str, str]:
    """Identify relevant imports without triggering scientific library startup."""
    loaded = tuple(
        mod
        for mod in ("numpy", "scipy", "scipy.special", "scipy.optimize")
        if sys.modules.get(mod) is not None
    )
    state = "warm" if "scipy.special" in loaded else "cold"
    runtime = digest(
        [
            _SCHEMA,
            sys.implementation.name,
            sys.version,
            sys.platform,
            sqlite3.sqlite_version,
            loaded,
        ]
    )
    return state, runtime


def _size(value: Any) -> str:
    """Histogram over bounded literals, independent of request IDs and keyed commitments."""
    counts: Counter[tuple[int, str, int]] = Counter()

    def visit(v: Any, depth: int) -> None:
        kind = type(v)
        size = 0
        if kind in (str, bytes):
            size = len(v).bit_length()
        elif kind is dict:
            size = len(v)
            for k, x in v.items():
                visit(k, depth + 1)
                visit(x, depth + 1)
        elif kind in (tuple, list):
            size = len(v)
            for item in v:
                visit(item, depth + 1)
        counts[depth, kind.__name__, size] += 1

    visit(value, 0)
    return digest(sorted(counts.items()))


def shape(trial: Trial) -> str:
    """Bind execution, not the recipient's prices or fresh case identities."""
    plan = trial.plan.to_dict()
    plan.pop("workload_root")
    impact = plan.get("impact")
    if impact:
        plan["impact"] = {k: impact[k] for k in ("schema", "panels", "controls", "max_case_loss")}
    roster = trial._source.roster
    stages = []
    for stage in (roster.development, roster.qualification, roster.verification):
        groups: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for token in stage:
            item = roster.cases[token["case_id"]]
            summary = _size((item.arguments(), item.expected if item.labeled else None))
            groups[token["group"]].append((item.frequency or 1, summary))
        stages.append(sorted(sorted(rows) for rows in groups.values()))
    return digest([_SCHEMA, plan, roster.labeled, stages])


@dataclass(frozen=True, slots=True)
class TrialTiming:
    """A host-local receipt for one dispatch. Its digest checks integrity, not provenance."""

    schema: str
    decision: str
    shape: str
    runtime: str
    startup: str
    calls: int
    maximum_calls: int
    elapsed_ns: int
    ledger_ns: int
    root: str

    def __post_init__(self) -> None:
        if (
            self.schema != _SCHEMA
            or self.startup not in ("cold", "warm")
            or not all(
                type(v) is str and _HEX.fullmatch(v)
                for v in (self.decision, self.shape, self.runtime, self.root)
            )
            or not all(
                type(n) is int and 0 <= n < 2**63
                for n in (self.calls, self.maximum_calls, self.elapsed_ns, self.ledger_ns)
            )
            or not 0 < self.calls <= self.maximum_calls
            or self.elapsed_ns == 0
        ):
            raise ValueError("invalid trial timing")
        row = self.to_dict()
        root = row.pop("root")
        if digest(row) != root:
            raise ValueError("trial timing digest mismatch")

    @property
    def complete(self) -> bool:
        """Only a trial that ran the full planned comparison supplies a cost floor."""
        return self.calls == self.maximum_calls

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, record: Mapping[str, Any]) -> TrialTiming:
        """Load an exact local receipt. Only accept host-approved history."""
        try:
            return cls(**dict(record))
        except TypeError as exc:
            raise ValueError("malformed trial timing") from exc


@dataclass(frozen=True, slots=True)
class Dispatch:
    """A start mark belongs only to the caller that began a new trial."""

    decision: str
    shape: str
    startup: str
    runtime: str
    start_ns: int

    @classmethod
    def begin(cls, decision: str, price: FrozenMap) -> Dispatch:
        start = perf_counter_ns()
        state, runtime = _startup()
        if price["matched"] and (runtime != price["runtime"] or state != price["startup"]):
            raise ValueError("runtime changed since pricing, prioritize again")
        return cls(decision, price["shape"], state, runtime, start)

    def finish(self, result: Result, maximum_calls: int) -> TrialTiming | None:
        elapsed = perf_counter_ns() - self.start_ns
        units = result.resource_usage["compute_units"]
        # No transfer from a pilot, a partially accounted host or an interrupted clock.
        if (
            result.pilot is not None
            or not 0 < units <= maximum_calls
            or units != int(units)
            or elapsed <= 0
        ):
            return None
        body: dict[str, Any] = dict(
            schema=_SCHEMA,
            decision=self.decision,
            shape=self.shape,
            startup=self.startup,
            runtime=self.runtime,
            elapsed_ns=elapsed,
            maximum_calls=maximum_calls,
            calls=int(units),
            ledger_ns=ceil(Fraction(str(result.resource_usage["seconds"])) * 10**9),
        )
        return TrialTiming(**body, root=digest(body))


class History:
    """Index one immutable snapshot of host-approved receipts for a set of trials."""

    def __init__(self, history: Sequence[TrialTiming], scope: str, required: bool) -> None:
        if type(scope) is not str or not scope.strip() or len(scope) > 128:
            raise ValueError("use a short nonempty timing scope")
        if type(required) is not bool:
            raise TypeError("require_timing must be boolean")
        if (
            not isinstance(history, Sequence)
            or isinstance(history, (str, bytes))
            or len(history) > 4096
        ):
            raise ValueError("supply up to 4096 local trial timings")
        self._scope = scope
        self._required = required
        self._startup, self._runtime = _startup()
        self._by_shape: dict[str, list[TrialTiming]] = defaultdict(list)
        seen: dict[str, str] = {}
        for record in history:
            if type(record) is not TrialTiming:
                raise TypeError("supply only TrialTiming records")
            if record.decision in seen:
                if seen[record.decision] != record.root:
                    raise ValueError("conflicting timings for a single dispatch")
                continue
            seen[record.decision] = record.root
            self._by_shape[record.shape].append(record)
        self._count = len(seen)

    def quote(self, structure: str, calls: int) -> FrozenMap:
        key = digest([_SCHEMA, structure, self._scope])
        eligible = [t for t in self._by_shape.get(key, ()) if t.maximum_calls == calls]
        similar = [t for t in eligible if t.runtime == self._runtime and t.startup == self._startup]
        complete = [t for t in similar if t.complete]
        return FrozenMap(
            dict(
                shape=key,
                runtime=self._runtime,
                startup=self._startup,
                required=self._required,
                different_plan=self._count - len(eligible),
                different_runtime=len(eligible) - len(similar),
                incomplete=len(similar) - len(complete),
                matched=sorted(t.root for t in complete),
                floor_ns=max((max(t.elapsed_ns, t.ledger_ns) for t in complete), default=0),
            )
        )
