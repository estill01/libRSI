"""Frozen observations, independent labels and resistance to simple evidence mistakes."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from docs.implementation.audit import replay_study as replay


def test_registered_arms_and_original_labels_reconcile() -> None:
    receipt = replay.reconcile()
    assert receipt["counts"] == dict(
        arms=49,
        held_out=7664,
        attempts=9987,
        primary=18,
        arm_panels=122,
        contrasts=104,
        held_out_failures=0,
    )
    assert receipt["outcomes"] == {
        "benefit": 4,
        "practical equivalence": 6,
        "insufficient evidence": 8,
    }
    assert receipt["digit_streams"] == dict(
        development=64, audit=16, qualification=1152, replication=1152
    )
    assert receipt["generations"] == 7152
    assert (
        receipt["labels_sha256"]
        == "2da7f6687d40353a5f428dd4f34aadcaca35bd1f9f597d39b2c0adca52de00a0"
    )


def test_missing_domain_or_rewritten_result_does_not_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = replay.unpack(tmp_path)
    folder = tmp_path / "study"
    procedure = replay.module("repeat_domains")
    audit = procedure.checker()
    (folder / "operations.json.gz").unlink()
    with pytest.raises(AssertionError):
        procedure.verify_study(folder, run["manifest_sha256"], audit)
    values = json.loads(replay.SCORECARD.read_bytes())
    values["outcomes"]["benefit"] += 1
    altered = tmp_path / "report.json"
    altered.write_text(json.dumps(values))
    monkeypatch.setattr(replay, "SCORECARD", altered)
    with pytest.raises(ValueError, match="report.json"):
        replay.unpack(tmp_path / "other")


def test_scalar_replay_requires_real_gate_and_retained_answer() -> None:
    predict = replay.oracle([((float(i),), i) for i in range(10)])
    # Stable first tie. Reversal followed by inversion restores the image.
    assert predict((1.5,), "stable", "identity") == 1
    assert predict((4.0,), "reversal", "negative") == 4
    probes = [((float(i),), i) for i in range(6)]
    pair = [((1.0,), 3), ((2.0,), 2)]
    row = dict(
        attempts=[["centroid", 1], ["identity", 1]],
        proposed="centroid",
        passed=False,
        retained="identity",
        quality=1,
        verified_target=False,
    )
    assert replay.outcomes(row, "stable", probes, pair, predict)["downstream"] == [2, 2]
    for key, value in [
        ("passed", True),
        ("retained", "centroid"),
        ("quality", 0),
        ("verified_target", True),
        ("attempts", [["centroid", 1], ["identity", 0]]),
    ]:
        with pytest.raises(ValueError):
            replay.outcomes({**row, key: value}, "stable", probes, pair, predict)


def test_all_reconstructed_generation_records_have_observation_keys() -> None:
    evidence = json.loads(gzip.decompress(replay.PREDICTIONS.read_bytes()))
    keys = {entry["receipt"] for entry in evidence}
    assert len(evidence) == len(keys) == 2384
    assert all(len(entry["predictions"]) == 3 for entry in evidence)
    assert sum(len(g["expected"]) for e in evidence for g in e["predictions"]) == 6 * 7152
