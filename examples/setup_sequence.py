"""Score repeated production cycles with directed, synthetic setup times in minutes."""

from __future__ import annotations

import math
import random
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


def workload(seed: int, family: int, *, size: int = 14) -> dict[str, Any]:
    """Generate uniform, grouped, geometric or sparse low-cost transitions."""
    if type(size) is not int or not 3 <= size <= 20:
        raise ValueError("expected 3 to 20 jobs")
    rng = random.Random(seed)
    groups = rng.sample([i % 4 for i in range(size)], size)
    points = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(size)]
    costs = []
    for i in range(size):
        row = []
        for j in range(size):
            if i == j:
                value = 0
            elif family == 0:
                value = rng.randint(1, 99)
            elif family == 1:
                value = rng.randint(1, 20) if groups[i] == groups[j] else rng.randint(30, 99)
            elif family == 2:
                distance = math.dist(points[i], points[j])
                value = max(1, round(distance * rng.uniform(0.5, 1.5)))
            elif family == 3:
                value = rng.randint(1, 10) if rng.random() < 0.22 else rng.randint(35, 99)
            else:
                raise ValueError("unknown workload family")
            row.append(value)
        costs.append(row)
    return {"id": f"setup-{seed}", "family": family, "costs": costs}


def cost(matrix: Sequence[Sequence[int]], order: Sequence[int]) -> int:
    """Count every transition, including the last job's return to the first."""
    return sum(matrix[a][b] for a, b in zip(order, [*order[1:], order[0]], strict=True))


def greedy(matrix: Sequence[Sequence[int]]) -> list[int]:
    """Strong reference: best nearest-neighbor cycle over every starting job."""
    routes = []
    for start in range(len(matrix)):
        order = [start]
        while len(order) < len(matrix):
            order.append(
                min(
                    (j for j in range(len(matrix)) if j not in order),
                    key=lambda j: (matrix[order[-1]][j], j),
                )
            )
        offset = order.index(0)
        routes.append(order[offset:] + order[:offset])
    return min(routes, key=lambda route: (cost(matrix, route), route))


def local_search(matrix: Sequence[Sequence[int]], initial: Sequence[int]) -> list[int]:
    """Run a deterministic relocate/swap hill climb to a local minimum."""
    order = list(initial)
    while True:
        best, best_cost = order, cost(matrix, order)
        for i in range(1, len(order)):
            removed = order[:i] + order[i + 1 :]
            for j in range(1, len(order)):
                candidate = removed[:j] + [order[i]] + removed[j:]
                value = cost(matrix, candidate)
                if value < best_cost:
                    best, best_cost = candidate, value
                candidate = list(order)
                candidate[i], candidate[j] = candidate[j], candidate[i]
                value = cost(matrix, candidate)
                if value < best_cost:
                    best, best_cost = candidate, value
        if best == order:
            return order
        order = best


def build_oracle(output: Path) -> Path:
    """Compile the bundled Held–Karp reference in a caller-owned workspace."""
    output = output.absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O2",
            str(Path(__file__).with_name("sequence_oracle.cpp")),
            "-o",
            str(output),
        ],
        check=True,
        timeout=60,
    )
    return output


class SequenceProblem:
    """Freeze a workload and its greedy baseline. Exact scoring is optional."""

    def __init__(self, data: Mapping[str, Any], oracle: Path | None = None) -> None:
        self.identifier = data["id"]
        if not isinstance(self.identifier, str) or not self.identifier.strip():
            raise ValueError("a workload needs an identifier")
        self.matrix = tuple(tuple(row) for row in data["costs"])
        self.n = len(self.matrix)
        if not 3 <= self.n <= 20 or any(len(row) != self.n for row in self.matrix):
            raise ValueError("expected a square matrix for 3 to 20 jobs")
        for i, row in enumerate(self.matrix):
            if any(
                type(value) is not int or not int(i != j) <= value <= 1_000_000
                for j, value in enumerate(row)
            ):
                raise ValueError(
                    "setup times between distinct jobs must be positive integer minutes"
                )
        self.starting_order = greedy(self.matrix)
        self.starting_cost = cost(self.matrix, self.starting_order)
        self.optimal_cost: int | None = None
        self.optimal_order: list[int] | None = None
        if oracle is not None:
            text = str(self.n) + "\n" + "\n".join(" ".join(map(str, row)) for row in self.matrix)
            value, route = subprocess.check_output(
                [str(oracle.resolve())], input=text, text=True, timeout=30
            ).splitlines()
            self.optimal_cost = int(value)
            self.optimal_order = list(map(int, route.split()))
            if (
                sorted(self.optimal_order) != list(range(self.n))
                or self.optimal_order[0] != 0
                or cost(self.matrix, self.optimal_order) != self.optimal_cost
                or self.optimal_cost > self.starting_cost
            ):
                raise ValueError("invalid reference cycle or cost")

    def quality(self, minutes: int) -> float | None:
        """Report the optimum divided by observed minutes when a reference exists."""
        return self.optimal_cost / minutes if self.optimal_cost is not None else None

    def parse(self, configuration: Mapping[str, Any]) -> list[int]:
        if set(configuration) != {"order"} or not isinstance(configuration["order"], str):
            raise ValueError("expected one order string")
        order = [int(value.strip()) for value in configuration["order"].split(",")]
        if sorted(order) != list(range(self.n)) or order[0] != 0:
            raise ValueError("order must start at zero and contain each job exactly once")
        return order

    def trace(self, order: Sequence[int]) -> list[dict[str, int]]:
        return [
            {"from": a, "to": b, "minutes": self.matrix[a][b]}
            for a, b in zip(order, [*order[1:], order[0]], strict=True)
        ]

    def evaluate(self, choices: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Keep the cheapest valid proposal only if it improves the baseline."""
        candidates: list[dict[str, Any]] = []
        for choice in choices:
            raw = choice.get("configuration")
            configuration = dict(raw) if isinstance(raw, Mapping) else {}
            try:
                order = self.parse(configuration)
                candidates.append(
                    {
                        "configuration": configuration,
                        "valid": True,
                        "cost": cost(self.matrix, order),
                        "transitions": self.trace(order),
                    }
                )
            except ValueError as error:
                candidates.append(
                    {
                        "configuration": configuration,
                        "valid": False,
                        "error": str(error),
                    }
                )
        best = min((r for r in candidates if r["valid"]), key=lambda r: r["cost"], default=None)
        if best is not None and best["cost"] < self.starting_cost:
            selected, chosen_cost = best["configuration"], best["cost"]
        else:
            selected = {"order": ",".join(map(str, self.starting_order))}
            chosen_cost = self.starting_cost
        return {
            "selected": selected,
            "cost": chosen_cost,
            "quality": self.quality(chosen_cost),
            "starting_cost": self.starting_cost,
            "optimal_cost": self.optimal_cost,
            "candidates": candidates,
        }
