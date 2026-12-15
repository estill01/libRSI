"""Observe one explicitly approved Python operation, without replacing the function."""

from __future__ import annotations

import inspect
import sys
import threading
from collections.abc import Callable, Mapping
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

    def enter(self, code: CodeType, offset: int) -> None:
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
            frame = sys._getframe(1)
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
    _validate_workload(workload)
    project = window._project
    if project is None:
        raise ValueError("collect requires a function bound to an inspected project")
    project.check()
    calls = _Calls(window)
    with window._gate:
        if window._state != "open" or not window._live():
            raise RuntimeError("collect requires an open window with the original function")
        if (
            window._collected
            or window._collecting
            or window._pending
            or any(window._counts.values())
        ):
            raise RuntimeError("use a fresh window for collection")
        window._collecting = True
    events = monitoring.events
    try:
        _monitor(
            workload,
            {
                events.PY_START: calls.enter,
                events.PY_RETURN: calls.leave,
                events.PY_UNWIND: calls.unwind,
            },
            f"libRSI.capture.{id(calls)}",
            code=calls.code,
        )
        project.check()
        if calls.failed or calls.depth or calls.pending is not None:
            raise ValueError("incomplete collection, check registration and frame access")
        with window._gate:
            if window._state == "cancelled":
                raise Cancelled("capture cancelled")
            if window._state not in ("open", "conflict") or not window._live():
                raise ValueError("the function changed during collection")
    except BaseException:
        window.cancel()
        raise
    finally:
        with window._gate:
            window._collecting = False
            window._collected = True
    return window.summary()
