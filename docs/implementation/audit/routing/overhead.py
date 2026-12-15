"""Compare two installed wheels in alternating, single-process blocks.

Run with Python 3.12+ and -IB. See overhead.md before collecting.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import random
import runpy
import subprocess
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from time import perf_counter_ns
from typing import Any, TextIO

type Row = dict[str, Any]
type Worker = subprocess.Popen[str]

HERE = Path(__file__).resolve()
AUDIT = Path("docs/implementation/audit")
APPLICATION = Path("examples/stockroom/run.py")
PREVIOUS = "deea5f98106de96dcb836ead30ddfb41552be548"
VERSIONS = ("312", "313", "314")
MIXES = {"mix": (1, 8, 72), "changed": (1, 5, 16, 96)}
_APP: Any


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def emit(target: TextIO, **value: Any) -> None:
    print(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False),
        file=target,
        flush=True,
    )


def hand(store: int, stock: list[tuple[int, int]], wanted: list[int]) -> list[int]:
    """A frozen host control with no upper bound."""
    return _APP.availability(store, stock, wanted, method="index" if len(wanted) >= 5 else "scan")


def later(trial: Any, study: Row, serving: Row) -> Row:
    from librsi.autonomous import Budget, Result
    from librsi.tuning import verify_followup

    start = perf_counter_ns()
    panels: dict[str, list[Any]] = {}
    evidence = {}
    for position, (name, sizes) in enumerate(MIXES.items()):
        data = []
        for store, stock, _ in _APP.workload(10_000 + 12 * position, 12):
            rng = random.Random(100_000 + store)
            for i in range(12):
                items = [rng.randrange(108) for _ in range(96)]
                items[0] = i
                data.append((store, stock, items[: sizes[i % len(sizes)]]))
        panels[name] = [_APP.witness(row) for row in data]
        evidence[name] = dict(
            inputs=serving["digest"](data),
            answers=serving["digest"]([case.expected for case in panels[name]]),
        )
    controls = {"index": {"method": "index"}, "hand": hand}
    original = trial.run().result
    setup = perf_counter_ns()
    check = trial.prepare_followup(
        panels,
        mode="batch",
        controls=controls,
        retain_measurements=True,
        host_seconds=study["elapsed_ns"]["total"] / 1e9,
        extra_cost=(setup - start) / 1e9,
        budget=Budget(evaluations=4, compute_units=3456, model_calls=0, tokens=0, max_cost_usd=0),
    )
    ready = perf_counter_ns()
    report = check.run()
    finished = perf_counter_ns()
    bundle = [original.to_dict(), check.plan.to_dict(), report.to_dict()]
    old, plan, new = json.loads(json.dumps(bundle, allow_nan=False))
    problem = None
    try:
        verify_followup(Result.from_dict(old), plan, new, expected_root=report["root"])
    except ValueError as exc:
        # Preserve even a failed verification in the one-shot record.
        problem = str(exc)
    done = perf_counter_ns()
    return dict(
        problem=problem,
        inputs=evidence,
        source=old,
        plan=plan,
        report=new,
        host_ns=dict(
            data=setup - start,
            planning=ready - setup,
            running=finished - ready,
            verifying=done - finished,
            total=done - start,
        ),
    )


def installation(tree: Path) -> tuple[Row, Row, Row]:
    import librsi

    root = tree / "src"
    (wheel,) = (tree / "dist").glob("*.whl")
    source = {
        str(p.relative_to(root)): sha(p)
        for p in (root / "src/librsi").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    if sys.prefix == sys.base_prefix or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError("require an isolated installation and -IB")
    observer = runpy.run_path(str(root / AUDIT / "observe.py"))
    base = observer["installed"](wheel, source)
    if Path(librsi.__file__).resolve().parent != base:
        raise ValueError("unexpected installation")
    if {q.name for q in (root / APPLICATION.parent).iterdir()} != {APPLICATION.name}:
        raise ValueError("unexpected contents in the project")
    collector = root / AUDIT / "routing/collect.py"
    serving = runpy.run_path(str(collector))
    details = dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        packages={p.metadata["Name"]: p.version for p in metadata.distributions()},
        revision=(tree / "head").read_text().strip(),
        wheel=sha(wheel),
        archive=sha(tree / "source.tar"),
        members=len(source),
        application=sha(root / APPLICATION),
        collector=sha(collector),
        observer=sha(root / AUDIT / "observe.py"),
        procedure=sha(HERE),
        protocol=sha(HERE.with_suffix(".md")),
    )
    return details, observer, serving


def worker(tree: Path) -> None:
    global _APP
    details, observer, serving = installation(tree)
    _APP = serving["load"]()
    entered = perf_counter_ns()
    trial, study = _APP.routed()
    elapsed = perf_counter_ns() - entered
    matched = (
        trial is not None
        and study["decision"] == "qualified"
        and study["calls"] == 432
        and study["suggested"] == {"route": {"minimum": 8, "setting": {"method": "index"}}}
        and study["active"] == {"route": {"minimum": None, "setting": {"method": "scan"}}}
    )
    emit(sys.stdout, setup=details, study=study, elapsed_ns=elapsed, matched=matched)
    for line in sys.stdin:
        action, *params = json.loads(line)
        start = perf_counter_ns()
        if action == "block" and matched:
            panel, group = params
            sizes = list(MIXES.values())[panel]
            response = serving["record"](_APP, trial, 8, panel + 20, group, sizes)
        elif action == "follow" and matched and details["revision"] != PREVIOUS:
            response = later(trial, study, serving)
        elif action == "close":
            base = Path(str(metadata.distribution("librsi").locate_file("librsi"))).resolve()
            emit(sys.stdout, modules=observer["origins"](base))
            return
        else:
            raise ValueError("unplanned serving operation")
        emit(sys.stdout, value=response, elapsed_ns=perf_counter_ns() - start)


@contextmanager
def launch(tree: Path, tag: str) -> Iterator[Worker]:
    interpreter = tree / f"routing/venv{tag}/bin/python"
    process = subprocess.Popen(
        [interpreter, "-IB", str(HERE), "worker", str(tree)],
        cwd=tree / "src",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf8",
    )
    with process:
        try:
            yield process
        finally:
            if process.poll() is None:
                if process.stdin:
                    process.stdin.close()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.terminate()


def receive(job: Worker, *request: Any) -> Row:
    if not job.stdin or not job.stdout:
        raise RuntimeError("missing worker pipes")
    if request:
        print(json.dumps(request), file=job.stdin, flush=True)
    line = job.stdout.readline()
    if not line:
        raise RuntimeError(f"worker stopped with {job.poll()}")
    return dict(json.loads(line))


def compare(before: Path, after: Path, log: TextIO) -> None:
    if (before / "head").read_text().strip() != PREVIOUS or (
        after / "head"
    ).read_text().strip() == PREVIOUS:
        raise ValueError("supply the previous and new exports in order")
    for key in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[key] = "1"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ.pop("PYTHONPATH", None)
    for sequence, tag in enumerate(VERSIONS):

        def keep(build: str, action: str, row: Row, tag: str = tag) -> None:
            emit(log, at=datetime.now(UTC).isoformat(), tag=tag, build=build, action=action, **row)

        with ExitStack() as pool:
            workers = {}
            matches = {}
            for label, tree in (("old", before), ("new", after)):
                job = pool.enter_context(launch(tree, tag))
                setup = receive(job)
                keep(label, "open", setup)
                workers[label] = job
                matches[label] = setup["matched"]
            if all(matches.values()):
                for panel in range(2):
                    for group in range(12):
                        order = ("new", "old") if (sequence + group) % 2 else ("old", "new")
                        for label in order:
                            keep(label, "block", receive(workers[label], "block", panel, group))
            if matches["new"]:
                keep("new", "follow", receive(workers["new"], "follow"))
            for label, job in workers.items():
                keep(label, "close", receive(job, "close"))
                if job.wait():
                    raise RuntimeError("worker exit")
        print(tag, "matches", matches, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        worker(Path(sys.argv[2]))
    elif len(sys.argv) == 4:
        with Path(sys.argv[3]).open("x", encoding="utf8") as stream:
            compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), stream)
    else:
        raise SystemExit("usage: overhead.py old-export new-export fresh-log")
