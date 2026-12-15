"""Small synthetic controls and offline replay. No new application trials or effect claims."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from benchmarks.discovery.applications import Predictive
from benchmarks.discovery.archive import raw
from benchmarks.discovery.evidence import Record, audit, record
from benchmarks.discovery.investigate import Investigation
from benchmarks.discovery.measurements import (
    MEASUREMENT_VERSION,
    _generations,
    diagnostics,
    verify_observation,
)
from benchmarks.discovery.protocol import ARCHIVE, PANELS, read_protocol
from benchmarks.discovery.results import score
from benchmarks.discovery.sources import Source
from librsi.identity import digest


def _predictive() -> Investigation:
    records: Record = {
        f"{group}-{i}": (group, [i, (i + 1) % 3], i % 2)
        for group in ("wine", "diagnostic")
        for i in range(4)
    }
    panels = {"training": list(records)}
    for i, phase in enumerate(("development", "audit", *PANELS)):
        records[phase] = ("wine", [i + 0.25, 1], i % 2)
        panels[phase] = [phase]
    return Investigation("ml", "incumbent", Source(records, {}, digest(records)), panels)


def test_predictive_final_inputs_are_unavailable_before_sealing() -> None:
    arm = _predictive()
    with pytest.raises(ValueError, match="selection"):
        arm.observe("qualification", "qualification", "base", 7)
    assert len(arm.attempts) == 1 and arm.app.preparation["fits"] == {}


def test_predictive_overlap_cannot_turn_a_final_input_into_development() -> None:
    arm = _predictive()
    panels = {stage: list(keys) for stage, keys in arm.panels.items()}
    panels["development"].append("qualification")
    with pytest.raises(ValueError, match="duplicate entity"):
        Investigation("ml", "incumbent", arm.source, panels)
    panels["development"].pop()
    fresh = Investigation("ml", "incumbent", arm.source, panels)
    panels["development"].append("qualification")
    with pytest.raises(ValueError, match="unauthorized"):
        fresh.observe("development", "qualification", "base", 7)
    assert len(fresh.attempts) == 1 and fresh.app.preparation["fits"] == {}


def test_predictive_tuning_after_exposure_invalidates_export() -> None:
    arm = _predictive()
    arm.select()
    for phase in PANELS:
        for seed in arm.seeds:
            assert arm.observe(phase, phase, "base", seed)["status"] == "ok"
    assert arm.export()["selected"] == "base"
    before = digest(arm.app.preparation)
    with pytest.raises(ValueError, match="tuning"):
        arm.observe("development", "development", "regularized", 7)
    assert digest(arm.app.preparation) == before
    with pytest.raises(ValueError, match="invalid"):
        arm.export()


def test_predictive_post_selection_fit_and_duplicate_access_are_blocked() -> None:
    arm = _predictive()
    arm.select()
    assert isinstance(arm.app, Predictive)
    with pytest.raises(PermissionError, match="sealed"):
        arm.app.fit("balanced", 7, "wine")
    first = arm.observe("qualification", "qualification", "base", 7)
    assert first["status"] == "ok"
    with pytest.raises(ValueError, match="exposure"):
        arm.observe("qualification", "qualification", "base", 7)


def test_repriced_tuning_row_after_exposure_fails_replay() -> None:
    arm = _predictive()
    arm.select()
    for phase in PANELS:
        for seed in arm.seeds:
            arm.observe(phase, phase, "base", seed)
    billed = arm.export()
    extra = record("incumbent", "development", "balanced", 11, entity="development", seed=7)
    billed["attempts"].insert(-1, extra)
    billed["ns"] += 11
    billed["calls"] += 1
    with pytest.raises(ValueError, match="tuning"):
        audit(billed, arm.panels, arm.seeds)


def test_new_invoices_require_explicit_origin_even_after_rehashing() -> None:
    arm = _predictive()
    arm.select()
    for phase in PANELS:
        for seed in arm.seeds:
            arm.observe(phase, phase, "base", seed)
    billed = arm.export()
    final = billed["attempts"][-1]
    assert final.pop("origin") == "measurement"
    final["receipt"] = digest({k: v for k, v in final.items() if k != "receipt"})
    with pytest.raises(ValueError, match="origin"):
        audit(billed, arm.panels, arm.seeds, require_origin=True)


def _stream(verified: tuple[bool, bool, bool], *, final_ns: int, initial_ns: int = 10) -> Record:
    # Deliberately let identity succeed on a downstream case after a failed
    # independent gate. Accuracy alone must not count as a verified target.
    return {
        "regime": "reversal",
        "stream_seed": 7,
        "generations": [
            dict(
                generation=index,
                attempts=[("identity", 0.3), ("centroid", 0.7)],
                proposed="centroid",
                retained="centroid" if passed else "identity",
                passed=passed,
                verified_target=passed,
                quality=1,
                gate_ns=3,
                ns=elapsed,
            )
            for index, (passed, elapsed) in enumerate(
                zip(verified, (initial_ns, 20, final_ns), strict=True)
            )
        ],
    }


def test_verified_recovery_only_charges_work_after_target_loss() -> None:
    streams = [
        _stream((True, False, True), final_ns=45),
        _stream((True, False, False), final_ns=25, initial_ns=15),
        _stream((False, False, True), final_ns=500),
        _stream((True, True, True), final_ns=700),
    ]
    report = _generations(streams)
    assert report["lost_targets"] == 2
    assert report["recovered"] == report["recovery_censored"] == 1
    assert report["recovery_seconds"] == pytest.approx(70e-9)
    assert report["successful_recovery_seconds"] == pytest.approx(45e-9)
    assert report["censored_recovery_seconds"] == pytest.approx(25e-9)
    assert report["seconds_per_recovery"] == pytest.approx(70e-9)
    assert report["recovery_delta_seconds"] == pytest.approx((70 - 25) * 1e-9)
    # Work unrelated to restoration remains in the complete generation bill.
    assert report["generations"][2]["seconds"] == pytest.approx(1270e-9)
    assert _generations(streams[2:])["recovery_seconds"] == 0
    missed = _generations(streams[1:])
    assert missed["recovery_seconds"] == pytest.approx(25e-9)
    assert missed["seconds_per_recovery"] is None
    legacy = _generations(streams, measurement_version=1)
    assert legacy["recovered"] == 0 and legacy["recovery_seconds"] == pytest.approx(1270e-9)
    assert "recovery_delta_seconds" not in legacy


def test_generation_receipts_fit_inside_the_billed_invocation() -> None:
    stream = _stream((True, False, True), final_ns=45)
    row = record("learner", "development", "learner", 75, seed=7, score=1, details=stream)
    verify_observation("self", row, {})
    stream["generations"][-1]["ns"] += 1
    altered = record("learner", "development", "learner", 75, seed=7, score=1, details=stream)
    with pytest.raises(ValueError, match="invoice"):
        verify_observation("self", altered, {})


def test_recovery_version_preserves_the_original_report() -> None:
    archived = raw(ARCHIVE, "self")
    version = archived.get("measurement_version", 1)
    assert version == 1 < MEASUREMENT_VERSION
    sample = [
        row
        for row in archived["arms"]["learner"]["attempts"]
        if row["phase"] == "qualification" and row["details"]["regime"] == "reversal"
    ]
    retained = json.loads((ARCHIVE / "summary.json").read_bytes())["domains"]["self"]
    panel = retained["panels"]["qualification"]["reversal"]
    assert (
        diagnostics("self", sample, measurement_version=version)
        == panel["arms"]["learner"]["measures"]
    )
    current = diagnostics("self", sample)
    lost = [
        row["details"]["generations"]
        for row in sample
        if row["details"]["generations"][0]["verified_target"]
        and not row["details"]["generations"][1]["verified_target"]
    ]
    assert current["lost_targets"] == len(lost)
    assert current["recovery_seconds"] == pytest.approx(sum(r[2]["ns"] for r in lost) * 1e-9)


def test_favorable_demonstration_cannot_improve_the_primary_comparison() -> None:
    # Replay one small public domain in memory. Never execute the benchmark.
    study = read_protocol()["studies"]["software"]
    data = raw(ARCHIVE, "software")
    expected = json.loads((ARCHIVE / "summary.json").read_bytes())["domains"]["software"]
    example = record(
        "discovery",
        "demonstration",
        "perfect",
        9,
        entity="custom-example",
        seed=7,
        score=1,
        origin="demonstration",
    )
    assert (
        example["score"]
        > expected["panels"]["qualification"]["all"]["arms"]["discovery"]["quality"]
    )
    data["demonstrations"] = [example]
    result = score(data, study, {})
    assert result["exclusions"] == [
        {"reason": "demonstration", "receipt": example["receipt"], "ns": 9}
    ]
    assert result["panels"] == expected["panels"]
    assert result["invoices"] == expected["invoices"]
    assert result["attempts"] == expected["attempts"]

    attempts = data["arms"]["discovery"]["attempts"]
    index = next(i for i, row in enumerate(attempts) if row["phase"] == "qualification")
    original = attempts[index]
    # A marker on a registered entity cannot justify dropping that observation.
    data["demonstrations"] = [
        record(
            "discovery",
            "demonstration",
            original["method"],
            9,
            entity=original["entity"],
            seed=original["seed"],
            score=1,
            origin="demonstration",
        )
    ]
    with pytest.raises(ValueError, match="outside the study"):
        score(data, study, {})

    # Give a demonstration a valid new receipt, a real identity, plausible
    # measurements and an unchanged invoice. It must never enter the panel.
    data["demonstrations"] = []
    details = deepcopy(original["details"])
    details.update(samples_ns=[1] * 7, throughput=1e9)
    attempts[index] = record(
        "discovery",
        "qualification",
        original["method"],
        original["ns"],
        entity=original["entity"],
        seed=original["seed"],
        score=300 / 301,
        details=details,
        origin="demonstration",
    )
    verify_observation("software", attempts[index], {})
    with pytest.raises(ValueError, match="demonstration"):
        score(data, study, {})
