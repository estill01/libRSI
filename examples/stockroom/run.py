"""Discover and check a faster inventory lookup on disjoint synthetic stores."""

from __future__ import annotations

import json
import random
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Literal

from librsi.autonomous import Budget, ImpactPolicy
from librsi.tuning import Case, scout

type Request = tuple[int, list[tuple[int, int]], list[int]]


# The application code needs no framework imports, wrappers or profiling hooks.
def availability(
    store: int,
    movements: list[tuple[int, int]],
    wanted: list[int],
    *,
    method: Literal["scan", "index"] = "scan",
) -> list[int]:
    if method == "scan":
        answer = []
        for key in wanted:
            quantity = 0
            for item, change in movements:
                if item == key:
                    quantity += change
            answer.append(quantity)
        return answer
    balance: dict[int, int] = {}
    for item, change in movements:
        balance[item] = balance.get(item, 0) + change
    return [balance.get(k, 0) for k in wanted]


def dispatch(stores: list[Request]) -> int:
    processed = 0
    for request in stores:
        processed += len(availability(*request))
    return processed


def workload(first: int, count: int) -> list[Request]:
    stores = []
    for store in range(first, first + count):
        rng = random.Random(store)
        stock = [(rng.randrange(100), rng.randint(-7, 12)) for _ in range(480)]
        wanted = [rng.randrange(108) for _ in range(72)]
        stores.append((store, stock, wanted))
    return stores


def witness(request: Request) -> Case:
    """The host computes fresh answers without calling either inventory algorithm."""
    _, stock, wanted = request
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE changes (item INTEGER, quantity INTEGER)")
        db.executemany("INSERT INTO changes VALUES (?, ?)", stock)
        answer = [
            db.execute(
                "SELECT COALESCE(SUM(quantity), 0) FROM changes WHERE item=?", (item,)
            ).fetchone()[0]
            for item in wanted
        ]
    return Case.call(request, expected=answer)


def main() -> dict[str, Any]:
    traffic = workload(0, 6)
    ranking = scout(
        Path(__file__).resolve().parent, lambda: dispatch(traffic), allow=[availability]
    )
    if not ranking.lead:
        return dict(decision="hold", reasons=ranking.skipped.to_dict())
    samples = workload(100, 12)
    window = ranking.capture(capacity=len(samples), group="store")
    observed = window.collect(lambda: dispatch(samples))
    # The host approves a new, independently checked test panel before search.
    verification = [witness(request) for request in workload(200, 8)]
    trial = window.prepare(
        budget=Budget(compute_units=120),
        verification=verification,
        impact=ImpactPolicy(
            uses=50_000, value_per_unit=1e-9, cost_per_second=1, compute_unit_cost=0
        ),
    )
    if not trial.available:
        return dict(decision="hold", reasons=list(trial.plan["blockers"]))
    result = trial.run()
    summary: dict[str, Any] = dict(
        component=ranking.lead.component,
        replay_examples=observed["accepted"],
        maximum_calls=trial.plan["maximum_calls"],
        calls=result.result.resource_usage["compute_units"],
        decision=result.result.disposition,
        suggested=trial.choice().to_dict(),
        active=result.fallback.to_dict(),
    )
    if result.impact:
        panel = result.impact["panels"]["all"]["baseline"]
        summary["verified_groups"] = panel["comparison"]["metrics"]["elapsed_ns"]["n"]
        summary["verification"] = panel["comparison"]["metrics"]["elapsed_ns"].to_dict()
        summary["checks"] = list(panel["comparison"]["violations"])
        summary["net_positive"] = panel["projection"]["clears_net"]
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True))
