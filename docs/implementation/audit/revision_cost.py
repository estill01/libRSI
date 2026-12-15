"""Reprice an archived decision to try two revisions. No observations are collected."""

from __future__ import annotations

import gzip
import json
import math
import sys
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path
from typing import Any

if not __package__:
    root = Path(__file__).resolve().parents[3]
    sys.path[:0] = [str(root), str(root / "src")]

from docs.implementation.audit import recheck_reuse as original
from librsi.reuse import ReuseOutcome, assess_reuse

type Row = dict[str, Any]
SETTINGS = tuple(product((1, 2), original.REGIMES, (4, 16)))
PRICE = 0.0005
CPU = 0.002


def sensitivity(records: list[Row]) -> Row:
    """One event per independent stream, irrespective of the number of attempts."""
    if not records or len({r["stream"] for r in records}) != len(records):
        raise ValueError("expected independent stream identities")
    streams = len(records)
    paid = attempts = accepted = 0
    for record in records:
        stages = record["snapshots"]
        if len(stages) != 2 or any(
            type(s["level"]["accepted"]) is not bool
            or type(s["setup"]) is not int
            or s["setup"] < 0
            for s in stages
        ):
            raise ValueError("incomplete revision history")
        accepted += any(s["level"]["accepted"] for s in stages)
        attempts += len(stages)
        paid += sum(s["setup"] for s in stages)
    if accepted:
        raise ValueError("zero-event bound does not apply after an accepted revision")
    setup = Fraction(paid, 20 * streams)  # 100 points times 0.0005 per call
    upper = -math.expm1(math.log(0.05) / streams)
    return dict(
        streams=streams,
        attempts=attempts,
        accepted=accepted,
        setup_units=paid,
        mean_setup_points=float(setup),
        upper=upper,
        strict_gain_points={str(h): float(setup) / (upper * h) for h in (4, 16)},
    )


def invoice(record: Row, setting: original.Setting) -> list[ReuseOutcome]:
    gen, regime, h = setting
    scope = f"reanalysis/{gen}/{regime}/{h}"
    rows = []
    for panel in record["panels"]:
        if (panel["generation"], panel["regime"], panel["horizon"]) != setting:
            continue
        arm = panel["arm"]
        setup: list[Row] = record["snapshots"][:gen] if arm == "recursive" else []
        jobs = panel["jobs"]
        units = sum(s["setup"] for s in setup)
        counts = {j["task"]: j["count"] for j in jobs}
        if len(counts) != len(jobs) or units + sum(counts.values()) != panel["invoice"]:
            raise ValueError("job counts and setup do not match invoice")
        ns = sum(s["cpu_ns"] for s in setup) + sum(j["cpu_ns"] for j in jobs)
        values = {
            j["task"]: (j["monitoring"][1][0] - j["monitoring"][0][0] if j["switch"] else 0)
            for j in jobs
        }
        rows.append(
            ReuseOutcome(
                scope,
                record["stream"],
                arm,
                values,
                panel["invoice"],
                units,
                stress_cost=ns / 500_000_000_000,
                violations=tuple(j["task"] for j in jobs if j["rollback"]),
                job_evaluations=counts if arm == "memory" else None,
            )
        )
    return rows


def evaluate(
    records: list[Row], setting: original.Setting, reference: list[dict[str, original.Bill]]
) -> Row:
    gen, regime, h = setting
    rows = [r for item in records for r in invoice(item, setting)]
    roster = {r.stream: tuple(r.changes) for r in rows if r.arm == "original"}
    decision = assess_reuse(
        rows,
        scope=f"reanalysis/{gen}/{regime}/{h}",
        assignments=roster,
        price=PRICE,
        direct_controls=("memory",),
        settings=len(SETTINGS),
    )
    # Reference bills follow the original replay, including actual restarts,
    # all shadow checks and losses preceding protected rollbacks.
    original.require(
        decision.violations == sum(r["recursive"].rollbacks for r in reference),
        "different protected losses",
    )
    for k in original.CONTROLS:
        actual = decision.effects[k]
        for adverse in (False, True):
            deltas = []
            for bills in reference:
                paid = bills["recursive"]
                control = bills[k]
                net = paid.net(h) - control.net(h)
                if adverse:
                    net -= CPU * (paid.cpu_ns - control.cpu_ns) / 1e9 / h
                deltas.append(net)
            expected = original.interval(deltas, 64)
            measured = actual["stress_effect"] if adverse else actual
            for field in ("mean", "lower", "upper", "alpha"):
                original.close(measured[field], expected[field], field)
            original.require(measured["n"] == len(records), "wrong independent unit")
    return dict(generation=gen, regime=regime, **decision.to_dict())


def analyze() -> Row:
    raw = original.MEASUREMENTS.read_bytes()
    original.require(sha256(raw).hexdigest() == original.SHA256, "different reuse measurements")
    records = [
        json.loads(line, object_pairs_hook=original.unique)
        for line in gzip.decompress(raw).splitlines()
    ]
    roster = [f"{d}/{i}" for d in original.DOMAINS for i in range(12)]
    original.require([r["stream"] for r in records] == roster, "incomplete stream roster")
    totals: Counter[str] = Counter()
    bills = [original.reconcile_stream(row, totals) for row in records]
    comparisons = [evaluate(records, setting, [s[setting] for s in bills]) for setting in SETTINGS]
    return dict(
        price=PRICE,
        cpu_price=CPU,
        source=original.SHA256,
        comparisons=64,
        observations=totals["jobs"],
        sensitivity=sensitivity(records),
        settings=comparisons,
    )


if __name__ == "__main__":
    print(json.dumps(analyze(), allow_nan=False, sort_keys=True, indent=2))
