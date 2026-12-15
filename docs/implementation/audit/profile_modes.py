"""Explain retry and durable checkpoint costs with fresh wheel consumers.

See storage-results.md for the balanced order and interpretation. The two wheel
arguments must match the reviewed builds. Only a replay imports the probe or
product. Checking a retained receipt uses just the Python standard library.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import runpy
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PROBE = HERE.parents[2] / "tests/exchange_baseline.py"
CHECKSUM = "718570aa93f13016615c520d9f477c50ad5ce7cceeb11fbfe102b12d1a505e7d"
VERSIONS = {
    "before": "c7b1290fcb90817d876c6ce9d2f0f1c9f7ca42450fdab7156c6c280a0d731fbc",
    "after": "6b29aebde438052bf0491a630ffb2346b729459987664f127316e24234da188e",
}
ORDER = ("before", "after", "after", "before", "after", "before", "before", "after")
MODES = ("delete", "wal", "wal", "delete", "wal", "delete", "delete", "wal")
type Row = dict[str, Any]


def need(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observe(action: Callable[[], Any]) -> tuple[Any, Row]:
    collections = gc.get_stats()[2]["collections"]
    start, wall = time.process_time_ns(), time.perf_counter_ns()
    result = action()
    elapsed = time.perf_counter_ns() - wall
    used = time.process_time_ns() - start
    return result, dict(
        wall_ms=elapsed * 1e-6,
        cpu_ms=used * 1e-6,
        full_collections=gc.get_stats()[2]["collections"] - collections,
    )


def discovery(probe: Any, folder: Path) -> Row:
    """Keep the first retry separate. Require unchanged responses and no new host work."""
    runner = probe(folder)
    measure = runner.time
    repeats = []

    def monitor(name: str, action: Callable[[], Any]) -> Any:
        if name != "retry":
            return measure(name, action)
        first, timing = observe(action)
        runner.data[name] = timing
        for _ in range(8):
            result, item = observe(action)
            need(result == first, "retry report changed")
            repeats.append(item)
        return first

    runner.time = monitor
    gc.collect()
    runner.discovery(16)
    return dict(first=runner.data["retry"], repeats=repeats, check=runner.data["check"])


def improvement(probe: Any, folder: Path, mode: str, client: Any, writer: Any) -> Row:
    counts = {"commits": 0, "issued": 0}
    sync: list[int] = []
    save = writer.save

    def commit(instance: Any) -> None:
        if not sync:
            sync.append(instance.db.execute("PRAGMA synchronous").fetchone()[0])
        save(instance)
        counts["commits"] += 1
        counts["issued"] += int(instance._issuing is not None)

    trial = probe(folder)
    gc.collect()
    _, configuration = observe(lambda: client.open(folder).configure_journal(mode))
    with patch.object(writer, "save", commit):
        trial.improvement(128)
    with closing(sqlite3.connect(folder / "investigations.sqlite")) as db:
        need(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "journal integrity")
        need(db.execute("PRAGMA journal_mode").fetchone() == (mode,), "mode drift")
        count = db.execute("SELECT count(*) FROM measurements").fetchone()[0]
    return dict(
        **counts, measurements=count, synchronous=sync[0], configuration=configuration, **trial.data
    )


def worker(wheel: Path, label: str) -> Row:
    # Verified inputs only. Isolated process, one library, no shared profile.
    version = label if label in ORDER else "after"
    need(sha(PROBE) == CHECKSUM and sha(wheel) == VERSIONS[version], "probe or wheel changed")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        site = root / "package"
        with ZipFile(wheel) as files:
            files.extractall(site)
        sys.path.insert(0, str(site))
        probe = runpy.run_path(str(PROBE))["Probe"]
        folder = root / "profile"
        folder.mkdir()
        if label in ORDER:
            result = discovery(probe, folder)
        else:
            module = sys.modules["librsi.autonomous"]
            journal = sys.modules["librsi.autonomous.journal"]
            result = improvement(probe, folder, label, module.RSI, journal.Journal)
        for name, m in sys.modules.copy().items():
            if name == "librsi" or name.startswith("librsi."):
                need(m.__file__ and Path(m.__file__).is_relative_to(site), "mixed wheel imports")
        return result


def summarize(report: Row) -> Row:
    """No speed threshold. Preserve first calls and reversed pairs separately."""
    need(report["wheels"] == VERSIONS and report["probe"] == CHECKSUM, "different inputs")
    results: Row = {}
    for job, order in (("retry", ORDER), ("journal", MODES)):
        series = report[job]
        need(
            [sample["label"] for sample in series] == list(order), "incomplete or unbalanced order"
        )
        first = series[0]["check"]
        for row in series:
            check = row["check"]
            need(check["order"] == first["order"] and len(check["order"]) == 64, "host order")
            if job == "retry":
                need(
                    len(row["repeats"]) == 8
                    and check["spent"] == {"dollars": 49}
                    and check["calls"] == 98
                    and check["rounds"] == 16,
                    "retry bill",
                )
                times = [row["first"], *row["repeats"]]
                need(
                    all(
                        type(t["full_collections"]) is int and t["full_collections"] >= 0
                        for t in times
                    ),
                    "missing collection data",
                )
            else:
                need(
                    check["calls"] == check["units"] == row["issued"] == row["measurements"] == 640
                    and row["commits"] == 1288
                    and row["synchronous"] in (2, 3),
                    "different checkpoint contract",
                )
                times = [row["configuration"], row["start"], row["replay"]]
            need(
                all(math.isfinite(t[k]) and t[k] > 0 for t in times for k in ("wall_ms", "cpu_ms")),
                "missing timings",
            )
        for label in dict.fromkeys(order):
            rows = [r for r in series if r["label"] == label]
            fields = (
                ("first", "repeats") if job == "retry" else ("configuration", "start", "replay")
            )
            summary = {}
            for field in fields:
                values = [s for r in rows for s in (r[field] if field == "repeats" else [r[field]])]
                summary[field] = {
                    k: statistics.median(s[k] for s in values) for k in ("cpu_ms", "wall_ms")
                }
                if job == "retry":
                    summary[field]["full_collections"] = sum(s["full_collections"] for s in values)
            results[label] = summary
    return results


def run(first: Path, second: Path, cpu: int) -> Row:
    need(cpu in os.sched_getaffinity(0), "choose an available Linux CPU")
    current = Path(__file__).resolve()
    env = {
        **os.environ,
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "HF_HUB_OFFLINE": "1",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    }

    def measure(label: str) -> Row:
        wheel = first if label == "before" else second
        with tempfile.TemporaryDirectory() as working:
            out = subprocess.check_output(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    sys.executable,
                    "-IB",
                    str(current),
                    "--worker",
                    label,
                    str(wheel.resolve()),
                ],
                env=env,
                cwd=working,
                timeout=180,
            )
            return dict(label=label, **json.loads(out))

    report = dict(
        schema="librsi.profile-modes/v1",
        probe=sha(PROBE),
        procedure=sha(current),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        os=platform.system(),
        cpu=cpu,
        wheels=VERSIONS,
        retry=[measure(k) for k in ORDER],
        journal=[measure(k) for k in MODES],
    )
    return {**report, "medians": summarize(report)}


def verify(record: Row) -> None:
    need(
        record["schema"] == "librsi.profile-modes/v1"
        and record["procedure"] == sha(Path(__file__))
        and sha(PROBE) == CHECKSUM,
        "different procedure",
    )
    need(record["medians"] == summarize(record), "different summary")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    group.add_argument(
        "--compare", nargs=2, type=Path, metavar=("ORIGINAL_WHEEL", "FOLLOW_UP_WHEEL")
    )
    group.add_argument("--check", type=Path)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not sys.flags.isolated or not __debug__ or not sys.flags.dont_write_bytecode:
        parser.error("use python -IB with assertions enabled")
    if args.worker:
        label, path = args.worker
        need(label in ORDER + MODES, "unknown exercise")
        print(json.dumps(worker(Path(path), label)))
        return
    if args.check:
        result = json.loads(args.check.read_bytes())
        verify(result)
    else:
        if args.cpu is None or not args.output or args.output.exists():
            parser.error("supply --cpu and a new --output path")
        result = run(args.compare[0], args.compare[1], args.cpu)
        verify(result)
        with args.output.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    print(json.dumps(result["medians"], sort_keys=True))


if __name__ == "__main__":
    main()
