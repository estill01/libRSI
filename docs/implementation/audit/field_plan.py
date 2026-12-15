"""Check a frozen field design against asymmetric limits without enrolling a site."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from librsi.exchange.conditions import Feature, Plan
from librsi.exchange.field import Design, Limits, assess, check_registration, first_size
from librsi.exchange.field.planning import LIMIT, Row, rows, scenario
from librsi.exchange.portable import Input
from librsi.identity import digest

__all__ = ["Limits", "assess", "check_registration", "demo", "first_size", "scenario"]


def demo(*, sensitivity: bool = False) -> Row:
    """Reconstruct the public lookup plan without measuring or opening a panel."""
    plan = Plan(
        package="fc636e987efee3001be37d3474f5e1a4f2403c8c4bd62c2e1675a1ab29143f88",
        valuation=Input(type="int", unit="probe", definition="Net probes avoided per batch"),
        features=(
            Feature(
                name="queries",
                contract=Input(
                    type="int",
                    unit="query",
                    definition="Lookups against one sorted list of 64 distinct IDs",
                ),
                values=(1, 32),
                cut=32,
            ),
        ),
        training=tuple(digest(["generated-family", i]) for i in range(1000, 1128)),
        validation=tuple(digest(["generated-family", i]) for i in range(2000, 2128)),
        bound=128,
        min_families=32,
    )
    design = Design(
        populations=("pilot",),
        strata=("small",),
        alternatives=("binary",),
        horizon="One batch including setup, measurement and fallback",
        cutoff=1_700_000_100,
        per_family=66,
        budget=320 * 66,
        effect=55,
    )
    if sensitivity:
        design = replace(design, budget=LIMIT * 66, effect=30)
    return dict(
        plan=plan.to_dict(),
        design=design.to_dict(),
        limits=Limits(gain=126, loss=66, transfer_floor=66).to_dict(),
        cells=rows({("pilot", "small"): (320, 160)}),
    )


def unique(items: list[tuple[str, Any]]) -> Row:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Repeated field")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--demo", choices=["original", "sensitivity"], help="Write input JSON")
    action.add_argument("--check", type=Path, help="Check private design JSON without enrollment")
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(demo(sensitivity=args.demo == "sensitivity"), indent=2))
        return
    try:
        with args.check.open("rb") as stream:
            data = stream.read((2 << 20) + 1)
        if len(data) > 2 << 20:
            raise ValueError("Input exceeds 2 MiB")
        analysis = scenario(json.loads(data.decode("utf-8"), object_pairs_hook=unique))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(analysis, sort_keys=True, indent=2, allow_nan=False))
    if not analysis["possible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
