"""Compare initial, repeated and one-changed-run Observatory history polls."""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parent))
import measure  # noqa: E402

BASE = "10e201b9e7e79245100bfc8bd3743e4b7d5dc62b"
MODULE = "observatory/journal.py"
CASES = {"single": (1, 8), "active": (24, 48), "paged": (108, 6)}


def _prepare(folder, runs, length):
    from librsi.observatory.contracts import digest
    from librsi.observatory.journal import Journal

    writer = Journal(folder / "live", "live")
    plan = dict(objective="Measure sensor noise", limits={"tokens": 50, "evaluations": length})
    for index in range(runs):
        key, _ = writer.submit(plan, str(index), digest([plan, None]))
        writer.append(
            key, dict(kind="stage", title="Start", detail="", usage={"tokens": 0}), state="running"
        )
        for n in range(1, length - 2):
            writer.append(
                key,
                dict(
                    kind="finding" if n % 7 == 0 else "experiment",
                    title=f"Compare offset {n}",
                    detail="Reference and candidate on the same observation window",
                    evidence={"observed": list(range(n, n + 48))},
                    usage={"evaluations": n},
                ),
            )
        if index == runs - 1:
            writer.append(
                key,
                dict(
                    kind="routing",
                    title="Request",
                    detail="",
                    source="Connections",
                    evidence={"schema": "librsi.model-request/v1", "status": "pending"},
                    usage={"model_calls": 1},
                ),
            )
        else:
            writer.append(
                key,
                dict(kind="result", title="Keep", detail="", outcome={"decision": "hold"}),
                state="completed",
            )
    shutil.copyfile(writer.file, folder / "initial")
    writer.append(
        key,
        dict(
            kind="routing",
            title="Response",
            detail="",
            source="Connections",
            evidence={"schema": "librsi.model-request/v1", "status": "settled"},
            usage={"tokens": 13},
        ),
    )
    shutil.copyfile(writer.file, folder / "updated")


def _sample(folder, count, length, candidate, traced):
    from librsi.observatory import Observatory
    from librsi.observatory.contracts import digest

    metrics = {}
    with tempfile.TemporaryDirectory() as workspace:
        file = Path(workspace) / "live/activity.sqlite3"
        file.parent.mkdir()
        shutil.copyfile(folder / "initial", file)
        with Observatory(Path(workspace), readonly=True) as station:

            def poll():
                return station.history(mode="live")

            initial, metrics["first"] = measure._measure(poll, traced)
            repeated, metrics["unchanged"] = measure._measure(poll, traced)
            assert repeated == initial and len(initial) == min(100, count)
            assert all(item["seq"] == length for item in initial)
            assert file.read_bytes() == (folder / "initial").read_bytes()
            retained = getattr(station._journals["live"], "_summary_size", 0)
            # Connections are closed between requests. Substitute one exact
            # post-append image so every arm sees the same new timestamp.
            shutil.copyfile(folder / "updated", file)
            changed, metrics["changed"] = measure._measure(poll, traced)
            assert changed[1:] == initial[1:] and changed[0]["seq"] == length + 1
            older = station.history(mode="live", before=changed[-1]["cursor"])
            assert len(older) == count - len(initial)
            assert len({row["id"] for row in (*changed, *older)}) == count
            full = station.read(changed[0]["id"])
            if candidate:
                assert initial[0]["unconfirmed_model_use"]
                assert initial[0]["usage"] == {
                    "tokens": 0,
                    "evaluations": length - 3,
                    "model_calls": 1,
                }
                assert "unconfirmed_model_use" not in changed[0]
                assert changed[0]["usage"] == full["usage"] == {**initial[0]["usage"], "tokens": 13}
            assert file.read_bytes() == (folder / "updated").read_bytes()

    # Compare the entire historical response shape except the two new fields.
    common = [
        {k: v for k, v in row.items() if k not in {"usage", "unconfirmed_model_use"}}
        for row in (*initial, *changed, *older)
    ]
    return dict(
        metrics=metrics,
        retained=retained,
        common=digest(common),
        rows=len(initial),
        selected_events=length * len(initial),
        older=len(older),
    )


def _worker(path, folder, version, phase):
    sys.path.insert(0, path)
    import librsi

    assert Path(librsi.__file__).resolve().parent == Path(path) / "librsi"
    results = {}
    for key, (count, length) in CASES.items():
        case = Path(folder) / key
        if phase == "prepare":
            _prepare(case, count, length)
        else:
            results[key] = _sample(case, count, length, version == "after", phase == "trace")
    return results


def run(folder):
    # The frozen runtime benchmark names four files. Pin just this one for
    # the polling comparison and leave the original driver unchanged.
    original = measure.BASE, measure.MODULES
    try:
        measure.BASE = BASE
        measure.MODULES = (MODULE,)  # type: ignore[assignment]
        sources = measure._sources(folder)
    finally:
        measure.BASE, measure.MODULES = original

    def worker(version, phase):
        command = [sys.executable, "-IB", SCRIPT, sources[version], folder, version, phase]
        return json.loads(subprocess.check_output(command, timeout=90))

    worker("before", "prepare")
    observations: dict[str, Any] = {}
    samples: dict[str, Any] = {}
    for phase, n in (("time", 6), ("trace", 2)):
        for pair in range(n):
            for version in tuple(sources) if pair % 2 == 0 else reversed(sources):
                for key, row in worker(version, phase).items():
                    metrics = row.pop("metrics")
                    retained = row.pop("retained")
                    assert observations.setdefault(key, row) == row
                    series = samples.setdefault(key, {}).setdefault(version, {})
                    assert series.setdefault("retained_bytes", retained) == retained
                    for label, values in metrics.items():
                        for name, value in values.items():
                            series.setdefault(f"{label}_{name}", []).append(value)
    return dict(
        baseline=BASE,
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        machine=platform.machine(),
        os=platform.system(),
        script_sha256=hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
        measure_sha256=hashlib.sha256(measure.SCRIPT.read_bytes()).hexdigest(),
        journal_sha256=hashlib.sha256(
            (sources["after"] / "librsi" / MODULE).read_bytes()
        ).hexdigest(),
        observations=observations,
        samples=samples,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so measurement assertions stay enabled")
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as root:
            print(json.dumps(run(Path(root)), sort_keys=True, indent=2))
    else:
        print(json.dumps(_worker(*sys.argv[1:])))
