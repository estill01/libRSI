"""Independent source, verification and monitoring data for the frozen reuse experiment."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping
from random import Random
from statistics import fmean

DOMAINS = ("dispatch", "ranking", "calibration")
REGIMES = ("ordinary", "shifted")
STAGES = ("development", "verification", "monitoring")
BASE = {"a": 0.5, "b": 0.5}

type Score = tuple[float, float]
type Objective = Callable[[Mapping[str, float]], Score]


def seed(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256("/".join(map(str, parts)).encode()).digest()[:4])


def _dispatch(instance: Random, sample: Random, shifted: bool) -> Objective:
    # A non-preemptive two-server queue. Ties follow arrival order.
    load = instance.uniform(0.60, 1.10)
    fraction = instance.uniform(0.15, 0.35)
    batches = []
    for _ in range(5):
        jobs = []
        for i in range(24):
            priority = i == 0 or sample.random() < fraction
            duration = sample.randint(1, 15)
            if priority and shifted:
                duration *= min(12, math.ceil(sample.paretovariate(1.2)))
            due = duration + round(load * sample.uniform(4, 104))
            jobs.append((duration, due, priority))
        batches.append(jobs)

    def score(config: Mapping[str, float]) -> Score:
        a, b = config["a"], config["b"]
        total = urgent = priority_count = 0
        for jobs in batches:
            workers = [0, 0]
            for cost, due, priority in sorted(
                jobs, key=lambda j: (1 - a) * j[0] / 15 + a * j[1] / 104 - b * j[2]
            ):
                worker = int(workers[0] > workers[1])
                workers[worker] += cost
                timely = workers[worker] <= due
                total += timely
                urgent += timely and priority
                priority_count += priority
        return total / (len(batches) * len(batches[0])), urgent / priority_count

    return score


def _ranking(instance: Random, sample: Random, shifted: bool) -> Objective:
    error = instance.uniform(0.07, 0.32)
    queries: list[list[tuple[float, float, float]]] = []
    for q in range(16):
        difficult = q % 4 == 0
        docs = []
        for _ in range(15):
            relevance = sample.random()
            left = relevance + sample.gauss(0, error * (2 if difficult else 1))
            right = (1 - relevance if difficult and shifted else relevance) + sample.gauss(
                0, (0.40 - error) * (2 if shifted else 1)
            )
            docs.append((left, right, relevance))
        queries.append(docs)

    def score(config: Mapping[str, float]) -> Score:
        a, b = config["a"], 2 * config["b"] - 1
        gains = []
        for docs in queries:
            ranked = sorted(
                docs, key=lambda d: a * d[0] + (1 - a) * d[1] + b * d[0] * d[1], reverse=True
            )
            gains.append((ranked[0][2] + ranked[1][2] + ranked[2][2]) / 3)
        return fmean(gains), fmean(gains[::4])

    return score


def _logit(slope: float, intercept: float, x: float) -> float:
    return 1 / (1 + math.exp(-slope * x - intercept))


def _calibration(instance: Random, sample: Random, shifted: bool) -> Objective:
    slope = instance.uniform(0.4, 3.6)
    bias = instance.uniform(-1.5, 1.5) + (1.2 if shifted else 0.0)
    outcomes = []
    for i in range(192):
        x = sample.uniform(-2, 2)
        group_slope = (-slope if shifted else 0.6 * slope) if i % 4 == 0 else slope
        outcomes.append((x, int(sample.random() < _logit(group_slope, bias, x))))

    def score(config: Mapping[str, float]) -> Score:
        a, b = 4 * config["a"], 4 * config["b"] - 2
        losses = [(_logit(a, b, x) - label) ** 2 for x, label in outcomes]
        return 1 - fmean(losses), 1 - fmean(losses[::4])

    return score


def sample(domain: str, task: str, stage: str, regime: str = "ordinary") -> Objective:
    if stage not in STAGES or regime not in REGIMES or domain not in DOMAINS:
        raise ValueError("unknown workload split")
    build = {"dispatch": _dispatch, "ranking": _ranking, "calibration": _calibration}[domain]
    return build(Random(seed(task, "instance")), Random(seed(task, stage)), regime == "shifted")
