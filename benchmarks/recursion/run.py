"""Execute the frozen reuse design. Report and replay live in separate modules."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import time
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import optuna

from librsi.identity import digest
from librsi.recursion import RecursionPolicy, SelectorProblem, optimize_selector
from librsi.resources import Budget, Ledger
from librsi.search import Real, Space, search, selector_defaults

from .workloads import BASE, DOMAINS, REGIMES, STAGES, sample, seed

type Row = dict[str, Any]

SPACE = Space({"a": Real(0, 1), "b": Real(0, 1)})
ARMS = ("original", "recursive", "reinvest", "memory")
HORIZONS = (4, 16)
REPLICATES = 12
TRIALS = 10
MAX_SETUP = 122


def _clock() -> tuple[int, int]:
    return time.monotonic_ns(), time.process_time_ns()


def _elapsed(start: tuple[int, int]) -> dict[str, int]:
    wall, cpu = _clock()
    return {"wall_ns": wall - start[0], "cpu_ns": cpu - start[1]}


def _problem(domain: str, name: str, calls: dict[str, int]) -> SelectorProblem:
    score = sample(domain, name, "development")
    calls[name] = 0

    def evaluate(config: Mapping[str, float]) -> tuple[float]:
        calls[name] += 1
        return (score(config)[0],)

    return SelectorProblem(name, SPACE, evaluate, (0.0,), TRIALS, seed(name, "search"))


def learn(domain: str, stream: str) -> list[Row]:
    prior = selector_defaults()
    snapshots = []
    for generation in (1, 2):
        start = _clock()
        account = Ledger(Budget(evaluations=MAX_SETUP))
        key = f"{stream}/source/{generation}"
        calls: dict[str, int] = {}
        train = [_problem(domain, f"{key}/develop/{i}", calls) for i in range(2)]
        hold = [_problem(domain, f"{key}/qualify/{i}", calls) for i in range(3)]
        decision = optimize_selector(
            train,
            hold,
            initial=prior,
            ledger=account,
            seed=seed(key, "selector"),
            policy=RecursionPolicy(fraction=1, trials=2, max_depth=1),
        )
        prior = decision.selector.to_dict()
        elapsed = _elapsed(start)
        if sum(calls.values()) + 2 != account.usage["evaluations"]:
            raise ValueError("source ledger disagrees with observed work")
        snapshots.append(
            dict(
                generation=generation,
                calls=calls,
                selector=prior,
                reason=decision.stop_reason,
                level=decision.levels[0].to_dict(),
                setup=account.usage["evaluations"],
                **elapsed,
            )
        )
    return snapshots


def job(
    domain: str, task: str, regime: str, trials: int, selector: Mapping[str, Any]
) -> tuple[Row, Row]:
    start = _clock()
    ledger = Ledger(Budget(evaluations=trials + 4))
    develop = sample(domain, task, STAGES[0], regime)
    seen: list[Mapping[str, Any]] = []
    segments: list[int] = []
    best = None
    state = dict(selector)
    while len(seen) < trials:
        experiment = search(
            SPACE,
            lambda x: (develop(x)[0],),
            selector=state,
            exclude=seen,
            baseline=best.scores if best else (0.0,),
            seed=seed(task, "restart", len(segments)) if segments else seed(task, "search"),
            ledger=ledger,
            max_trials=trials - len(seen),
        )
        winner = experiment.best
        if winner is None:
            raise ValueError(f"empty segment on {task}")
        if best is None or winner.scores > best.scores:
            best = winner
        state = experiment.selector
        segments.append(len(experiment.trials))
        seen.extend(t.config for t in experiment.trials)
        if len(seen) < trials and experiment.stop_reason != "stagnation":
            raise ValueError(f"unexpected {experiment.stop_reason} on {task}")
    if best is None or len(seen) != trials or ledger.usage["evaluations"] != trials:
        raise ValueError(f"unmatched search on {task}")
    config = best.config.to_dict()
    result: Row = dict(trials=trials, winner=config, quality=best.scores[0], segments=segments)
    for stage in STAGES[1:]:
        score = sample(domain, task, stage, regime)
        ledger.charge(evaluations=2)
        result[stage] = [score(BASE), score(config)]
        if stage == "verification":
            reference, proposed = result[stage]
            switch = proposed[0] > reference[0] and proposed[1] >= reference[1]
            result["switch"] = switch
        else:
            reference, proposed = result[stage]
            result["rollback"] = result["switch"] and proposed[1] < reference[1]
    result.update(_elapsed(start))
    result.update(
        task=task,
        count=ledger.usage["evaluations"],
        incoming=digest(selector),
        outgoing=digest(state),
    )
    return result, state


def panel(
    domain: str,
    stream: str,
    regime: str,
    horizon: int,
    arm: str,
    revision: Row,
    setup: int,
) -> Row:
    extra, remainder = divmod(setup if arm in {"reinvest", "memory"} else 0, horizon)
    selector = revision["selector"] if arm == "recursive" else selector_defaults()
    rows = []
    for i in range(horizon):
        task = f"{stream}/downstream/{regime}/{i}"
        row, history = job(domain, task, regime, TRIALS + extra + (i < remainder), selector)
        rows.append(row)
        if arm == "memory":
            selector = history
    invoice = sum(r["count"] for r in rows) + (setup if arm == "recursive" else 0)
    if invoice != (TRIALS + 4) * horizon + (0 if arm == "original" else setup):
        raise ValueError("unbalanced reinvestment")
    return dict(
        arm=arm,
        regime=regime,
        generation=revision["generation"],
        horizon=horizon,
        invoice=invoice,
        jobs=rows,
    )


def execute(case: tuple[str, int]) -> Row:
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    domain, index = case
    stream = f"{domain}/{index}"
    snapshots = learn(domain, stream)
    arms = ARMS[index % len(ARMS) :] + ARMS[: index % len(ARMS)]
    spent = 0
    panels = []
    for revision in snapshots:
        spent += revision["setup"]
        for regime in REGIMES:
            for horizon in HORIZONS:
                for arm in arms:
                    panels.append(panel(domain, stream, regime, horizon, arm, revision, spent))
    return dict(stream=stream, snapshots=snapshots, panels=panels)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=[1, 2, 3, 4], default=1)
    args = parser.parse_args()
    cases = [(d, i) for d in DOMAINS for i in range(REPLICATES)]
    path: Path = args.output
    partial = path.with_suffix(".incomplete")
    if path.exists():
        parser.error("choose a new output path")
    with (
        partial.open("xb") as sink,
        gzip.GzipFile(fileobj=sink, mode="wb", mtime=0) as archive,
        ProcessPoolExecutor(max_workers=args.workers) as pool,
    ):
        for i, row in enumerate(pool.map(execute, cases)):
            archive.write(json.dumps(row, separators=(",", ":"), allow_nan=False).encode() + b"\n")
            archive.flush()
            print(f"{i + 1}/{len(cases)} {row['stream']}", flush=True)
    os.link(partial, path)
    partial.unlink()
    print(platform.python_version(), platform.system(), platform.machine(), args.workers, "workers")


if __name__ == "__main__":
    main()
