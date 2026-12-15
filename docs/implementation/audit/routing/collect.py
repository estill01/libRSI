"""One fresh installed trial, then an offline comparison of six ways to serve orders."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import platform
import random
import runpy
import sys
from pathlib import Path
from time import perf_counter_ns
from typing import Any

import librsi
from librsi.tuning import Case, Trial

ROOT = Path(__file__).resolve().parents[4]
PROGRAM = ROOT / "examples/stockroom/run.py"
ARMS = ("scan", "index", "hand", "fixed", "batch", "each")
SIZES = {
    "mix": (1, 8, 72),
    "small": (1,),
    "medium": (8,),
    "bulk": (72,),
    "changed": (1, 5, 16, 96),
}
type Request = tuple[int, list[tuple[int, int]], list[int]]
type Row = dict[str, Any]


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def load() -> Any:
    spec = importlib.util.spec_from_file_location("stock", PROGRAM)
    if not spec or not spec.loader:
        raise ImportError(str(PROGRAM))
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    return app


def orders(app: Any, first: int, sizes: tuple[int, ...]) -> list[Request]:
    requests = []
    for i, (store, stock, wanted) in enumerate(app.workload(first, 12)):
        extra = random.Random(20_000 + store)
        keys = wanted + [extra.randrange(108) for _ in range(24)]
        requests.append((store, stock, keys[: sizes[i % len(sizes)]]))
    return requests


def serve(
    app: Any, arm: str, requests: list[Request], trial: Trial, minimum: int | None
) -> tuple[list[str], list[list[int]]]:
    if arm == "batch":
        advice = trial.choices_for([Case.call(row) for row in requests])
        settings = [config["method"] for config in advice]
    elif arm == "each":
        settings = [trial.choice_for(*row)["method"] for row in requests]
    elif arm == "fixed":
        settings = [
            "index" if minimum is not None and minimum <= len(row[2]) <= 72 else "scan"
            for row in requests
        ]
    elif arm == "hand":
        settings = ["index" if len(row[2]) >= 5 else "scan" for row in requests]
    elif arm in ("scan", "index"):
        settings = [arm] * len(requests)
    else:
        raise ValueError("unknown serving path")
    return settings, [
        app.availability(*row, method=method)
        for row, method in zip(requests, settings, strict=True)
    ]


def record(
    app: Any, trial: Trial, minimum: int | None, panel: int, group: int, sizes: tuple[int, ...]
) -> Row:
    first = 6000 + 12 * (panel * 12 + group)
    requests = orders(app, first, sizes)
    inputs = digest(requests)
    expected = [app.witness(request).expected for request in requests]
    settings: dict[str, list[str]] = {}
    samples: dict[str, list[int]] = {arm: [] for arm in ARMS}
    # Each arm occupies each position exactly once per block.
    order = list(ARMS)
    random.Random(first).shuffle(order)
    for i in range(len(order)):
        for arm in order[i:] + order[:i]:
            start = perf_counter_ns()
            methods, response = serve(app, arm, requests, trial, minimum)
            duration = perf_counter_ns() - start
            if (
                methods != settings.setdefault(arm, methods)
                or response != expected
                or any(type(v) is not int for values in response for v in values)
            ):
                raise ValueError(f"unstable setting or incorrect answer at {first}/{arm}")
            samples[arm].append(duration)
    if digest(requests) != inputs or not settings["fixed"] == settings["batch"] == settings["each"]:
        raise ValueError("input changed or methods disagree")
    return dict(
        first=first,
        order=order,
        inputs=inputs,
        answers=digest(expected),
        ns=samples,
        methods={k: "".join(m[0] for m in v) for k, v in settings.items()},
    )


def main() -> Row:
    start = perf_counter_ns()
    path = Path(librsi.__file__).resolve()
    if not path.is_relative_to(Path(sys.prefix).resolve()) or sys.prefix == sys.base_prefix:
        raise ValueError("require an isolated installation")
    wheel_path = Path(sys.argv[1])
    audit = runpy.run_path(str(Path(__file__).resolve().parent.parent / "observe.py"))
    expected = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (ROOT / "src/librsi").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    base = audit["installed"](wheel_path, expected)
    wheel = hashlib.sha256(wheel_path.read_bytes()).hexdigest()
    app = load()
    trial, outcome = app.routed()
    panels = {}
    if trial is not None:
        minimum = outcome["suggested"]["route"]["minimum"]
        panels = {
            key: [record(app, trial, minimum, i, j, sizes) for j in range(12)]
            for i, (key, sizes) in enumerate(SIZES.items())
        }
        if trial.choice().to_dict() != outcome["suggested"]:
            raise ValueError("decision changed during check")
    return dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        program=hashlib.sha256(PROGRAM.read_bytes()).hexdigest(),
        collector=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        wheel=wheel,
        imported=audit["origins"](base),
        study=outcome,
        panels=panels,
        elapsed_ns=perf_counter_ns() - start,
    )


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True))
