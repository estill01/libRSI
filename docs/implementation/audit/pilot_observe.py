"""Collect the preregistered policy comparison from a clean CPython 3.12 wheel."""

from __future__ import annotations

import argparse
import json
import platform
import runpy
import sqlite3
import sys
from hashlib import sha256, shake_256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit.wheel_checks import build, observe, require

type Row = dict[str, Any]
EXAMPLE = "examples/tune_runtime.py"
PROTOCOL = "docs/implementation/audit/pilot-protocol.md"
DRIVER = "docs/implementation/audit/pilot_observe.py"
SCENARIOS = ((16, 4, 400), (48, 3, 400), (16, 4, 40), (16, 4, 1))


def orders(s: int, index: int) -> bytes:
    raw = shake_256(f"librsi.pilot.v1/{s}/{index}".encode("ascii")).digest(30)
    return bytes(1 + b % 103 for b in raw)


def measure(s: int, example: Row, seen: set[bytes], output: Row) -> None:
    from librsi import SQLiteRuntimeStore
    from librsi.autonomous import Objective
    from librsi.resources import AllocationPolicy, Budget, Ledger
    from librsi.search import Integer, search
    from librsi.tuning import (
        Activity,
        Case,
        Pilot,
        TrialEstimate,
        prepare,
        prepare_pilot,
        prioritize,
        verify_pilot,
    )

    short, full, periods = SCENARIOS[s]
    counts = {"summary": short, "trace": full}
    logs: list[Row] = []
    answers: dict[int, dict[str, str]] = {}
    origin: dict[str, tuple[str, int]] = {}
    hashes: dict[str, str] = {}
    output.update(scenario=s, counts=counts, periods=periods, order_digests=hashes, files=logs)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "schema.db"
        with SQLiteRuntimeStore(path):
            pass
        floor = output["schema"] = path.stat().st_size

    def archive(name: str, i: int) -> str:
        if i not in answers:
            raw = orders(s, i)
            require(raw not in seen, "reused order set")
            seen.add(raw)
            hashes[str(i)] = sha256(raw).hexdigest()
            result = search(
                {"size": Integer(1, 32)},
                lambda c: (-sum((n + c["size"] - 1) // c["size"] * (2 + c["size"]) for n in raw),),
                strategy="grid",
                seed=10000 + 1000 * s + i,
                ledger=Ledger(Budget(evaluations=32)),
            )
            assert result.best is not None
            trace = result.to_dict()
            require(
                len(trace["trials"]) == 32 and result.best.to_dict() in trace["trials"],
                "incomplete trace",
            )
            answers[i] = {
                key: json.dumps(data, sort_keys=True, separators=(",", ":"))
                for key, data in (("summary", result.best.to_dict()), ("trace", trace))
            }
            for key, payload in answers[i].items():
                require(payload not in origin, "duplicate payload")
                origin[payload] = (key, i)
        return answers[i][name]

    phase = "profile"
    roots: dict[str, str] = {}

    def store(data: str, *, compress: bool = False) -> Row:
        row: Row = example["store"](data, compress=compress)
        label, index = origin[data]
        checksum = sha256(data.encode()).hexdigest()
        logs.append(
            dict(name=label, index=index, compressed=compress, phase=phase, payload=checksum, **row)
        )
        require(
            row["intact"]
            and row["restored"] == checksum
            and roots.setdefault(checksum, row["root"]) == row["root"],
            "mismatched database or payload",
        )
        return row

    pilots = []
    trials = {}
    activity = Activity()
    for name, count in counts.items():
        sizes = []
        for i in range(count):
            row = store(archive(name, i))
            sizes.append(row["size"])
            activity.record(name, elapsed_ns=row["write_ns"] + row["reopen_ns"], work=row["size"])
        trial = prepare(
            store,
            [Case(archive(name, i), group=f"order-{i}") for i in range(200, 212)],
            space={"compress": [False, True]},
            name=name,
            measure=example["check"],
            objective=Objective(minimize="work", constraints=["intact == 1"]),
        )
        trials[name] = trial
        estimate = TrialEstimate(
            trial, next_cost=36 * max(sizes), remaining_gain_per_use=sum(sizes) // count - floor
        )
        pilots.append(
            Pilot(
                estimate,
                setting={"compress": True},
                cost=8 * max(sizes),
                cases=[Case(archive(name, i), group=f"order-{i}") for i in range(100, 104)],
            )
        )
    policy = AllocationPolicy(periods=periods)
    ordinary = prioritize(
        activity,
        [p.estimate for p in pilots],
        unit="work",
        focus="work",
        available=32 * 1024**2,
        maximum_calls=24,
        policy=policy,
    )
    study = prepare_pilot(
        activity,
        pilots,
        unit="work",
        focus="work",
        available=32 * 1024**2,
        maximum_calls=40,
        policy=policy,
    )
    output.update(ordinary=ordinary.report.to_dict(), plan=study.plan.to_dict())
    phase = "pilot"
    decision = study.run()
    output["pilot"] = decision.report.to_dict()
    verify_pilot(study.plan, decision.report, expected_root=decision.report["root"])
    chosen = decision.report["selected"]
    output["trials"] = {}
    # The separate direct controls are authorized by the evaluation, never
    # by the planner. Both policies are frozen before these fresh observations.
    for name in sorted(counts, key=lambda n: n != chosen):
        phase = "main"
        result = decision.run() if chosen == name else trials[name].run()
        effects = result.result.improvements
        output["trials"][name] = dict(
            result=result.result.disposition,
            active=result.fallback.to_dict(),
            suggested=result.config.to_dict() if result.config else None,
            calls=result.result.resource_usage["compute_units"],
            qualification=effects["qualification"].to_dict()
            if "qualification" in effects
            else None,
        )
        if result.config:
            phase = "confirmation"
            for i in range(300, 306):
                for setting in (True, False) if i % 2 else (False, True):
                    store(archive(name, i), compress=setting)

    phase = "evaluation"
    for i in range(400, 424):
        for name in ["trace", "summary"] if i % 2 else ["summary", "trace"]:
            for setting in (True, False) if (i // 2) % 2 else (False, True):
                store(archive(name, i), compress=setting)


def collect(tree: Path, output: Path) -> None:
    require(
        sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and __debug__
        and sys.prefix != sys.base_prefix
        and sys.version_info[:2] == (3, 12)
        and platform.system() == "Linux",
        "use isolated Linux CPython 3.12 with -IB",
    )
    revision = (tree / "head").read_text().strip()
    target = build.TARGETS[revision[:7]]
    source = tree / "source.tar"
    wheel = tree / "dist" / build.WHEEL
    require(
        target.revision == revision
        and build.sha(source) == target.source
        and build.sha(wheel) == target.digests[build.WHEEL],
        "different installation",
    )
    files = build.read_tar(source, git=True, target=target)
    base = observe.installed(wheel, files)
    inputs = {name: files[name] for name in (EXAMPLE, DRIVER, PROTOCOL)}
    root = tree / "src"
    require(
        build.sha(Path(__file__)) == inputs[DRIVER]
        and all(build.sha(root / name) == pin for name, pin in inputs.items()),
        "different protocol or code",
    )
    example = runpy.run_path(str(root / EXAMPLE))
    previous = {bytes(1 + ((j + 17) * (i + 3)) % 103 for j in range(30)) for i in range(103)}
    scenarios: list[Row] = []
    doc: Row = dict(
        schema="librsi.storage-pilot/v1",
        revision=revision,
        wheel=build.sha(wheel),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        inputs=inputs,
        scenarios=scenarios,
        completed=False,
    )
    with output.open("x") as stream:
        try:
            for i in range(len(SCENARIOS)):
                row: Row = {}
                scenarios.append(row)
                measure(i, example, previous, row)
            doc.update(completed=True, modules=observe.origins(base))
        finally:
            json.dump(doc, stream, allow_nan=False, sort_keys=True, separators=(",", ":"))
            stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    collect(args.tree.resolve(), args.output)
