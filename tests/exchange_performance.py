"""Reproduce selection costs from a checkout with the development extra.

python -m tests.exchange_performance --packages 24 240 --samples 5

Cost probe only. All evidence and prices are synthetic. Queries are local.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sqlite3
import statistics
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from librsi.exchange import Assessment, Client, Profile, Source, assess, shortlist
from librsi.exchange.api import create_app

from .exchange_fixtures import NOW, Network, evidence, profile, workload
from .test_exchange_http import _serve


@dataclass
class Traffic:
    requests: int = 0
    body_bytes: int = 0
    reads: int = 0

    def reset(self) -> None:
        self.requests = self.body_bytes = self.reads = 0


class _CountTraffic:
    def __init__(self, app: ASGIApp, totals: Traffic) -> None:
        self.app = app
        self.totals = totals

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def count(message: Message) -> None:
            if message["type"] == "http.response.start":
                self.totals.requests += 1
            if message["type"] == "http.response.body":
                self.totals.body_bytes += len(message.get("body", b""))
            await send(message)

        await self.app(scope, receive, count)


def _seed(net: Network, size: int) -> Profile:
    # Each entry is a unique method × applicable feature comparison. One
    # in three receives a replication and some are deliberately adverse.
    features = {f"case{i}": True for i in range(math.ceil(size / 100))}
    methods = tuple(f"reuse-{i}" for i in range(min(size, 100)))
    for index in range(size):
        root = net.publish(
            replace(
                net.item,
                name=f"sample-{index}",
                method=methods[index % 100],
                workload=workload(features={f"case{index // 100}": True}),
                evidence=evidence(f"publisher-{index}", gain=0.1 + (index % 10) * 0.005),
            )
        )
        if index % 3 == 0:
            net.other.replicate(
                root,
                evidence(f"lab-{index}", gain=-0.05 if index % 21 == 0 else 0.1),
                disclose=True,
            )
    return profile(workload=workload(features=features), methods=methods)


def _separate(source: Source, p: Profile) -> tuple[Assessment, ...]:
    """Reference path for this all-matching fixture with the same ordering."""
    rows = []
    cursor = None
    while True:
        batch = source.browse(family=p.workload.family, limit=48, before=cursor)
        rows.extend(assess(source.get(row.root), p, now=NOW) for row in batch.items)
        cursor = batch.before
        if cursor is None:
            break
    rows.sort(key=lambda a: (a.decision != "trial", -(a.conservative_net or 0), a.root))
    return tuple(rows[:20])


def _measure(
    action: Callable[[], tuple[Assessment, ...]],
    expected: tuple[Assessment, ...],
    totals: Traffic,
    samples: int,
) -> dict[str, Any]:
    def once() -> dict[str, Any]:
        totals.reset()
        tick = time.perf_counter_ns()
        cpu = time.process_time_ns()
        result = action()
        elapsed = time.process_time_ns() - cpu
        wall = time.perf_counter_ns() - tick
        if expected != result:
            raise RuntimeError("Inconsistent rankings")
        return dict(
            wall_ms=wall / 1e6,
            cpu_ms=elapsed / 1e6,
            requests=totals.requests,
            body_bytes=totals.body_bytes,
        )

    first = once()
    subsequent = [once() for _ in range(samples)]

    # Count reads in a distinct untimed pass. No SQL or credentials retained.
    original = sqlite3.connect

    def traced(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        db = original(*args, **kwargs)

        def read(sql: str) -> None:
            totals.reads += int(sql.lstrip().upper().startswith("SELECT"))

        db.set_trace_callback(read)
        return db

    with patch.object(sqlite3, "connect", traced):
        one = once()
    return dict(
        first=first,
        subsequent=subsequent,
        warmed_median_ms={
            key: statistics.median(r[key + "_ms"] for r in subsequent) for key in ("wall", "cpu")
        },
        warmed_requests=one["requests"],
        warmed_bytes=one["body_bytes"],
        warmed_selects=totals.reads,
    )


def measure(directory: Path, size: int, samples: int) -> dict[str, Any]:
    net = Network(directory)
    p = _seed(net, size)
    db = net.db
    totals = Traffic()
    expected = _separate(net.other, p)

    def ranked(source: Source) -> tuple[Assessment, ...]:
        candidates = shortlist(source, p, now=NOW, scan_limit=size)
        if candidates.before or candidates.scanned != size:
            raise RuntimeError("Incomplete scan")
        return candidates.items

    result: dict[str, Any] = dict(
        releases=size,
        reports=net.other.browse().replications,
        database_bytes=db.path.stat().st_size,
    )
    result["embedded"] = _measure(lambda: ranked(net.other), expected, totals, samples)
    app = create_app(db)
    app.add_middleware(_CountTraffic, totals=totals)
    with _serve(app) as origin:
        client = Client(origin, token=net.peer)
        result["http"] = _measure(lambda: ranked(client), expected, totals, samples)
        client = Client(origin, token=net.peer)
        result["separate_http"] = _measure(lambda: _separate(client, p), expected, totals, samples)
    if result["http"]["warmed_requests"] != math.ceil(size / 12):
        raise RuntimeError("Unexpected batch request count")
    if result["separate_http"]["warmed_requests"] != size + math.ceil(size / 48):
        raise RuntimeError("Unexpected reference request count")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", nargs="+", type=int, default=[24, 240])
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.samples <= 100 or not all(1 <= size <= 2400 for size in args.packages):
        parser.error("Choose 1 to 100 samples and 1 to 2400 packages.")
    with tempfile.TemporaryDirectory() as scratch:
        rows = [
            measure(Path(scratch) / str(i), size, args.samples)
            for i, size in enumerate(args.packages)
        ]
    print(
        json.dumps(
            {
                "scope": "Synthetic, one reader, on-host storage and loopback HTTP without TLS. Client and service CPU combined.",
                "first": "Initial selection on a new client after setup, including audience lookup. OS caches may be warm.",
                "subsequent": "Same process and client, separate transactions. HTTP headers and setup excluded from byte counts.",
                "ranking": "Complete matching-family scan. Top 20 checked for exact equality on every pass.",
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "samples": args.samples,
                "runs": rows,
            },
            indent=2,
        )
    )
