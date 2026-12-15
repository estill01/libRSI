"""Interleave a historical and current operation adapter on a fixed, off-study fixture."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from types import ModuleType

from librsi.autonomous import ImpactPolicy
from librsi.tuning import Case

ROOT = Path(__file__).resolve().parents[4]
SOURCE = "src/librsi/tuning/operation.py"
BEFORE = "7530612e6b0b5ac20c0fbb72c49329ae097ee1ca"
ORIGINAL = "cf49a6d34a0ed4b2d75979bdc51c22acf1769be20c84a863adac38e0996c4396"


def load(source: bytes) -> ModuleType:
    module = ModuleType("librsi.tuning.operation")
    module.__package__ = "librsi.tuning"
    # Both compile with the same logical path, as the code identity includes it.
    exec(compile(source, SOURCE, "exec", dont_inherit=True), vars(module))
    return module


class Probe:
    def __init__(self):
        self.reads = self.calls = self.measured = 0

    def active(self):
        self.reads += 1
        return "v1"

    def invoke(self, request):
        self.calls += 1
        data = json.loads(request)
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(request).hexdigest(),
                output=[data["input"], 100 // data["config"]["width"]],
            )
        ).encode()

    def score(self, output, case):
        self.measured += 1
        assert output[0] == case.value
        return {"work": output[1]}


def trial(module, app):
    return module.prepare_operation(
        "operation",
        [Case(i) for i in range(12)],
        qualification=[Case(i) for i in range(12, 18)],
        verification=[Case(i) for i in range(18, 30)],
        measure=app.score,
        objective="minimize work",
        invoke=app.invoke,
        version="v1",
        current_version=app.active,
        initial={"width": 1},
        space={"width": [1, 2, 4]},
        impact=ImpactPolicy(
            uses=2000, value_per_unit=1, compute_unit_cost=1, controls={"direct": {"width": 2}}
        ),
        case_key=b"x" * 32,
    )


def main():
    old = subprocess.run(
        ["git", "show", f"{BEFORE}:{SOURCE}"], cwd=ROOT, check=True, capture_output=True
    ).stdout
    if hashlib.sha256(old).hexdigest() != ORIGINAL:
        raise ValueError("unrecognized historical module")
    new = (ROOT / SOURCE).read_bytes()
    modules = [load(old), load(new)]
    plans = [trial(m, Probe()).plan for m in modules]
    assert plans[0] == plans[1], [k for k in plans[0] if plans[0][k] != plans[1][k]]
    records = []
    for iteration in range(10):
        row = {}
        for i in [0, 1] if iteration % 2 == 0 else [1, 0]:
            app = Probe()
            before = trial(modules[i], app)
            app.reads = 0
            wall, cpu = perf_counter_ns(), process_time_ns()
            for _ in range(2048):
                before._check()
            check_wall = perf_counter_ns() - wall
            check_cpu = process_time_ns() - cpu
            assert app.reads == 2048
            app = Probe()
            wall, cpu = perf_counter_ns(), process_time_ns()
            receipt = trial(modules[i], app).run()
            run_wall = perf_counter_ns() - wall
            run_cpu = process_time_ns() - cpu
            assert receipt.config == {"width": 4} and app.calls == app.measured == 84
            row[["previous", "revised"][i]] = dict(
                reads=app.reads,
                check_wall=check_wall,
                check_cpu=check_cpu,
                run_wall=run_wall,
                run_cpu=run_cpu,
            )
        assert row["previous"]["reads"] == row["revised"]["reads"] == 255
        if iteration:
            records.append(row)
    result = {}
    for field in ("reads", "check_wall", "check_cpu", "run_wall", "run_cpu"):
        prev, revised = [[r[key][field] for r in records] for key in ("previous", "revised")]
        result[field] = dict(
            previous=median(prev),
            revised=median(revised),
            paired_ratio=median(r / p for r, p in zip(revised, prev, strict=True)),
            wins=sum(r < p for r, p in zip(revised, prev, strict=True)),
        )
    print(
        json.dumps(
            dict(
                before=ORIGINAL,
                after=hashlib.sha256(new).hexdigest(),
                script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                python=platform.python_version(),
                units="ns",
                checks_per_batch=2048,
                operation_calls_per_run=84,
                rows=records,
                medians=result,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
