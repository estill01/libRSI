"""Opt-in profiling of an already trusted synchronous workload in the current thread."""

from __future__ import annotations

import inspect
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from sys import monitoring
from threading import get_ident
from time import perf_counter_ns
from types import CodeType

from ..discovery.understand import ApplicationMap, understand
from .activity import Activity, Opportunity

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


@dataclass(frozen=True, slots=True)
class FunctionProfile:
    """Counts and durations for a single map component. Total excludes recursion overlap."""

    component: str
    calls: int
    recursive_calls: int
    exceptional_exits: int
    self_ns: int
    total_ns: int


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
        previous: dict[int, Callable[..., object] | None] = {}
        _check_slot()
        try:
            monitoring.use_tool_id(_SLOT, owner)
        except ValueError as exc:
            raise RuntimeError("another profiler just acquired the monitoring slot") from exc
        try:
            for event, callback in callbacks.items():
                previous[event] = monitoring.register_callback(_SLOT, event, callback)
            monitoring.set_events(_SLOT, sum(callbacks))
            started = perf_counter_ns()
            result = workload()
            elapsed = perf_counter_ns() - started
        finally:
            if monitoring.get_tool(_SLOT) == owner:
                monitoring.set_events(_SLOT, 0)
                for event, original in previous.items():
                    monitoring.register_callback(_SLOT, event, original)
                monitoring.free_tool_id(_SLOT)
            else:
                self.invalid = True
        if (
            inspect.iscoroutine(result)
            and inspect.getcoroutinestate(result) == inspect.CORO_CREATED
        ):
            result.close()
        if inspect.isawaitable(result) or inspect.isasyncgen(result) or inspect.isgenerator(result):
            raise TypeError("run the workload to completion inside the callback")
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
        activity = Activity(limit=max(1, len(functions)))
        for row in functions:
            if not activity.record_total(
                row.component,
                calls=row.calls,
                elapsed_ns=row.self_ns,
                failures=row.exceptional_exits,
            ):
                raise OverflowError("profile exceeds activity counter limits")
        hotspots = activity.rank(application=application, focus="time", minimum_calls=minimum_calls)
        return ProfileReport(
            application.root, functions, self.other.calls, self.other.self_ns, elapsed, hotspots
        )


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
    if not callable(workload) or any(
        check(workload)
        for check in (
            inspect.isgeneratorfunction,
            inspect.iscoroutinefunction,
            inspect.isasyncgenfunction,
        )
    ):
        raise TypeError("expected a synchronous workload callback")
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
