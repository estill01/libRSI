"""Confirmatory protocol invariants. All constructed values here are software controls."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace

import pytest

from benchmarks.discovery.controls import admit, adverse
from benchmarks.discovery.evidence import audit, manifest, paired, quality, record, verify, write
from benchmarks.discovery.protocol import (
    CAPS,
    DOMAINS,
    REFERENCE,
    assignment,
    freeze,
    read_protocol,
    reserve,
)
from librsi.experimental import EvidenceLedger
from librsi.identity import digest


def test_dsc_006_protocol(tmp_path):
    protocol = read_protocol()
    assert protocol["root"] == "3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6"
    for study in protocol["studies"].values():
        assert study["power"] >= 0.8 and not study["exploratory"]
        assert study["panels"]["qualification"] != study["panels"]["replication"]
    p = DOMAINS["retrieval"]
    units = {"v1": [str(i) for i in range(120)]}
    ids = assignment(p, units, REFERENCE)
    fixed = freeze(p, ids, seed=REFERENCE, inputs="v1")
    settings = dict(seed=REFERENCE, inputs="v1", original=fixed["root"])
    assert not freeze(p, ids, **settings)["exploratory"]
    assert freeze(replace(p, metric="new"), ids, **settings)["exploratory"]
    assert freeze(p, assignment(p, units, 234), **settings)["exploratory"]
    short = freeze(p, {**ids, "replication": ids["replication"][:5]}, **settings)
    assert short["low_power"] and short["exploratory"]
    with pytest.raises(ValueError, match="reuse"):
        freeze(p, {**ids, "qualification": ids["replication"]}, **settings)
    with pytest.raises(ValueError, match="insufficient"):
        assignment(p, {"empty": []}, REFERENCE)
    reserve(tmp_path, ids)
    with pytest.raises(ValueError, match="exposed"):
        reserve(tmp_path, ids)


def _comparison():
    panel = {"qualification": ["A", "B"], "replication": ["C", "D"]}
    rows = [record("control", "setup", "fit", 3)]
    for key, ids in panel.items():
        rows.extend(
            record(
                "control",
                key,
                "base",
                2,
                entity=x,
                seed=7,
                status="timeout" if x == "A" else "ok",
                score=0 if x == "A" else 0.8,
            )
            for x in ids
        )
    arm = dict(
        name="control",
        selected="base",
        baseline="base",
        access=digest(panel),
        limits=CAPS,
        calls=len(rows),
        ns=11,
        attempts=rows,
    )
    return arm, panel


def test_dsc_007_comparisons():
    arm, panel = _comparison()
    audit(arm, panel, (7,))
    for change in (
        dict(ns=3),
        dict(limits={**CAPS, "seconds": 181}),
        dict(baseline="other"),
        dict(access="private"),
        dict(attempts=arm["attempts"][:1] + arm["attempts"][2:]),
    ):
        with pytest.raises(ValueError):
            audit({**arm, **change}, panel, (7,))
    for first in (
        record("control", "setup", "fit", 0),
        record("control", "audit", "fit", 3, entity="A"),
    ):
        altered = [first, *arm["attempts"][1:]]
        with pytest.raises(ValueError):
            audit({**arm, "attempts": altered, "ns": 8 + first["ns"]}, panel, (7,))


def test_dsc_008_estimands():
    arm, _ = _comparison()
    raw = arm["attempts"][1:3]
    summary = quality(raw, target=0.75, verified=True, setup=0.5, horizon=2)
    assert summary["quality"] == 0.4 and summary["target_success"] == 0.5
    assert summary["failed"] == summary["censored"] == 1
    assert summary["net"] == pytest.approx(0.4 - 0.01 * (0.25 + 2e-9))
    left = [
        dict(entity=str(i), seed=s, score=0.8 + 0.01 * (i % 2)) for i in range(20) for s in (1, 2)
    ]
    right = [{**r, "score": 0.5} for r in left]
    effect = paired(left, right, margin=0.1)
    assert effect["mean"] == pytest.approx(0.305) and effect["n"] == 20
    assert effect["outcome"] == "benefit" and effect["alpha"] < 0.05
    assert paired(right, left, margin=0.1)["outcome"] == "harm"
    assert paired(left, right, margin=0.4)["outcome"] == "practical equivalence"
    assert paired(left, right, margin=0.305)["outcome"] == "insufficient evidence"
    with pytest.raises(ValueError, match="unmatched"):
        paired(left, right[1:], margin=0.1)


def test_dsc_009_controls():
    ledger = EvidenceLedger()
    for objective, features in (("goal", ["residual"]), ("new", ["input"])):
        with pytest.raises(ValueError):
            admit(ledger, objective=objective, expected="goal", features=features, audit="sealed")
    admit(ledger, objective="goal", expected="goal", features=["input"], audit="sealed")
    with pytest.raises(ValueError, match="overlap"):
        admit(ledger, objective="goal", expected="goal", features=["input"], audit="sealed")
    outcomes = adverse()
    assert outcomes["null"]["adjusted"] <= 500 < outcomes["null"]["unadjusted"]
    assert outcomes["reversal"] == ["benefit", "harm"]
    assert outcomes["delayed"] == {"looks": 3, "result": "benefit"}
    assert outcomes["delayed_route"]["cost"] == {"dollars": 3}
    assert outcomes["delayed_route"]["eligible"] and not outcomes["continue_on_zero"]
    assert not outcomes["rare"]["eligible"] and not outcomes["stale"] and not outcomes["infeasible"]
    assert outcomes["interaction"] == [outcomes["plateau"]] * 2 + ["benefit"]
    assert outcomes["confounding"]["intervention"] == outcomes["plateau"] == "insufficient evidence"
    assert outcomes["misleading"]["direct"] == "harm"


def test_dsc_010_archive(tmp_path):
    arm, panels = _comparison()
    write(tmp_path / "raw.json", {"arm": arm, "panels": panels})
    write(tmp_path / "manifest.json", manifest(tmp_path))
    replay = """from benchmarks.discovery.evidence import verify,audit,quality
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);verify(p)
data=json.loads((p/'raw.json').read_bytes())
audit(data['arm'],data['panels'],[7])
print(json.dumps(quality(data['arm']['attempts'][1:],target=.6,verified=True,setup=.1,horizon=1)))
"""
    result = subprocess.run(
        [sys.executable, "-c", replay, str(tmp_path)], capture_output=True, check=True, text=True
    )
    assert json.loads(result.stdout)["failed"] == 1
    for obj in (arm["attempts"][2:], {**arm, "ns": 6}, {**panels, "qualification": ["alien"]}):
        (tmp_path / "raw.json").write_text(json.dumps(obj))
        with pytest.raises(ValueError, match="altered"):
            verify(tmp_path)
