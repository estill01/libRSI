"""Check mechanics on hand-built or practice data only. No registered study seeds."""

from __future__ import annotations

import json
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
