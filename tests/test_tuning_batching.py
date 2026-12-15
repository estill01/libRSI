"""Tune practice logs and independently reconcile the archived study receipts."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import accumulate
from pathlib import Path
from random import Random
from typing import Any

import pytest

from benchmarks.applications import batching
from librsi.identity import canonical_json, digest
from librsi.tuning import Case

LINES = ['["α",10]\n', '["water",-2]\n', '["α",7]\n', '["heat",0]\n', '["water",11]\n']


def test_real_recovery_at_commit_boundary_and_final_read_charges_every_byte():
    # The interruptions fire before commits. Rows 1–2, 3 and 5 must be replayed.
    case = Case({"lines": LINES, "faults": [2, 3, 5]}, group="hand-built")
    result = batching.process(case.value, batch=2)
    expected: list[Any] = [5, {"α": [2, 17, 7, 10], "water": [2, 9, -2, 11], "heat": [1, 0, 0, 0]}]
    assert json.loads(result["checkpoint"]) == batching.oracle(LINES) == expected
    snapshots = [len(canonical_json(batching.oracle(LINES[:i])).encode()) for i in (0, 2, 4, 5)]
    reads = sum(len(line.encode()) for line in (*LINES, *LINES[:3], LINES[4]))
    assert result["reads"] == reads and result["replayed_rows"] == 4
    assert result["writes"] == sum(snapshots) and result["restores"] == sum(snapshots[:3])
    assert result["work"] == reads + sum(snapshots) + sum(snapshots[:3])
    assert result["peak_uncommitted"] == 2
    assert batching.score(result, case)["errors"] == 0
    expected[1]["heat"][0] = True
    assert batching.score({**result, "checkpoint": canonical_json(expected)}, case)["errors"] == 1


def test_every_record_can_fail_once_without_double_counting():
    value = {"lines": LINES, "faults": [1, 2, 3, 4, 5]}
    for batch in batching.BATCHES:
        answer = batching.process(value, batch=batch)
        assert json.loads(answer["checkpoint"]) == batching.oracle(LINES)
        assert answer["replayed_rows"] >= len(LINES)
    assert value["faults"] == [1, 2, 3, 4, 5]
    for invalid in (0, True, -1):
        with pytest.raises(ValueError, match="positive"):
            batching.process(value, batch=invalid)
    with pytest.raises(ValueError, match="unique"):
        batching.process({"lines": LINES, "faults": [1, 1]})


def test_report_charges_full_setup_and_holds_unsafe_or_unqualified_results():
    rows = [dict(group=str(i), saved=3, valid=True) for i in range(4)]
    options: dict[str, Any] = dict(seed=digest("exercise"), setup=3, qualified=True)
    report = batching._report(rows, **options)
    one, many = report["horizons"]
    assert one["net"] == 0 and one["decision"] == "hold"
    assert many["lower"] == many["upper"] == 3 * 2048 - 3 and many["decision"] == "consider"
    declined = batching._report(rows, **{**options, "qualified": False})
    assert all(h["decision"] == "hold" for h in declined["horizons"])
    rows[-1]["valid"] = False
    unsafe = batching._report(rows, **options)
    assert all(h["decision"] == "hold" for h in unsafe["horizons"])
    rows[-1].update(valid=True, saved=-100)
    rows[-2]["saved"] = 0
    mixed = batching._report(rows, **options)
    assert (mixed["wins"], mixed["ties"], mixed["losses"]) == (2, 1, 1)
    assert mixed["horizons"][1]["decision"] == "hold"
    with pytest.raises(ValueError, match="distinct"):
        batching._report([rows[0], rows[0]], **options)


def test_public_tuner_practice_study_preserves_disjoint_roles_and_pays_for_rejections():
    namespace = "practice-batch-regression"
    assert namespace != batching.STUDY
    report = batching._study(namespace, training=4, measurement=3)
    assert report["qualified"] and report["selected"] in (4, 8, 16, 32)
    assert report["evaluations"] == 8 and len(report["attempts"]) == 32
    trials = report["attempts"]
    rejected = [row for row in trials if row["batch"] == 64]
    assert len(rejected) == 4 and all(row["peak_uncommitted"] == 64 for row in rejected)
    payments = report["payments"]
    assert payments["investigation"] == sum(r["work"] for r in trials)
    assert payments["investigation_checks"] == sum(r["verification"] for r in trials)
    assert payments["install"] == 2 * len(canonical_json({"batch": report["selected"]}).encode())
    inputs: dict[str, str] = {}
    for stage in ("development", "qualification"):
        stage_rows = [r for r in trials if r["stage"] == stage]
        groups = {r["group"]: r["input_root"] for r in stage_rows}
        assert len(groups) == 4 and inputs.keys().isdisjoint(groups)
        inputs.update(groups)

    measurements = []
    for panel in report["populations"].values():
        assert len(panel["families"]) == 3 and panel["valid"]
        assert panel["wins"] + panel["losses"] + panel["ties"] == 3
        for row in panel["families"]:
            assert row["group"] not in inputs
            inputs[row["group"]] = row["input_root"]
            runs = row["runs"]
            measurements.extend(runs.values())
            assert len({r["checkpoint_root"] for r in runs.values()}) == 1
            assert (
                row["saved"]
                == min(runs["default"]["work"], runs["fixed"]["work"]) - runs["selected"]["work"]
            )
    assert len(inputs) == len(set(inputs.values())) == 14
    assert len(measurements) == 18
    assert payments["measurement"] == sum(r["work"] for r in measurements)
    assert payments["measurement_checks"] == sum(r["verification"] for r in measurements)
    assert payments["inputs"] == sum(
        len(canonical_json(batching._case(namespace, split, i).value).encode())
        for split, n in (
            ("development", 4),
            ("qualification", 4),
            ("ordinary", 3),
            ("interruptions", 3),
        )
        for i in range(n)
    )
    assert report["setup"] == sum(payments.values())


def test_failed_qualification_keeps_invoices_and_the_default():
    namespace = "practice-batch-hand-check"
    assert namespace != batching.STUDY
    report = batching._study(namespace, training=2, measurement=2)
    assert not report["qualified"] and report["selected"] is None
    assert report["payments"]["install"] == 0
    assert report["payments"]["investigation"] == sum(r["work"] for r in report["attempts"])
    for panel in report["populations"].values():
        assert all(row["runs"]["selected"]["batch"] == 1 for row in panel["families"])
        assert all(h["decision"] == "hold" for h in panel["horizons"])


# This check uses only the published protocol, the saved report and the standard
# library. It does not ask the implementation that produced the report to verify it.
_REGISTERED = "checkpoint-batching-v1"


def _wire(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _pin(value: Any) -> str:
    return sha256(_wire(value)).hexdigest()


def _reconstruct(
    split: str, index: int, intervals: tuple[int, ...]
) -> tuple[str, dict[str, Any], dict[int, dict[str, Any]]]:
    group = _pin([_REGISTERED, split, index])
    rng = Random(int(group, 16))
    n, meters = rng.randint(128, 192), rng.randint(6, 12)
    lines = []
    readings: dict[str, list[int]] = defaultdict(list)
    sizes = [len(b"[0,{}]")]
    for i in range(1, n + 1):
        meter, value = f"{group[:8]}-{rng.randrange(meters):02}", rng.randint(-500, 500)
        lines.append(_wire([meter, value]).decode() + "\n")
        readings[meter].append(value)
        # Compute every distinct prefix once by grouping its raw readings.
        stats = {m: [len(xs), sum(xs), min(xs), max(xs)] for m, xs in readings.items()}
        checkpoint = _wire([i, stats])
        sizes.append(len(checkpoint))
    if split == "interruptions":
        faults = []
        pos = 0
        while (pos := pos + rng.randint(3, 9)) <= n:
            faults.append(pos)
    else:
        faults = sorted(rng.sample(range(1, n + 1), rng.randint(1, 3)))

    ends = list(accumulate((len(line.encode()) for line in lines), initial=0))
    runs: dict[int, dict[str, Any]] = {}
    for b in intervals:
        # Each fault adds exactly the reads since the last strictly earlier
        # checkpoint. No recovery state machine or SQL oracle is needed.
        extra = [(f, b * ((f - 1) // b)) for f in faults]
        reads = ends[-1] + sum(ends[f] - ends[start] for f, start in extra)
        restores = sum(sizes[start] for _, start in extra)
        writes = sum(sizes[::b]) + (sizes[-1] if n % b else 0)
        runs[b] = dict(
            group=group,
            batch=b,
            checkpoint_root=_pin(checkpoint.decode()),
            replayed_rows=sum(f - start for f, start in extra),
            reads=reads,
            restores=restores,
            writes=writes,
            work=reads + restores + writes,
            peak_uncommitted=min(b, n),
            verification=ends[-1] + sizes[-1],
            errors=0,
        )
    return group, {"lines": lines, "faults": faults}, runs


def _check_projection(split: str, panel: dict[str, Any], gains: list[int], setup: int) -> None:
    assert len(panel["families"]) == len(gains) == 24 and panel["valid"] is True
    assert panel["wins"] == sum(g > 0 for g in gains)
    assert panel["ties"] == gains.count(0)
    assert panel["losses"] == sum(g < 0 for g in gains)
    assert panel["mean_saved"] == sum(gains) / 24
    rng = Random(int(_pin([_REGISTERED, "bootstrap", split]), 16))
    totals = sorted(sum(gains[int(rng.random() * 24)] for _ in range(24)) for _ in range(4000))
    for count, projection in zip((1, 2048), panel["horizons"], strict=True):
        lower = count * totals[49] / 24 - setup
        assert projection == dict(
            streams=count,
            net=count * sum(gains) / 24 - setup,
            lower=lower,
            upper=count * totals[-50] / 24 - setup,
            decision="consider" if lower > 0 else "hold",
        )


def test_registered_checkpoint_receipts_match_prefix_costs_and_decisions():
    path = (
        Path(__file__).resolve().parents[1]
        / "docs/implementation/audit/evidence/batching-application.json"
    )
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["study"] == _REGISTERED
    assert report["qualified"] is True and report["disposition"] == "qualified"
    assert report["selected"] == 32 and report["trials"] == 5 and report["evaluations"] == 8
    attempts = {(r["group"], r["batch"]): r for r in report["attempts"]}
    assert len(attempts) == len(report["attempts"]) == 48
    panels = report["populations"]
    assert set(panels) == {"ordinary", "interruptions"}
    costs = Counter(install=2 * len(_wire({"batch": 32})))
    seen: set[str] = set()
    for split, count, intervals in (
        ("development", 6, (1, 4, 8, 16, 32, 64)),
        ("qualification", 6, (1, 32)),
        ("ordinary", 24, (1, 8, 32)),
        ("interruptions", 24, (1, 8, 32)),
    ):
        role = "measurement" if split in panels else "investigation"
        gains = []
        totals: Counter[int] = Counter()
        for index in range(count):
            group, trace, runs = _reconstruct(split, index, intervals)
            pin = _pin(trace)
            assert seen.isdisjoint((group[:8], pin))
            seen.update((group[:8], pin))
            costs["inputs"] += len(_wire(trace))
            for b, run in runs.items():
                costs[role] += run["work"]
                costs[role + "_checks"] += run["verification"]
                if split not in panels:
                    totals[b] += run["work"]
                    assert attempts.pop((group, b)) == dict(stage=split, input_root=pin, **run)
            if split in panels:
                gains.append(min(runs[1]["work"], runs[8]["work"]) - runs[32]["work"])
                assert panels[split]["families"][index] == dict(
                    group=group,
                    input_root=pin,
                    faults=len(trace["faults"]),
                    valid=True,
                    saved=gains[-1],
                    runs=dict(default=runs[1], fixed=runs[8], selected=runs[32]),
                )
        if split in panels:
            _check_projection(split, panels[split], gains, report["setup"])
        else:
            assert min((b for b in totals if b <= 32), key=totals.__getitem__) == 32
            if split == "development":
                assert (totals[64], totals[32]) == (32_554, 35_094)
    assert not attempts
    assert dict(costs) == report["payments"]
    assert report["setup"] == costs.total() == 5_546_779
