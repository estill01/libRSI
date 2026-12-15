"""Publish two generated SQLite order studies to a new or temporary workspace.

Run `python -B -m examples.observatory_followup` from the checkout. Add
`--workspace PATH` to retain the isolated Observatory history for inspection.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any, Literal

from librsi.autonomous import ImpactPolicy
from librsi.observatory import Observatory
from librsi.observatory.followup import publish_followup
from librsi.observatory.opportunities import submit_opportunity
from librsi.resources import AllocationPolicy
from librsi.tuning import Activity, Case, TrialEstimate, prepare, prioritize


def _expected(order: int) -> list[tuple[int, int]]:
    # Follow-up orders are larger and were never used to choose the setting.
    return [(i, i * order % 17 + 1) for i in range(24 if order < 36 else 32)]


def _cases(start: int, end: int) -> list[Case]:
    return [Case(i, _expected(i)) for i in range(start, end)]


def _study(owner: Observatory, db: sqlite3.Connection, direct: bool) -> dict[str, Any]:
    db.execute(
        "CREATE TABLE items (receipt INTEGER, sku INTEGER, quantity INTEGER,"
        " PRIMARY KEY(receipt, sku))"
    )
    db.executemany(
        "INSERT INTO items VALUES(?,?,?)",
        ((order, i, n) for order in range(44) for i, n in reversed(_expected(order))),
    )
    db.execute("PRAGMA query_only=ON")
    reads: list[int] = []

    def fetch(order: int, *, page: Literal[1, 4, 8] = 1) -> list[tuple[int, int]]:
        count = 0

        def trace(sql: str) -> None:
            nonlocal count
            if sql.startswith("SELECT"):
                count += 1

        db.set_trace_callback(trace)
        rows: list[tuple[int, int]] = []
        while True:
            batch = db.execute(
                "SELECT sku,quantity FROM items WHERE receipt=? ORDER BY sku LIMIT ? OFFSET ?",
                (order, page, len(rows)),
            ).fetchall()
            rows.extend(batch)
            if len(batch) < page:
                break
        # Check every path against the independent Python answer and query count.
        if rows != _expected(order) or count != 1 + len(_expected(order)) // page:
            raise AssertionError("Mismatch in order contents or SQL trace")
        reads.append(count)
        return rows

    activity = Activity()
    for order in range(16):
        start = perf_counter_ns()
        fetch(order)
        activity.record("orders", elapsed_ns=perf_counter_ns() - start, work=reads[-1])
    reads.clear()  # Existing traffic is outside the two investigations.
    trial = prepare(
        fetch,
        _cases(16, 22),
        qualification=_cases(22, 28),
        verification=_cases(28, 36),
        objective="minimize work",
        measure=lambda _value, _case: {"work": reads[-1]},
        name="orders",
        impact=ImpactPolicy(
            uses=500,
            value_per_unit=1,
            compute_unit_cost=1,
            setup_cost=8,
            controls={"smaller": {"page": 4}},
        ),
    )
    # Quote each callback plus up to 25 SQL reads. One cost unit per callback
    # and one per read are host assumptions. The trace supplies both counts.
    decision = prioritize(
        activity,
        [TrialEstimate(trial, next_cost=8 + 26 * trial.plan["maximum_calls"])],
        available=1500,
        unit="work",
        focus="work",
        policy=AllocationPolicy(periods=32, initial_fraction=0.25),
    )
    key = "direct" if direct else "registered"
    source = submit_opportunity(owner, decision, submission=key)
    original = owner.wait(source, timeout=30)
    if not original["outcome"] or original["outcome"]["decision"] != "recommend":
        raise AssertionError("Expected a local recommendation")
    count = len(reads)
    earlier = sum(reads)
    follow = trial.prepare_followup(
        _cases(36, 44),
        controls={"direct": {"page": 8}} if direct else None,
        retain_measurements=True,
        extra_cost=earlier,
    )
    follow.run()
    later = sum(reads[count:])
    priced = follow.account(extra_cost=later, extra_per_use_cost=0.5)
    charged = 8 + len(reads) + earlier + later
    before = tuple(reads)
    run = publish_followup(
        owner,
        priced,
        source_submission=key,
        submission="check-" + key,
        disclose=lambda: True,  # Only generated local aggregates in this isolated workspace.
    )
    final = owner.wait(run, timeout=30)
    if not final["outcome"]:
        raise AssertionError("The host did not publish the follow-up")
    result = final["outcome"]["evidence"]["decision"]
    # Resolve each numbered control privately. Recompute net independently
    # using the SQL count formula, the host invoice and the assumed horizon.
    pages = (1, 4, 8) if direct else (1, 4)
    for row, page in zip(result["comparisons"], pages, strict=True):
        gain = (1 + 32 // page) - (1 + 32 // 8)
        if row["mean"] != gain or row["priced"]["net"] != (gain - 0.5) * 500 - charged:
            raise AssertionError("Follow-up does not match observed query counts or costs")
    if (
        result["reason"] != ("hold" if direct else "supported")
        or result["source_run"] != source
        or result["source_revision"] != original["revision"]
        or result["account"]["total_cost"] != charged
        or result["realized_impact"] is not None
        or tuple(reads) != before
    ):
        raise AssertionError("Unexpected linkage, charges, claim or application execution")
    return dict(
        source=source,
        run=run,
        reason=result["reason"],
        initial_reads=earlier,
        fresh_reads=later,
        worst=result["account"]["worst"],
        root=result["root"],
    )


def run_studies(workspace: Path) -> list[dict[str, Any]]:
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError("Choose an empty, dedicated example workspace")
    studies = []
    with Observatory(workspace) as owner:
        for direct in (False, True):
            # Only the single supervisor worker uses the connection during the trial.
            with closing(sqlite3.connect(":memory:", check_same_thread=False)) as db:
                studies.append(_study(owner, db, direct))
    with Observatory(workspace, readonly=True) as reader:
        for study in studies:
            saved = reader.read(study["run"])["outcome"]["evidence"]["decision"]
            if saved["root"] != study["root"]:
                raise AssertionError("Publication changed after reopening")
    return studies


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        print(json.dumps(run_studies(args.workspace or Path(folder)), indent=2))


if __name__ == "__main__":
    main()
