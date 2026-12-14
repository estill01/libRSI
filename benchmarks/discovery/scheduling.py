"""Finite job-shop search and a separate feasibility checker over public instances."""

from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter_ns
from typing import Any

from .applications import Application
from .evidence import Record, View

type Schedule = list[tuple[int, int, int, int]]
LIMIT = 250_000_000


def check(job: View, schedule: Sequence[Sequence[int]]) -> int:
    """Check exact operations and resource use, without trusting reported costs."""
    machines = job["machines_matrix"]
    durations = job["duration_matrix"]
    done = [0] * len(machines)
    finished = [0] * len(machines)
    available = [0] * len(machines[0])
    for i, m, start, end in schedule:
        if (
            any(type(n) is not int or n < 0 for n in (i, m, start, end))
            or i >= len(done)
            or m >= len(available)
        ):
            raise ValueError("invalid resource")
        k = done[i]
        if k >= len(machines[i]) or machines[i][k] != m or durations[i][k] != end - start:
            raise ValueError("wrong operation or duration")
        if start < max(finished[i], available[m]):
            raise ValueError("overlapping machine or precedence violation")
        available[m] = finished[i] = end
        done[i] += 1
    if done != list(map(len, machines)):
        raise ValueError("omitted required work")
    return max(finished)


def solve(job: View, method: str, begin: int) -> Schedule:
    machines = job["machines_matrix"]
    duration = job["duration_matrix"]
    n, width = len(machines), len(machines[0])
    remaining = [[sum(row[i:]) for i in range(width + 1)] for row in duration]
    beam = 3 if method == "beam" else 2 if method == "narrow" else 1
    paths: list[tuple[list[int], list[int], list[int], Schedule]] = [
        ([0] * n, [0] * n, [0] * width, [])
    ]
    for _ in range(n * width):
        if perf_counter_ns() - begin > LIMIT:
            raise TimeoutError("solver deadline")
        pool = []
        for done, times, free, trace in paths:
            moves = []
            for i, k in enumerate(done):
                if k == width:
                    continue
                m = machines[i][k]
                start = max(times[i], free[m])
                duration_i = duration[i][k]
                end = start + duration_i
                urgency = remaining[i][k]
                if method == "base":
                    rank = (start, duration_i)
                elif method == "work":
                    rank = (-urgency, start)
                elif method == "finish":
                    rank = (end, -urgency)
                else:
                    rank = (start, -urgency)
                moves.append((rank, (i, m, start, end)))
            for _, move in sorted(moves)[:beam]:
                i, m, start, end = move
                steps, t, slots = done.copy(), times.copy(), free.copy()
                steps[i] += 1
                t[i] = slots[m] = end
                lower = max(t[j] + remaining[j][p] for j, p in enumerate(steps))
                pool.append(((lower, end, move), (steps, t, slots, trace + [move])))
        paths = [p for _, p in sorted(pool, key=lambda item: item[0])[:beam]]
    return min(paths, key=lambda p: max(p[1]))[-1]


class JobShop(Application):
    methods = ("base", "finish", "work", "beam", "narrow", "route")
    expert = ("beam",)
    alternative = ("work",)
    design = "narrow"
    routing = "route"

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        begin = perf_counter_ns()
        preferred = "beam" if len(item["duration_matrix"]) <= 15 else "work"
        trace = solve(item, preferred if method == "route" else method, begin)
        makespan = check(item, trace)
        elapsed = perf_counter_ns() - begin
        if elapsed > LIMIT:
            raise TimeoutError("schedule not delivered by deadline")
        bound = item["metadata"]["lower_bound"]
        if not 0 < bound <= makespan:
            raise ValueError("published bound contradiction")
        return dict(
            score=bound / makespan,
            objective=makespan,
            lower_bound=bound,
            relative_gap=makespan / bound - 1,
            solution_ns=elapsed,
            schedule=trace,
        )
