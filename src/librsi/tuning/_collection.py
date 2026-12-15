"""Observe explicitly approved Python operations without replacing them."""

from __future__ import annotations

import inspect
import sys
import threading
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from sys import monitoring
from time import perf_counter_ns
from types import CodeType
from typing import Any

from ..identity import FrozenMap
from ..resources import Cancelled
from ._binding import _shape, signature
from .capturing import Capture
from .profiling import _monitor, _validate_workload
from .study import _same


def _fixed(function: Callable[..., Any], sig: inspect.Signature) -> bool:
    # No inferred *args/**kwargs packing, wrapper-specific signatures or cell state.
    return (
        inspect.isfunction(function)
        and not function.__closure__
        and not hasattr(function, "__wrapped__")
        and not hasattr(function, "__signature__")
        and all(p.kind not in (p.VAR_KEYWORD, p.VAR_POSITIONAL) for p in sig.parameters.values())
    )


class _Calls:
    def __init__(self, window: Capture[..., Any]) -> None:
        self.window = window
        function = window._binding.function
        if not _fixed(function, window._signature):
            raise ValueError("automatic collection needs a fixed, plain function signature")
        if window._binding.options:
            # Frames contain bound values, including default arguments.
            # They lose whether callers used keywords or omitted a default.
            shape = _shape(window._signature)
            if any(
                _shape(signature(variant)) != shape for variant in window._binding.options.values()
            ):
                raise ValueError("automatic collection requires matching substitute signatures")
        self.code = function.__code__
        self.namespace = function.__globals__
        self.thread = threading.get_ident()
        self.depth = 0
        self.failed = False
        self.pending: str | None = None
        self.start = 0
        self.positional = []
        self.named = []
        self.knobs = {}
        for name, p in window._signature.parameters.items():
            if name in window._knobs:
                if p.kind != p.KEYWORD_ONLY or p.default is p.empty:
                    raise ValueError("collect only controls with keyword-only defaults")
                self.knobs[name] = p.default
            elif p.kind == p.KEYWORD_ONLY:
                self.named.append(name)
            else:
                self.positional.append(name)

    def _admit(self, values: Mapping[str, Any]) -> str | None:
        if any(not _same(v, values[k]) for k, v in self.knobs.items()):
            with self.window._gate:
                self.window._counts["overrides"] += 1
            return None
        args = tuple(values[k] for k in self.positional)
        kwargs = {k: values[k] for k in self.named}
        return self.window._begin(args, kwargs)

    def enter(self, code: CodeType, offset: int, *, caller: int = 1) -> None:
        if code is not self.code or threading.get_ident() != self.thread:
            return
        self.depth += 1
        if self.depth > 1 or self.failed:
            return
        with self.window._gate:
            if self.window._state != "open":
                return
            if len(self.window._rows) >= self.window._capacity:
                self.window._counts["after_capacity"] += 1
                return
        try:
            # Read only the declared parameters of this exact registered code at
            # entry. Never store a frame or its locals mapping, even temporarily
            # in the capture window. A host may forbid frame access.
            frame = sys._getframe(caller)
            if frame.f_code is not code or frame.f_globals is not self.namespace:
                self.failed = True
                return
            self.pending = self._admit(frame.f_locals)
            self.start = perf_counter_ns()
        except Exception:
            # An instrumentation failure must not replace an application call.
            self.failed = True

    def leave(self, code: CodeType, offset: int, value: Any, *, failed: bool = False) -> None:
        if code is not self.code or threading.get_ident() != self.thread:
            return
        self.depth -= 1
        if self.depth < 0:
            self.failed = True
        if self.depth or self.pending is None:
            return
        token, self.pending = self.pending, None
        try:
            self.window._finish(token, perf_counter_ns() - self.start, failed, value)
        except Exception:
            self.failed = True

    def unwind(self, code: CodeType, offset: int, value: BaseException) -> None:
        self.leave(code, offset, None, failed=True)


def collect(window: Capture[..., Any], workload: Callable[[], object]) -> FrozenMap:
    collect_windows((window,), workload)
    return window.summary()


def collect_windows(windows: tuple[Capture[..., Any], ...], workload: Callable[[], object]) -> None:
    """Open all windows before the first event and close them before any can prepare."""
    _validate_workload(workload)
    if not windows:
        raise ValueError("supply at least one capture window")
    project = windows[0]._project
    if project is None or any(w._project is not project for w in windows):
        raise ValueError("collect requires a function bound to an inspected project")
    project.check()
    targets = tuple(_Calls(w) for w in windows)
    by_code = {id(c.code): c for c in targets}
    if len(by_code) != len(windows):
        raise ValueError("register distinct function code objects")
    ordered = sorted(windows, key=id)

    def enter(code: CodeType, offset: int) -> None:
        if (calls := by_code.get(id(code))) is not None:
            calls.enter(code, offset, caller=2)

    def leave(code: CodeType, offset: int, value: Any) -> None:
        if (calls := by_code.get(id(code))) is not None:
            calls.leave(code, offset, value)

    def unwind(code: CodeType, offset: int, value: BaseException) -> None:
        if (calls := by_code.get(id(code))) is not None:
            calls.unwind(code, offset, value)

    events = monitoring.events
    first = targets[0]
    single = len(windows) == 1
    callbacks: dict[int, Callable[..., None]] = {
        events.PY_START: first.enter if single else enter,
        events.PY_RETURN: first.leave if single else leave,
        events.PY_UNWIND: first.unwind if single else unwind,
    }
    with ExitStack() as gates:
        for w in ordered:
            gates.enter_context(w._gate)
            if w._state != "open" or not w._live():
                raise RuntimeError("collect requires an open window with the original function")
            if w._collected or w._collecting or w._pending or any(w._counts.values()):
                raise RuntimeError("use a fresh window for collection")
        for w in windows:
            w._collecting = True
    try:
        _monitor(
            workload,
            callbacks,
            f"libRSI.capture.{id(first)}",
            code=first.code if single else tuple(c.code for c in targets),
        )
        project.check()
        if any(c.failed or c.depth or c.pending is not None for c in targets):
            raise ValueError("incomplete collection, check registration and frame access")
        with ExitStack() as gates:
            for w in ordered:
                gates.enter_context(w._gate)
                if w._state == "cancelled":
                    raise Cancelled("capture cancelled")
                if w._state not in ("open", "conflict") or not w._live():
                    raise ValueError("the function changed during collection")
    except BaseException:
        for w in windows:
            w.cancel()
        raise
    finally:
        with ExitStack() as gates:
            for w in ordered:
                gates.enter_context(w._gate)
                w._collecting = False
                w._collected = True
