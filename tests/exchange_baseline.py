"""Compare the same synthetic host costs against two installed wheels.

Run each interpreter with -I tests/exchange_baseline.py --samples 3.
Counterbalance by running them again in reverse order on one idle core.
All billing units and case values here are test fixtures. Import time,
provisioning and schema creation are outside the timers unless noted.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import platform
import sqlite3
import tempfile
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

import librsi
from librsi.autonomous import RSI, Budget, Objective, Target
from librsi.discovery.contracts import DiscoverySpec
from librsi.discovery.knowledge import Catalog
from librsi.discovery.library import DiscoveryLibrary
from librsi.identity import digest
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
from librsi.sqlite_knowledge import SQLiteKnowledgeStore


class Probe:
    def __init__(self, path: Path) -> None:
        self.data: dict[str, Any] = {}
        self.path = path

    def time[T](self, name: str, action: Callable[[], T]) -> T:
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        result = action()
        elapsed = time.process_time_ns() - cpu
        wall = time.perf_counter_ns() - start
        self.data[name] = dict(cpu_ms=elapsed / 1e6, wall_ms=wall / 1e6)
        return result

    def catalog(self, n: int) -> None:
        args = dict(
            kind="composition",
            family="f",
            operations=("predict", "verify"),
            features={"smooth": True},
            dependencies={"model": "v1"},
            cost=1,
            uncertainty=0.1,
            gain=0.3,
            method="test",
            share_with=("reader",),
            expires_at=10,
        )
        with (
            Catalog(self.path / "owner", profile="owner", clock=lambda: 1) as owner,
            Catalog(self.path / "reader", profile="reader", clock=lambda: 1) as reader,
        ):
            keys = self.time(
                "capture", lambda: [owner.capture(**args, run_id=f"run-{i}").root for i in range(n)]
            )
            manifest = self.time("export", lambda: owner.export(keys, destination="reader"))
            commitment = digest(manifest)
            received = self.time(
                "import",
                lambda: reader.import_bundle(manifest, owner=owner, expected_digest=commitment),
            )
            assert set(received) == set(keys)
            query = dict(
                family="f",
                alternatives=("direct", "test"),
                features={"smooth": True},
                dependencies={"model": "v1"},
            )
            assert self.time("local", lambda: owner.suggest(**query)) == ("test",)
            assert self.time("recipient", lambda: reader.suggest(**query)) == ("test",)
            assert self.time("repeat", lambda: reader.suggest(**query)) == ("test",)
            owner.revoke(keys[0], destination="reader")
            assert len(reader.history()) == n - 1
            self.data["check"] = dict(
                roots=len(keys), bytes=len(manifest.encode()), commitment=commitment, retained=n - 1
            )

    def library(self, n: int) -> None:
        with (
            SQLiteKnowledgeStore(self.path / "memory") as store,
            DiscoveryLibrary(store, context="owner") as owner,
            DiscoveryLibrary(store, context="other") as other,
        ):
            entries = self.time(
                "capture",
                lambda: [
                    (owner if i % 2 == 0 else other).record(
                        kind="algorithm",
                        family="discovery",
                        run_id=f"run-{i}",
                        procedure={"method": "fit", "variant": i},
                        gain=0.2,
                        cost=1,
                        features={"smooth": True},
                        dependencies={"model": "v1"},
                    )
                    for i in range(n)
                ],
            )
            key = entries[0].root
            assert self.time("store", lambda: store.get(key)) == entries[0].record
            assert self.time("get", lambda: owner.get(key)) == entries[0]
            assert self.time("repeat", lambda: owner.get(key)) == entries[0]
            assert len(self.time("history", owner.history)) == n // 2
            owner.invalidate(entries[0], reason="superseded")
            try:
                owner.get(key)
            except KeyError:
                pass
            else:
                raise AssertionError("invalidated entry remained visible")
            self.data["check"] = dict(retained=n // 2 - 1, first=key)

    def sessions(self, n: int, *, discovery: bool = False) -> None:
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
            cohort("dev"),
            tuple(cohort(f"c{i}") for i in range(n)),
            tuple(cohort(f"v{i}") for i in range(n)),
            (cohort("audit"),),
        )
        calls = []

        def evaluate(point: Mapping[str, Any], cases: Cohort) -> list[dict[str, float]]:
            calls.append(point["v"])
            return [{"quality": 0.2 + point["v"] / (2 * n)}]

        host = Host(
            "tiny",
            {"v": 0},
            Scope({"v": list(range(n + 1))}),
            panels,
            evaluate,
            {"quality": metric},
            {"dollars": 3 * n + 1},
            {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
            candidates=tuple({"v": i + 1} for i in range(n)),
            goal=Goal((Criterion(metric),)),
            census=True,
            max_rounds=n,
            discovery=DiscoverySpec("local", "owner") if discovery else None,
        )
        request = Request()
        with Sessions(self.path, host) as runs:
            report = self.time("start", lambda: runs.start("run", request))
            assert report["round_count"] == n
            count = len(calls)
            self.time("status", lambda: runs.status("run"))
            self.time("report", lambda: runs.report("run"))
            self.time("retry", lambda: runs.start("run", request))
            if discovery:
                self.time("replay", lambda: runs.replay("run"))

        with Sessions(self.path, host) as runs:
            self.time("restart", lambda: runs.status("run"))
            assert len(calls) == count
        db_path = self.path / "sessions.sqlite"
        with closing(sqlite3.connect(db_path)) as db:
            size = db.execute("SELECT length(body) FROM session_accounts").fetchone()[0]
        self.data["check"] = dict(
            rounds=n,
            calls=count,
            order=digest(calls),
            spent=report["spent"],
            account_chars=size,
            db_bytes=db_path.stat().st_size,
        )

    def discovery(self, n: int) -> None:
        self.sessions(n, discovery=True)

    def improvement(self, n: int) -> None:
        calls = []

        def evaluate(point: Mapping[str, int], case: int) -> dict[str, int]:
            calls.append([point["x"], case])
            return {"quality": point["x"], "memory": 1}

        args = dict(
            target=Target("grid", {"x": 0}, {"x": [0, 1, 2]}),
            objective=Objective(maximize="quality", constraints=["memory <= 1"]),
            evaluator=evaluate,
            development_cases=tuple(range(n)),
            qualification_cases=tuple(range(n, 2 * n)),
            search="grid",
            transfer=False,
            budget=Budget(evaluations=5),
        )

        # This one timer includes opening a brand new profile.
        def improve():
            return RSI.open(self.path).improve(**args)

        result = self.time("start", improve)
        assert result.disposition == "qualified" and result.best_candidate == {"x": 2}
        assert self.time("replay", improve) == result
        assert len(calls) == 5 * n
        self.data["check"] = dict(
            calls=len(calls),
            order=digest(calls),
            units=result.resource_usage["compute_units"],
        )


SIZES = {"catalog": 32, "library": 128, "sessions": 16, "discovery": 16, "improvement": 128}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--cases", nargs="+", choices=SIZES, default=list(SIZES))
    args = parser.parse_args()
    if args.samples < 1 or not __debug__:
        parser.error("require positive samples and assertions enabled")
    base = Path(librsi.__file__).parent
    inputs = {
        f.relative_to(base).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(base.rglob("*.py"))
    }
    result = {}
    for case in args.cases:
        rows = []
        for _ in range(1 + args.samples):
            with tempfile.TemporaryDirectory() as folder:
                test = Probe(Path(folder))
                gc.collect()
                getattr(test, case)(SIZES[case])
                rows.append(test.data)
        result[case] = dict(size=SIZES[case], first=rows[0], subsequent=rows[1:])
    print(
        json.dumps(
            dict(
                python=platform.python_version(),
                sqlite=sqlite3.sqlite_version,
                inputs=hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
                runs=result,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
