"""Discover and check a faster inventory lookup on disjoint synthetic stores."""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns
from typing import Any, Literal

from librsi.autonomous import Budget, ImpactPolicy
from librsi.tuning import Case, Route, Trial, scout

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


def main(*, include_small: bool = False) -> dict[str, Any]:
    start = perf_counter_ns()
    offset = 1000 if include_small else 0
    traffic = workload(offset, 6)
    ranking = scout(
        Path(__file__).resolve().parent, lambda: dispatch(traffic), allow=[availability]
    )
    if not ranking.lead:
        return dict(decision="hold", reasons=ranking.skipped.to_dict())
    samples = workload(offset + 100, 12)
    window = ranking.capture(capacity=len(samples), group="store")
    observed = window.collect(lambda: dispatch(samples))
    # The host approves a new, independently checked test panel before search.
    verification = {"bulk": [witness(request) for request in workload(offset + 200, 8)]}
    if include_small:
        # A second, distinct set of stores asks about just one item at a time.
        verification["single"] = [
            witness((store, stock, items[:1])) for store, stock, items in workload(offset + 300, 8)
        ]
    trial = window.prepare(
        budget=Budget(compute_units=168 if include_small else 120),
        verification=verification,
        impact=ImpactPolicy(
            uses=50_000, value_per_unit=1e-9, cost_per_second=1, compute_unit_cost=0
        ),
    )
    if not trial.available:
        return dict(decision="hold", reasons=list(trial.plan["blockers"]))
    prepared = perf_counter_ns()
    result = trial.run()
    completed = perf_counter_ns()
    summary: dict[str, Any] = dict(
        component=ranking.lead.component,
        elapsed_ns=dict(
            preparation=prepared - start, trial=completed - prepared, total=completed - start
        ),
        qualification=result.result.improvements.to_dict().get("qualification"),
        replay_examples=observed["accepted"],
        maximum_calls=trial.plan["maximum_calls"],
        calls=result.result.resource_usage["compute_units"],
        decision=result.result.disposition,
        suggested=trial.choice().to_dict(),
        active=result.fallback.to_dict(),
    )
    if result.impact:
        summary["impact"] = result.impact.to_dict()
        panels = [row["baseline"] for row in result.impact["panels"].values()]
        summary["verified_groups"] = sum(
            row["comparison"]["metrics"]["elapsed_ns"]["n"] for row in panels
        )
        if not include_small:
            summary["verification"] = panels[0]["comparison"]["metrics"]["elapsed_ns"].to_dict()
        summary["checks"] = [issue for row in panels for issue in row["comparison"]["violations"]]
        summary["net_positive"] = all(row["projection"]["clears_net"] for row in panels)
    return summary


def mixed(first: int, count: int) -> list[Request]:
    """Each store submits one small, one medium and one bulk order."""
    return [
        (store, rows, keys[:size])
        for store, rows, keys in workload(first, count)
        for size in (1, 8, 72)
    ]


def routed() -> tuple[Trial | None, dict[str, Any]]:
    """Discover a bounded switch on new stores and leave the original unchanged."""
    start = perf_counter_ns()
    traffic = mixed(5000, 6)
    ranking = scout(
        Path(__file__).resolve().parent, lambda: dispatch(traffic), allow=[availability]
    )
    if not ranking.lead:
        return None, dict(decision="hold", reasons=ranking.skipped.to_dict())
    samples = mixed(5100, 12)
    window = ranking.capture(capacity=len(samples), group="store", max_bytes=8 << 20)
    observed = window.collect(lambda: dispatch(samples))
    trial = window.prepare(
        route=Route("wanted"),
        budget=Budget(compute_units=432),
        verification={"mixed": [witness(request) for request in mixed(5200, 8)]},
        impact=ImpactPolicy(
            uses=50_000, value_per_unit=1e-9, cost_per_second=1, compute_unit_cost=0
        ),
    )
    if not trial.available:
        return None, dict(decision="hold", reasons=list(trial.plan["blockers"]))
    prepared = perf_counter_ns()
    result = trial.run()
    choice = trial.choice()
    finished = perf_counter_ns()
    return trial, dict(
        component=ranking.lead.component,
        elapsed_ns=dict(
            preparation=prepared - start, trial=finished - prepared, total=finished - start
        ),
        profile_calls=len(traffic),
        replay_examples=observed["accepted"],
        routing=trial.plan["routing"].to_dict(),
        maximum_calls=trial.plan["maximum_calls"],
        calls=result.result.resource_usage["compute_units"],
        qualification=result.result.improvements.to_dict().get("qualification"),
        decision=result.result.disposition,
        suggested=choice.to_dict(),
        active=result.fallback.to_dict(),
        impact=result.impact.to_dict() if result.impact else None,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    methods = parser.add_mutually_exclusive_group()
    methods.add_argument(
        "--route", action="store_true", help="try conditional settings on a fresh mix of orders"
    )
    methods.add_argument(
        "--include-small",
        action="store_true",
        help="require independent wins on bulk and single-item requests",
    )
    args = parser.parse_args()
    summary = routed()[1] if args.route else main(include_small=args.include_small)
    print(json.dumps(summary, sort_keys=True))
