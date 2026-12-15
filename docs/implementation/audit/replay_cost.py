"""Separate the Discovery replay timer from preceding work on two installed builds.

See storage-results.md. The first observation in each fresh profile follows
the original operation order. A second series replays that completed session
alone after a single collection. Normal garbage collection remains enabled.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.util
import json
import math
import platform
import runpy
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROBE = HERE.parents[2] / "tests/exchange_baseline.py"
PRIOR = HERE / "evidence/exchange-times-267148e.json"
BASELINE_PIN = "226511d61bce2ffb676e438f976eca625263351af94c936f19e4157ff4b7717e"
STAGES = ("start", "status", "report", "retry", "replay", "restart")
ORDER = ("baseline", "candidate", "candidate", "baseline")
type Row = dict[str, Any]


def check(ok: object, note: str) -> None:
    if not ok:
        raise ValueError(note)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline() -> Row:
    check(digest(PRIOR) == BASELINE_PIN, "different reference")
    result: Row = json.loads(PRIOR.read_bytes())
    check(digest(PROBE) == result["probe_sha256"], "probe changed")
    return result


def one_profile(test: Any) -> Row:
    with tempfile.TemporaryDirectory() as work:
        probe = test(Path(work))
        original = probe.time
        isolated = []
        events: list[int] = []

        def stamp(phase: str, info: Row) -> None:
            if phase == "stop":
                events.append(info["generation"])

        def call(name: str, action: Any) -> Any:
            start = len(events)
            result = original(name, action)
            probe.data[name]["gc"] = events[start:]
            if name == "replay":
                # Nothing performed in this series is included in the first timer.
                gc.collect()
                for _ in range(8):
                    start = len(events)
                    response = original("isolated", action)
                    check(response == result, "changed caller-visible replay")
                    isolated.append({**probe.data.pop("isolated"), "gc": events[start:]})
            return result

        probe.time = call
        gc.collect()
        gc.callbacks.append(stamp)
        try:
            probe.discovery(16)
        finally:
            gc.callbacks.remove(stamp)
        return {**probe.data, "isolated": isolated}


def sample() -> Row:
    test = runpy.run_path(str(PROBE))["Probe"]
    root = Path(str(sys.modules["librsi"].__file__)).parent
    check(root.is_relative_to(sys.prefix), "not installed")
    sources = {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*.py")}
    inputs = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
    rows = [one_profile(test) for _ in range(4)]
    return dict(
        inputs=inputs, python=platform.python_version(), sqlite=sqlite3.sqlite_version, rows=rows
    )


def summarize(blocks: list[Row]) -> Row:
    reference = baseline()
    checks = reference["blocks"][0]["result"]["runs"]["discovery"]["first"]["check"]
    check([b["side"] for b in blocks] == list(ORDER), "wrong order")
    for b in blocks:
        check(
            b["inputs"] == reference[b["side"]]["inputs"]
            and b["python"] == reference["python"]
            and b["sqlite"] == reference["sqlite"]
            and len(b["rows"]) == 4,
            "wrong wheel or runtime",
        )
        for row in b["rows"]:
            check(
                all(row["check"][k] == checks[k] for k in ("calls", "spent", "order", "rounds")),
                "host work changed",
            )
            check(len(row["isolated"]) == 8, "missing isolated replay")
            for item in [*(row[k] for k in STAGES), *row["isolated"]]:
                check(
                    all(math.isfinite(item[k]) and item[k] > 0 for k in ("cpu_ms", "wall_ms"))
                    and all(level in (0, 1, 2) for level in item["gc"]),
                    "bad sample",
                )
    result = {}
    for side in ("baseline", "candidate"):
        warm = [r for b in blocks if b["side"] == side for r in b["rows"][1:]]
        by_stage = {stage: [r[stage] for r in warm] for stage in STAGES}
        by_stage["isolated"] = [r for w in warm for r in w["isolated"]]
        stats = {}
        for key, values in by_stage.items():
            stats[key] = dict(
                n=len(values),
                full=sum(r["gc"].count(2) for r in values),
                cpu_ms=statistics.median(v["cpu_ms"] for v in values),
                wall_ms=statistics.median(v["wall_ms"] for v in values),
            )
        result[side] = stats
    return result


def measure(candidate: Path, cpu: int) -> Row:
    spec = importlib.util.spec_from_file_location("compare_exchange", HERE / "compare_exchange.py")
    if spec is None or spec.loader is None:
        raise ImportError("missing comparison helper")
    compare = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compare)
    reference = baseline()
    check(reference["candidate"] == compare.candidate_identity(candidate), "unreviewed build")
    blocks = []
    with tempfile.TemporaryDirectory(prefix="librsi-replay-") as tmp:
        work = Path(tmp)
        compare.prepare(work, candidate)
        for side in ORDER:
            result = subprocess.check_output(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    work / side / "bin/python",
                    "-IB",
                    Path(__file__).resolve(),
                    "--worker",
                ],
                cwd=work,
                env=compare.environment(work),
                timeout=240,
            )
            blocks.append({"side": side, **json.loads(result)})
    return dict(
        procedure=digest(Path(__file__)),
        cpu=cpu,
        reference=BASELINE_PIN,
        blocks=blocks,
        summary=summarize(blocks),
    )


def verify(record: Row) -> None:
    check(
        record["procedure"] == digest(Path(__file__)) and record["reference"] == BASELINE_PIN,
        "procedure drift",
    )
    check(record["summary"] == summarize(record["blocks"]), "summary mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--check", type=Path)
    group.add_argument("--candidate", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cpu", type=int)
    args = parser.parse_args()
    if not __debug__ or not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("use python -IB")
    if args.worker:
        print(json.dumps(sample()))
        return
    if args.check:
        record = json.loads(args.check.read_bytes())
    else:
        if args.cpu is None or not args.output or args.output.exists():
            parser.error("specify --cpu and an unused --output")
        record = measure(args.candidate.resolve(), args.cpu)
        with args.output.open("x") as file:
            json.dump(record, file, indent=2, sort_keys=True, allow_nan=False)
            file.write("\n")
    verify(record)
    print(json.dumps(record["summary"]))


if __name__ == "__main__":
    main()
