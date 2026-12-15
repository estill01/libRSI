"""Independently reconcile the frozen checkpoint comparison and its public report.

No imports from the application, collector or their dependencies. Supply another
location for either published file with --measurements or --report. Both hashes
are fixed. A fresh experiment requires a separate record and verification.
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from hashlib import sha256
from itertools import combinations
from math import comb
from pathlib import Path
from random import Random
from typing import Any

type Row = dict[str, Any]

EVIDENCE = Path(__file__).resolve().parent / "evidence"
MEASUREMENTS = EVIDENCE / "checkpoint-ceiling.json.gz"
REPORT = EVIDENCE / "checkpoint-report.json"
ARCHIVE_SHA256 = "1849d06c3c0b61df5226352341d3e73cefacb26ed65277fa6db0a91eaee2a9a7"
REPORT_SHA256 = "ea5ddb38bf82902a6fc034018cdb0ac0131e8452976f24e113e477a544705e6d"
PROTOCOL = "checkpoint-selector-ceiling-v1"
LAWS = ("ordinary", "interruptions")


def _encode(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def _digest(value: Any) -> str:
    return sha256(_encode(value)).hexdigest()


@cache
def _mass(n: int, law: str) -> tuple[tuple[int, ...], int]:
    """Count draws that hit each offset, expressed over a common denominator."""
    if law == "ordinary":
        # For each count, choose all other faults from the remaining offsets.
        inclusion = (
            sum((Fraction(comb(n - 1, k - 1), comb(n, k)) for k in (1, 2, 3)), Fraction()) / 3
        )
        return (inclusion.numerator,) * n, inclusion.denominator
    if law != "interruptions":
        raise ValueError("Unregistered interruption law")

    # A fault at j after k gaps corresponds to an ordered composition of j.
    # Count those sequences for each length and weight each by 7**(-k).
    # Positive gaps ensure a draw cannot hit the same position twice.
    limit = n // 3
    mass = [0] * n
    previous = Counter({0: 1})
    for length in range(1, limit + 1):
        current: Counter[int] = Counter()
        for start, count in previous.items():
            for stop in range(start + 3, min(n, start + 9) + 1):
                current[stop] += count
        for stop, count in current.items():
            mass[stop - 1] += count * 7 ** (limit - length)
        previous = current
    return tuple(mass), 7**limit


def _trace(role: str, tenant: int, law: str) -> Row:
    """Build each checkpoint incrementally from the registered raw readings."""
    group = _digest([PROTOCOL, role, tenant])
    rng = Random(int(group, 16))
    size = rng.randint(128, 192)
    meters = rng.randint(6, 12)
    lines = []
    sizes = [len(_encode([0, {}]))]
    offsets = [0]
    totals: dict[str, list[int]] = {}
    for index in range(1, size + 1):
        meter = f"{group[:8]}-{rng.randrange(meters):02}"
        value = rng.randint(-500, 500)
        line = _encode([meter, value]) + b"\n"
        lines.append(line.decode())
        offsets.append(offsets[-1] + len(line))
        count, total, low, high = totals.get(meter, [0, 0, value, value])
        totals[meter] = [count + 1, total + value, min(low, value), max(high, value)]
        sizes.append(len(_encode([index, totals])))
    checkpoint = _digest(_encode([size, totals]).decode())

    weights, denominator = _mass(size, law)
    rng = Random(int(_digest([group, law]), 16))
    if law == "ordinary":
        faults = sorted(rng.sample(range(1, size + 1), rng.randint(1, 3)))
    else:
        faults = []
        position = rng.randint(3, 9)
        while position <= size:
            faults.append(position)
            position += rng.randint(3, 9)
    calls = []
    for batch in range(1, 33):
        # Walk the planned commits once, tallying the separate amounts that
        # each possible interruption would restore and reread at this offset.
        weighted = saved = restores = replayed = 0
        writes, reads = sizes[0], offsets[-1]
        for index in range(1, size + 1):
            reread = offsets[index] - offsets[saved]
            weighted += (reread + sizes[saved]) * weights[index - 1]
            if index in faults:
                restores += sizes[saved]
                reads += reread
                replayed += index - saved
            if index - saved == batch or index == size:
                saved = index
                writes += sizes[index]
        calls.append(
            dict(
                batch=batch,
                work=writes + reads + restores,
                reads=reads,
                writes=writes,
                restores=restores,
                peak_uncommitted=batch,
                verification=offsets[-1] + sizes[-1],
                checkpoint_root=checkpoint,
                errors=0,
                expected=str(Fraction(weighted, denominator) + offsets[-1] + writes),
                replayed_rows=replayed,
            )
        )
    return dict(
        group=group,
        input_root=_digest(dict(lines=lines, faults=faults)),
        faults=faults,
        calls=calls,
    )


def _setup(source: list[Row]) -> Row:
    """Enumerate all possible triples for each selector on each source log."""
    floor = 0
    for row in source:
        bills = [x["work"] + x["verification"] for x in row["calls"]]
        floor += 2 * min(map(sum, combinations(bills, 3)))
    controls = {f"fixed{b}": dict(batch=b, setup=0, calls=0) for b in (8, 32)}
    for name, n, choices in (("small", 2, (8, 16, 32)), ("reinvest", 6, (1, 4, 8, 16, 24, 32))):
        selected = [x for row in source[:n] for x in row["calls"] if x["batch"] in choices]
        _, batch = min((sum(x["work"] for x in selected if x["batch"] == b), b) for b in choices)
        total = sum(x["work"] + x["verification"] for x in selected)
        controls[name] = dict(batch=batch, setup=total, calls=len(selected))
    return dict(selector_floor=floor, controls=controls)


def _first_positive(saving: Fraction, extra: int) -> int | None:
    """Find the first strict improvement by bracketing and integer bisection."""
    if saving < 0:
        raise ValueError("A best choice lost to a feasible alternative")
    if extra < 0:
        return 1
    if not saving:
        return None
    lower, upper = 0, 1
    while saving * upper <= extra:
        lower, upper = upper, 2 * upper
    while upper - lower > 1:
        middle = (lower + upper) // 2
        if saving * middle > extra:
            upper = middle
        else:
            lower = middle
    return upper


def _effects(traces: list[Row], setup: Row) -> Row:
    results: Row = {}
    for endpoint, field in (("before_faults", "expected"), ("clairvoyant", "work")):
        rows = [[Fraction(x[field]) for x in trace["calls"]] for trace in traces]
        ideal = sum(map(min, rows), Fraction())
        results[endpoint] = {}
        for name, control in setup["controls"].items():
            total = sum((row[control["batch"] - 1] for row in rows), Fraction())
            gain = (total - ideal) / len(rows)
            extra = setup["selector_floor"] - control["setup"]
            margins = {h: h * gain - extra for h in (1, 2048)}
            results[endpoint][name] = dict(
                saving=str(gain),
                incremental=extra,
                first_possible=_first_positive(gain, extra),
                upper={str(h): str(v) for h, v in margins.items()},
                ruled_out=[h for h, v in margins.items() if v <= 0],
            )
    return results


def reconstruct() -> Row:
    """Derive every receipt, control, bill and bound from the frozen design."""
    source = [_trace("source", i, "ordinary") for i in range(6)]
    setup = _setup(source)
    terminal = {law: [_trace("terminal", i, law) for i in range(32)] for law in LAWS}
    traces = [*source, *terminal["ordinary"], *terminal["interruptions"]]
    if len({x["group"][:8] for x in traces}) != 38 or len({x["input_root"] for x in traces}) != 70:
        raise ValueError("Unexpected tenant or trace overlap")
    calls = [x for row in traces for x in row["calls"]]
    return dict(
        protocol=PROTOCOL,
        calls=len(calls),
        study_bytes={key: sum(x[key] for x in calls) for key in ("work", "verification")},
        source=source,
        setup=setup,
        terminal=terminal,
        summary={law: _effects(rows, setup) for law, rows in terminal.items()},
    )


def recheck(measurements: Path = MEASUREMENTS, report: Path = REPORT) -> Row:
    """Check both immutable files and require exact independently generated bytes."""
    archive, published = measurements.read_bytes(), report.read_bytes()
    if sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Frozen checkpoint archive changed")
    if sha256(published).hexdigest() != REPORT_SHA256:
        raise ValueError("Frozen checkpoint report changed")
    expected = reconstruct()
    if gzip.decompress(archive) != _encode(expected):
        raise ValueError("Reconstructed receipts or decisions differ from the archive")
    summary = dict(
        sha256=ARCHIVE_SHA256,
        **{k: expected[k] for k in ("protocol", "calls", "study_bytes", "setup", "summary")},
    )
    if published != (json.dumps(summary, indent=2, allow_nan=False) + "\n").encode():
        raise ValueError("Reconstructed decisions differ from the published report")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measurements", type=Path, default=MEASUREMENTS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    try:
        result = recheck(args.measurements, args.report)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Verified {result['calls']:,} calls, four controls, 16 volume thresholds and 32 bounds.")
    for law, label in (("ordinary", "ordinary"), ("interruptions", "frequent")):
        options = result["summary"][law]["before_faults"]
        first = max(row["first_possible"] for row in options.values())
        print(
            f"With {label} faults, a gain over all four controls requires at least {first:,} uses."
        )


if __name__ == "__main__":
    main()
