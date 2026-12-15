"""Run the frozen archive comparison with an isolated installed wheel."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import runpy
import sqlite3
import sys
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit.wheel_checks import build, observe, require

type Row = dict[str, Any]
EXAMPLE = "examples/tune_runtime.py"
PROTOCOL = "docs/implementation/audit/runtime-protocol.md"
DRIVER = "docs/implementation/audit/runtime_observe.py"


def panel(f: Row) -> list[Row]:
    records: list[Row] = []
    for i in range(50, 98):
        names = ["summary", "trace"]
        if i % 2:
            names.reverse()
        arms = ["plain", "compressed"]
        if (i // 2) % 2:
            arms.reverse()
        outputs = {}
        for name in names:
            data = f["study"](i, name == "trace")
            outputs[name] = json.loads(data, object_pairs_hook=observe.unique)
            payload = hashlib.sha256(data.encode()).hexdigest()
            results = {arm: f["store"](data, compress=arm == "compressed") for arm in arms}
            require(
                results["plain"]["root"] == results["compressed"]["root"]
                and all(r["intact"] and r["restored"] == payload for r in results.values()),
                f"storage disagreement at {name} {i}",
            )
            records.append(dict(name=name, index=i, order=arms, payload=payload, **results))
        # The two independent searches must describe the same application answer.
        trials = outputs["trace"]["trials"]
        winner = outputs["summary"]
        require(
            len(trials) == 32
            and {r["config"]["size"] for r in trials} == set(range(1, 33))
            and winner in trials
            and winner["scores"] == max(r["scores"] for r in trials),
            f"search or trace disagreement at {i}",
        )
    return records


def run(tree: Path) -> Row:
    revision = (tree / "head").read_text().strip()
    target = build.TARGETS[revision[:7]]
    archive = tree / "source.tar"
    wheel = tree / "dist" / build.WHEEL
    require(
        sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and __debug__
        and sys.prefix != sys.base_prefix
        and revision == target.revision
        and build.sha(archive) == target.source
        and build.sha(wheel) == target.digests[build.WHEEL],
        "use -IB in the isolated installation of the registered export",
    )
    files = build.read_tar(archive, git=True, target=target)
    base = observe.installed(wheel, files)
    root = tree / "src"
    inputs = {key: files[key] for key in (EXAMPLE, PROTOCOL, DRIVER)}
    require(
        all(build.sha(root / key) == h for key, h in inputs.items())
        and build.sha(Path(__file__)) == inputs[DRIVER],
        "changed study input",
    )
    f = runpy.run_path(str(root / EXAMPLE))
    default = f["run"]()
    decisions = [default, f["run"](target="trace")]
    if default["decision"]["selected"] == "trace":
        decisions.append(f["run"](target="summary"))
    # Freeze the original reports before collecting any independent comparisons.
    encoded = json.dumps(decisions, sort_keys=True, allow_nan=False)
    records = panel(f)
    return dict(
        schema="librsi.storage-opportunity/v1",
        revision=revision,
        wheel=build.sha(wheel),
        inputs=inputs,
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        modules=observe.origins(base),
        decisions=json.loads(encoded),
        records=records,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    print(
        json.dumps(
            run(parser.parse_args().tree.resolve()),
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
