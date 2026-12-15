"""Explicit one-window replay examples from a trusted, synchronous host function."""

from __future__ import annotations

import inspect
import marshal
import math
import secrets
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from sys import getsizeof
from time import perf_counter_ns
from typing import Any, SupportsIndex

from ..autonomous import Budget, ImpactPolicy, Objective
from ..identity import FrozenMap
from ..resources import Cancelled
from ..search import Space
from ._binding import _shape, bind_function, signature
from ._cases import Case, _canonical, _commit
from ._regressions import normalize
from .activity import Activity, _label
from .project import Project
from .routing import Route
from .study import Measure, Trial, _objective, _same
from .study import prepare as _prepare

__all__ = ["Capture", "capture"]


class _TooLarge(ValueError):
    pass


def _snapshot(value: Any, available: int) -> tuple[Any, int]:
    """Copy only exact built-ins, charging each node before constructing a container."""
    remaining = available
    seen: set[int] = set()

    def charge(amount: int) -> None:
        nonlocal remaining
        remaining -= amount
        if remaining < 0:
            raise _TooLarge

    def copy(x: Any, depth: int) -> Any:
        kind = type(x)
        if depth > 32:
            raise ValueError
        if (
            x is None
            or kind is bool
            or kind is str
            or kind is bytes
            or kind is int
            and x.bit_length() <= 1024
            or kind is float
            and math.isfinite(x)
        ):
            charge(getsizeof(x))
            return x
        if kind is not list and kind is not tuple and kind is not dict:
            raise TypeError
        if kind is not tuple or x:
            if id(x) in seen:
                raise ValueError
            seen.add(id(x))
        size = getsizeof(x)
        charge(size)
        result: Any
        if kind is dict:
            result = {}
            for key, item in x.items():
                if type(key) is not str:
                    raise TypeError
                charge(getsizeof(key))
                result[key] = copy(item, depth + 1)
        elif kind is list:
            result = [copy(item, depth + 1) for item in x]
        else:
            result = tuple(copy(item, depth + 1) for item in x)
        charge(max(0, getsizeof(result) - size))
        return result

    result = copy(value, 0)
    return result, available - remaining


@dataclass(frozen=True, slots=True, repr=False)
class _Input:
    args: tuple[Any, ...]
    kwargs: dict[str, Any]
    group: str | None
    size: int

    def answered(self, result: Any) -> Case:
        if len(self.args) == 1 and not self.kwargs:
            return Case(self.args[0], result, group=self.group, frequency=1)
        return Case.call(self.args, self.kwargs, expected=result, group=self.group, frequency=1)


_DROPS = ("unsupported", "too_large", "overlap", "failed", "activity_dropped")
type _Verification = Mapping[str, Sequence[Case]] | Sequence[Case]


class Capture[**P, R]:
    """A local one-shot window. Call the wrapper normally, then prepare or cancel."""

    def __init__(
        self,
        function: Callable[P, R],
        *,
        capacity: int,
        max_bytes: int,
        group: str | None,
        space: Space | Mapping[str, Any] | None,
        name: str | None,
        activity: Activity | None,
        project: Project | None,
        alternatives: Mapping[str, Callable[P, R]] | None = None,
    ) -> None:
        if type(capacity) is not int or not 4 <= capacity <= 4096:
            raise ValueError("choose a capacity of 4 to 4096 cases")
        if type(max_bytes) is not int or not 1 <= max_bytes <= 8 << 20:
            raise ValueError("supply a positive byte quota up to 8 MiB")
        if not inspect.isfunction(function):
            raise TypeError("capture a trusted synchronous Python function")
        if activity is not None and type(activity) is not Activity:
            raise TypeError("supply a local Activity meter")
        binding = bind_function(
            function,
            alternatives=alternatives,
            space=space,
            initial=None,
            version=None,
            scorer=None,
        )
        sig = signature(function)
        # An alternative's "method" label selects a callable, not an argument.
        self._knobs = frozenset() if binding.options else frozenset(binding.domain)
        if group is not None and (
            type(group) is not str
            or group not in sig.parameters
            or group in self._knobs
            or sig.parameters[group].kind
            in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        ):
            raise ValueError("group by a declared input argument outside the tuning space")
        if project is not None:
            component, examples = project.bind(function)
            normalize(binding, examples)
            if name is not None and name != component:
                raise ValueError("name differs from the inspected function")
            name = component
        self._name = _label(name if name is not None else function.__name__)
        self._project = project
        self._binding = binding
        self._signature = sig
        # An omitted default and an explicit value can be equivalent only
        # for the incumbent. Unobserved call forms can also select a fallback.
        self._require_form = False
        if binding.options:
            shape = _shape(sig)
            self._require_form = any(
                _shape(signature(fn)) != shape for fn in binding.options.values()
            )
        self._group = group
        self._capacity = capacity
        self._max_bytes = max_bytes
        self._activity = activity or Activity(limit=1)
        self._key = secrets.token_bytes(32)
        self._gate = threading.Lock()
        self._rows: dict[str, Case | _Input] = {}
        self._pending: set[str] = set()
        self._used = 0
        self._state = "open"
        self._collecting = False
        self._collected = False
        self._counts = dict.fromkeys(
            (*_DROPS, "accepted", "duplicates", "overrides", "after_capacity"), 0
        )

    @property
    def activity(self) -> Activity:
        """Aggregate timing for the observed operation, usable with select()."""
        return self._activity

    def __reduce_ex__(self, protocol: SupportsIndex) -> Any:
        raise TypeError("a local capture cannot be serialized or copied")

    def summary(self) -> FrozenMap:
        """Report bounded counts and omissions without displaying any recorded data."""
        with self._gate:
            return FrozenMap(
                dict(
                    **self._counts,
                    state="full"
                    if len(self._rows) == self._capacity and not self._pending
                    else "collected"
                    if self._collected and self._state == "open"
                    else self._state,
                    component=self._name,
                    capacity=self._capacity,
                    max_bytes=self._max_bytes,
                    bytes=self._used,
                    retained=len(self._rows),
                    pending=len(self._pending),
                    dropped=sum(self._counts[k] for k in _DROPS),
                )
            )

    def _clear(self, state: str) -> None:
        self._state = state
        self._rows.clear()
        self._pending.clear()
        self._used = 0
        self._key = b""

    def cancel(self) -> None:
        """Discard retained snapshots. Host calls keep running and late results are ignored."""
        with self._gate:
            if self._state == "prepared":
                raise RuntimeError("the returned trial owns the examples, cancel that trial")
            self._clear("cancelled")

    def _live(self) -> bool:
        try:
            self._binding.live()
        except (ValueError, TypeError, RuntimeError):
            self._clear("changed")
            return False
        return True

    def _family(self, arguments: Mapping[str, Any]) -> str | None:
        if self._group is None:
            return None
        value = arguments[self._group]
        if type(value) is int and value.bit_length() <= 1024:
            return str(value)
        if type(value) is str and value and value.strip() == value:
            return value
        raise ValueError("the group argument must be an integer or normalized text")

    def _verification(self, cases: _Verification | None) -> _Verification | None:
        """Enforce the same family partition on separately supplied host evidence."""
        if cases is None or self._group is None:
            return cases
        remaining = 4096

        def grouped(rows: Sequence[Case]) -> tuple[Case, ...]:
            nonlocal remaining
            if not isinstance(rows, Sequence) or len(rows) > remaining:
                raise ValueError("provide bounded verification panels")
            remaining -= len(rows)
            result = []
            for case in rows:
                if type(case) is not Case:
                    raise TypeError("supply verification Case records")
                args, kwargs = case.arguments()
                call = self._signature.bind(*args, **kwargs)
                call.apply_defaults()
                group = self._family(call.arguments)
                if case.group is not None and case.group != group:
                    raise ValueError("verification group differs from the capture argument")
                result.append(replace(case, group=group))
            return tuple(result)

        if isinstance(cases, Mapping):
            return {k: grouped(rows) for k, rows in cases.items()}
        return grouped(cases)

    def _same_request(
        self,
        row: Case | _Input,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        inputs: dict[str, Any],
    ) -> bool:
        """A shared exposure may represent more than one observable request.

        Both snapshots contain only checked literals. Protocol 2 preserves
        dictionary order, sequence types and numeric representation. Compare
        on demand so no second copy or stable identifier survives the call.
        """
        before, named = row.arguments() if isinstance(row, Case) else (row.args, row.kwargs)
        if self._require_form:
            return marshal.dumps((before, named), 2) == marshal.dumps((args, kwargs), 2)
        prior = self._signature.bind(*before, **named)
        prior.apply_defaults()
        original = {k: v for k, v in prior.arguments.items() if k not in self._knobs}
        return marshal.dumps(original, 2) == marshal.dumps(inputs, 2)

    def _begin(self, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str | None:
        with self._gate:
            if self._state != "open" or self._collected:
                return None
            if len(self._rows) == self._capacity:
                self._counts["overlap" if self._pending else "after_capacity"] += 1
                return None
            if not self._live():
                return None
            try:
                if any(type(k) is not str for k in kwargs):
                    raise TypeError
                supplied = self._signature.bind(*args, **kwargs)
                if any(k in supplied.arguments for k in self._knobs):
                    self._counts["overrides"] += 1
                    return None
                (before, named), size = _snapshot((args, kwargs), self._max_bytes - self._used)
                call = self._signature.bind(*before, **named)
                call.apply_defaults()
                inputs = {k: v for k, v in call.arguments.items() if k not in self._knobs}
                group = self._family(inputs)
                identity = _commit(self._key, "input", _canonical(inputs))
                prior = self._rows.get(identity)
                if prior is not None and not self._same_request(prior, before, named, inputs):
                    # Never test just one spelling while crediting both,
                    # even if the original function returns the same answer.
                    self._clear("conflict")
                    return None
            except _TooLarge:
                self._counts["too_large"] += 1
                return None
            except (TypeError, ValueError, RuntimeError):
                self._counts["unsupported"] += 1
                return None
            if identity in self._pending:
                self._counts["overlap"] += 1
                return None
            if identity not in self._rows:
                # Dict insertion order fixes the chronological split before the host runs.
                self._rows[identity] = _Input(before, named, group, size)
                self._used += size
            self._pending.add(identity)
            return identity

    def _finish(self, identity: str, elapsed: int, failed: bool, value: Any = None) -> None:
        with self._gate:
            if identity not in self._pending or not self._live():
                return
            self._pending.remove(identity)
            if not self._activity.record(self._name, elapsed_ns=elapsed, failed=failed):
                self._counts["activity_dropped"] += 1
            row = self._rows[identity]
            if failed:
                self._counts["failed"] += 1
            elif isinstance(row, Case):
                if not _same(row.expected, value):
                    self._clear("conflict")
                else:
                    self._rows[identity] = replace(row, frequency=(row.frequency or 1) + 1)
                    self._counts["duplicates"] += 1
                return
            else:
                try:
                    answer, size = _snapshot(value, self._max_bytes - self._used)
                except _TooLarge:
                    self._counts["too_large"] += 1
                except (TypeError, ValueError, RuntimeError):
                    self._counts["unsupported"] += 1
                else:
                    self._rows[identity] = row.answered(answer)
                    self._used += size
                    self._counts["accepted"] += 1
                    return
            if isinstance(row, _Input):
                del self._rows[identity]
                self._used -= row.size

    def __call__(self, /, *args: P.args, **kwargs: P.kwargs) -> R:
        """Perform exactly one original call, preserving its result or exception."""
        function = self._binding.function
        with self._gate:
            collecting = self._collecting
        # During explicit collection the profiler observes the underlying
        # callable, including calls through this wrapper, exactly once.
        if collecting:
            return function(*args, **kwargs)
        identity = self._begin(args, kwargs)
        if identity is None:
            return function(*args, **kwargs)
        start = perf_counter_ns()
        try:
            result = function(*args, **kwargs)
        except BaseException:
            self._finish(identity, perf_counter_ns() - start, True)
            raise
        self._finish(identity, perf_counter_ns() - start, False, result)
        return result

    def collect(self, workload: Callable[[], object]) -> FrozenMap:
        """Observe original calls inside one approved synchronous workload.

        The registered project function must have a fixed signature. Only the
        calling thread and outermost calls to this code are admitted. The
        caller is authorizing the complete workload and local data collection.
        """
        from ._collection import collect

        return collect(self, workload)

    def prepare(
        self,
        *,
        objective: Objective | str | None = None,
        measure: Measure | None = None,
        verification: _Verification | None = None,
        impact: ImpactPolicy | None = None,
        route: Route | None = None,
        trials: int = 8,
        budget: Budget | None = None,
        repeats: int | None = None,
        seed: int = 0,
        allow_partial: bool = False,
    ) -> Trial:
        """Hand one quiescent window to native planning, without authorizing replay."""
        # Simple request errors do not require another observation window.
        # Inspect caller-supplied objects outside the capture lock.
        _objective(objective, measure)
        if measure is not None:
            signature(measure).bind(None, None)
        if (impact is None) != (verification is None):
            raise ValueError("supply an impact policy and fresh verification cases together")
        if type(allow_partial) is not bool:
            raise TypeError("supply an explicit partial-window decision")
        with self._gate:
            if self._state == "cancelled":
                raise Cancelled("capture cancelled")
            if self._state != "open" or not self._live():
                raise RuntimeError(f"capture is {self._state}")
            if self._pending or self._collecting:
                raise RuntimeError("wait for outstanding host calls to finish")
            if not allow_partial and any(self._counts[k] for k in _DROPS):
                raise ValueError(
                    "review omitted calls in summary() before allowing a partial window"
                )
            cases = tuple(row for row in self._rows.values() if isinstance(row, Case))
            if len({row.group or key for key, row in zip(self._rows, cases, strict=True)}) < 4:
                raise ValueError("collect at least four distinct input groups")
            omissions = {
                k: self._counts[k]
                for k in (*_DROPS, "after_capacity", "overrides")
                if self._counts[k]
            }
            self._clear("preparing")
        try:
            trial = _prepare(
                self._binding.function,
                cases,
                space=None if self._binding.options else self._binding.domain,
                alternatives={k: fn for k, fn in self._binding.options.items() if k != "current"}
                or None,
                name=self._name,
                objective=objective,
                measure=measure,
                verification=self._verification(verification),
                impact=impact,
                route=route,
                trials=trials,
                budget=budget,
                repeats=repeats,
                seed=seed,
                project=self._project,
            )
            self._binding.live()
        except BaseException:
            with self._gate:
                if self._state == "preparing":
                    self._clear("failed")
            raise
        with self._gate:
            if self._state == "cancelled":
                trial.cancel()
                raise Cancelled("capture cancelled")
            self._state = "prepared"
            plan = FrozenMap({**trial.plan, "capture_omissions": omissions})
            return replace(trial, plan=plan)


def capture[**P, R](
    function: Callable[P, R],
    *,
    capacity: int = 32,
    max_bytes: int = 1 << 20,
    group: str | None = None,
    space: Space | Mapping[str, Any] | None = None,
    name: str | None = None,
    activity: Activity | None = None,
    project: Project | None = None,
    alternatives: Mapping[str, Callable[P, R]] | None = None,
) -> Capture[P, R]:
    """Collect successful calls. Compare either registered substitutes or parameter choices."""
    return Capture(
        function,
        capacity=capacity,
        max_bytes=max_bytes,
        group=group,
        space=space,
        name=name,
        activity=activity,
        project=project,
        alternatives=alternatives,
    )
