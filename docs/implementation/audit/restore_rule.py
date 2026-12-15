"""Post hoc checkpoint sensitivity using only the frozen pre-fault expectations."""

from __future__ import annotations

import argparse
import gzip
import json
from fractions import Fraction
from hashlib import sha256
from math import ceil
from pathlib import Path
from typing import Any

type Gaps = dict[str, dict[int, Fraction]]
type Row = dict[str, Any]

ARCHIVE = Path(__file__).resolve().parent / "evidence" / "checkpoint-ceiling.json.gz"
PIN = "1849d06c3c0b61df5226352341d3e73cefacb26ed65277fa6db0a91eaee2a9a7"
HORIZON = 2048
ORDINARY, FREQUENT = "ordinary", "interruptions"


def choose(previous_restores: int | None) -> int:
    """Use only the number of completed recoveries in the preceding log."""
    if previous_restores is None:
        return 32
    if type(previous_restores) is not int or previous_restores < 0:
        raise ValueError("Require a nonnegative event count")
    return 16 if previous_restores > 3 else 32


# Every ordinary count is at most 3. Even 128 rows with gaps of 9 give 14.
AFTER = {ORDINARY: choose(3), FREQUENT: choose(14)}


def load(path: Path = ARCHIVE) -> tuple[int, Gaps]:
    """Return setup floor and mean excess bytes over each payload's best interval."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Expected the frozen checkpoint archive")
    data = json.loads(gzip.decompress(raw))
    gaps: Gaps = {}
    for law in (ORDINARY, FREQUENT):
        rows = [
            {cell["batch"]: Fraction(cell["expected"]) for cell in trace["calls"]}
            for trace in data["terminal"][law]
        ]
        optimum = sum((min(row.values()) for row in rows), Fraction())
        gaps[law] = {
            b: (sum((row[b] for row in rows), Fraction()) - optimum) / len(rows)
            for b in range(1, 33)
        }
    return data["setup"]["selector_floor"], gaps


def stable(
    first: Fraction, later: Fraction, floor: int, setup: Fraction, telemetry: Fraction
) -> Row:
    """Bound a stationary law, allowing a different interval on the first log."""
    if floor < 0 or min(first, later, setup, telemetry) < 0:
        raise ValueError("Costs and gaps must be nonnegative")
    # At h uses the ceiling is h * slope - hurdle. A tie cannot pay.
    slope = later + telemetry
    hurdle = floor - setup - (first - later)
    crossing: int | None = None
    if slope > 0:
        crossing = max(1, hurdle // slope + 1)
    elif hurdle < 0:
        crossing = 1
    return dict(
        first_gap=first,
        later_gap=later,
        first_possible=crossing,
        net_at_one=slope - hurdle,
        net_at_horizon=HORIZON * slope - hurdle,
        max_total_direct_cost=floor - first - (HORIZON - 1) * later,
    )


def open_mix(gaps: Gaps, horizon: int, floor: int, fixed_setup: Fraction) -> tuple[int, int] | None:
    """Ordinary log counts for which every fixed interval leaves a gain possible."""
    low, high = 0, horizon
    for b, frequent in gaps[FREQUENT].items():
        # A strict gain requires ordinary_count * slope > hurdle.
        slope = gaps[ORDINARY][b] - frequent
        hurdle = floor - fixed_setup - horizon * frequent
        if slope > 0:
            low = max(low, hurdle // slope + 1)
        elif slope < 0:
            high = min(high, ceil(hurdle / slope) - 1)
        elif hurdle >= 0:
            return None
    return (low, high) if low <= high else None


def worst_gap(
    gaps: Gaps, horizon: int, switches: int, ordinary_counts: tuple[int, int] | None = None
) -> Fraction | None:
    """Largest rule gap for exactly this many switches, or None if infeasible."""
    if not 0 <= switches < horizon:
        raise ValueError("Require fewer switches than logs, starting at zero")
    low, high = ordinary_counts or (0, horizon)
    starts = []
    for a, b in ((ORDINARY, FREQUENT), (FREQUENT, ORDINARY)):
        # Each run needs its initial log. Allocate remaining logs to the
        # visited law with higher repeat gap, subject to the mix bounds.
        runs = {a: 1 + switches // 2, b: (switches + 1) // 2}
        lo = max(low, runs[ORDINARY] if runs[FREQUENT] else horizon)
        hi = min(high, horizon - runs[FREQUENT] if runs[ORDINARY] else 0)
        if lo > hi:
            continue
        ordinary = gaps[ORDINARY][AFTER[ORDINARY]]
        frequent = gaps[FREQUENT][AFTER[FREQUENT]]
        count = hi if ordinary > frequent else lo
        starts.append(
            gaps[a][choose(None)]
            + runs[b] * gaps[b][AFTER[a]]
            + (runs[a] - 1) * gaps[a][AFTER[b]]
            + (count - runs[ORDINARY]) * ordinary
            + (horizon - count - runs[FREQUENT]) * frequent
        )
    return max(starts, default=None)


def sensitivity(
    floor: int,
    gaps: Gaps,
    *,
    fixed_setup: Fraction = Fraction(),
    rule_setup: Fraction = Fraction(),
    telemetry: Fraction = Fraction(),
    switches: int = 0,
) -> Row:
    if not 0 <= switches < HORIZON:
        raise ValueError(f"Require 0 to {HORIZON - 1} switches")
    fixed = {
        law: {b: stable(g, g, floor, fixed_setup, Fraction()) for b, g in costs.items()}
        for law, costs in gaps.items()
    }
    rule = {
        law: stable(costs[choose(None)], costs[AFTER[law]], floor, rule_setup, telemetry)
        for law, costs in gaps.items()
    }
    cost = rule_setup + HORIZON * telemetry
    worst = Fraction()
    first_open: int | None = None
    mix = open_mix(gaps, HORIZON, floor, fixed_setup)
    first_joint: int | None = None
    bounds = []
    for k in range(HORIZON):
        exact = worst_gap(gaps, HORIZON, k)
        if exact is None:
            raise ValueError("Missing feasible schedule")
        worst = max(worst, exact)
        net = worst + cost - floor
        if first_open is None and net > 0:
            first_open = k
        if first_joint is None and mix is not None and net > 0:
            restricted = worst_gap(gaps, HORIZON, k, mix)
            if restricted is not None and restricted + cost > floor:
                first_joint = k
        bounds.append(
            dict(
                switches=k,
                net_exact=exact + cost - floor,
                net_at_most=net,
                max_total_direct_cost=floor - worst,
            )
        )
    selected = {0, switches, HORIZON - 1}
    if first_open is not None:
        selected.update((max(0, first_open - 1), first_open))
    return dict(
        archive_sha256=PIN,
        unit="logical bytes",
        horizon=HORIZON,
        selector_floor=floor,
        fixed_setup=fixed_setup,
        fixed=fixed,
        rule_setup=rule_setup,
        telemetry_per_log=telemetry,
        rule=rule,
        first_unresolved_switch_count=first_open,
        ordinary_counts_unresolved_by_fixed=mix,
        first_joint_unresolved_switch_count=first_joint,
        rule_switch_bounds=[bounds[i] for i in sorted(selected)],
    )


def _cost(text: str) -> Fraction:
    try:
        value = Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise argparse.ArgumentTypeError("Use a decimal or fraction") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("Use a nonnegative cost")
    return value


def _display(value: Fraction) -> str:
    if 0 < abs(value) < Fraction(1, 100):
        return "0<x<0.01" if value > 0 else "-0.01<x<0"
    return f"{value:.2f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixed-setup", type=_cost, default=Fraction(), help="bytes per fixed option"
    )
    parser.add_argument("--rule-setup", type=_cost, default=Fraction(), help="one-time rule bytes")
    parser.add_argument("--telemetry", type=_cost, default=Fraction(), help="rule bytes per log")
    parser.add_argument("--switches", type=int, default=0, help="additional switch count to report")
    parser.add_argument("--json", action="store_true", help="emit exact fractions and all fields")
    args = parser.parse_args()
    try:
        report = sensitivity(
            *load(),
            fixed_setup=args.fixed_setup,
            rule_setup=args.rule_setup,
            telemetry=args.telemetry,
            switches=args.switches,
        )
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2, default=str))
        return
    print(f"Post hoc selector ceilings over {HORIZON} logs in logical bytes")
    print(
        f"Selector floor {report['selector_floor']}, fixed setup {args.fixed_setup},"
        f" rule setup {args.rule_setup}, telemetry per log {args.telemetry}"
    )
    print("Nonpositive rules out strict gain. Positive leaves it unresolved.")
    print("Law             Option   Later gap   First possible       Net   Max direct cost")
    for law, rows in report["fixed"].items():
        for name, row in [*rows.items(), ("rule", report["rule"][law])]:
            print(
                f"{law:<15} {name:>6} {_display(row['later_gap']):>11}"
                f" {str(row['first_possible']):>16} {_display(row['net_at_horizon']):>10}"
                f" {_display(row['max_total_direct_cost']):>17}"
            )
    print("Switches    Rule net (exact)   Rule net (at most)   Max direct cost (at most)")
    for row in report["rule_switch_bounds"]:
        print(
            f"{row['switches']:>8} {_display(row['net_exact']):>19}"
            f" {_display(row['net_at_most']):>20} {_display(row['max_total_direct_cost']):>27}"
        )
    print("First unresolved switch count for the rule", report["first_unresolved_switch_count"])
    print(
        "Ordinary counts unresolved by all fixed options",
        report["ordinary_counts_unresolved_by_fixed"],
    )
    print(
        "First switch count unresolved by all options",
        report["first_joint_unresolved_switch_count"],
    )


if __name__ == "__main__":
    main()
