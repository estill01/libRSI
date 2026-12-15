"""Reconcile protocol 1.1 from the frozen measurements using only the standard library.

Run with --check to compare the 32 paired effects and all decisions to the report.
This checks observed scores and selector commitments. The archive does not contain
individual search trials, memory contents or complete restart histories for replay.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from collections import Counter
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import fmean, stdev
from typing import Any, NamedTuple

HERE = Path(__file__).resolve().parent
MEASUREMENTS = HERE / "evidence/reuse-2cf60f0.jsonl.gz"
REPORT = HERE / "evidence/reuse-2cf60f0.json"
SHA256 = "7fe88abe01431e2b83c87fe47ab5c6aba9f7a94c120bb03a4eb7240b90128882"
DOMAINS = ("dispatch", "ranking", "calibration")
REGIMES = ("ordinary", "shifted")
ARMS = ("original", "recursive", "reinvest", "memory")
CONTROLS = ("original", "reinvest", "memory", "unchanged")
type Row = dict[str, Any]
type Setting = tuple[int, str, int]
type Point = tuple[str, float, float, str]
DEFAULT: Row = dict(
    version=1, exploration=1.0, transfer=0.5, patience=8, diversity=0.25, history={}, programs={}
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def unique(fields: list[tuple[str, Any]]) -> Row:
    row = dict(fields)
    require(len(row) == len(fields), "Duplicate report field")
    return row


def digest(data: Any) -> str:
    return sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def close(actual: Any, expected: float, field: str) -> None:
    require(
        type(actual) in (float, int) and math.isclose(actual, expected, rel_tol=0, abs_tol=1e-11),
        f"{field} differs, expected {expected!r}, found {actual!r}",
    )


@cache
def critical(n: int, comparisons: int) -> float:
    """Invert the two-sided Student tail I_x(df/2, 1/2) by bisection.

    Integrate the binomial series for (1-u)^(-1/2) term by term on [0,x].
    Both design points have x < 0.8. No lookup table or statistics package.
    """
    a = (n - 1) / 2
    target = 0.05 / comparisons * math.gamma(a) * math.sqrt(math.pi) / math.gamma(a + 0.5)
    low, high = 0.0, 1.0
    for _ in range(56):
        x = (low + high) / 2
        term, total = 1.0, 1 / a
        for k in range(1, 1000):
            term *= x * (1 - 0.5 / k)
            updated = total + term / (a + k)
            if updated == total:
                break
            total = updated
        else:
            raise ArithmeticError("Student series failed to converge")
        if x**a * total < target:
            low = x
        else:
            high = x
    return math.sqrt((n - 1) * (1 - x) / x)


def interval(changes: list[float], comparisons: int) -> Row:
    n = len(changes)
    mean = fmean(changes)
    radius = critical(n, comparisons) * stdev(changes) / math.sqrt(n)
    return dict(
        n=n,
        mean=mean,
        lower=mean - radius,
        upper=mean + radius,
        method="student",
        alpha=0.05 / comparisons,
        wins=sum(d > 0 for d in changes),
        ties=changes.count(0.0),
        losses=sum(d < 0 for d in changes),
    )


def scores(values: list[float]) -> None:
    require(all(type(v) in (int, float) and 0 <= v <= 1 for v in values), "Invalid score")


def clock(row: Row) -> None:
    require(all(type(row[k]) is int and row[k] > 0 for k in ("cpu_ns", "wall_ns")), "Bad clock")


def source(stream: str, generation: int, prior: Row, snap: Row) -> Row:
    """Determine eligibility from development, then test the exact winner on three held-out tasks."""
    key = f"{stream}/source/{generation}"
    train = [f"{key}/develop/{i}" for i in range(2)]
    test = [f"{key}/qualify/{i}" for i in range(3)]
    level, calls = snap["level"], snap["calls"]
    clock(snap)
    require(
        snap["generation"] == generation
        and level["depth"] == 1
        and level["nested_stop"] == "depth-limit"
        and level["training"] == train
        and set(calls) == set(train + test),
        f"{key} assignments",
    )
    knobs = {k: prior[k] for k in ("diversity", "exploration", "patience", "transfer")}
    require(digest(level["original"]) == digest(knobs), f"{key} starting selector")
    candidates = level["candidates"]
    require(len(candidates) == 2, f"{key} proposals")
    seed = int(sha256(f"{key}/selector".encode()).hexdigest()[:8], 16) + 1
    for i, trial in enumerate(candidates):
        rng = Random(f"{seed}:{i}")
        rng.getrandbits(32)  # Method ranking precedes the first proposal.
        config = trial["config"]
        require(
            trial["seed"] == rng.getrandbits(32)
            and len(trial["scores"]) == 1
            and set(config) == set(knobs)
            and type(config["patience"]) is int
            and 2 <= config["patience"] <= 32
            and 0 <= config["exploration"] <= 3,
            f"{key} proposal assignment",
        )
        scores([config["diversity"], config["transfer"], *trial["scores"]])
    points = [knobs, *(c["config"] for c in candidates)]
    require(len(set(map(digest, points))) == 3, f"{key} duplicate proposal")
    # Each comparison gets up to ten trials. Stagnation requires twice the patience.
    minimum = sum(min(10, 2 * p["patience"]) for p in points)
    require(
        all(type(v) is int for v in calls.values())
        and all(minimum <= calls[t] <= 30 for t in train),
        f"{key} development charges",
    )
    setup = sum(calls.values()) + len(candidates)
    cost = level["cost"]
    require(setup == snap["setup"] == cost["evaluations"] <= 122, f"{key} setup")
    require(
        0 < cost["seconds"] <= snap["wall_ns"] / 1e9
        and all(
            cost[k] == 0
            for k in ("model_calls", "tokens", "cost_usd", "compute_units", "memory_mb")
        ),
        f"{key} source ledger",
    )
    scores([level["baseline_utility"]])
    best = max(candidates, key=lambda c: c["scores"])
    accepted = False
    reason = "no-development-gain"
    if best["scores"][0] > level["baseline_utility"]:
        require(
            level["tasks"] == test and digest(level["proposed"]) == digest(best["config"]),
            f"{key} held-out assignment",
        )
        changes = []
        for task, base, revised in zip(test, level["baseline"], level["revision"], strict=True):
            for measured, point in ((base, knobs), (revised, best["config"])):
                scores([measured["gain"]])
                require(
                    measured["utility"] == measured["gain"]
                    and min(10, 2 * point["patience"]) <= measured["cost"] <= 10
                    and float(measured["cost"]).is_integer(),
                    f"{task} measurement",
                )
            require(calls[task] == base["cost"] + revised["cost"], f"{task} charges")
            changes.append(revised["gain"] - base["gain"])
        effect = interval(changes, 1)
        compare(effect, level["effect"], key)
        accepted = effect["lower"] > 0
        reason = "qualified" if accepted else "insufficient-downstream-gain"
    else:
        require(
            level["reason"] == reason
            and all(calls[t] == 0 for t in test)
            and not ({"tasks", "baseline", "revision", "proposed", "effect"} & level.keys()),
            f"{key} unused qualification",
        )
    retained = {**prior, **best["config"]} if accepted else prior
    require(
        level["accepted"] is accepted
        and snap["reason"] == reason
        and digest(snap["selector"]) == digest(retained),
        f"{key} retention",
    )
    return retained


class Bill(NamedTuple):
    gain: float
    units: int
    cpu_ns: int
    rollbacks: int
    wall_ns: int = 0
    switches: int = 0
    losses: int = 0

    def net(self, horizon: int) -> float:
        return (self.gain - 0.0005 * self.units) / horizon


def realized(job: Row, samples: dict[Point, list[Any]]) -> float:
    """Switch on verification only. Charge the full monitoring loss before rollback."""
    task, winner = job["task"], job["winner"]
    require(set(winner) == {"a", "b"}, f"{task} controls")
    scores([job["quality"], *winner.values()])
    base, proposal = job["verification"]
    monitor, outcome = job["monitoring"]
    for sample in (base, proposal, monitor, outcome):
        require(len(sample) == 2, f"{task} sample")
        scores(sample)
    for point, values in (
        ((task, 0.5, 0.5, "held-out"), [base, monitor]),
        ((task, winner["a"], winner["b"], "held-out"), [proposal, outcome]),
        ((task, winner["a"], winner["b"], "development"), [job["quality"]]),
    ):
        require(samples.setdefault(point, values) == values, f"{task} unmatched sample")
    switch = proposal[0] > base[0] and proposal[1] >= base[1]
    rollback = switch and outcome[1] < monitor[1]
    require(job["switch"] is switch and job["rollback"] is rollback, f"{task} decision")
    return outcome[0] - monitor[0] if switch else 0.0


def reconcile_stream(row: Row, totals: Counter[str]) -> dict[Setting, dict[str, Bill]]:
    stream = row["stream"]
    rotation = int(stream.split("/")[1]) % 4
    order = ARMS[rotation:] + ARMS[:rotation]
    prior = DEFAULT
    panels = iter(row["panels"])
    paired: dict[Setting, dict[str, Bill]] = {}
    repeats: dict[tuple[str, int, str], Row] = {}
    scores_by_point: dict[Point, list[Any]] = {}
    setup = setup_ns = setup_wall = 0
    for gen, snap in zip((1, 2), row["snapshots"], strict=True):
        prior = source(stream, gen, prior, snap)
        setup += snap["setup"]
        setup_ns += snap["cpu_ns"]
        setup_wall += snap["wall_ns"]
        for regime, horizon in product(REGIMES, (4, 16)):
            setting = gen, regime, horizon
            paired[setting] = {"unchanged": Bill(0, 0, 0, 0)}
            for arm in order:
                panel: Row = next(panels, {})
                labels = ("generation", "regime", "horizon", "arm")
                assignment = tuple(panel.get(k) for k in labels)
                require(assignment == (*setting, arm), f"{stream} arm assignment")
                selector = prior if arm == "recursive" else DEFAULT
                incoming = digest(selector)
                extra, remainder = divmod(setup if arm in ("memory", "reinvest") else 0, horizon)
                gains = []
                rollbacks = switches = 0
                cpu = setup_ns if arm == "recursive" else 0
                wall = setup_wall if arm == "recursive" else 0
                units = setup if arm == "recursive" else 0
                for i, job in zip(range(horizon), panel["jobs"], strict=True):
                    task = f"{stream}/downstream/{regime}/{i}"
                    trials = 10 + extra + (i < remainder)
                    parts = job["segments"]
                    clock(job)
                    require(
                        job["task"] == task
                        and job["incoming"] == incoming
                        and len(job["outgoing"]) == 64
                        and all(c in "0123456789abcdef" for c in job["outgoing"]),
                        f"{task} assignment or memory",
                    )
                    require(
                        job["trials"] == trials
                        and job["count"] == trials + 4
                        and all(type(v) is int and v > 0 for v in parts)
                        and sum(parts) == trials
                        and all(v >= 2 * selector["patience"] for v in parts[:-1]),
                        f"{task} segments or bill",
                    )
                    key = task, trials, incoming
                    observed = {k: v for k, v in job.items() if k not in {"cpu_ns", "wall_ns"}}
                    require(
                        repeats.setdefault(key, observed) == observed, f"{task} repeated search"
                    )
                    if arm == "memory":
                        incoming = job["outgoing"]
                    gains.append(realized(job, scores_by_point))
                    rollbacks += job["rollback"]
                    switches += job["switch"]
                    units += trials + 4
                    cpu += job["cpu_ns"]
                    wall += job["wall_ns"]
                    totals["jobs"] += 1
                    totals["restarts"] += len(parts) - 1
                require(
                    units == panel["invoice"] == 14 * horizon + (0 if arm == "original" else setup),
                    f"{stream} panel invoice",
                )
                losses = sum(g < 0 for g in gains)
                paired[setting][arm] = Bill(
                    math.fsum(gains), units, cpu, rollbacks, wall, switches, losses
                )
    require(next(panels, None) is None, f"{stream} extra panels")
    return paired


def summarize(setting: Setting, observations: list[dict[str, Bill]]) -> Row:
    generation, regime, horizon = setting
    require(len(observations) == 36, "Incomplete paired design")
    arms = {}
    for arm in ARMS:
        values = [s[arm] for s in observations]
        arms[arm] = dict(
            evaluations=sum(v.units for v in values),
            switches=sum(v.switches for v in values),
            rollbacks=sum(v.rollbacks for v in values),
            losses=sum(v.losses for v in values),
            wall_s=sum(v.wall_ns for v in values) / 1e9,
            cpu_s=sum(v.cpu_ns for v in values) / 1e9,
            net=fmean(v.net(horizon) for v in values),
            zero=fmean(v.gain / horizon for v in values),
        )
    effects = {}
    for control in CONTROLS:
        pairs = [(s["recursive"], s[control]) for s in observations]
        deltas = [a.net(horizon) - b.net(horizon) for a, b in pairs]
        effects[control] = dict(
            **interval(deltas, 32),
            domain_means={d: fmean(deltas[i * 12 : (i + 1) * 12]) for i, d in enumerate(DOMAINS)},
            zero=fmean((a.gain - b.gain) / horizon for a, b in pairs),
            double=fmean(deltas) - 0.0005 * fmean(a.units - b.units for a, b in pairs) / horizon,
            cpu=fmean(deltas)
            - 0.002 * fmean(a.cpu_ns - b.cpu_ns for a, b in pairs) / 1e9 / horizon,
        )
    rollbacks = arms["recursive"]["rollbacks"]
    eligible = rollbacks == 0 and all(e["lower"] > 0 and e["cpu"] > 0 for e in effects.values())
    return dict(
        generation=generation,
        regime=regime,
        horizon=horizon,
        arms=arms,
        effects=effects,
        rollbacks=rollbacks,
        eligible=eligible,
    )


def robust(settings: dict[Setting, Row]) -> list[Row]:
    return [
        dict(generation=g, horizon=h)
        for g, h in product((1, 2), (4, 16))
        if all(settings[g, r, h]["eligible"] for r in REGIMES)
    ]


def recheck(measurements: Path = MEASUREMENTS) -> Row:
    raw = measurements.read_bytes()
    require(sha256(raw).hexdigest() == SHA256, "Frozen measurements changed")
    rows = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    roster = [f"{domain}/{i}" for domain in DOMAINS for i in range(12)]
    require([r["stream"] for r in rows] == roster, "Incomplete stream roster")
    totals: Counter[str] = Counter()
    pairs = [reconcile_stream(r, totals) for r in rows]
    generations = []
    for i in (1, 2):
        snapshots = [r["snapshots"][i - 1] for r in rows]
        generations.append(
            dict(
                generation=i,
                setup=sum(s["setup"] for s in snapshots),
                qualification=sum(
                    n for s in snapshots for k, n in s["calls"].items() if "/qualify/" in k
                ),
                cpu_s=sum(s["cpu_ns"] for s in snapshots) / 1e9,
                wall_s=sum(s["wall_ns"] for s in snapshots) / 1e9,
                stops=dict(Counter(s["reason"] for s in snapshots)),
                accepted=sum(s["level"]["accepted"] for s in snapshots),
            )
        )
    settings = {k: summarize(k, [s[k] for s in pairs]) for k in product((1, 2), REGIMES, (4, 16))}
    changes = [
        dict(
            regime=r,
            horizon=h,
            additional_net=settings[2, r, h]["effects"]["original"]["mean"]
            - settings[1, r, h]["effects"]["original"]["mean"],
        )
        for h, r in product((4, 16), REGIMES)
    ]
    return dict(
        raw_sha256=SHA256,
        streams=len(rows),
        **totals,
        price=0.0005,
        cpu_price=0.002,
        comparisons=32,
        generations=generations,
        settings=list(settings.values()),
        robust=robust(settings),
        changes=changes,
    )


def compare(result: Any, report: Any, path: str = "report") -> None:
    """Check every field, including exact counts, labels, roster order and decisions."""
    if isinstance(result, float):
        close(report, result, path)
        return
    require(type(result) is type(report), f"{path} type differs")
    if isinstance(result, dict):
        require(result.keys() == report.keys(), f"{path} fields differ")
        for key, value in result.items():
            compare(value, report[key], f"{path}.{key}")
    elif isinstance(result, list):
        require(len(result) == len(report), f"{path} length differs")
        for i, value in enumerate(result):
            compare(value, report[i], f"{path}[{i}]")
    else:
        require(result == report, f"{path} differs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurements", type=Path, default=MEASUREMENTS)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = recheck(args.measurements)
    if args.check:
        compare(
            result, json.loads(args.report.read_text(encoding="utf-8"), object_pairs_hook=unique)
        )
        print(
            f"Verified {result['streams']} streams, {result['jobs']} jobs and {result['comparisons']} paired effects"
        )
    else:
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
