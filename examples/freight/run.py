"""Select a freight operation to investigate. Run with python -I examples/freight/run.py."""

from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns
from typing import Any, Literal

from librsi.autonomous import Budget, ImpactPolicy
from librsi.resources import AllocationPolicy
from librsi.tuning import Case, scout

type Lines = list[tuple[int, int]]
type Shipment = tuple[int, Lines, list[int]]


# The application exposes two settings. Neither function needs an instrumentation hook.
def summarize(
    consignment: int, items: Lines, *, method: Literal["scan", "index"] = "scan"
) -> dict[int, int]:
    """Count packages by item, including corrections, in order of first appearance."""
    if method == "index":
        totals: dict[int, int] = {}
        for sku, quantity in items:
            totals[sku] = totals.get(sku, 0) + quantity
        return totals
    return {key: sum(q for sku, q in items if sku == key) for key in dict(items)}


def top_charge(
    consignment: int, charges: list[int], *, chooser: Literal["sort", "single"] = "sort"
) -> int:
    """Most expensive charge on a nonempty invoice, in cents."""
    if chooser == "single":
        return max(charges)
    return sorted(charges)[-1]


def workflow(manifest: list[Shipment]) -> list[tuple[dict[int, int], int]]:
    return [(summarize(i, items), top_charge(i, fees)) for i, items, fees in manifest]


def shipments(first: int, count: int) -> list[Shipment]:
    """Independent synthetic inputs with a repeatable mix of invoice sizes."""
    manifest = []
    for offset in range(count):
        order = first + offset
        rng = random.Random(order)
        size = offset % 4
        catalog = rng.sample(range(1000, 9000), 60 + 4 * size)
        items = [(sku, rng.randint(1, 9)) for sku in catalog]
        items.extend((rng.choice(catalog), rng.randint(-2, 5)) for _ in range(30))
        rng.shuffle(items)
        fees = [rng.randint(-150, 25000) for _ in range(120 + 12 * size)]
        manifest.append((order, items, fees))
    return manifest


def witnesses(manifest: list[Shipment]) -> tuple[list[Case], list[Case]]:
    """Compute independent answers with SQL. Make the order of the keys explicit."""
    summaries = []
    maxima = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE items(sku INTEGER, qty INTEGER)")
        db.execute("CREATE TABLE fees(cents INTEGER)")
        for order, items, fees in manifest:
            db.execute("DELETE FROM items")
            db.execute("DELETE FROM fees")
            db.executemany("INSERT INTO items VALUES (?,?)", items)
            db.executemany("INSERT INTO fees VALUES (?)", ((fee,) for fee in fees))
            totals = dict(
                db.execute("SELECT sku,sum(qty) FROM items GROUP BY sku ORDER BY min(rowid)")
            )
            top = db.execute("SELECT max(cents) FROM fees").fetchone()[0]
            summaries.append(Case.call((order, items), expected=totals))
            maxima.append(Case.call((order, fees), expected=top))
    return summaries, maxima


def main() -> dict[str, Any]:
    started = perf_counter_ns()
    approved: list[Callable[..., Any]] = [summarize, top_charge]
    traffic = shipments(1, 12)
    ranking = scout(
        Path(__file__).resolve().parent,
        lambda: workflow(traffic),
        allow=approved,
        inline_generators=True,
    )
    if len(ranking.opportunities) != len(approved):
        return dict(decision="hold", reasons=ranking.skipped.to_dict())
    batch = ranking.capture_many(approved, group="consignment", capacity=12)
    sample = shipments(101, 12)
    counts = batch.collect(lambda: workflow(sample))
    if any(r["accepted"] != len(sample) for r in counts.values()):
        return dict(decision="hold", counts=counts.to_dict())
    # 12 inputs per period. Here we expect the workload to repeat 20,000 times.
    periods = 20_000
    for operation, cases in zip(approved, witnesses(shipments(201, 10)), strict=True):
        batch.prepare(
            operation,
            verification=cases,
            repeats=3,
            impact=ImpactPolicy(
                uses=12 * periods, value_per_unit=1e-9, compute_unit_cost=1e-9, cost_per_second=1
            ),
            budget=Budget(compute_units=132, seconds=15),
        )
    decision = batch.prioritize(
        available_ns=2_000_000_000, policy=AllocationPolicy(periods=periods)
    )
    if decision.investigation is None:
        return dict(decision="hold", trials=decision.report["trials"].to_dict())
    result = decision.run()
    elapsed = (perf_counter_ns() - started) / 1e9
    review = result.reprice_impact(host_seconds=elapsed)
    cleared = bool(result.config and review and review["accepted"])
    return dict(
        selected=decision.report["selected"],
        collected={name: r["accepted"] for name, r in counts.items()},
        decision="check in use" if cleared else "hold",
        suggested=result.config.to_dict() if result.config and cleared else None,
        active=result.fallback.to_dict(),
        calls=result.result.resource_usage["compute_units"],
        elapsed_seconds=elapsed,
        first_passing_use=review["first_passing_use"] if review else None,
        timing=decision.timing.to_dict() if decision.timing else None,
    )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
