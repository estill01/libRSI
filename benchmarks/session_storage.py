"""Measure account writes for monitoring against completed local sessions."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import process_time_ns
from typing import Any

from librsi.identity import canonical_json, digest
from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Request,
    Scope,
    Sessions,
)
from librsi.sessions.store import SessionStore


def _host(rounds: int, samples: int) -> Host:
    metric = Metric(
        "quality",
        "fraction",
        "maximize",
        "mean utility",
        "synthetic",
        "quality-v1",
        "local",
        bounds=(0, 1),
    )

    def cohort(key: str) -> Cohort:
        return Cohort(key, (Case(key, {"id": key}),))

    panels = Cohorts(
        cohort("development"),
        tuple(cohort(f"confirm-{i}") for i in range(rounds)),
        tuple(cohort(f"verify-{i}") for i in range(rounds)),
        (cohort("audit"),),
    )
    return Host(
        "local",
        {"v": 0},
        Scope({"v": list(range(rounds + 1))}),
        panels,
        lambda point, panel: [{"quality": 0.2 + point["v"] / (2 * rounds)}],
        {"quality": metric},
        {"dollars": 3 * rounds + 1 + samples * 2},
        {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
        candidates=tuple({"v": i + 1} for i in range(rounds)),
        goal=Goal((Criterion(metric),)),
        census=True,
        max_rounds=rounds,
    )


def measure(rounds: int, samples: int) -> dict[str, Any]:
    """Create real history, then time only three public meter transactions per sample."""
    if rounds < 1 or samples < 1:
        raise ValueError("provide positive round and sample counts")
    with TemporaryDirectory() as directory:
        started = process_time_ns()
        with Sessions(directory, _host(rounds, samples), clock=lambda: 1) as owner:
            report = owner.start("run", Request())
            if report["round_count"] != rounds or report["status"] != "completed":
                raise RuntimeError("unexpected session trajectory")
        start_ms = (process_time_ns() - started) / 1e6
        path = Path(directory) / "sessions.sqlite"
        cpu, writes = [], []
        with closing(sqlite3.connect(path)) as db, SessionStore(path, clock=lambda: 2) as store:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("SQLite WAL support is required for the measurement")
            page_size = db.execute("PRAGMA page_size").fetchone()[0]
            prior = store.load("run")
            for index in range(samples):
                if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                    raise RuntimeError("could not reset the measurement window")
                key = f"monitor-{index}"
                started = process_time_ns()
                store.reserve("run", key, {"dollars": 2}, stage="monitoring")
                if not store.dispatch("run", key):
                    raise RuntimeError("monitor was not authorized")
                store.settle("run", key, {"dollars": 1}, result={"sample": index})
                cpu.append((process_time_ns() - started) / 1e6)
                _, frames, copied = db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
                if frames < 1 or copied != frames:
                    raise RuntimeError("incomplete WAL measurement")
                writes.append(frames * page_size)
            account_bytes = db.execute(
                "SELECT length(CAST(body AS BLOB)) FROM session_accounts WHERE id='run'"
            ).fetchone()[0]
        with SessionStore(path, clock=lambda: 2) as reopened:
            current, receipts = reopened.snapshot("run")
        if (
            current["state"] != prior["state"]
            or current["open"]
            or current["spent"]["dollars"] != prior["spent"]["dollars"] + samples
            or [r["result"] for r in receipts[-samples:]] != [{"sample": i} for i in range(samples)]
        ):
            raise RuntimeError("reopened state, cost or monitoring history changed")
        return dict(
            rounds=rounds,
            samples=samples,
            state_bytes=len(canonical_json(current["state"]).encode()),
            account_bytes=account_bytes,
            start_cpu_ms=round(start_ms, 3),
            median_meter_cpu_ms=round(median(cpu), 3),
            median_wal_page_bytes=median(writes),
            spent=current["spent"],
            outcome=digest([current["state"], receipts]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, nargs="+", default=[2, 12])
    parser.add_argument("--samples", type=int, default=5)
    arguments = parser.parse_args()
    print(json.dumps([measure(n, arguments.samples) for n in arguments.rounds], indent=2))
