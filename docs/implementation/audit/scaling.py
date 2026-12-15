"""Measure discovery catalog screens on a bounded local SQLite fixture.

Run with PYTHONPATH=src. The --check mode compares deterministic operation
counts and implementation hashes. It reports timing separately because
machine load and filesystem caching vary.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Any
from unittest.mock import patch

from librsi.discovery import _journal, knowledge
from librsi.discovery.knowledge import Catalog, Finding

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE = HERE / "evidence" / "scaling.json"
SIZES = (16, 128)
REPEATS = 5
type Row = dict[str, Any]


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


class Writer(Catalog):
    """Measure actual SQLite changes within one catalog write transaction."""

    changes: int = 0

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[sqlite3.Connection | None]:
        with super()._db(write=write) as db:
            if write and db is not None:
                start = db.total_changes
                yield db
                self.changes = db.total_changes - start
            else:
                yield db

    def record(self, run: int, gain: float = 1) -> Finding:
        return self.capture(
            kind="optimization",
            family="curve",
            run_id=f"development-{run}",
            method="fit",
            operations=("measure",),
            gain=gain,
            cost=1,
            features={"wide": True},
            dependencies={"model": "v1"},
        )


def prefix(path: Path) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT seq,id,body,root FROM discovery_events WHERE stream='catalog' ORDER BY seq"
        ).fetchall()


def screen(reader: Catalog, *, veto: bool = False) -> None:
    result = reader.screen(
        family="curve",
        features={"wide": True},
        dependencies={"model": "v1"},
        alternatives=("direct", "fit"),
    )
    expected = ((), frozenset({"fit"})) if veto else (("fit",), frozenset())
    require(result == expected, "Recommendation diverged from current evidence")


def counts(reader: Catalog, *, veto: bool = False) -> dict[str, int]:
    """Count validated events and reconstructed findings without instrumenting timed runs."""
    total = Counter(verified_events=0, native_decodes=0)
    verify = _journal._root
    decode = Finding.from_dict

    def event(*args: Any) -> str:
        total["verified_events"] += 1
        return verify(*args)

    def finding(data: Row) -> Finding:
        total["native_decodes"] += 1
        return decode(data)

    with (
        patch.object(_journal, "_root", event),
        patch.object(Finding, "from_dict", staticmethod(finding)),
    ):
        screen(reader, veto=veto)
    return dict(total)


def measure(path: Path, size: int) -> tuple[Row, Row]:
    with Writer(path, profile="owner") as writer, Catalog(path, profile="owner") as reader:
        for i in range(size):
            writer.record(i)
        original = prefix(path)
        operations: Row = dict(initial=counts(reader), unchanged=counts(reader))
        fresh = []
        warm = []
        for _ in range(REPEATS):
            with Catalog(path, profile="owner") as other:
                start = perf_counter_ns()
                screen(other)
                fresh.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            screen(reader)
            warm.append(perf_counter_ns() - start)
        adverse = writer.record(size, -1)
        operations["append_sql_changes"] = writer.changes
        operations["after_append"] = counts(reader, veto=True)
        require(writer.retain(adverse) == adverse.root, "Replay changed identity")
        operations["replay_sql_changes"] = writer.changes
        operations["after_replay"] = counts(reader, veto=True)
        latest = prefix(path)
        require(latest[:-1] == original and latest[-1][1] == adverse.root, "An old event changed")
        writer.withdraw(adverse.root, reason="invalidated")
        operations["after_withdrawal"] = counts(reader)
        require(prefix(path) == latest, "Withdrawal rewrote the catalog")
        require(
            operations
            == {
                "initial": dict(verified_events=size, native_decodes=size),
                "unchanged": dict(verified_events=size, native_decodes=0),
                "append_sql_changes": 2,
                "after_append": dict(verified_events=size + 1, native_decodes=1),
                "replay_sql_changes": 0,
                "after_replay": dict(verified_events=size + 1, native_decodes=0),
                "after_withdrawal": dict(verified_events=size + 2, native_decodes=0),
            },
            "Unexpected event verification, reconstruction or persistence counts",
        )
        timings = dict(new_reader=median(fresh), same_reader=median(warm))
        return operations, timings


def measure_profiles() -> Row:
    files = [Path(__file__), Path(_journal.__file__), Path(knowledge.__file__)]
    hashes = {str(p.resolve().relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in files}
    operations = {}
    times = {}
    with tempfile.TemporaryDirectory(prefix="catalog-check-") as temp:
        for size in SIZES:
            operations[str(size)], times[str(size)] = measure(Path(temp) / f"{size}.sqlite", size)
    return dict(
        files=hashes,
        method="Fresh and reused reader objects access the same SQLite file. The writer uses a separate connection. Times cover the screen call only and exclude the counters.",
        limits="All journal events remain verified on each read. This removes repeated native record construction within the bounded prefix. It does not remove the linear scan or ancestry checks.",
        persistence="One new finding inserts one event and advances one head. Replaying the identical record changes zero rows. Withdrawal appends a separate event.",
        repeats=REPEATS,
        operations=operations,
        median_nanoseconds=times,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = measure_profiles()
    if args.check:
        retained = json.loads(EVIDENCE.read_bytes())
        timings = result.pop("median_nanoseconds")
        retained.pop("median_nanoseconds")
        require(result == retained, "Catalog input hashes or operation counts differ")
        print(f"Verified {len(SIZES)} catalog sizes. Current median nanoseconds {timings}")
    else:
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
