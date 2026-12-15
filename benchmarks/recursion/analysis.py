"""Aggregate registered stream-level effects. Replay every non-clock field on request."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import fsum
from pathlib import Path
from statistics import fmean

from librsi.experimental import paired_effect
from librsi.reuse import ReuseOutcome, assess_reuse

from .run import ARMS, HORIZONS, REPLICATES, Row, execute
from .workloads import DOMAINS, REGIMES

PRICE = 0.0005
CPU = 0.002
CONTROLS = ("original", "reinvest", "memory", "unchanged")
CASES = tuple(product(DOMAINS, range(REPLICATES)))
SETTINGS = tuple(product((1, 2), REGIMES, HORIZONS))
COMPARISONS = len(SETTINGS) * len(CONTROLS)

# Only the original, byte-pinned protocol 1.1 observations use v1 reporting.
# The public decision is always assessed with current decimal settlement.
V1_ARCHIVE = "7fe88abe01431e2b83c87fe47ab5c6aba9f7a94c120bb03a4eb7240b90128882"


def _v1_value(outcome: ReuseOutcome, price: float, *, stress: bool = False) -> float:
    """Reproduce the published binary rounding after each per-job division."""
    jobs = len(outcome.changes)
    cost = price * outcome.evaluations + outcome.other_cost
    return (
        fsum(outcome.changes.values()) / jobs
        - cost / jobs
        - (outcome.stress_cost / jobs if stress else 0.0)
    )


def _receipts(
    records: Iterable[Row], generation: int, regime: str, horizon: int, *, v1: bool
) -> list[Row]:
    scope = f"reuse/{generation}/{regime}"
    results = []
    for stream in records:
        prefix = stream["snapshots"][:generation]
        domain = stream["stream"].split("/")[0]
        rows: dict[str, Row] = {}
        for panel in stream["panels"]:
            if (panel["generation"], panel["regime"], panel["horizon"]) != (
                generation,
                regime,
                horizon,
            ):
                continue
            arm = panel["arm"]
            if arm not in ARMS or arm in rows or len(panel["jobs"]) != horizon:
                raise ValueError("invalid arm or job roster")
            jobs = panel["jobs"]
            setup = prefix if arm == "recursive" else []
            total = sum(r["count"] for r in jobs) + sum(r["setup"] for r in setup)
            required = 14 * horizon + (0 if arm == "original" else sum(s["setup"] for s in prefix))
            if total != panel["invoice"] or total != required:
                raise ValueError("invalid realized expenditure")
            switches = []
            loss = critical = 0
            for job in jobs:
                old, new = job["verification"]
                if job["switch"] is not (new[0] > old[0] and new[1] >= old[1]):
                    raise ValueError("incorrect verification")
                old, new = job["monitoring"]
                if job["rollback"] is not (job["switch"] and new[1] < old[1]):
                    raise ValueError("incorrect rollback")
                if job["switch"]:
                    switches.append(new[0] - old[0])
                    loss += new[0] < old[0]
                    critical += new[1] < old[1]
            cpu = sum(t["cpu_ns"] for t in [*jobs, *setup]) / 1e9
            outcome = ReuseOutcome(
                scope,
                stream["stream"],
                arm,
                {
                    j["task"]: j["monitoring"][1][0] - j["monitoring"][0][0] if j["switch"] else 0.0
                    for j in jobs
                },
                total,
                setup=sum(s["setup"] for s in setup),
                stress_cost=CPU * cpu,
                violations=tuple(j["task"] for j in jobs if j["rollback"]),
            )
            value = _v1_value if v1 else ReuseOutcome.value
            rows[arm] = dict(
                outcome=outcome,
                net=value(outcome, PRICE),
                zero=value(outcome, 0),
                double=value(outcome, 2 * PRICE),
                stress=value(outcome, PRICE, stress=True),
                losses=loss,
                rollbacks=critical,
                switches=len(switches),
                cpu_s=cpu,
                wall_s=sum(t["wall_ns"] for t in [*jobs, *setup]) / 1e9,
                evaluations=total,
            )
        if set(rows) != set(ARMS):
            raise ValueError("missing paired arm")
        results.append(dict(domain=domain, arms=rows))
    return results


def _effect(rows: list[Row], control: str, result: Row, *, v1: bool) -> Row:
    def difference(item: Row, key: str) -> float:
        arms = item["arms"]
        return arms["recursive"][key] - (arms[control][key] if control != "unchanged" else 0.0)

    if v1:
        # V1 rounded each arm separately before taking paired differences.
        result = paired_effect(
            [difference(r, "net") for r in rows], comparisons=COMPARISONS
        ).to_dict()
        result["cpu"] = fmean(difference(r, "stress") for r in rows)
    else:
        result["cpu"] = result.pop("stress")
    for key in ("zero", "double"):
        result[key] = fmean(difference(r, key) for r in rows)
    result["domain_means"] = {
        name: fmean(difference(r, "net") for r in rows if r["domain"] == name) for name in DOMAINS
    }
    return result


def _panel(records: list[Row], generation: int, regime: str, horizon: int, *, v1: bool) -> Row:
    rows = _receipts(records, generation, regime, horizon, v1=v1)
    decision = assess_reuse(
        [r["arms"][arm]["outcome"] for r in rows for arm in ARMS],
        scope=f"reuse/{generation}/{regime}",
        price=PRICE,
        settings=len(SETTINGS),
        controls=("memory",),
        assignments={
            r["stream"]: [f"{r['stream']}/downstream/{regime}/{i}" for i in range(horizon)]
            for r in records
        },
    )
    effects = {arm: _effect(rows, arm, decision.effects[arm].to_dict(), v1=v1) for arm in CONTROLS}
    totals = {}
    for name in ARMS:
        by_arm = [r["arms"][name] for r in rows]
        totals[name] = {
            key: (fmean if key in ("net", "zero") else sum)(r[key] for r in by_arm)
            for key in (
                "net",
                "zero",
                "evaluations",
                "switches",
                "losses",
                "rollbacks",
                "cpu_s",
                "wall_s",
            )
        }
    rollbacks = totals["recursive"]["rollbacks"]
    return dict(
        generation=generation,
        regime=regime,
        horizon=horizon,
        arms=totals,
        effects=effects,
        rollbacks=rollbacks,
        eligible=decision.supports(f"reuse/{generation}/{regime}", jobs=horizon),
    )


def summarize(records: list[Row], *, _v1: bool = False) -> Row:
    if [r["stream"] for r in records] != [f"{d}/{i}" for d, i in CASES]:
        raise ValueError("incorrect stream roster")
    if any(len(r["panels"]) != len(SETTINGS) * len(ARMS) for r in records):
        raise ValueError("incomplete settings")
    generations = []
    for g in (1, 2):
        snapshots = [r["snapshots"][g - 1] for r in records]
        generations.append(
            dict(
                generation=g,
                accepted=sum(s["level"]["accepted"] for s in snapshots),
                stops=dict(Counter(s["reason"] for s in snapshots)),
                setup=sum(s["setup"] for s in snapshots),
                qualification=sum(
                    n for s in snapshots for k, n in s["calls"].items() if "/qualify/" in k
                ),
                cpu_s=sum(s["cpu_ns"] for s in snapshots) / 1e9,
                wall_s=sum(s["wall_ns"] for s in snapshots) / 1e9,
            )
        )
    settings = [_panel(records, *design, v1=_v1) for design in SETTINGS]
    robust = []
    changes = []
    for horizon in HORIZONS:
        for regime in REGIMES:
            a, b = (
                s["effects"]["original"]["mean"]
                for s in settings
                if (s["horizon"], s["regime"]) == (horizon, regime)
            )
            changes.append(dict(regime=regime, horizon=horizon, additional_net=b - a))
        for generation in (1, 2):
            if all(
                s["eligible"]
                for s in settings
                if (s["generation"], s["horizon"]) == (generation, horizon)
            ):
                robust.append(dict(horizon=horizon, generation=generation))
    return dict(
        streams=len(records),
        jobs=sum(len(p["jobs"]) for r in records for p in r["panels"]),
        restarts=sum(
            len(j["segments"]) - 1 for r in records for p in r["panels"] for j in p["jobs"]
        ),
        price=PRICE,
        cpu_price=CPU,
        comparisons=COMPARISONS,
        generations=generations,
        settings=settings,
        changes=changes,
        robust=robust,
    )


def _without_clocks(record: Row) -> str:
    # Only strip the measured times at their defined locations.
    for snapshot in record["snapshots"]:
        del snapshot["level"]["cost"]["seconds"]
        del snapshot["cpu_ns"], snapshot["wall_ns"]
    for panel in record["panels"]:
        for job in panel["jobs"]:
            del job["cpu_ns"], job["wall_ns"]
    # Canonical wire equality treats tuples as JSON arrays while preserving
    # distinctions such as true vs 1 and unrounded score values.
    return json.dumps(record, sort_keys=True, allow_nan=False)


def replay(measured: list[Row], workers: int = 1) -> None:
    """Regenerate all tasks, selectors, searches, observations and final decisions."""
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for expected, observed in zip(measured, pool.map(execute, CASES), strict=True):
            if _without_clocks(expected) != _without_clocks(observed):
                raise ValueError(f"non-clock results changed in {expected['stream']}")


def analyze(path: Path, *, rerun: bool = False, workers: int = 1) -> Row:
    data = path.read_bytes()
    rows = [json.loads(line) for line in gzip.decompress(data).splitlines()]
    root = hashlib.sha256(data).hexdigest()
    result = summarize(rows, _v1=root == V1_ARCHIVE)
    if rerun:
        replay(rows, workers)
    return dict(raw_sha256=root, **result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--workers", type=int, choices=[1, 2, 3, 4], default=1)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    result = analyze(args.archive, rerun=args.replay, workers=args.workers)
    if args.check is None:
        print(json.dumps(result, allow_nan=False, indent=2, sort_keys=True))
    elif json.loads(args.check.read_bytes()) != result:
        parser.error("report changed")
    else:
        print("Compared", result["jobs"], "jobs across", result["streams"], "streams")


if __name__ == "__main__":
    main()
