"""Explore how many warm calls would repay the recorded investigation time.

Reads only the pinned 267148e study. No optimizer or benchmark code runs.
See software-timing.md for the interpretation and exclusions.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from statistics import median
from typing import Any
from zipfile import ZipFile

ARCHIVE = Path(__file__).resolve().parent / "evidence/domains-267148e.zip"
ZIP_PIN = "128cfbc8241f1d74b3388c4a6e31c38b6cc7644e760417e695fc98db03cd8d7a"
PANELS = ("qualification", "replication")
CONTROLS = ("expert", "adaptive", "alternative")
type Row = dict[str, Any]
type Timings = dict[str, tuple[Fraction, int]]


def read(path: Path = ARCHIVE) -> Row:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != ZIP_PIN:
        raise ValueError("unexpected study archive")
    with ZipFile(BytesIO(data)) as archive:
        return json.loads(gzip.decompress(archive.read("study/software.json.gz")))


def measure(actor: Row) -> tuple[Row, dict[str, Timings]]:
    """Reconcile every charge and keep one warm median and first touch per name."""
    panels: dict[str, Timings] = {phase: {} for phase in PANELS}
    setup = total = 0
    for row in actor["attempts"]:
        charge = row["ns"]
        if type(charge) is not int or charge <= 0 or row["arm"] != actor["name"]:
            raise ValueError("invalid software charge")
        total += charge
        phase = row["phase"]
        if phase not in panels:
            setup += charge
            continue
        entity = row["entity"]
        if (
            row["status"] != "ok"
            or row["method"] != actor["selected"]
            or row["seed"] != 7
            or any(entity in times for times in panels.values())
        ):
            raise ValueError("invalid or reused software observation")
        samples = row["details"]["samples_ns"]
        cold = row["details"]["cold_ns"]
        if (
            type(cold) is not int
            or cold <= 0
            or len(samples) != 7
            or any(not math.isfinite(t) or t <= 0 for t in samples)
        ):
            raise ValueError("invalid software timing")
        # The batch means divide integer nanoseconds by 256, exactly representable.
        panels[phase][entity] = Fraction(median(samples)), cold
    if total != actor["ns"] or len(actor["attempts"]) != actor["calls"]:
        raise ValueError("unreconciled software bill")
    if any(len(times) != 40 for times in panels.values()):
        raise ValueError("incomplete software panel")
    artifact = actor["preparation"]["builds"][actor["selected"]]["artifact"]
    return dict(method=actor["selected"], artifact=artifact, setup_ns=setup, total_ns=total), panels


def crossing(cost: int, saving: Fraction) -> int | None:
    """First positive integer call count strictly covering an added fixed cost."""
    if saving <= 0:
        return None
    return max(1, cost // saving + 1)


def compare(target: Timings, control: Timings, bill: Row, reference: Row) -> Row:
    if target.keys() != control.keys() or not target:
        raise ValueError("unmatched software names")
    hot = sum((control[k][0] - target[k][0] for k in target), Fraction()) / len(target)
    cold = [control[k][1] - target[k][1] for k in target]
    same = bill["artifact"] == reference["artifact"]
    result = dict(
        names=len(target),
        same_artifact=same,
        setup_delta_ns=bill["setup_ns"] - reference["setup_ns"],
        total_delta_ns=bill["total_ns"] - reference["total_ns"],
        mean_warm_saved_ns=float(hot),
        median_first_touch_saved_ns=median(cold),
        first_touch_wins=sum(t > 0 for t in cold),
        first_touch_ties=cold.count(0),
        first_touch_losses=sum(t < 0 for t in cold),
    )
    # Never extrapolate clock differences for two copies of the same implementation.
    if not same:
        result["warm_calls_for_setup"] = crossing(result["setup_delta_ns"], hot)
        result["warm_calls_for_total"] = crossing(result["total_delta_ns"], hot)
    return result


def analyze(raw: Row) -> Row:
    if raw["domain"] != "software":
        raise ValueError("wrong workload")
    bills, times = {}, {}
    for arm in ("discovery", *CONTROLS):
        actor = raw["arms"][arm]
        if actor["name"] != arm:
            raise ValueError("different software arm")
        bills[arm], times[arm] = measure(actor)
    comparisons = {
        phase: {
            arm: compare(
                times["discovery"][phase], times[arm][phase], bills["discovery"], bills[arm]
            )
            for arm in CONTROLS
        }
        for phase in PANELS
    }
    return dict(scope="exploratory", bills=bills, comparisons=comparisons)


if __name__ == "__main__":
    print(json.dumps(analyze(read()), sort_keys=True, indent=2, allow_nan=False))
