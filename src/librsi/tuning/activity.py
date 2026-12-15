"""Bounded measurements of explicitly selected operations, with no argument capture."""

from __future__ import annotations

import inspect
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
from math import lcm
from typing import Any, Protocol

from ..experimental.evidence import _name
from ..identity import FrozenMap, digest

_MAX = (1 << 63) - 1
_SIGNALS = ("time", "work", "errors", "tail")


class _Application(Protocol):
    @property
    def root(self) -> str: ...

    @property
    def opportunities(self) -> tuple[FrozenMap, ...]: ...


def _label(name: str) -> str:
    if len(_name(name)) > 256 or not name.isprintable():
        raise ValueError("use a short, fixed operation name")
    return name


@dataclass
class _Counters:
    calls: int = 0
    recursive_calls: int = 0
    failed: int = 0
    elapsed_ns: int = 0
    work: int = 0
    buckets: list[int] = field(default_factory=lambda: [0] * 64)

    def summary(self) -> FrozenMap:
        rank = (95 * self.calls + 99) // 100
        floor = None
        if sum(self.buckets) == self.calls:
            for bits, count in enumerate(self.buckets):
                rank -= count
                if rank <= 0:
                    floor = (1 << (bits - 1)) if bits else 0
                    break
        summary = dict(
            calls=self.calls,
            failed=self.failed,
            elapsed_ns=self.elapsed_ns,
            work=self.work,
            p95_floor_ns=floor,
        )
        # Preserve existing receipt identities for ordinary operations.
        if self.recursive_calls:
            summary["recursive_calls"] = self.recursive_calls
        return FrozenMap(summary)


def _outer_calls(counts: FrozenMap) -> int:
    return counts["calls"] - counts.get("recursive_calls", 0)


@dataclass(frozen=True, slots=True)
class Opportunity:
    """A measured lead. Share is a fraction of observations, never a predicted saving."""

    component: str
    focus: str
    share: float
    observed: FrozenMap
    evidence_root: str
    application_root: str | None
    leads: tuple[FrozenMap, ...]
    dropped: int
    signal_total: int | None = None

    @property
    def outer_calls(self) -> int:
        """Invocations eligible for separate replay and per-use forecasts."""
        return _outer_calls(self.observed)


class Activity:
    """Local aggregates over a host-defined window.

    Use the same work unit on all recorded operations. Nested timings are inclusive.
    Only explicitly named operations enter the bounded map. No file or network output.
    """

    def __init__(
        self, *, limit: int = 128, clock: Callable[[], int] = time.perf_counter_ns
    ) -> None:
        if type(limit) is not int or not 1 <= limit <= 65536 or not callable(clock):
            raise ValueError("expected a bounded operation count and callable clock")
        self._limit = limit
        self._clock = clock
        self._lock = threading.Lock()
        self._counters: dict[str, _Counters] = {}
        self._dropped = 0

    def record(
        self, component: str, *, elapsed_ns: int, work: int = 0, failed: bool = False
    ) -> bool:
        """Return false when capacity or a counter limit would be exceeded."""
        if type(failed) is not bool:
            raise ValueError("record an explicit failure flag")
        return self._add(component, 1, elapsed_ns, work, int(failed), sample=True)

    def record_total(
        self,
        component: str,
        *,
        calls: int,
        elapsed_ns: int,
        work: int = 0,
        failures: int = 0,
        recursive_calls: int = 0,
    ) -> bool:
        """Add aggregate counters, including any recursive entries in calls.

        Count elapsed time and work only once across overlapping invocations.
        Tail measurements require individual calls.
        """
        return self._add(
            component,
            calls,
            elapsed_ns,
            work,
            failures,
            sample=False,
            recursive_calls=recursive_calls,
        )

    def _add(
        self,
        component: str,
        calls: int,
        elapsed_ns: int,
        work: int,
        failures: int,
        *,
        sample: bool,
        recursive_calls: int = 0,
    ) -> bool:
        _label(component)
        if (
            any(
                type(v) is not int or not 0 <= v <= _MAX
                for v in (calls, elapsed_ns, work, failures, recursive_calls)
            )
            or recursive_calls >= calls
            or failures > calls
        ):
            raise ValueError("record valid nonnegative counts and time")
        with self._lock:
            row = self._counters.get(component)
            if row is None:
                if len(self._counters) == self._limit:
                    self._dropped = min(_MAX, self._dropped + calls)
                    return False
                self._counters[component] = row = _Counters()
            if (
                row.calls + calls > _MAX
                or row.elapsed_ns + elapsed_ns > _MAX
                or row.work + work > _MAX
            ):
                self._dropped = min(_MAX, self._dropped + calls)
                return False
            row.calls += calls
            row.recursive_calls += recursive_calls
            row.elapsed_ns += elapsed_ns
            row.work += work
            row.failed += failures
            if sample:
                row.buckets[elapsed_ns.bit_length()] += 1
            return True

    @contextmanager
    def observe(self, component: str, *, work: int = 0) -> Iterator[None]:
        """Time one host operation. Preserve its return or original exception."""
        _label(component)
        if type(work) is not int or not 0 <= work <= _MAX:
            raise ValueError("work must be a nonnegative integer")
        try:
            start = self._clock()
        except Exception:
            start = None
        failed = True
        try:
            yield
            failed = False
        finally:
            try:
                if type(start) is not int:
                    raise ValueError("invalid start time")
                end = self._clock()
                if type(end) is not int:
                    raise ValueError("invalid end time")
                self.record(component, elapsed_ns=end - start, work=work, failed=failed)
            except Exception:
                with self._lock:
                    self._dropped = min(_MAX, self._dropped + 1)

    def track(self, component: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Instrument a regular function or await its async result. Use observe for streams."""
        _label(component)

        def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
            if inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn):
                raise TypeError("observe the consumption of a generator explicitly")
            if inspect.iscoroutinefunction(fn):

                @wraps(fn)
                async def awaited(*args: Any, **kwargs: Any) -> Any:
                    with self.observe(component):
                        return await fn(*args, **kwargs)

                return awaited

            @wraps(fn)
            def wrapped(*args: Any, **kwargs: Any) -> Any:
                with self.observe(component):
                    return fn(*args, **kwargs)

            return wrapped

        return decorate

    def snapshot(self, *, reset: bool = False) -> FrozenMap:
        """Return a consistent immutable window. Rotate atomically when requested."""
        if type(reset) is not bool:
            raise ValueError("invalid reset")
        with self._lock:
            result = FrozenMap(
                {
                    "schema": 1,
                    "dropped": self._dropped,
                    "operations": {k: v.summary() for k, v in self._counters.items()},
                }
            )
            if reset:
                self._counters = {}
                self._dropped = 0
            return result

    def rank(
        self,
        *,
        application: _Application | None = None,
        focus: str = "auto",
        minimum_calls: int = 3,
        components: Sequence[str] | None = None,
    ) -> tuple[Opportunity, ...]:
        """Order likely bottlenecks in one window. Empty evidence gives no suggestion.

        Time, work and failures are additive within their own units. Automatic
        mode uses the largest supported share, with two failures required for
        the error signal. Tail mode ranks p95 lower endpoints and needs 20
        observations on each included operation.
        """
        if type(minimum_calls) is not int or minimum_calls <= 0 or focus not in ("auto", *_SIGNALS):
            raise ValueError("supply a supported focus and positive minimum sample count")
        if isinstance(components, str):
            raise ValueError("expected a collection of component names")
        allowed = None if components is None else frozenset(_label(n) for n in components)
        snapshot = self.snapshot()
        rows = snapshot["operations"]
        mapping = {"time": "elapsed_ns", "work": "work", "errors": "failed", "tail": "p95_floor_ns"}
        signals = ("time", "work", "errors") if focus == "auto" else (focus,)
        totals = {
            signal: sum(
                (row[mapping[signal]] or 0)
                for row in rows.values()
                if signal != "tail" or row["calls"] >= 20
            )
            for signal in signals
        }
        # At most three denominators share a window. Compare integer numerators
        # on their common scale so rounded display shares cannot create ties.
        denominator = lcm(*(total for total in totals.values() if total))
        scale = {key: denominator // total for key, total in totals.items() if total}
        root = application.root if application else None
        reasons: dict[str, list[FrozenMap]] = {}
        if application:
            for lead in application.opportunities:
                reasons.setdefault(lead["component"], []).append(lead)
        evidence = digest(
            [snapshot, root, focus, minimum_calls, sorted(allowed) if allowed is not None else None]
        )
        ranked = []
        for name, row in rows.items():
            if (allowed is not None and name not in allowed) or _outer_calls(row) < minimum_calls:
                continue
            values = []
            for signal in signals:
                if signal == "tail" and row["calls"] < 20:
                    continue
                if focus == "auto" and signal == "errors" and row["failed"] < 2:
                    continue
                amount = row[mapping[signal]]
                if amount:
                    values.append((amount * scale[signal], signal))
            if values:
                numerator, selected = max(values, key=lambda x: x[0])
                opportunity = Opportunity(
                    name,
                    selected,
                    numerator / denominator,
                    row,
                    evidence,
                    root,
                    tuple(reasons.get(name, ())),
                    snapshot["dropped"],
                    totals[selected],
                )
                ranked.append((numerator, opportunity))
        ranked.sort(key=lambda x: (-x[0], -x[1].outer_calls, x[1].component))
        return tuple(opportunity for _, opportunity in ranked)
