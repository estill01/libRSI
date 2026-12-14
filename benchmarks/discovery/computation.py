"""Timed, independently checked numerical and Python application workloads."""

from __future__ import annotations

import difflib
import hashlib
import importlib
import importlib.util
import math
import shutil
import sys
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any

import numpy as np

from librsi.identity import digest

from .applications import Application, Training
from .evidence import Record


def _timed(call: Callable[..., Any], value: Any, rounds: int) -> list[float]:
    for _ in range(8):
        call(value)
    samples = []
    for _ in range(7):
        start = perf_counter_ns()
        for _ in range(rounds):
            call(value)
        samples.append((perf_counter_ns() - start) / rounds)
    return samples


def equivalent(actual: np.ndarray, expected: float, tolerance: int) -> float:
    if actual.shape != (128,) or not np.all(np.isfinite(actual)):
        raise ValueError("invalid kernel output")
    distance = float(np.max(np.abs(actual - expected))) / math.ulp(expected)
    if distance > tolerance:
        raise ValueError("validation reference error exceeds ULP allowance")
    return distance


class Kernel(Application):
    methods = ("base", "vector", "reuse", "dispatch", "compiled")
    expert = ("vector",)
    alternative = ("reuse",)
    design = "compiled"
    routing = "dispatch"

    def __init__(self, training: Training, shared: Any) -> None:
        super().__init__(training, shared)
        # Simultaneous dispatch and output allocation are inside the timed call.
        begin = perf_counter_ns()
        self.impl = {}
        for op in ("expm1", "log1p", "sin", "tanh"):
            scalar = getattr(math, op)
            vector = getattr(np, op)
            # Compile a fixed, trusted Python expression, never user-supplied text.
            fn = eval(
                compile("lambda x: op(x, out=x.copy())", "<kernel>", "eval"),
                {"__builtins__": {}, "op": vector},
            )
            self.impl[op] = scalar, vector, fn
        self.preparation["compile_ns"] = perf_counter_ns() - begin

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        op, value, expected, tolerance = item
        scalar, vector, compiled = self.impl[op]
        values = np.full(128, value)
        buffer = np.empty_like(values)
        actions = {
            "base": lambda arr: np.array(list(map(scalar, arr))),
            "vector": vector,
            "reuse": lambda arr: vector(arr, out=buffer),
            "dispatch": lambda arr: vector(arr, out=buffer) if arr.size >= 64 else vector(arr),
            "compiled": compiled,
        }
        execute = actions[method]
        distance = equivalent(execute(values), expected, tolerance)
        samples = _timed(execute, values, 16)
        return dict(
            score=5000 / (5000 + median(samples)),
            samples_ns=samples,
            operation=op,
            ulp=distance,
            tolerance=tolerance,
            scalar_operations=128,
            vector_calls=int(method != "base"),
        )


def patch(code: str, method: str) -> str:
    if method == "base":
        return code
    if method == "fast":
        marker = "    # Ensure all ``.`` and ``_`` are ``-``"
        if code.count(marker) != 1:
            raise ValueError("unsupported release")
        return code.replace(
            marker, "    if name.isalnum():\n        return name.lower()\n" + marker
        )
    if method == "broken":
        return code + "\ndef canonicalize_name(name, *, validate=False):\n    return name.lower()\n"
    if method not in ("small", "cache", "route"):
        raise ValueError("unregistered transformation")
    capacity = 16 if method == "small" else 256
    cached = f"""
from functools import lru_cache
_uncached = canonicalize_name
_cached = lru_cache(maxsize={capacity})(canonicalize_name)
"""
    if method == "route":
        return (
            code
            + cached
            + """
def canonicalize_name(name, *, validate=False):
    if validate or len(name)>64:
        return _uncached(name, validate=validate)
    return _cached(name)
"""
        )
    return code + cached + "canonicalize_name = _cached\n"


def build(method: str) -> tuple[Callable[..., str], Record]:
    """Apply a bounded transformation to a new copy of the trusted pinned package."""
    import packaging

    source = Path(packaging.__file__).parent
    if packaging.__version__ != "26.4":
        raise ValueError("needs pinned packaging release")
    original = (source / "utils.py").read_text(encoding="utf8")
    edited = patch(original, method)
    fragment = "".join(difflib.unified_diff(original.splitlines(True), edited.splitlines(True)))
    with TemporaryDirectory() as work:
        directory = Path(work) / "candidate"
        shutil.copytree(source, directory, ignore=shutil.ignore_patterns("__pycache__"))
        (directory / "utils.py").write_text(edited, encoding="utf8")
        name = "_discovery_" + digest(work)
        spec = importlib.util.spec_from_file_location(name, directory / "__init__.py")
        if spec is None or spec.loader is None:
            raise ImportError("cannot import isolated build")
        try:
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded = importlib.import_module(name + ".utils")
            call = loaded.canonicalize_name
            check_package(call)
        finally:
            for module_name in tuple(sys.modules):
                if module_name == name or module_name.startswith(name + "."):
                    sys.modules.pop(module_name)
    return call, dict(
        artifact=hashlib.sha256(edited.encode()).hexdigest(),
        patch=digest(fragment),
        source=hashlib.sha256(original.encode()).hexdigest(),
    )


def check_package(function: Callable[..., str]) -> None:
    from packaging.utils import InvalidName, canonicalize_name

    for query in (
        "A__B...C",
        "a_",
        "UPPER",
        "a..b",
        "",
        "A B",
        "Ärger",
        "a" + "x" * 100,
        "mixed-._-Case",
    ):
        for validate in (True, False):
            try:
                expected = canonicalize_name(query, validate=validate)
            except InvalidName:
                try:
                    function(query, validate=validate)
                except ValueError as exc:
                    if type(exc).__name__ == "InvalidName":
                        continue
                raise ValueError("change omitted validation") from None
            if function(query, validate=validate) != expected:
                raise ValueError("change altered required behavior")


class Software(Application):
    methods = ("base", "fast", "small", "cache", "route")
    expert = ("base",)
    alternative = ("cache",)
    design = "cache"
    routing = "route"

    def __init__(self, training: Training, shared: Any) -> None:
        super().__init__(training, shared)
        self.calls: dict[str, Callable[..., str]] = {}
        self.preparation["builds"] = {}

    def prepare(self, method: str) -> None:
        if method not in self.calls:
            begin = perf_counter_ns()
            call, record = build(method)
            self.calls[method] = call
            self.preparation["builds"][method] = {**record, "elapsed_ns": perf_counter_ns() - begin}

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        from packaging.utils import canonicalize_name

        call = self.calls[method]
        begin = perf_counter_ns()
        actual = call(item)
        cold_ns = perf_counter_ns() - begin
        if actual != canonicalize_name(item):
            raise ValueError("functional regression")
        samples = _timed(call, item, 256)
        own = not tracemalloc.is_tracing()
        if own:
            tracemalloc.start()
        try:
            # A separate allocation probe includes a cold key and a warm hit.
            before = tracemalloc.get_traced_memory()[0]
            call(item.upper())
            call(item)
            peak = max(0, tracemalloc.get_traced_memory()[1] - before)
        finally:
            if own:
                tracemalloc.stop()
        ns = median(samples)
        return dict(
            score=300 / (300 + ns),
            samples_ns=samples,
            throughput=1e9 / ns,
            peak_python_bytes=peak,
            cold_ns=cold_ns,
        )
