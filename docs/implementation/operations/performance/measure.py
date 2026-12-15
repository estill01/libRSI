"""Bounded, paired SQLite runtime measurements. See README.md for the method."""

from __future__ import annotations

import cProfile
import gc
import hashlib
import io
import json
import platform
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import tracemalloc
import zlib
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[4]
BASE = "7239c3597fcf3160ccda9140d069887c50f53dbe"
MODULES = ("records.py", "runtime/records.py", "runtime/engine.py", "runtime/sqlite.py")
CASES = {"short": (4, False), "long": (64, False), "compressed": (64, True)}
TIMED, TRACED = 6, 2


def _trace(lib, count):
    run = lib.Run(
        run_id="meter",
        intent=lib.Goal(statement="Calibrate offset").ref,
        budget=lib.RunBudget(max_actions=count, resource_limits={"tokens": 5 * count}),
    )
    update = lib.RuntimeEngine.start(run)
    steps = [update.transition]
    for index in range(count):
        action = lib.Action(
            run=run.ref, action_id=str(index), kind="measure", budget_reservation={"tokens": 5}
        )
        request = lib.RuntimeEngine.request(update.state, action)
        update = lib.RuntimeEngine.submit(
            request.state,
            lib.ActionResult(
                action=action,
                disposition="succeeded",
                resource_usage={"tokens": 5},
                payload={"offset": index % 7 - 3, "samples": list(range(index, index + 16))},
            ),
        )
        steps.extend((request.transition, update.transition))
    return steps


def _measure(operation, traced):
    gc.collect()
    if traced:
        tracemalloc.start()
        try:
            result = operation()
            return result, {"peak_bytes": tracemalloc.get_traced_memory()[1]}
        finally:
            tracemalloc.stop()
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    result = operation()
    used = time.process_time_ns() - cpu
    elapsed = time.perf_counter_ns() - start
    return result, {"cpu_us": round(used / 1000), "wall_us": round(elapsed / 1000)}


def _reopen(lib, path):
    with lib.SQLiteRuntimeStore(path) as store:
        return store.resume("meter")


def _profile(lib, steps):
    """Probe deterministic replay and retained projection text outside timing."""
    from librsi.runtime.sqlite import _RecordCodec

    profiler = cProfile.Profile()
    trace = profiler.runcall(
        lib.RuntimeEngine.replay_trace, steps[0].next_state.run, tuple(s.event for s in steps)
    )
    reference = lib.RecordRef.from_record.__func__.__code__
    calls = next(row.callcount for row in profiler.getstats() if row.code is reference)
    codec = _RecordCodec()
    for item in trace:
        codec.serialize(item.next_state)
        codec.serialize(item)
    projections = [
        text
        for record, text in codec._encoded.values()
        if isinstance(record, (lib.RunState, lib.Transition))
    ]
    last = getattr(codec, "_last_state", None)
    if last is not None:
        projections.append(last[1])
    return {
        "reference_calls": calls,
        "held_projection_bytes": sum(len(text.encode()) for text in projections),
    }


def _sample(lib, path, count, compress, traced, reopen):
    metrics = {}
    if reopen:
        state, metrics["reopen"] = _measure(lambda: _reopen(lib, path), traced)
    else:
        steps = _trace(lib, count)
        with lib.SQLiteRuntimeStore(path, compress=compress) as store:
            prefix, metrics["batch"] = _measure(lambda: store.append_batch(steps[:-1]), traced)
            assert prefix == steps[-2].next_state and len(prefix.pending_actions) == 1
            paid, metrics["append"] = _measure(lambda: store.append(steps[-1]), traced)
            view, metrics["status"] = _measure(
                lambda: lib.RuntimeEngine.step(store.load("meter")), traced
            )
            state = view.state
            assert state == paid == steps[-1].next_state and not view.actions
        if traced and not compress:
            metrics["profile"] = _profile(lib, steps)
    assert state.status == "active" and state.sequence == count * 2
    assert len(state.results) == count and state.exact_resource_usage == {"tokens": 5 * count}
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "metrics": metrics,
        "events": state.sequence + 1,
        "state_root": state.root,
        "db_bytes": path.stat().st_size,
        "db_sha256": digest,
    }


def _worker(source, folder, phase, operation):
    sys.path.insert(0, source)
    import librsi

    assert Path(librsi.__file__).resolve().parent == Path(source) / "librsi"
    return {
        key: _sample(
            librsi, Path(folder) / key, count, compress, phase == "trace", operation == "read"
        )
        for key, (count, compress) in CASES.items()
    }


def _sources(folder):
    archive = subprocess.check_output(["git", "archive", BASE, "src/librsi"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder / "before", filter="data")
    sources = {key: folder / key / "src" for key in ("before", "after")}
    shutil.copytree(sources["before"], sources["after"])
    for module in MODULES:
        shutil.copyfile(ROOT / "src/librsi" / module, sources["after"] / "librsi" / module)
    return sources


def _measure_pair(source, phase, report, version):
    with tempfile.TemporaryDirectory() as folder:
        for operation in ("write", "read"):
            command = [sys.executable, "-IB", str(SCRIPT), str(source), folder, phase, operation]
            rows = json.loads(subprocess.check_output(command, timeout=120))
            for case, row in rows.items():
                metrics = row.pop("metrics")
                if report["histories"].setdefault(case, row) != row:
                    raise ValueError(f"State or database divergence for {case}")
                for name, readings in metrics.items():
                    series = report["samples"].setdefault(f"{case}.{name}", {})
                    for unit, value in readings.items():
                        series.setdefault(unit, {"before": [], "after": []})[version].append(value)


def paired():
    report: dict[str, Any] = {
        "baseline": BASE,
        "script_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
        "python": platform.python_version(),
        "os": platform.system(),
        "machine": platform.machine(),
        "sqlite": sqlite3.sqlite_version,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "histories": {},
        "samples": {},
    }
    with tempfile.TemporaryDirectory() as folder:
        sources = _sources(Path(folder))
        report["overlay_sha256"] = {
            name: hashlib.sha256((sources["after"] / "librsi" / name).read_bytes()).hexdigest()
            for name in MODULES
        }
        for phase, repetitions in (("time", TIMED), ("trace", TRACED)):
            for index in range(repetitions):
                for version in tuple(sources) if index % 2 == 0 else reversed(sources):
                    _measure_pair(sources[version], phase, report, version)
    for series in report["samples"].values():
        for readings in series.values():
            pairs = zip(readings["before"], readings["after"], strict=True)
            delta = statistics.median(100 * (after / before - 1) for before, after in pairs)
            readings["median_paired_change_pct"] = round(delta, 1)
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so measurement assertions stay enabled")
    if len(sys.argv) == 1:
        print(json.dumps(paired(), indent=2, sort_keys=True))
    else:
        print(json.dumps(_worker(*sys.argv[1:])))
