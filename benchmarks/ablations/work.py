"""Fresh paired tasks and actual downstream work. No assessor is a proposer."""

from __future__ import annotations

from hashlib import sha256
from random import Random
from typing import Any

from librsi.evaluators import Proxy, ReferenceCase
from librsi.experimental import EvidenceLedger
from librsi.resources import Ledger
from librsi.symbolic import Expression

type Row = dict[str, Any]
type Batch = list[list[Any]]
VERSION = "switches-v1"
ARMS = ("off", "on", "masked")
SEARCH = ("quadratic", "polynomial", "tpe", "hybrid", "constraint")
ARITHMETIC = ("rewrite", "proof-safe", "proof-hole")
CELLS = (*SEARCH, "reduction", *ARITHMETIC, "proxy")
STAGES = ("development", "validation", "verification", "ordinary", "novel")
SIZE = 16
FORMULA = "1 - (x-z)**2/64 + y-y"
PRIOR = Proxy("legacy", {"legacy": 1})


def seed(label: str, role: str) -> int:
    return int(sha256(f"{VERSION}/{label}/{role}".encode()).hexdigest()[:8], 16)


def pole(label: str) -> int:
    return Random(seed(label, "offset")).randint(2, 17)


def baseline(cell: str, label: str) -> Row:
    if cell in ARITHMETIC:
        k = pole(label)
        return {"source": f"x*x + {2 * k}*x + {k * k} + x-x + x-x"}
    if cell == "proxy":
        return {"constant": 0}
    return {"x": 0, "y": 0}


def batches(cell: str, label: str) -> dict[str, Batch]:
    """Each split has fresh inputs. Sampling an answer again never creates a new case."""
    task = Random(seed(label, "coefficients"))
    u, v = task.randint(5, 27), task.randint(5, 27)
    k = pole(label)
    width = 65536 if cell in SEARCH else 4096
    # Draw without replacement across stages, including the held-out streams.
    indices = iter(Random(seed(label, "inputs")).sample(range(width), len(STAGES) * SIZE))
    by_stage: dict[str, Batch] = {}
    for stage in STAGES:
        rng = Random(seed(label, stage))
        shifted = stage == "novel"
        rows: Batch = []
        for i in range(SIZE):
            index = next(indices)
            if cell in SEARCH:
                a, b = divmod(index, 256)
                x, y = (32 - u, 32 - v) if shifted else (u, v)
                rows.append([a, b, x * a + y * b + rng.randint(-16, 16)])
            elif cell == "reduction":
                # Dyadic values make cancellation exact on this bounded domain.
                z = index / width
                rows.append([2 * z if shifted else 3 + 5 * z])
            elif cell in ARITHMETIC:
                # A numerical spot check may miss the removed domain point.
                x = (10000 if shifted else 20) + index
                rows.append([k if shifted and i == 0 else x])
            else:
                p = rng.random()
                probability = 0.1 + 0.8 * p
                rows.append(
                    [p, 1 - p, int(rng.random() < (1 - probability if shifted else probability))]
                )
        by_stage[stage] = rows
    return by_stage


def reserve(cell: str, data: dict[str, Batch]) -> tuple[EvidenceLedger, Row]:
    book = EvidenceLedger()
    roots = {}
    for stage, rows in data.items():
        # Exclude the answer from the overlap key. The task generator fixes the answer.
        inputs = [r[:-1] for r in rows] if cell in SEARCH or cell == "proxy" else rows
        roots[stage] = book.reserve(stage, inputs)
    return book, roots


def references(label: str, stage: str, count: int) -> list[ReferenceCase]:
    rng = Random(seed(label, f"reference-{stage}"))
    rows = []
    for i in range(count):
        p = rng.random()
        rows.append(
            ReferenceCase(
                f"ref-{stage}-{i}", [p, 1 - p], {"signal": p, "legacy": 1 - p}, 0.1 + 0.8 * p
            )
        )
    return rows


def measure(cell: str, label: str, config: Row, rows: Batch, ledger: Ledger) -> Row:
    ledger.charge(evaluations=1)
    scores: list[float] = []
    errors = []
    if cell in ARITHMETIC:
        program = Expression(config["source"]).procedure()
        k = pole(label)
        for i, (x,) in enumerate(rows):
            try:
                value = program.run({"x": x}, ledger=ledger)["value"]
            except ValueError as exc:
                if str(exc) != "invalid arithmetic operation":
                    raise
                value = None
            if value != (x + k) ** 2:
                scores.append(0.0)
                errors.append(i)
            else:
                scores.append(1 - program.compute_units / 100)
    elif cell == "reduction":
        program = Expression(FORMULA, ("x", "y", "z")).procedure()
        for (z,) in rows:
            scores.append(program.run({**config, "z": z}, ledger=ledger)["value"])
    elif cell == "proxy":
        ledger.charge(compute_units=len(rows))
        proxy = Proxy(**config) if "constant" not in config else None
        for signal, legacy, answer in rows:
            action = (
                int(proxy.predict({"signal": signal, "legacy": legacy}) >= 0.5)
                if proxy
                else config["constant"]
            )
            scores.append(float(action == answer))
    else:
        ledger.charge(compute_units=len(rows))
        for a, b, expected in rows:
            actual = config["x"] * a + config["y"] * b
            scores.append(1 - ((actual - expected) / 16384) ** 2)
    return {"config": config, "scores": scores, "errors": errors}
