"""Execute the frozen BEN-006 supplement or replay its complete observations."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
from dataclasses import asdict
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
from pathlib import Path

from librsi.identity import canonical_json, digest

from .check import summarize
from .study import LIMIT, run_arm
from .work import ARMS, CELLS, SIZE, STAGES, VERSION, Row

LABELS = tuple(f"registered-{i}" for i in range(8))


def plan() -> Row:
    return dict(
        version=VERSION,
        cells=list(CELLS),
        labels=list(LABELS),
        arms=list(ARMS),
        stages=list(STAGES),
        size=SIZE,
        limit=asdict(LIMIT),
    )


def environment() -> Row:
    return dict(
        python=platform.python_version(),
        platform=platform.platform(),
        packages={
            p: version(p)
            for p in ("librsi", "numpy", "scipy", "sympy", "z3-solver", "optuna", "scikit-learn")
        },
        threads={
            k: os.environ.get(k)
            for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
        },
        source={
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(__file__).parent.glob("*.py"))
        },
    )


def run() -> Row:
    # Imports are one-time application setup. Actual fits and solver calls are timed.
    for module in (
        "scipy.stats",
        "scipy.optimize",
        "sympy",
        "z3",
        "sklearn.linear_model",
        "sklearn.preprocessing",
        "optuna",
    ):
        import_module(module)
    records = []
    for cell in CELLS:
        for i, label in enumerate(LABELS):
            for j in range(len(ARMS)):
                records.append(run_arm(cell, label, ARMS[(i + j) % len(ARMS)]))
    return dict(
        plan=plan(),
        environment=environment(),
        records=records,
        summary=summarize(records, LABELS, CELLS),
    )


def check(raw: Row) -> None:
    if digest(raw["plan"]) != digest(plan()):
        raise ValueError("unexpected study design")
    if raw["environment"]["source"] != environment()["source"]:
        raise ValueError("use the registered version of the benchmark")
    summary = summarize(raw["records"], LABELS, CELLS, replay=True)
    if digest(raw["summary"]) != digest(summary):
        raise ValueError("reported summary differs from observations")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output", type=Path)
    target.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.output:
        if args.output.exists():
            raise FileExistsError("choose a fresh evidence file")
        result = run()
        raw = gzip.compress(canonical_json(result).encode(), mtime=0)
        with args.output.open("xb") as handle:
            handle.write(raw)
    else:
        raw = args.check.read_bytes()
        result = json.loads(gzip.decompress(raw))
        check(result)
    print("SHA256", sha256(raw).hexdigest())
    print("Cell, terminal cohort, on minus off, simultaneous limits, priced mean")
    for name in CELLS:
        for stage in STAGES[-2:]:
            row = result["summary"][name][stage]
            effect = row["paired"]
            print(
                name,
                stage,
                *(f"{effect[k]:+.6f}" for k in ("mean", "lower", "upper")),
                f"{row['priced']:+.6f}",
            )


if __name__ == "__main__":
    main()
