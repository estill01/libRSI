"""Nested search over dispatch portfolios, with separated calibration and terminal jobs."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import platform
import sys
import time
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import digest
from librsi.resources import Budget, Ledger
from librsi.search import Space, search

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "benchmarks/discovery/inputs/jobshop.json.gz"
INPUT = "17d12fcb317057188a00deab413b2b321b0ab2d9b2526ae8c9676e33b6b4d0a4"
# The incumbent uses the earliest start, then shortest duration.
BASE = "ready-short"
RANKS = ("long", "work", "steps", "waiting", "tail", "fraction", "load")
RULES = tuple(f"{mode}-{rank}" for mode in ("ready", "conflict") for rank in RANKS)
EXPERT = (
    "conflict-work",
    "ready-work",
    "conflict-steps",
    "ready-steps",
    "conflict-tail",
    "ready-tail",
    "conflict-load",
    "ready-load",
)
SOURCE = ("original", "expert", "memory", "proposal")
TARGET = (*SOURCE, "one", "direct3", "direct8", "expert3", "expert8")


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def fingerprint(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def split() -> tuple[Row, dict[str, list[str]]]:
    raw = gzip.decompress(DATA.read_bytes())
    require(fingerprint(raw) == INPUT, "Unexpected scheduling corpus")
    tasks = json.loads(raw)
    assigned: dict[str, list[str]] = {"training": [], "terminal": []}
    keys = set()
    for name, job in sorted(
        tasks.items(), key=lambda item: fingerprint(("selector-1/" + item[0]).encode())
    ):
        durations, machines = job["duration_matrix"], job["machines_matrix"]
        signature = digest([durations, machines])
        require(signature not in keys, "Duplicate workload")
        keys.add(signature)
        count = len(durations) * len(durations[0])
        assigned["training" if count <= 480 else "terminal"].append(name)
    small = assigned["training"]
    groups = dict(
        development=small[:8],
        qualification=small[8:18],
        confirmation=small[18:28],
        terminal=assigned["terminal"],
    )
    require(list(map(len, groups.values())) == [8, 10, 10, 50], "Unexpected cohort sizes")
    return tasks, groups


def solve(job: Row, rule: str) -> tuple[int, bytes]:
    """Return job IDs in serial generation order and a feasible completion time."""
    mode, method = rule.split("-")
    require(rule == BASE or rule in RULES, "Unknown dispatch rule")
    durations, machines = job["duration_matrix"], job["machines_matrix"]
    height, width = len(durations), len(durations[0])
    done = [0] * height
    finished = [0] * height
    free = [0] * width
    remaining = [sum(row) for row in durations]
    load = [0] * width
    for row, route in zip(durations, machines, strict=True):
        for amount, machine in zip(row, route, strict=True):
            load[machine] += amount
    order = bytearray()
    for _ in range(height * width):
        # (earliest finish, earliest start, job, machine, duration)
        moves = []
        for i, k in enumerate(done):
            if k == width:
                continue
            m = machines[i][k]
            start = max(finished[i], free[m])
            length = durations[i][k]
            moves.append((start + length, start, i, m, length))
        if mode == "ready":
            first = min(move[1] for move in moves)
            eligible = [move for move in moves if move[1] == first]
        else:
            end, _, _, resource, _ = min(moves)
            eligible = [move for move in moves if move[3] == resource and move[1] < end]

        def priority(move: tuple[int, int, int, int, int]) -> tuple[float, int, int]:
            _, start, i, _, length = move
            if method == "work":
                value: float = -remaining[i]
            elif method == "steps":
                value = done[i]
            elif method == "long":
                value = -length
            elif method == "waiting":
                value = finished[i]
            elif method == "tail":
                value = length - remaining[i]
            elif method == "fraction":
                value = length / remaining[i]
            elif method == "load":
                # Attend to work heading next to a busy machine.
                k = done[i] + 1
                value = -load[machines[i][k]] if k < width else 0
            else:
                value = length
            return value, start, i

        end, _, i, m, length = min(eligible, key=priority)
        order.append(i)
        finished[i] = free[m] = end
        done[i] += 1
        remaining[i] -= length
        load[m] -= length
    return max(finished), bytes(order)


def witness(job: Row, order: bytes) -> int:
    """Independently place every operation at its earliest feasible time."""
    route, duration = job["machines_matrix"], job["duration_matrix"]
    machines: dict[int, int] = {}
    clocks = [0] * len(route)
    positions = [0] * len(route)
    for i in order:
        require(i < len(route) and positions[i] < len(route[i]), "Invalid job sequence")
        j = positions[i]
        resource = route[i][j]
        finish = max(clocks[i], machines.get(resource, 0)) + duration[i][j]
        clocks[i] = machines[resource] = finish
        positions[i] += 1
    require(positions == list(map(len, route)), "Incomplete solution")
    return max(clocks)


def score(job: Row, span: int) -> float:
    bound = job["metadata"]["lower_bound"]
    require(0 < bound <= span, "Contradiction with the published lower bound")
    return 100 * bound / span


def clock() -> tuple[int, int]:
    return time.process_time_ns(), time.perf_counter_ns()


def elapsed(start: tuple[int, int]) -> Row:
    cpu, wall = clock()
    return dict(cpu_ns=cpu - start[0], wall_ns=wall - start[1])


def probe(job: Row, rule: str) -> Row:
    start = clock()
    span, order = solve(job, rule)
    require(witness(job, order) == span, "Schedule does not replay")
    return dict(
        rule=rule, makespan=span, order=order.hex(), score=score(job, span), **elapsed(start)
    )


def run(
    job: Row, name: str, base: float, methods: Sequence[str] | None, n: int, ledger: Ledger
) -> Row:
    """One ordinary libRSI search. The meta procedure can change its proposal order."""
    start = clock()
    before = ledger.remaining_evaluations
    calls: list[Row] = []

    def evaluate(config: Any) -> tuple[float]:
        row = probe(job, config["rule"])
        calls.append(row)
        return (row["score"],)

    result = search(
        Space({"rule": list(RULES if methods is None else methods)}),
        evaluate,
        ledger=ledger,
        baseline=(base,),
        seed=int(fingerprint(name.encode())[:8], 16),
        strategy="adaptive" if methods is None else "grid",
        max_trials=n,
    )
    require(before - ledger.remaining_evaluations == len(calls) == n, "Search bill changed")
    require(len(set(r["rule"] for r in calls)) == n, "Repeated method")
    for trial, record in zip(result.trials, calls, strict=True):
        require(
            trial.config["rule"] == record["rule"] and trial.scores == (record["score"],),
            "Unbound call",
        )
        record.update(strategy=trial.strategy, seed=trial.seed)
    require(result.best is not None, "No valid schedule")
    return dict(calls=calls, score=max(base, max(r["score"] for r in calls)), **elapsed(start))


def optimize(training: Row, account: Ledger) -> Row:
    """Change how search spends two probes on an instance using disjoint source jobs."""
    start = clock()
    pairs = ["+".join(pair) for pair in itertools.combinations(RULES, 2)]
    matrix = [
        {
            r["rule"]: max(r["score"], item["baseline"]["score"])
            for r in item["arms"]["matrix"]["calls"]
        }
        for item in training.values()
    ]

    def evaluate(config: Any) -> tuple[float]:
        a, b = config["pair"].split("+")
        return (fmean(max(row[a], row[b]) for row in matrix),)

    result = search(
        Space({"pair": pairs}),
        evaluate,
        ledger=account,
        strategy="grid",
        evaluation_meter="compute_units",
        max_trials=len(pairs),
        seed=1214,
    )
    require(
        len(result.trials) == len(pairs) == 91 and result.best is not None, "Incomplete pair search"
    )
    if result.best is None:
        raise ValueError("No best pair")
    learned = result.best.config["pair"].split("+")
    table = [dict(pair=t.config["pair"], score=t.scores[0]) for t in result.trials]
    timer = elapsed(start)
    start = clock()
    leader = sorted(RULES, key=lambda k: -fmean(row[k] for row in matrix))[:2]
    return dict(proposal=learned, memory=leader, table=table, memory_timer=elapsed(start), **timer)


def screen(phase: Row) -> Row:
    effects = {}
    for arm in ("original", "expert", "memory"):
        effect = paired_effect(
            [r["arms"]["proposal"]["score"] - r["arms"][arm]["score"] for r in phase.values()],
            alpha=0.01,
            comparisons=6,
        )
        effects[arm] = effect.to_dict()
    return effects


def assignments(order: Row) -> dict[str, tuple[Sequence[str] | None, int]]:
    return dict(
        matrix=(RULES, len(RULES)),
        original=(None, 2),
        proposal=(order["proposal"], 2),
        expert=(EXPERT[:2], 2),
        memory=(order["memory"], 2),
        one=(EXPERT[:1], 1),
        direct3=(None, 3),
        direct8=(None, 8),
        expert3=(EXPERT[:3], 3),
        expert8=(EXPERT, 8),
    )


def phase(
    tasks: Row, roster: list[str], order: Row | None, ledger: Ledger, *, terminal: bool = False
) -> Row:
    recorded = {}
    for name in roster:
        job = tasks[name]
        child = ledger.child(name)
        child.charge(evaluations=1)
        baseline = probe(job, BASE)
        menu = assignments(order) if order else {"matrix": (RULES, len(RULES))}
        arms: Row = {}
        active = (TARGET if terminal else SOURCE) if order else ("matrix",)
        for arm in sorted(active, key=lambda k: fingerprint(f"arm/{name}/{k}".encode())):
            methods, n = menu[arm]
            arms[arm] = run(job, name, baseline["score"], methods, n, child.child(arm))
        recorded[name] = dict(baseline=baseline, arms=arms)
    return recorded


def run_source(tasks: Row, groups: dict[str, list[str]]) -> Row:
    account = Ledger(Budget(evaluations=300, compute_units=91))
    dev = phase(tasks, groups["development"], None, account)
    order = optimize(dev, account.child("outer"))
    panels: Row = {}
    gates: Row = {}
    timer = clock()
    gate_cpu = 0
    gate_wall = 0
    for group in ("qualification", "confirmation"):
        panels[group] = phase(tasks, groups[group], order, account)
        started = clock()
        gates[group] = screen(panels[group])
        spent = elapsed(started)
        gate_cpu += spent["cpu_ns"]
        gate_wall += spent["wall_ns"]
    qualified = all(x["lower"] > 0 for row in gates.values() for x in row.values())
    require(
        account.remaining_evaluations == 0 and account.usage["compute_units"] == 91,
        "Incomplete setup",
    )
    return dict(
        development=dev,
        **panels,
        order=order,
        gates=gates,
        qualified=qualified,
        gate_timer=dict(cpu_ns=gate_cpu, wall_ns=gate_wall),
        panels_timer=elapsed(timer),
        evaluations=300,
        compute_units=91,
    )


def run_target(tasks: Row, groups: dict[str, list[str]], source: Row) -> Row:
    account = Ledger(Budget(evaluations=1600))
    terminal = phase(tasks, groups["terminal"], source["order"], account, terminal=True)
    require(account.remaining_evaluations == 0, "Incomplete terminal measurements")
    return dict(terminal=terminal, evaluations=1600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--expect")
    args = parser.parse_args()
    require((args.source is None) == (args.expect is None), "Pin the source stage")
    timer = clock()
    tasks, groups = split()
    provenance = dict(
        data=INPUT,
        groups=groups,
        rules=RULES,
        expert=EXPERT,
        python=platform.python_version(),
        system=platform.system(),
        library=version("libRSI"),
        program=fingerprint(Path(__file__).read_bytes()),
        argv=sys.argv[1:],
    )
    if args.source is not None:
        raw = args.source.read_bytes()
        require(fingerprint(raw) == args.expect, "Unexpected source result")
        source = json.loads(gzip.decompress(raw))
        for key in ("program", "groups", "data", "python", "library"):
            require(source["provenance"][key] == provenance[key], "Runner or source changed")
        provenance["source"] = args.expect
    with args.output.open("xb") as target:
        result = run_target(tasks, groups, source) if args.source else run_source(tasks, groups)
        row = dict(provenance=provenance, **result, **elapsed(timer))
        output = gzip.compress(
            json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
            compresslevel=9,
            mtime=0,
        )
        target.write(output)
    print(
        args.output.name, fingerprint(output), result["evaluations"], row["cpu_ns"], row["wall_ns"]
    )


if __name__ == "__main__":
    main()
