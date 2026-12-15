"""Opt-in profiling of an already trusted synchronous workload in the current thread."""

from __future__ import annotations

import inspect
import sys
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from sys import monitoring
from threading import get_ident
from time import perf_counter_ns
from types import CodeType

from ..discovery.understand import ApplicationMap, understand
from ..identity import digest
from .activity import _MAX, Activity, Opportunity

__all__ = ["FunctionProfile", "ProfileReport", "profile_workload"]

_EVENTS = monitoring.events
_SLOT = monitoring.PROFILER_ID
_SUSPENDS = inspect.CO_ASYNC_GENERATOR | inspect.CO_GENERATOR | inspect.CO_COROUTINE


def _check_slot() -> None:
    # In CPython 3.12 cProfile uses this slot without setting sys.getprofile().
    if (
        sys.getprofile() is not None
        or monitoring.get_tool(_SLOT) is not None
        or monitoring.get_events(_SLOT)
    ):
        raise RuntimeError("an existing profiler is active")


def _validate_workload(workload: Callable[[], object]) -> None:
    if not callable(workload) or any(
        check(workload)
        for check in (
            inspect.isgeneratorfunction,
            inspect.iscoroutinefunction,
            inspect.isasyncgenfunction,
        )
    ):
        raise TypeError("expected a synchronous workload callback")


def _monitor(
    workload: Callable[[], object],
    callbacks: dict[int, Callable[..., None]],
    owner: str,
    *,
    code: CodeType | None = None,
) -> int:
    """Reserve the profiler slot for one callback and restore it on all exits."""
    lost = local = False
    previous: dict[int, Callable[..., object] | None] = {}
    _check_slot()
    try:
        monitoring.use_tool_id(_SLOT, owner)
    except ValueError as exc:
        raise RuntimeError("another profiler just acquired the monitoring slot") from exc
    try:
        for event, callback in callbacks.items():
            previous[event] = monitoring.register_callback(_SLOT, event, callback)
        if code is None:
            monitoring.set_events(_SLOT, sum(callbacks))
        else:
            if monitoring.get_local_events(_SLOT, code):
                raise RuntimeError("existing local profiler events")
            # Unwind is a global event. The callback filters by exact code and thread.
            monitoring.set_local_events(_SLOT, code, _EVENTS.PY_START | _EVENTS.PY_RETURN)
            local = True
            monitoring.set_events(_SLOT, _EVENTS.PY_UNWIND)
        started = perf_counter_ns()
        result = workload()
        elapsed = perf_counter_ns() - started
    finally:
        current = monitoring.get_tool(_SLOT)
        lost = current != owner
        if current is None:
            # On 3.12 and 3.13 free_tool_id leaves handlers and event masks
            # armed. Reserve the abandoned slot before touching any of them.
            with suppress(ValueError):  # Another profiler may acquire it first.
                monitoring.use_tool_id(_SLOT, owner)
        if monitoring.get_tool(_SLOT) == owner:
            expected = sum(callbacks) if code is None else _EVENTS.PY_UNWIND
            lost |= monitoring.get_events(_SLOT) != expected
            if local and code is not None:
                lost |= monitoring.get_local_events(_SLOT, code) != (
                    _EVENTS.PY_START | _EVENTS.PY_RETURN
                )
            monitoring.set_events(_SLOT, 0)
            if local and code is not None:
                monitoring.set_local_events(_SLOT, code, 0)
            for event, original in previous.items():
                active = monitoring.register_callback(_SLOT, event, original)
                lost |= active is not callbacks[event]
            monitoring.free_tool_id(_SLOT)
        else:
            lost = True
    if inspect.iscoroutine(result) and inspect.getcoroutinestate(result) == inspect.CORO_CREATED:
        result.close()
    if inspect.isawaitable(result) or inspect.isasyncgen(result) or inspect.isgenerator(result):
        raise TypeError("run the workload to completion inside the callback")
    if lost:
        raise ValueError("incomplete profile, monitoring changed")
    return elapsed


@dataclass(frozen=True, slots=True)
class FunctionProfile:
    """Counts and durations for a single map component. Total excludes recursion overlap."""

    component: str
    calls: int
    recursive_calls: int
    exceptional_exits: int
    self_ns: int
    total_ns: int

    @property
    def outer_calls(self) -> int:
        """Count each recursion tree once, as in automatic collection."""
        return self.calls - self.recursive_calls


@dataclass(frozen=True, slots=True)
class ProfileReport:
    """A completed measurement. Coverage is over observed Python frame segments."""

    application_root: str
    functions: tuple[FunctionProfile, ...]
    unmapped_calls: int
    unmapped_self_ns: int
    wall_ns: int
    hotspots: tuple[Opportunity, ...]

    @property
    def matched_calls(self) -> int:
        return sum(row.calls for row in self.functions)

    @property
    def matched_self_ns(self) -> int:
        return sum(row.self_ns for row in self.functions)

    @property
    def call_coverage(self) -> float | None:
        count = self.matched_calls + self.unmapped_calls
        return self.matched_calls / count if count else None

    @property
    def time_coverage(self) -> float | None:
        elapsed = self.matched_self_ns + self.unmapped_self_ns
        return self.matched_self_ns / elapsed if elapsed else None

    def _covers(self, minimum: float) -> bool:
        """Compare measured integers against the stated decimal threshold."""
        matched = self.matched_self_ns
        total = matched + self.unmapped_self_ns
        return total > 0 and Fraction(matched, total) >= Fraction(str(minimum))

    def rank(
        self,
        *,
        application: ApplicationMap,
        focus: str = "time",
        minimum_calls: int = 3,
        minimum_time_coverage: float = 0.5,
        components: Sequence[str] | None = None,
    ) -> tuple[Opportunity, ...]:
        """Rank measured work within the original map. Ignore any precomputed hotspots.

        Coverage refers to all mapped self time before filtering by component.
        An absent denominator or too little mapped time gives no recommendation.
        """
        if not isinstance(application, ApplicationMap) or application.root != self.application_root:
            raise ValueError("supply the same inspected application as the profile")
        if focus not in ("auto", "time", "errors"):
            raise ValueError("workload profiles measure self time and exceptional exits only")
        if type(minimum_time_coverage) not in (int, float) or not 0 <= minimum_time_coverage <= 1:
            raise ValueError("expected minimum time coverage between zero and one")
        if (
            type(self.functions) is not tuple
            or any(
                type(v) is not int or not 0 <= v <= _MAX
                for v in (self.unmapped_calls, self.unmapped_self_ns, self.wall_ns)
            )
            or (not self.unmapped_calls and self.unmapped_self_ns)
        ):
            raise ValueError("invalid profile totals")
        targets = {c["id"] for c in application.components if not c["decorated"] and not c["async"]}
        activity = Activity(limit=max(1, len(self.functions)))
        measured = self.unmapped_self_ns
        longest = 0
        observed = []
        for row in self.functions:
            if (
                type(row) is not FunctionProfile
                or type(row.component) is not str
                or row.component not in targets
                or type(row.calls) is not int
                or type(row.recursive_calls) is not int
                or not 0 <= row.recursive_calls < row.calls
                or type(row.self_ns) is not int
                or type(row.total_ns) is not int
                or not 0 <= row.self_ns <= row.total_ns <= self.wall_ns
            ):
                raise ValueError("invalid or duplicate profiled function")
            targets.remove(row.component)
            if not activity.record_total(
                row.component,
                calls=row.calls,
                recursive_calls=row.recursive_calls,
                elapsed_ns=row.self_ns,
                failures=row.exceptional_exits,
            ):
                raise OverflowError("profile exceeds activity counter limits")
            measured += row.self_ns
            longest = max(longest, row.total_ns)
            observed.append((row.component, row.recursive_calls, row.total_ns))
        if not longest <= measured <= self.wall_ns:
            raise ValueError("inconsistent profiled durations")
        leads = activity.rank(
            application=application,
            focus="time" if focus == "auto" else focus,
            minimum_calls=minimum_calls,
            components=components,
        )
        if not leads or not self._covers(minimum_time_coverage):
            return ()
        root = digest(
            [
                "librsi.profile/v1",
                leads[0].evidence_root,
                self.unmapped_calls,
                self.unmapped_self_ns,
                self.wall_ns,
                sorted(observed),
                float(minimum_time_coverage),
            ]
        )
        return tuple(replace(lead, evidence_root=root) for lead in leads)


@dataclass(slots=True)
class _Counter:
    component: str
    code: CodeType | None = None
    calls: int = 0
    recursive: int = 0
    exceptional: int = 0
    depth: int = 0
    start: int = 0
    self_ns: int = 0
    total_ns: int = 0


class _Window:
    def __init__(self, directory: Path, application: ApplicationMap) -> None:
        self.thread = get_ident()
        self.targets: dict[tuple[str, int, str, str], _Counter] = {}
        for item in application.components:
            name = item["id"]
            # Decorator locations differ from definition lines. Do not guess.
            if item["decorated"] or item["async"] or len(name) > 256:
                continue
            qualified = name.split(":", 1)[1]
            key = (str(directory / item["path"]), item["line"], qualified, qualified.split(".")[-1])
            if key in self.targets:
                raise ValueError("ambiguous component location")
            self.targets[key] = _Counter(name)
        self.other = _Counter("")
        self.stack: list[tuple[CodeType, _Counter]] = []
        self.active_ns = self.last = 0
        self.invalid = False

    def _charge(self) -> None:
        now = perf_counter_ns()
        if self.stack:
            elapsed = now - self.last
            self.stack[-1][1].self_ns += elapsed
            self.active_ns += elapsed

    def _enter(self, code: CodeType, offset: int, value: object = None) -> None:
        if get_ident() != self.thread:
            return
        self._charge()
        key = (code.co_filename, code.co_firstlineno, code.co_qualname, code.co_name)
        row = self.other if code.co_flags & _SUSPENDS else self.targets.get(key, self.other)
        if row is not self.other:
            if row.code is None:
                row.code = code
            elif row.code is not code:
                self.invalid = True
        row.calls += 1
        if row.depth:
            row.recursive += 1
        else:
            row.start = self.active_ns
        row.depth += 1
        self.stack.append((code, row))
        self.last = perf_counter_ns()

    def _leave(self, code: CodeType, offset: int, value: object, *, failed: bool = False) -> None:
        if get_ident() != self.thread:
            return
        self._charge()
        if not self.stack or self.stack[-1][0] is not code:
            self.invalid = True
            return
        _, row = self.stack.pop()
        row.exceptional += failed
        row.depth -= 1
        if not row.depth:
            row.total_ns += self.active_ns - row.start
        self.last = perf_counter_ns()

    def _unwind(self, code: CodeType, offset: int, value: object) -> None:
        self._leave(code, offset, value, failed=True)

    def measure(self, workload: Callable[[], object]) -> int:
        callbacks: dict[int, Callable[..., None]] = {
            _EVENTS.PY_START: self._enter,
            _EVENTS.PY_RESUME: self._enter,
            _EVENTS.PY_THROW: self._enter,
            _EVENTS.PY_YIELD: self._leave,
            _EVENTS.PY_RETURN: self._leave,
            _EVENTS.PY_UNWIND: self._unwind,
        }
        owner = f"libRSI.profile_workload.{id(self)}"
        elapsed = _monitor(workload, callbacks, owner)
        if self.invalid or self.stack:
            raise ValueError("ambiguous or incomplete profile, check for reloaded code")
        return elapsed

    def report(
        self, application: ApplicationMap, elapsed: int, minimum_calls: int
    ) -> ProfileReport:
        functions = tuple(
            FunctionProfile(
                row.component, row.calls, row.recursive, row.exceptional, row.self_ns, row.total_ns
            )
            for row in self.targets.values()
            if row.calls
        )
        report = ProfileReport(
            application.root, functions, self.other.calls, self.other.self_ns, elapsed, ()
        )
        # Publish all measured hotspots for inspection, even when coverage is
        # too low to authorize selection using the default policy.
        hotspots = report.rank(
            application=application, minimum_calls=minimum_calls, minimum_time_coverage=0
        )
        return replace(report, hotspots=hotspots)


def profile_workload(
    project: str | Path,
    workload: Callable[[], object],
    *,
    application: ApplicationMap | None = None,
    exclude: Sequence[str] = (),
    minimum_calls: int = 3,
) -> ProfileReport:
    """Run a trusted synchronous callback once and rank matched functions by self time.

    No project module is loaded by the profiler. Supply the previously reviewed map
    to prevent execution on a changed project. Exclusions apply to both inspections.
    The workload owns its side effects and must consume any streams or awaitables.
    """
    _validate_workload(workload)
    if type(minimum_calls) is not int or minimum_calls < 1:
        raise ValueError("supply a positive minimum call count")
    if isinstance(exclude, str):
        raise TypeError("supply a sequence of relative exclusion patterns")
    _check_slot()
    exclusions = tuple(exclude)
    directory = Path(project).absolute()
    if ".." in directory.parts:
        raise ValueError("supply the project path without aliases")
    before = understand(directory, exclude=exclusions)
    if application is not None and application.root != before.root:
        raise ValueError("application map changed since inspection")

    def identities() -> dict[Path, tuple[int, int, int]]:
        locations = {directory / item["path"] for item in before.components}
        locations.add(directory)
        records = {}
        for location in locations:
            info = location.stat(follow_symlinks=False)
            # Excluded files may change their directory's metadata.
            records[location] = (
                info.st_dev,
                info.st_ino,
                0 if location == directory else info.st_ctime_ns,
            )
        return records

    initial = identities()
    window = _Window(directory, before)
    elapsed = window.measure(workload)
    after = understand(directory, exclude=exclusions)
    if before.root != after.root or initial != identities():
        raise ValueError("project changed during profiling")
    return window.report(before, elapsed, minimum_calls)
