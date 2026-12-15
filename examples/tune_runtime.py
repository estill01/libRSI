"""Choose a storage experiment for libRSI's own search results, locally."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any

from librsi import Action, ActionResult, Goal, Run, RuntimeEngine, SQLiteRuntimeStore
from librsi.autonomous import Objective
from librsi.resources import AllocationPolicy, Budget, Ledger
from librsi.search import Integer, search
from librsi.tuning import Activity, Case, TrialEstimate, prepare, prioritize

type Row = dict[str, Any]


def study(index: int, detailed: bool) -> str:
    """Search a small order-packing problem. Archive either one answer or the full trace."""
    orders = [1 + ((i + 17) * (index + 3)) % 103 for i in range(30)]
    result = search(
        {"size": Integer(1, 32)},
        lambda c: (-sum((n + c["size"] - 1) // c["size"] * (2 + c["size"]) for n in orders),),
        strategy="grid",
        seed=index,
        ledger=Ledger(Budget(evaluations=32)),
    )
    assert result.best
    data = result.to_dict() if detailed else result.best.to_dict()
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def store(data: str, *, compress: bool = False) -> Row:
    """Write a real three-event history, close it, then open it with the default reader."""
    with TemporaryDirectory() as temp:
        path = Path(temp) / "history.sqlite"
        started = perf_counter_ns()
        with SQLiteRuntimeStore(path, compress=compress) as writer:
            run = Run(run_id="pack", intent=Goal(statement="choose package capacity").ref)
            initial = RuntimeEngine.start(run)
            assert initial.transition
            task = Action(run=run.ref, action_id="compare", kind="packing")
            request = RuntimeEngine.request(writer.append(initial.transition), task)
            assert request.transition
            result = ActionResult(action=task, disposition="succeeded", payload={"study": data})
            entry = RuntimeEngine.submit(writer.append(request.transition), result)
            assert entry.transition
            written = writer.append(entry.transition).root
        saved = perf_counter_ns()
        with SQLiteRuntimeStore(path) as reader:
            loaded = reader.resume("pack")
        read = perf_counter_ns()
        assert loaded is not None
        size = path.stat().st_size
        with closing(sqlite3.connect(path)) as db:
            pages = db.execute("PRAGMA page_count").fetchone()[0]
            width = db.execute("PRAGMA page_size").fetchone()[0]
            intact = (
                db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and pages * width == size
            )
        recovered = loaded.results[0].payload["study"]
        return dict(
            size=size,
            restored=sha256(recovered.encode()).hexdigest(),
            intact=intact and loaded.root == written,
            root=written,
            write_ns=saved - started,
            reopen_ns=read - saved,
        )


def check(row: Row, case: Case) -> dict[str, float]:
    same = row["intact"] and sha256(case.value.encode()).hexdigest() == row["restored"]
    return {"work": row["size"], "intact": int(same)}


def run(periods: int = 400, *, target: str | None = None) -> Row:
    """Consider both uses, or restrict this investigation to a host-selected use."""
    if target not in (None, "summary", "trace"):
        raise ValueError("unknown study archive")
    start = perf_counter_ns()
    meter = Activity()
    estimates = []
    profiles: dict[str, list[int]] = {}
    tested: list[int] = []

    def measure(row: Row, case: Case) -> dict[str, float]:
        tested.append(row["size"])
        return check(row, case)

    # Even an empty database has a schema. A file cannot shrink below this floor.
    with TemporaryDirectory() as temp:
        path = Path(temp) / "empty.sqlite"
        with SQLiteRuntimeStore(path):
            pass
        floor = path.stat().st_size
    for name, count in (("summary", 16), ("trace", 4)):
        full = name == "trace"
        sizes = profiles[name] = []
        for i in range(count):
            data = study(i, full)
            sample = store(data)
            if not check(sample, Case(data))["intact"]:
                raise ValueError("sample failed its integrity check")
            sizes.append(sample["size"])
            meter.record(
                name, elapsed_ns=sample["write_ns"] + sample["reopen_ns"], work=sample["size"]
            )
        trial = prepare(
            store,
            [Case(study(i, full)) for i in range(20, 32)],
            space={"compress": [False, True]},
            objective=Objective(minimize="work", constraints=["intact == 1"]),
            measure=measure,
            name=name,
        )
        # Plan in bytes of new files. Include a prospective independent review
        # of both settings on six further runs. This is an estimate, not a quota.
        estimates.append(
            TrialEstimate(
                trial,
                next_cost=(trial.plan["maximum_calls"] + 12) * max(sizes),
                remaining_gain_per_use=max(0, sum(sizes) // count - floor),
            )
        )
    decision = prioritize(
        meter,
        [e for e in estimates if target is None or e.trial.plan["component"] == target],
        focus="work",
        unit="work",
        available=32 * 1024**2,
        maximum_calls=24,
        policy=AllocationPolicy(periods=periods),
    )
    report: Row = dict(
        target=target,
        profile_bytes=profiles,
        schema_bytes=floor,
        decision=decision.report.to_dict(),
        trial_bytes=tested,
        sqlite=sqlite3.sqlite_version,
    )
    if decision.investigation:
        chosen = decision.investigation
        result = decision.run()
        report.update(
            suggested=result.config.to_dict() if result.config else None,
            active=result.fallback.to_dict(),
            outcome=result.result.disposition,
            qualification=result.result.improvements["qualification"].to_dict()
            if "qualification" in result.result.improvements
            else None,
            calls=result.result.resource_usage["compute_units"],
        )
        if result.config:
            pairs = []
            for i in range(40, 46):
                data = study(i, chosen.lead.component == "trace")
                keys = (False, True) if i % 2 == 0 else (True, False)
                rows = {k: store(data, compress=k) for k in keys}
                if rows[False]["root"] != rows[True]["root"] or not all(
                    check(row, Case(data))["intact"] for row in rows.values()
                ):
                    raise RuntimeError("replay differed across storage settings")
                pairs.append(dict(index=i, plain=rows[False], compressed=rows[True]))
            report["fresh"] = pairs
    total = floor + sum(map(sum, profiles.values())) + sum(tested)
    if "fresh" in report:
        pairs = report["fresh"]
        total += sum(r[arm]["size"] for r in pairs for arm in ("compressed", "plain"))
        saved = sum(r["plain"]["size"] - r["compressed"]["size"] for r in pairs)
        report["break_even_files"] = -(-total * len(pairs) // saved) if saved > 0 else None
    return {**report, "all_file_bytes": total, "elapsed_ns": perf_counter_ns() - start}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--periods", type=int, default=400)
    parser.add_argument("--target", choices=("summary", "trace"))
    args = parser.parse_args()
    print(json.dumps(run(args.periods, target=args.target), indent=2))
