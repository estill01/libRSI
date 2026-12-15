"""Collect one preregistered freight panel using this interpreter and the checkout."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))

from examples.freight import run as app
from librsi.autonomous import Budget, ImpactPolicy
from librsi.resources import AllocationPolicy
from librsi.tuning import Case, TrialTiming, scout

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "examples/freight/run.py"
type Row = dict[str, Any]
type Fn = Callable[..., Any]
ARMS = ("baseline", "direct", "static", "batch")
FUNCTIONS: tuple[Fn, ...] = (app.summarize, app.top_charge)
DIRECT = ({"method": "index"}, {"chooser": "single"})


def _measure_requests(
    index: int,
    first: int,
    static: dict[str, Any],
    lookup: Fn | None,
) -> Row:
    """Observe all four paths in rotating order, with independent answers for each request."""
    fn = FUNCTIONS[index]
    groups = []
    for block in range(8):
        cases = app.witnesses(app.shipments(first + 24 * block, 24))[index]
        calls = [case.arguments()[0] for case in cases]
        costs: dict[str, int] = {}
        shift = block % len(ARMS)
        for arm in ARMS[shift:] + ARMS[:shift]:
            start = perf_counter_ns()
            if arm == "baseline" or (arm == "batch" and lookup is None):
                got = [fn(*args) for args in calls]
            elif arm == "batch":
                if lookup is None:
                    raise ValueError("no batch lookup")
                advice = lookup([Case.call(args) for args in calls])
                got = [fn(*args, **kw) for args, kw in zip(calls, advice, strict=True)]
            else:
                config = DIRECT[index] if arm == "direct" else static
                got = [fn(*args, **config) for args in calls]
            costs[arm] = perf_counter_ns() - start
            for case, answer in zip(cases, got, strict=True):
                expected = case.expected
                if (
                    type(answer) is not type(expected)
                    or expected != answer
                    or (index == 0 and list(expected.items()) != list(answer.items()))
                ):
                    raise ValueError("freight answer differs from SQL")
        groups.append(costs)
    return dict(groups=groups, checked=8 * 24 * len(ARMS))


def _trial(index: int, first: int, periods: int, history: list[TrialTiming], started: int) -> Row:
    times = {}
    last = started

    def mark(label: str) -> None:
        nonlocal last
        now = perf_counter_ns()
        times[label] = now - last
        last = now

    mark("start")
    traffic = app.shipments(first, 12)
    fresh = app.shipments(first + 100, 12)
    mark("fixtures")
    ranking = scout(
        APP.parent, lambda: app.workflow(traffic), allow=FUNCTIONS, inline_generators=True
    )
    mark("profile")
    windows = ranking.capture_many(FUNCTIONS, group="consignment", capacity=12)
    counts = windows.collect(lambda: app.workflow(fresh))
    mark("collect")
    if any(w["accepted"] != 12 or w["dropped"] for w in counts.values()):
        raise ValueError("unexpected omissions")
    answers = app.witnesses(app.shipments(first + 200, 10))[index]
    mark("oracle")
    trial = windows.prepare(
        FUNCTIONS[index],
        verification=answers,
        repeats=3,
        impact=ImpactPolicy(
            uses=12 * periods, value_per_unit=1e-9, compute_unit_cost=1e-9, cost_per_second=1
        ),
        budget=Budget(compute_units=132, seconds=15),
    )
    name = windows.components[index]
    if trial.plan["maximum_calls"] != 132:
        raise ValueError("changed comparison")
    mark("prepare")
    policy = AllocationPolicy(periods=periods)
    learned = windows.prioritize(available_ns=2_000_000_000, policy=policy, history=history)
    mark("with_history")
    reference = windows.prioritize(available_ns=2_000_000_000, policy=policy)
    mark("without_history")
    record: Row = dict(
        component=name,
        first=first,
        uses=12 * periods,
        stages_ns=times,
        reference=reference.report.to_dict(),
        learned=learned.report.to_dict(),
        plan=trial.plan.to_dict(),
        counts=counts.to_dict(),
    )
    # Independent laboratory permission always follows the reference screen.
    # An alternative screen can only increase the price on this same trial.
    if reference.investigation is None:
        if learned.investigation is not None:
            raise ValueError("history authorized a blocked trial")
        record.update(timing=None, result=None, review=None)
        lookup = None
        static = trial.plan["initial"].to_dict()
        mark("dispatch")
    else:
        report = reference.run()
        mark("dispatch")
        sample = reference.timing
        if sample is None or report.result.adopted:
            raise ValueError("missing timing or unrequested activation")
        # A held alternative cannot learn from the counterfactual laboratory execution.
        if learned.investigation is not None:
            history.append(sample)
        review = report.reprice_impact(host_seconds=sum(times.values()) / 1e9)
        approved = bool(review and review["accepted"] and report.config)
        static = (trial.choice() if approved else report.fallback).to_dict()
        lookup = trial.choices_for if approved else None
        record.update(
            timing=sample.to_dict(),
            result=report.result.to_dict(),
            review=review.to_dict() if review else None,
        )
    mark("review")
    record["service"] = _measure_requests(index, first + 300, static, lookup)
    record["static"] = static
    mark("service")
    return record


def worker(task: int, start: int, history: list[TrialTiming]) -> list[Row]:
    index = (0, 1, 1, 0)[task % 4]
    first = 10_000_000 + sys.version_info.minor * 1_000_000 + task * 10_000
    outcomes = []
    for slot, periods in enumerate((200, 200, 200, 20_000)):
        outcomes.append(_trial(index, first + slot * 1000, periods, history, start))
        start = perf_counter_ns()
    return outcomes


def collect(folder: Path, preview: bool) -> None:
    label = f"cpython-{sys.version_info.major}{sys.version_info.minor}"
    out = folder / label
    out.mkdir(parents=True, exist_ok=False)
    history: list[Row] = []
    for task in range(4, 6) if preview else range(4):
        payload = json.dumps(history).encode()
        start = perf_counter_ns()
        run = subprocess.run(
            [sys.executable, "-IB", __file__, "--task", str(task), "--start", str(start)],
            input=payload,
            capture_output=True,
            check=False,
            timeout=120,
        )
        total = perf_counter_ns() - start
        if run.returncode:
            sys.stderr.buffer.write(run.stderr)
            raise ValueError(f"worker {task} failed")
        results = json.loads(run.stdout)
        residual = total - sum(sum(r["stages_ns"].values()) for r in results)
        body = dict(
            task=task,
            python=sys.version.split()[0],
            total_ns=total,
            residual_ns=residual,
            source=sha256(APP.read_bytes()).hexdigest(),
            collector=sha256(Path(__file__).read_bytes()).hexdigest(),
            rows=results,
        )
        with (out / f"{task}.json").open("x", encoding="utf8") as stream:
            json.dump(body, stream, sort_keys=True, separators=(",", ":"))
        history.extend(r["timing"] for r in results if r["timing"] and r["learned"]["selected"])
        print(label, task, total, residual, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--task", type=int)
    parser.add_argument("--start", type=int)
    args = parser.parse_args()
    if args.task is not None:
        old = [TrialTiming.from_dict(v) for v in json.load(sys.stdin)]
        json.dump(worker(args.task, args.start, old), sys.stdout, sort_keys=True)
    elif args.output is not None:
        collect(args.output, args.preview)
    else:
        parser.error("supply an output directory")


if __name__ == "__main__":
    main()
