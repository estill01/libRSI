"""Paired fresh-process measurements of one complete, interrupted AdaptiveLoop application."""

from __future__ import annotations

import argparse
import hashlib
import io
import itertools
import json
import platform
import resource
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib
from contextlib import contextmanager
from pathlib import Path

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[4]
sys.path.insert(0, str(SCRIPT.parent))
import adaptive  # noqa: E402
import measure  # noqa: E402

BASE = "5f900229e91d60076b87a700293f32b1db55aae3"
MODULES = ("identity.py", "records.py")
EXAMPLE = ROOT / "examples/adaptive_strategy.py"
REPS = 4


def seal(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample(source, folder, mode):
    sys.path[:0] = [str(source), str(EXAMPLE.parent)]
    import adaptive_strategy as app

    import librsi
    from librsi.facade import learning_telemetry
    from librsi.observatory.native import Native

    assert Path(app.__file__).resolve() == EXAMPLE
    assert Path(librsi.__file__).resolve().parent == source / "librsi"
    # Metadata clocks have no authority over resources. Use reproducible
    # readings there so a single changed byte elsewhere is observable.
    # Both external clocks below and measure._measure remain real.
    learning_telemetry.perf_counter = itertools.count(100.0, 0.001).__next__
    learning_telemetry.process_time = itertools.count(80.0, 0.0005).__next__
    store = app.LocalLearningStore
    times = {}

    # The application already opens a fresh handle for each phase. Observe
    # those blocks including close, without changing their inputs or results.
    stages = iter(("collect_to_pause", "resume_to_decision", "next_use"))

    @contextmanager
    def timed(*a, **kw):
        key = next(stages)
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        with store(*a, **kw) as owner:
            yield owner
        times[key] = dict(
            cpu_us=round((time.process_time_ns() - cpu) / 1000),
            wall_us=round((time.perf_counter_ns() - start) / 1000),
        )

    app.LocalLearningStore = timed
    summary, times["application"] = measure._measure(
        lambda: app.run_demo(folder, compress=mode == "compressed"), False
    )
    assert next(stages, None) is None
    assert summary["resumed_saved_pass"] and summary["native_disposition"] == "verified"
    assert summary["next_task_strategy_root"] == summary["active_root"] != summary["baseline_root"]
    assert summary["next_task_error"] == 0
    frozen = adaptive._digest(folder)
    size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())

    def inspect():
        reader = Native(folder)
        (journal,) = [j for j in reader.view()["journals"] if j["kind"] == "learning"]
        return reader, reader.read(journal["id"])

    (reader, run), times["first_view"] = measure._measure(inspect, False)
    revisited, times["warm_view"] = measure._measure(lambda: reader.read(run["id"]), False)
    assert run == revisited and frozen == adaptive._digest(folder)
    assert run["usage"] == {"adapter_calls": 18}
    decision = run["events"][-1]["evidence"]["decision"]
    assert decision["result_root"] == summary["native_result_root"] and not decision["pending"]
    events = [{k: v for k, v in e.items() if k != "at"} for e in run["events"]]
    return dict(
        timings=times,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        summary=summary,
        steps=len(events),
        usage=run["usage"],
        profile_sha256=frozen,
        profile_bytes=size,
        steps_sha256=hashlib.sha256(json.dumps(events, sort_keys=True).encode()).hexdigest(),
    )


def collect(directory):
    before = directory / "before"
    after = directory / "after"
    archive = subprocess.check_output(["git", "archive", BASE, "src/librsi"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(before, filter="data")
    shutil.copytree(before, after)
    for name in MODULES:
        shutil.copyfile(ROOT / "src/librsi" / name, after / "src/librsi" / name)

    profiles = {}
    for mode in ("plain", "compressed"):
        rows = []
        for n in range(REPS):
            order = ["before", "after"]
            if n % 2:
                order.reverse()
            for option in order:
                target = directory / "profile"
                cmd = [
                    sys.executable,
                    "-IB",
                    SCRIPT,
                    "--worker",
                    directory / option / "src",
                    target,
                    mode,
                ]
                print(mode, n + 1, option, file=sys.stderr, flush=True)
                data = json.loads(subprocess.check_output(cmd, timeout=120))
                # The same absolute path is part of each artifact's URI.
                with tempfile.TemporaryDirectory(dir=directory) as tmp:
                    target.rename(Path(tmp) / "finished")
                rows.append(
                    dict(
                        pair=n + 1,
                        version=option,
                        timings=data.pop("timings"),
                        peak_kib=data.pop("peak_kib"),
                    )
                )
                assert profiles.setdefault(mode, data) == data, (
                    "Different saved bytes, application result or visible evidence"
                )
        profiles[mode]["samples"] = rows
    for key in ("summary", "steps", "usage", "steps_sha256"):
        assert profiles["plain"][key] == profiles["compressed"][key], key
    return dict(
        schema="librsi.learning-measurement/v1",
        baseline=BASE,
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        zlib=zlib.ZLIB_RUNTIME_VERSION,
        machine=platform.machine(),
        os=platform.system(),
        pairs=REPS,
        inputs={
            str(p.relative_to(ROOT)): seal(p)
            for p in (
                SCRIPT,
                measure.SCRIPT,
                adaptive.SCRIPT,
                EXAMPLE,
                *(ROOT / "src/librsi" / name for name in MODULES),
            )
        },
        profiles=profiles,
    )


def review(result):
    assert result["baseline"] == BASE and result["pairs"] == REPS
    assert result["schema"] == "librsi.learning-measurement/v1"
    expected = (
        SCRIPT,
        measure.SCRIPT,
        adaptive.SCRIPT,
        EXAMPLE,
        *(ROOT / "src/librsi" / name for name in MODULES),
    )
    assert result["inputs"] == {str(p.relative_to(ROOT)): seal(p) for p in expected}
    for mode in ("plain", "compressed"):
        profile = result["profiles"][mode]
        samples = profile["samples"]
        assert len(samples) == 2 * REPS
        assert [s["version"] for s in samples] == ["before", "after", "after", "before"] * (
            REPS // 2
        )
        assert [s["pair"] for s in samples] == [i + 1 for i in range(REPS) for _ in range(2)]
        assert (
            profile["usage"] == {"adapter_calls": 18} and profile["summary"]["resumed_saved_pass"]
        )
        print(mode, profile["profile_bytes"], "bytes")
        for field in (*samples[0]["timings"], "peak_kib"):
            for stat in ("peak_kib",) if field == "peak_kib" else ("cpu_us", "wall_us"):
                values = [
                    [
                        row[stat] if field == "peak_kib" else row["timings"][field][stat]
                        for row in samples
                        if row["version"] == arm
                    ]
                    for arm in ("before", "after")
                ]
                assert all(n > 0 for series in values for n in series)
                ratios = [b / a for a, b in zip(*values, strict=True)]
                print(
                    field,
                    stat,
                    *(statistics.median(s) for s in values),
                    f"{(statistics.median(ratios) - 1):+.1%}",
                    sum(r < 1 for r in ratios),
                    "lower",
                )
    for key in ("summary", "steps", "usage", "steps_sha256"):
        assert result["profiles"]["plain"][key] == result["profiles"]["compressed"][key]


if __name__ == "__main__":
    if not __debug__ or platform.system() != "Linux":
        raise RuntimeError("Use Linux without -O for process peak KiB and active checks")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=3, help=argparse.SUPPRESS)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.worker:
        src, folder, encoding = args.worker
        print(json.dumps(sample(Path(src), Path(folder), encoding)))
    elif args.check:
        review(json.loads(args.check.read_bytes()))
    else:
        with tempfile.TemporaryDirectory() as name:
            print(json.dumps(collect(Path(name)), indent=2, sort_keys=True))
