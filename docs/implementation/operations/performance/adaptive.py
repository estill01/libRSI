"""Measure a sealed AdaptiveLoop pass with application and raw runtime readers."""

from __future__ import annotations

import hashlib
import io
import json
import platform
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import zlib
from contextlib import closing
from pathlib import Path

SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parent))
import measure  # noqa: E402

FIXTURES = ("tests/__init__.py", "tests/learning_store_support.py", "tests/test_adaptive_loop.py")


def _read(source, fixture, folder, mode, encoding):
    sys.path[:0] = [source, fixture]
    import librsi as lib
    from tests import test_adaptive_loop as sample

    assert Path(lib.__file__).resolve().parent == Path(source) / "librsi"
    assert Path(sample.__file__).resolve() == Path(fixture) / FIXTURES[-1]
    adapter, proposer, reviewer = sample.Ideas(), sample.Proposer(), sample.Reviewer()

    def owner():
        with lib.LocalLearningStore(
            folder,
            profile_id="ideas",
            initial_configuration={"offsets": [1]},
            compress=mode == "prepare" and encoding == "compressed",
        ) as store:
            loop = sample.loop(store, adapter=adapter, proposer=proposer, reviewer=reviewer)
            if mode == "prepare":
                for case in sample.TRAIN:
                    loop.run_task(case)
                result = loop.learn("pass-1", shadow_cases=sample.SHADOW, activate=True)
            else:
                (attempt,) = loop.history(limit=1)
                result = attempt.result
            assert result and result.adopted and result.strategy_after == store.active
            return {
                "disposition": result.disposition,
                "native": result.native.root,
                "strategy": result.strategy_after.root,
            }

    if mode == "prepare":
        result = owner()
        return {"result": result, "calls": [len(p.calls) for p in (adapter, proposer, reviewer)]}

    file = Path(folder) / "runtime.sqlite"
    with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
        keys = db.execute(
            "SELECT run_id,count(*) FROM runtime_events GROUP BY run_id ORDER BY run_id"
        ).fetchall()

    def histories():
        with lib.SQLiteRuntimeStore(file) as store:
            roots = {}
            for key, size in keys:
                state = store.resume(key)
                assert state is not None
                assert state.sequence + 1 == size and state.status == "completed"
                roots[key] = state.root
            return roots

    roots, replay = measure._measure(histories, mode == "trace")
    result, history = measure._measure(owner, mode == "trace")
    assert not (adapter.calls or reviewer.calls or proposer.calls)
    return {"result": result, "roots": roots, "metrics": {"sqlite": replay, "history": history}}


def _digest(folder):
    seal = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            seal.update(path.relative_to(folder).as_posix().encode())
            seal.update(hashlib.sha256(path.read_bytes()).digest())
    return seal.hexdigest()


def _compare(sources, tests, folder):
    def worker(version, mode):
        command = [
            sys.executable,
            "-IB",
            SCRIPT,
            sources[version],
            tests,
            folder,
            mode,
            folder.name,
        ]
        return json.loads(subprocess.check_output(command, timeout=150))

    report = worker("before", "prepare")
    seal = _digest(folder)
    file = folder / "runtime.sqlite"
    with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
        counts = dict(db.execute("SELECT run_id,count(*) FROM runtime_events GROUP BY run_id"))
    report.update(
        sqlite_bytes=file.stat().st_size,
        artifact_bytes=sum(
            path.stat().st_size for path in (folder / "artifacts").rglob("*") if path.is_file()
        ),
        events=counts,
        profile_sha256=seal,
    )
    for mode, reps in (("time", 4), ("trace", 2)):
        for index in range(reps):
            for version in tuple(sources) if index % 2 == 0 else reversed(sources):
                row = worker(version, mode)
                assert row["result"] == report["result"] and _digest(folder) == seal
                assert report.setdefault("roots", row["roots"]) == row["roots"]
                samples = report.setdefault("samples", {})
                for operation, readings in row["metrics"].items():
                    series = samples.setdefault(operation, {})
                    for unit, value in readings.items():
                        series.setdefault(unit, {"before": [], "after": []})[version].append(value)
    return report


def run(directory):
    sources = measure._sources(directory)
    tests = directory / "fixtures"
    archive = subprocess.check_output(["git", "archive", measure.BASE, *FIXTURES], cwd=measure.ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(tests, filter="data")
    profiles = {key: _compare(sources, tests, directory / key) for key in ("plain", "compressed")}
    plain, compressed = profiles["plain"], profiles["compressed"]
    for key in ("events", "calls"):
        assert plain[key] == compressed[key]
    for key in ("strategy", "disposition"):
        assert plain["result"][key] == compressed["result"][key]
    return {
        "profiles": profiles,
        "baseline": measure.BASE,
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "machine": platform.machine(),
        "os": platform.system(),
        "script_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
        "measure_sha256": hashlib.sha256(measure.SCRIPT.read_bytes()).hexdigest(),
        "overlay_sha256": {
            name: hashlib.sha256((sources["after"] / "librsi" / name).read_bytes()).hexdigest()
            for name in measure.MODULES
        },
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so measurement assertions stay enabled")
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(run(Path(folder)), sort_keys=True, indent=2))
    else:
        print(json.dumps(_read(*sys.argv[1:])))
