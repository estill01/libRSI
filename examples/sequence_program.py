"""Improve a production cycle with a bounded sequence of local searches.

Each nonempty program receives 256 candidate evaluations. A new stage can
continue, roll back to the best order or kick off with random swaps. The
returned cycle always retains the best score across stages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from librsi.resources import Budget, Ledger

if TYPE_CHECKING or not __package__:
    from setup_sequence import SequenceProblem, build_oracle, cost, workload
else:
    from .setup_sequence import SequenceProblem, build_oracle, cost, workload

BUDGET = 256
BASE_PROGRAM = {"program": '{"stages":[]}'}


def _unique(fields: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("duplicate program field")
    return result


def parse_program(
    configuration: Mapping[str, Any], *, allow_baseline: bool = True
) -> dict[str, Any]:
    """Validate a closed JSON grammar before spending any evaluation budget."""
    if set(configuration) != {"program"} or not isinstance(configuration["program"], str):
        raise ValueError("expected one program JSON string")
    if len(configuration["program"]) > 6000:
        raise ValueError("program too long")
    try:
        program = json.loads(configuration["program"], object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("program nested too deeply") from exc
    if not isinstance(program, dict) or set(program) != {"stages"}:
        raise ValueError("program must contain only stages")
    stages = program["stages"]
    if not isinstance(stages, list) or not (0 if allow_baseline else 1) <= len(stages) <= 6:
        raise ValueError("invalid stage count")
    fields = {
        "operators",
        "sampling",
        "acceptance",
        "temperature",
        "cooling",
        "restart",
        "kick",
        "weight",
    }
    for stage in stages:
        if not isinstance(stage, dict) or set(stage) != fields:
            raise ValueError("stage fields do not match the program contract")
        ops = stage["operators"]
        if (
            not isinstance(ops, list)
            or not ops
            or any(not isinstance(x, str) for x in ops)
            or len(set(ops)) != len(ops)
            or not set(ops) <= {"swap", "relocate", "reverse"}
        ):
            raise ValueError("invalid operators")
        for key, choices in {
            "sampling": {"random", "expensive", "scan"},
            "acceptance": {"improve", "anneal", "threshold"},
            "restart": {"continue", "best", "kick"},
        }.items():
            if not isinstance(stage[key], str) or stage[key] not in choices:
                raise ValueError(f"invalid {key}")
        for key, limit in (("temperature", 0.2), ("cooling", 1)):
            if type(stage[key]) not in (int, float) or not 0 <= stage[key] <= limit:
                raise ValueError(f"invalid {key}")
        for key, low, high in (("kick", 0, 4), ("weight", 1, 100)):
            if type(stage[key]) is not int or not low <= stage[key] <= high:
                raise ValueError(f"invalid {key}")
    return program


def mutate(order: Sequence[int], operator: str, i: int, j: int) -> list[int]:
    result = list(order)
    if operator == "swap":
        result[i], result[j] = result[j], result[i]
    elif operator == "relocate":
        result.insert(j, result.pop(i))
    elif operator == "reverse":
        a, b = sorted((i, j))
        result[a : b + 1] = reversed(result[a : b + 1])
    else:
        raise ValueError("invalid operator")
    return result


def execute(
    configuration: Mapping[str, Any], problem: SequenceProblem, *, ledger: Ledger | None = None
) -> dict[str, Any]:
    """Charge each candidate before scoring. Baseline and oracle setup are separate."""
    stages = parse_program(configuration)["stages"]
    if ledger is None:
        ledger = Ledger(Budget(evaluations=BUDGET))
    seed = int.from_bytes(hashlib.sha256(problem.identifier.encode()).digest()[:8], "big")
    rng = random.Random(seed)
    best = list(problem.starting_order)
    current = list(best)
    best_cost = current_cost = problem.starting_cost
    used = 0
    trace = []
    total_weight = sum(s["weight"] for s in stages)
    for stage_index, stage in enumerate(stages):
        count = (
            BUDGET - used
            if stage_index == len(stages) - 1
            else BUDGET * stage["weight"] // total_weight
        )
        if stage["restart"] in ("best", "kick"):
            current = list(best)
            current_cost = best_cost
        before = best_cost
        for step in range(count):
            if step == 0 and stage["restart"] == "kick":
                candidate = list(best)
                for _ in range(stage["kick"]):
                    i, j = rng.sample(range(1, problem.n), 2)
                    candidate = mutate(candidate, "swap", i, j)
            else:
                if stage["sampling"] == "scan":
                    i = 1 + (step // (problem.n - 2)) % (problem.n - 1)
                    other = [j for j in range(1, problem.n) if j != i]
                    j = other[step % len(other)]
                elif stage["sampling"] == "expensive":
                    i = rng.choices(
                        list(range(1, problem.n)),
                        weights=[
                            problem.matrix[current[k - 1]][current[k]] for k in range(1, problem.n)
                        ],
                    )[0]
                    j = rng.choice([j for j in range(1, problem.n) if j != i])
                else:
                    i, j = rng.sample(range(1, problem.n), 2)
                operator = stage["operators"][step % len(stage["operators"])]
                candidate = mutate(current, operator, i, j)
            ledger.charge(evaluations=1)
            value = cost(problem.matrix, candidate)
            used += 1
            if value < best_cost:
                best, best_cost = list(candidate), value
            delta = value - current_cost
            temperature = (
                stage["temperature"]
                * problem.starting_cost
                * (1 - stage["cooling"] * step / max(1, count - 1))
            )
            accept = delta < 0
            if stage["acceptance"] == "threshold":
                accept = delta <= temperature
            elif stage["acceptance"] == "anneal" and not accept and temperature > 0:
                accept = rng.random() < math.exp(-delta / temperature)
            if accept or (step == 0 and stage["restart"] == "kick"):
                current, current_cost = candidate, value
        trace.append(
            {
                "stage": stage_index,
                "evaluations": count,
                "cost_before": before,
                "best_cost": best_cost,
            }
        )
    return {
        "order": best,
        "cost": best_cost,
        "quality": problem.quality(best_cost),
        "cost_reduction": 1 - best_cost / problem.starting_cost,
        "evaluations": used,
        "stages": trace,
    }


def demonstrate(oracle: Path | None = None) -> dict[str, Any]:
    """Explore expensive transitions first, then scan moves from the best cycle."""
    problem = SequenceProblem(workload(1234, 0), oracle)
    explore = {
        "operators": ["relocate", "swap", "reverse"],
        "sampling": "expensive",
        "acceptance": "anneal",
        "temperature": 0.04,
        "cooling": 1,
        "restart": "continue",
        "kick": 0,
        "weight": 1,
    }
    refine = {**explore, "sampling": "scan", "acceptance": "improve", "restart": "best"}
    configuration = {"program": json.dumps({"stages": [explore, refine]})}
    return {
        "workload": problem.identifier,
        "unit": "minutes per cycle",
        "starting_cost": problem.starting_cost,
        "optimal_cost": problem.optimal_cost,
        **execute(configuration, problem),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", action="store_true", help="Compile a C++17 reference solver")
    args = parser.parse_args()
    if args.oracle and not shutil.which("c++"):
        parser.error("--oracle requires a C++17 compiler named c++")
    with TemporaryDirectory() as directory:
        reference = build_oracle(Path(directory) / "oracle") if args.oracle else None
        print(json.dumps(demonstrate(reference), indent=2))
