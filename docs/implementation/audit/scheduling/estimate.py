"""Evaluate the conditional value of the frozen dispatch portfolio using the installed pilot."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from statistics import fmean
from typing import Any

from librsi.reuse import ReuseOutcome, assess_reuse

type Row = dict[str, Any]
PRICE = 0.1
REPLAY = 0.001
HORIZONS = (50, 300)
SUBSETS = ("all", "swv11-20", "ta41-50", "ta51-60", "ta61-70", "ta71-80")
VIEWS = ("screened", "challenger")
CONTROLS = ("original", "reinvest", "expert_deep", "one", "expert", "memory")
SETTINGS = len(HORIZONS) * len(SUBSETS) * len(VIEWS)


def cohort(name: str) -> str:
    if name.startswith("swv") and 11 <= int(name[3:]) <= 20:
        return "swv11-20"
    if name.startswith("ta") and 41 <= int(name[2:]) <= 80:
        start = (int(name[2:]) - 1) // 10 * 10 + 1
        return f"ta{start}-{start + 9}"
    raise ValueError("Unregistered terminal job")


def receipt(name: str, source: Row, target: Row, *, view: str, horizon: int) -> Row:
    """Each decision compares one revision at a fixed amortization horizon."""
    setup = 300 // horizon
    count = 2 + setup
    chosen = "proposal" if view == "challenger" or source["qualified"] else "original"
    methods = dict(
        recursive=chosen,
        original="original",
        reinvest=f"direct{count}",
        expert_deep=f"expert{count}",
        one="one",
        expert="expert",
        memory="memory",
    )
    item = target["terminal"][name]
    base = item["baseline"]["score"]
    bill = {}
    for arm, key in methods.items():
        entry = item["arms"][key]
        revision = arm == "recursive"
        research = setup if revision else 0
        cpu = entry["cpu_ns"] / 1e9
        wall = entry["wall_ns"] / 1e9
        if revision:
            cpu += source["cpu_ns"] / 1e9 / horizon
            wall += source["wall_ns"] / 1e9 / horizon
        replay = REPLAY * source["compute_units"] / horizon if revision else 0
        calls = len(entry["calls"]) + research
        gain = entry["score"] - base
        # Stress triples the tariff and uses the higher of CPU and elapsed at triple price.
        stress = 2 * (PRICE * calls + replay) + 3 * max(cpu, wall) - cpu
        bill[arm] = dict(
            changes={name: gain},
            evaluations=calls,
            setup=research,
            other_cost=cpu + replay,
            stress_cost=stress,
        )
    return bill


def estimate(source: Row, target: Row) -> Row:
    if (
        source["evaluations"] != 300
        or target["evaluations"] != 1600
        or source["compute_units"] != 91
    ):
        raise ValueError("Unexpected budget")
    pool = target["terminal"]
    tasks = sorted(pool)
    if tasks != sorted(source["provenance"]["groups"]["terminal"]):
        raise ValueError("Incomplete terminal sample")
    all_reports: Row = {}
    for view in VIEWS:
        reports: Row = {}
        for horizon in HORIZONS:
            bills = {
                name: receipt(name, source, target, view=view, horizon=horizon) for name in tasks
            }
            comparisons: Row = {}
            for subset in SUBSETS:
                names = [key for key in tasks if subset == "all" or cohort(key) == subset]
                if len(names) != (50 if subset == "all" else 10):
                    raise ValueError("Missing or mislabeled cohort")
                scope = f"dispatch/{view}/{horizon}/{subset}"
                actuals = [
                    ReuseOutcome(scope=scope, stream=k, arm=arm, **entry)
                    for k in names
                    for arm, entry in bills[k].items()
                ]
                observed = assess_reuse(
                    actuals,
                    scope=scope,
                    assignments={name: (name,) for name in names},
                    price=PRICE,
                    controls=("expert_deep",),
                    capped_controls=("one", "expert", "memory"),
                    settings=SETTINGS,
                    alpha=0.04,
                )
                means = {}
                for arm in ("recursive", *CONTROLS):
                    rows = [r for r in actuals if r.arm == arm]
                    means[arm] = dict(
                        gross=fmean(r.changes[r.stream] for r in rows),
                        evaluations=sum(r.evaluations for r in rows),
                        additional=fmean(r.other_cost for r in rows),
                        net=fmean(r.value(PRICE) for r in rows),
                        stress=fmean(r.value(PRICE, stress=True) for r in rows),
                    )
                comparisons[subset] = dict(pilot=observed.to_dict(), means=means)
            reports[str(horizon)] = comparisons
        all_reports[view] = reports
    return dict(
        settings=SETTINGS,
        price=PRICE,
        replay=REPLAY,
        qualified=source["qualified"],
        order=source["order"]["proposal"],
        memory=source["order"]["memory"],
        reports=all_reports,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "target", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    s, t = args.source.read_bytes(), args.target.read_bytes()
    source, target = (json.loads(gzip.decompress(x)) for x in (s, t))
    left, right = hashlib.sha256(s).hexdigest(), hashlib.sha256(t).hexdigest()
    if target["provenance"]["source"] != left:
        raise ValueError("Terminal run identifies different training")
    result = estimate(source, target)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(
            dict(source=left, target=right, **result),
            stream,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        stream.write("\n")


if __name__ == "__main__":
    main()
