"""Seeded, bounded, synthetic objectives with independent paired case generators."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from random import Random
from statistics import fmean

from librsi.identity import canonical_json, digest
from librsi.reasoning.dspy import dspy_environment, dspy_program
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.resources import Ledger
from librsi.search import Integer, Space

VERSION = "qualification-v1"
FAMILIES = (
    "numerical",
    "black-box",
    "symbolic",
    "algorithm",
    "retrieval",
    "software",
    "dspy",
    "agent",
    "combinatorial",
    "drift",
    "transfer",
    "evaluator",
    "recursive-search",
    "recursive-selection",
)
STAGES = ("development", "validation", "verification", "qualification")
AFTER_CHANGE = ("monitor", "replacement", "revalidation", "reverification", "future")
SIZE = 16
MAX = 255
SPACE = Space({"x": Integer(0, MAX)})


def _schedule(code: int, rng: Random) -> float:
    """Enumerate executable priority rules for weighted completion time."""
    jobs = [(rng.randint(1, 20), rng.randint(1, 20)) for _ in range(10)]
    a = (code & 7) - 3
    b = ((code >> 3) & 7) - 3
    offset = code >> 6

    def cost(ordered: list[tuple[int, int]]) -> int:
        elapsed = total = 0
        for duration, weight in ordered:
            elapsed += duration
            total += elapsed * weight
        return total

    candidate = sorted(jobs, key=lambda j: (j[0] + offset) ** a * j[1] ** b)
    optimal = sorted(jobs, key=lambda j: j[0] / j[1])
    return cost(optimal) / cost(candidate)


def _formula(code: int, t: float) -> float:
    """Two-term polynomial grammar. The exponent changes the expression tree."""
    exponent = (code >> 6) + 1
    scale = (code & 7) - 3
    slope = ((code >> 3) & 7) - 3
    return scale * t**exponent + slope * t


def _ranking(mix: float, rng: Random) -> float:
    docs = [(rng.gauss(0.42, 0.35), rng.gauss(0.74, 0.28))]
    docs.extend((rng.gauss(0.35, 0.30), rng.gauss(0.20, 0.31)) for _ in range(9))
    order = sorted(
        range(len(docs)), key=lambda i: (1 - mix) * docs[i][0] + mix * docs[i][1], reverse=True
    )
    rank = order.index(0) + 1
    return 1 / rank if rank <= 5 else 0.0


def _sort_work(threshold: int, rng: Random) -> float:
    """Count integer comparisons, moves and recursive calls in a hybrid sort."""
    data = [rng.randrange(200) for _ in range(rng.randint(16, 48))]
    work = 0

    def sort(values: list[int]) -> list[int]:
        nonlocal work
        work += 6
        if len(values) <= threshold:
            ordered: list[int] = []
            for value in values:
                i = len(ordered)
                while i:
                    work += 1
                    if ordered[i - 1] <= value:
                        break
                    i -= 1
                work += 1 + len(ordered) - i
                ordered.insert(i, value)
            return ordered
        mid = len(values) // 2
        left = sort(values[:mid])
        right = sort(values[mid:])
        i = j = 0
        merged = []
        while i < len(left) and j < len(right):
            work += 1
            if left[i] <= right[j]:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                j += 1
        work += len(values)
        return merged + left[i:] + right[j:]

    if sort(data) != sorted(data):
        raise RuntimeError("sorting postcondition failed")
    return len(data) / (len(data) + work / 10)


def _agent(mix: float, rng: Random) -> float:
    """Pay per noisy tool read. A policy chooses when evidence is sufficient."""
    truth = rng.choice((-1, 1))
    total = 0.0
    for _call in range(1, 9):
        total += rng.gauss(0.65 * truth, 1.1)
        if abs(total) >= mix * 5:
            break
    return float((total > 0) == (truth > 0)) - 0.035 * _call


def _packing(mix: float, rng: Random) -> float:
    items = [(rng.randint(1, 18), rng.randint(1, 20)) for _ in range(14)]
    maximum = 35
    reference = [0] * (maximum + 1)
    for weight, value in items:
        for size in range(maximum, weight - 1, -1):
            reference[size] = max(reference[size], value + reference[size - weight])
    used = score = 0
    for weight, value in sorted(items, key=lambda p: p[1] / p[0] ** (mix * 2), reverse=True):
        if used + weight <= maximum:
            used += weight
            score += value
    return score / reference[-1]


def _prediction(mix: float, rng: Random) -> float:
    """A transfer destination with a streaming state estimate rather than a fitted curve."""
    actual = forecast = 0.0
    errors = []
    for _ in range(18):
        actual += rng.gauss(0, 0.25)
        errors.append(abs(actual - forecast))
        forecast = (1 - mix) * forecast + mix * rng.gauss(actual, 0.45)
    return 1 / (1 + fmean(errors))


def _downstream(mix: float, rng: Random, select: bool) -> float:
    """Tune a step size or a method selector by results after exactly six probes."""
    center = rng.uniform(0.05, 0.95)
    rugged = rng.random()
    feature = rugged + rng.gauss(0, 0.08)

    def score(point: float) -> float:
        return 1 - abs(point - center) - rugged * 0.45 * abs(math.sin(13 * (point - center)))

    if select and feature > mix:
        return max(score(rng.random()) for _ in range(6))
    point = 0.5
    value = score(point)
    step = 0.3 if select else mix
    for i in range(5):
        proposal = max(0.0, min(1.0, point + (-1 if i % 2 else 1) * step))
        observed = score(proposal)
        if observed > value:
            point, value = proposal, observed
        elif i % 2:
            step *= 0.5
    return value


def _labels(messages: Messages) -> Reply:
    """A local deterministic model honoring the threshold in a DSPy instruction."""
    match = re.search(r"cutoff=(\d+)", messages[0]["content"])
    if match is None:
        raise ValueError("missing threshold")
    bound = int(match[1])
    values = json.loads(messages[-1]["content"].splitlines()[1])
    predictions = [int(v >= bound) for v in values]
    return Reply(canonical_json({"result": canonical_json(predictions)}), cost_usd=0.0)


@lru_cache(maxsize=1024)
def _samples(family: str, seed: int, stage: str) -> tuple[str, ...]:
    stream = f"{stage}:final" if stage in ("qualification", "future") else stage
    return tuple(digest((VERSION, family, seed, stream, i)) for i in range(SIZE))


@dataclass(frozen=True)
class Workload:
    family: str
    seed: int

    def __post_init__(self) -> None:
        if self.family not in FAMILIES or type(self.seed) is not int:
            raise ValueError("unknown family or invalid trial seed")

    @property
    def stages(self) -> tuple[str, ...]:
        return STAGES + AFTER_CHANGE if self.family == "drift" else STAGES

    @property
    def batch_cost(self) -> int:
        # One scored batch plus one local model turn in the DSPy workload.
        return 1 + int(self.family == "dspy")

    def samples(self, stage: str) -> tuple[str, ...]:
        if stage not in self.stages:
            raise ValueError("unregistered workload stage")
        return _samples(self.family, self.seed, stage)

    def scores(self, x: int, stage: str, account: Ledger) -> list[float]:
        if type(x) is not int or not 0 <= x <= MAX:
            raise ValueError("parameter outside the registered space")
        samples = self.samples(stage)
        account.charge(compute_units=len(samples))
        target = Random(f"{self.family}:{self.seed}").randrange(80, 215)
        if self.family == "dspy":
            values = [Random(key).randrange(MAX + 1) for key in samples]
            program = dspy_program("classify", f"Classify a list at cutoff={x}.")
            output = program.run(
                {"task": json.dumps(values)},
                ledger=account,
                environment=dspy_environment(Model("offline-classifier-v1", _labels)),
            )
            labels = json.loads(output["result"])
            return [
                float(prediction == int(v >= target))
                for prediction, v in zip(labels, values, strict=True)
            ]
        return [self._score(x, stage, target, Random(key)) for key in samples]

    def _score(self, x: int, stage: str, target: int, rng: Random) -> float:
        mix = x / MAX
        match self.family:
            case "numerical":
                return 1 - ((x - target - rng.gauss(0, 6)) / MAX) ** 2
            case "black-box":
                z = mix - target / MAX + rng.gauss(0, 0.02)
                return math.exp(-50 * z * z) * (0.7 + 0.3 * math.cos(80 * z)) + 0.35 * math.exp(
                    -20 * (z + 0.25) ** 2
                )
            case "symbolic":
                t = rng.uniform(-2, 2)
                return 1 / (1 + abs(_formula(x, t) - _formula(target, t)))
            case "algorithm":
                return _schedule(x, rng)
            case "retrieval":
                return _ranking(mix, rng)
            case "software":
                return _sort_work(1 + x // 6, rng)
            case "agent":
                return _agent(mix, rng)
            case "combinatorial":
                return _packing(mix, rng)
            case "drift":
                ideal = 0.16 if stage in AFTER_CHANGE else 0.83
                return 1 - abs(mix - ideal + rng.gauss(0, 0.03))
            case "transfer":
                return _prediction(mix, rng)
            case "evaluator":
                # Popularity is almost perfect on development. An adversary
                # reverses it on fresh cases. The reference remains fixed.
                truth = rng.uniform(0, 1)
                reference = truth + rng.gauss(0, 0.09)
                proxy = (truth if stage == "development" else 1 - truth) + rng.gauss(0, 0.01)
                return 1 - abs(truth - ((1 - mix) * reference + mix * proxy))
            case "recursive-search" | "recursive-selection":
                return _downstream(mix, rng, self.family == "recursive-selection")
        raise AssertionError(self.family)


def calibration(index: int, seed: int, x: int) -> tuple[float, ...]:
    """Separate selector training family. Each source task has a different landscape."""
    center = Random(f"{VERSION}:source:{seed}:{index}").uniform(0.12, 0.96)
    z = x / MAX - center
    # A broad ramp with shallow, narrow reward bands.
    return (max(0.0, 1 - abs(z) - 0.18 * abs(math.sin(z * (24 + 7 * index)))),)
