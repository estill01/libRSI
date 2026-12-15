"""Check the extra value of optimizing a two-rule dispatch order on development alone."""

from __future__ import annotations

import gzip
import hashlib
import json
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import fmean, mean
from typing import Any

type Record = dict[str, Any]
type Table = dict[str, dict[str, Fraction]]
type Pair = tuple[str, str]

SOURCE = Path(__file__).resolve().parent.parent / "evidence/dispatch-source-1a9b21a.json.gz"
SHA256 = "e08b92d2bccd2490ca2086a36f429b6a85b3100532fc4f58bfa4a51c18f49ef8"
RUNNER = "50d31c7815cae6836156816c0c5da986baaf76f34bb62b45d12c5ab49fa37914"
CORPUS = "17d12fcb317057188a00deab413b2b321b0ab2d9b2526ae8c9676e33b6b4d0a4"
JOBS = ("swv07", "la13", "ta03", "swv03", "ta19", "la39", "ta39", "la23")
RULES = tuple(
    f"{mode}-{rank}"
    for mode in ("ready", "conflict")
    for rank in ("long", "work", "steps", "waiting", "tail", "fraction", "load")
)


def read(path: Path = SOURCE) -> Record:
    """Project only the recorded development search, identifiers and total setup bill."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Changed scheduling source receipt")
    source = json.loads(gzip.decompress(raw))
    info = source["provenance"]
    if (
        info["program"] != RUNNER
        or info["data"] != CORPUS
        or tuple(info["groups"]["development"]) != JOBS
        or tuple(info["rules"]) != RULES
    ):
        raise ValueError("Unexpected source identities")
    return {
        k: source[k] for k in ("development", "order", "evaluations", "compute_units", "cpu_ns")
    }


def matrix(development: Record) -> Table:
    """Recover the common integer lower bound and exact best score with fallback."""
    if set(development) != set(JOBS):
        raise ValueError("Unexpected development jobs")
    rows: Table = {}
    for name, job in development.items():
        base = job["baseline"]
        calls = job["arms"]["matrix"]["calls"]
        if base["rule"] != "ready-short" or tuple(c["rule"] for c in calls) != RULES:
            raise ValueError("Unexpected rule or order")
        # The published score was 100 * lower_bound / makespan. Verify the
        # recovered bound against the baseline and every recorded probe.
        bound = round(Fraction(base["score"]) * base["makespan"] / 100)
        for call in (base, *calls):
            span = call["makespan"]
            if (
                type(span) is not int
                or not 0 < bound <= span
                or 100 * bound / span != call["score"]
            ):
                raise ValueError("Inconsistent makespan or score")
        rows[name] = {
            c["rule"]: Fraction(100 * bound, min(base["makespan"], c["makespan"])) for c in calls
        }
    return rows


def value(row: dict[str, Fraction], pair: Pair) -> Fraction:
    return max(row[pair[0]], row[pair[1]])


def choices(rows: Table) -> tuple[Pair, Pair, Pair]:
    """Compare the top two individuals, best addition to the leader, and all pairs."""
    rules = tuple(next(iter(rows.values())))
    ranked = sorted(rules, key=lambda k: -mean(row[k] for row in rows.values()))
    first = ranked[0]

    def quality(pair: Pair) -> Fraction:
        return mean(value(row, pair) for row in rows.values())

    # The leader's score is fixed. Maximizing the pair mean maximizes the
    # marginal gain. Use the original rule order to break every tie.
    greedy = max(((first, k) for k in rules if k != first), key=quality)
    exhaustive = max(combinations(rules, 2), key=quality)
    return (first, ranked[1]), greedy, exhaustive


def check(source: Record) -> Record:
    rows = matrix(source["development"])
    history, greedy, exhaustive = choices(rows)
    order = source["order"]
    # Reproduce the original floating display separately from exact selection.
    expected = [
        dict(pair="+".join(pair), score=fmean(float(value(row, pair)) for row in rows.values()))
        for pair in combinations(RULES, 2)
    ]
    if (
        order["table"] != expected
        or order["memory"] != list(history)
        or order["proposal"] != list(exhaustive)
        or source["compute_units"] != len(expected)
        or source["evaluations"] != 300
    ):
        raise ValueError("Changed recorded ranking, pair scores or bill")

    gains = {}
    omitted = {}
    for name, row in rows.items():
        gains[name] = value(row, exhaustive) - value(row, history)
        direct, _, learned = choices({k: v for k, v in rows.items() if k != name})
        omitted[name] = dict(pair=learned, gain=value(row, learned) - value(row, direct))

    tariff = Fraction(1, 10)
    setup = (
        source["evaluations"] * tariff
        + Fraction(source["compute_units"], 1000)
        + Fraction(source["cpu_ns"], 10**9)
    )
    direct_cpu = order["memory_timer"]["cpu_ns"] + sum(
        job["baseline"]["cpu_ns"] + job["arms"]["matrix"]["cpu_ns"]
        for job in source["development"].values()
    )
    acquisition = len(rows) * (len(RULES) + 1) * tariff + Fraction(direct_cpu, 10**9)
    gap = mean(gains.values())
    return dict(
        jobs=len(rows),
        rules=len(RULES),
        historical=history,
        greedy=greedy,
        exhaustive=exhaustive,
        greedy_extensions=len(RULES) - 1,
        exhaustive_pairs=len(expected),
        same_two_rules=set(greedy) == set(exhaustive),
        historical_mean=mean(value(row, history) for row in rows.values()),
        exhaustive_mean=mean(value(row, exhaustive) for row in rows.values()),
        historical_second_adds=sum(value(row, history) > row[history[0]] for row in rows.values()),
        per_job_gain=gains,
        mean_gain=gap,
        oracle_gain=mean(max(row.values()) - value(row, history) for row in rows.values()),
        over_leader_after_extra_probe=mean(
            value(row, exhaustive) - row[history[0]] for row in rows.values()
        )
        - tariff,
        leave_one_out=omitted,
        setup=setup,
        direct_acquisition=acquisition,
        uses_if_gap_repeats={
            name: cost // gap + 1 if gap > 0 else None
            for name, cost in (("free_history", setup), ("paid_history", setup - acquisition))
        },
    )


if __name__ == "__main__":
    print(json.dumps(check(read()), default=str, indent=2, sort_keys=True))
