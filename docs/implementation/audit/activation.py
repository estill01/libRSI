"""Run the fixed, two-wheel adoption and recovery comparison on Linux."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
OLD, NEW = "2eea04e", "b28c087"
ORDER = [(OLD, NEW), (NEW, OLD), (NEW, OLD), (OLD, NEW)]
THREADS = ("MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS")
VERSIONS = "fa2f119499c6f42122e768734bf8694cd5a926322d3a9928e7c4e0617218bb50"


def check(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def installed(revision: str) -> Row:
    check(sys.flags.isolated and sys.prefix != sys.base_prefix, "use an isolated installation")
    check(platform.python_version() == "3.12.14", "different interpreter")
    check(sys.platform == "linux" and platform.machine() == "x86_64", "different platform")
    check(all(os.environ.get(name) == "1" for name in THREADS), "thread counts")
    versions = sorted((dist.name, dist.version) for dist in importlib.metadata.distributions())
    check(hashlib.sha256(json.dumps(versions).encode()).hexdigest() == VERSIONS, "dependencies")
    receipt = HERE / "evidence" / f"build-{revision}.json"
    build = json.loads(receipt.read_bytes())
    spec = importlib.util.find_spec("librsi")
    if not spec or not spec.origin:
        raise ImportError("missing wheel")
    package = Path(spec.origin).resolve().parent
    check(package.is_relative_to(Path(sys.prefix).resolve()), "unexpected import origin")
    files = {
        "src/" + p.relative_to(package.parent).as_posix(): sha(p)
        for p in package.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    check(
        files == {k: v for k, v in build["inputs"].items() if k.startswith("src/librsi/")}
        and len(files) == 393,
        "different installed files",
    )
    return dict(build=sha(receipt), revision=build["revision"], files=len(files), versions=VERSIONS)


def worker(path: Path, revision: str, *, reading: bool) -> Row:
    origin = installed(revision)
    from librsi.autonomous import RSI, Budget, Objective, Target
    from librsi.lifecycle import Lifecycle

    calls: list[list[int]] = []
    scores: list[list[int]] = []
    serving = False

    def adjust(config: Any, case: Any) -> int:
        check(serving or not reading, "replayed target measurement")
        result = int(case["reading"] + config["offset"])
        calls.append([case["reading"], config["offset"], result])
        return result

    def measure(value: int, case: Any) -> dict[str, int]:
        check(not serving and not reading, "replayed evaluation")
        scores.append([case["reading"], value, case["reference"]])
        return {"error": abs(value - case["reference"]), "magnitude": abs(value)}

    def samples(start: int) -> list[dict[str, int]]:
        return [{"reading": i, "reference": i + 2} for i in range(start, start + 2)]

    target = Target(
        "thermometer",
        {"offset": 0},
        {"offset": [0, 1, 2]},
        implementation=adjust,
        version="sensor-v1",
    )
    options: Row = dict(
        target=target,
        objective=Objective(minimize="error", minimum_effect=0.5, constraints=["magnitude <= 100"]),
        evaluator=measure,
        development_cases=samples(0),
        qualification_cases=samples(20),
        verification_cases=samples(30),
        budget=Budget(evaluations=18, model_calls=0, max_cost_usd=0),
        scorer_id="reference-v1",
        run_id="first",
        adoption="automatic_if_qualified",
    )
    check(path.exists() == reading, "wrong profile state")
    profile = RSI.open(path)
    wall = time.perf_counter_ns()
    cpu = time.process_time_ns()
    result = profile.improve(**options)
    cpu = time.process_time_ns() - cpu
    wall = time.perf_counter_ns() - wall
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    document = result.to_dict()
    with Lifecycle(path / "lifecycle.sqlite") as db:
        root = db.adoption_result(target.name, pass_id="first").native.root
    check(root == result.native_root and result.adopted, "adoption")
    history = profile.history(target)
    check(len(history) == 1 and digest(history[0]) == digest(document), "history")
    check(profile.active(target) == result.active, "active setting")
    serving = True
    output = profile.execute(target, {"reading": 40})
    check(calls.pop() == [40, 2, 42] and output == 42, "serving check")
    return {
        **origin,
        "cpu_ns": cpu,
        "wall_ns": wall,
        "peak_kib": peak,
        "calls": calls,
        "scores": scores,
        "outcome": dict(
            result=digest(document),
            history=digest(history[0]),
            receipt=root,
            decision=result.disposition,
            offset=result.active["offset"],
            verification=result.verification["verification"],
            repeats=result.verification["repeated_cases"],
            resources=document["resource_usage"],
            served=output,
        ),
    }


def collect(previous: Path, current: Path, output: Path) -> None:
    check(not output.exists(), "choose a new output file")
    scripts = {OLD: previous.resolve(), NEW: current.resolve()}
    for revision, tree in scripts.items():
        build = json.loads((HERE / f"evidence/build-{revision}.json").read_bytes())
        check((tree / "head").read_text().strip() == build["revision"], "wrong export")
        for name, expected in build["artifacts"].items():
            check(sha(tree / "dist" / name) == expected, "different distribution")
    env = dict(os.environ, **dict.fromkeys(THREADS, "1"))
    env.update(LITELLM_LOCAL_MODEL_COST_MAP="True", HF_HUB_OFFLINE="1")
    report: Row = dict(
        schema="librsi.adoption-comparison.v1",
        observer=sha(Path(__file__)),
        protocol=sha(HERE / "activation-protocol.md"),
        python="3.12.14",
        rows=[],
    )

    def observe(folder: Path, revision: str, mode: str) -> Row:
        command = [
            str(scripts[revision] / "dev/bin/python"),
            "-IB",
            str(Path(__file__).resolve()),
            "--worker",
            revision,
            mode,
            str(folder / "state"),
        ]
        invocation = subprocess.run(
            command, check=True, stdout=subprocess.PIPE, env=env, cwd=folder, timeout=300
        )
        row: Row = json.loads(invocation.stdout)
        return row

    # Keep a separate partial recording if any round is interrupted.
    progress = output.with_name(output.name + ".progress")
    with progress.open("x", encoding="utf8") as log:
        for pair, order in enumerate(ORDER, 1):
            for revision in order:
                with tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp)
                    written = observe(folder, revision, "write")
                    log.write(json.dumps(written) + "\n")
                    log.flush()
                    other = OLD if revision == NEW else NEW
                    restored = observe(folder, other, "read")
                    log.write(json.dumps(restored) + "\n")
                    log.flush()
                    check(written["outcome"] == restored["outcome"], "different recovered result")
                    check(not restored["calls"] and not restored["scores"], "callbacks on recovery")
                    report["rows"].append(dict(pair=pair, write=written, read=restored))
                    print(pair, revision, written["cpu_ns"], written["wall_ns"], flush=True)
    with output.open("x", encoding="utf8") as out:
        json.dump(report, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    run = parser.add_mutually_exclusive_group(required=True)
    run.add_argument("--collect", nargs=3, type=Path, metavar=("OLD_EXPORT", "NEW_EXPORT", "OUT"))
    run.add_argument("--worker", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        version, mode, location = args.worker
        check(version in (OLD, NEW) and mode in ("write", "read"), "worker arguments")
        print(json.dumps(worker(Path(location), version, reading=mode == "read"), allow_nan=False))
    else:
        collect(*args.collect)


if __name__ == "__main__":
    main()
