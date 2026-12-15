"""Elapsed-time sensitivity for the published name-normalization timings."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest

from docs.implementation.audit import software_timing as timing


def test_warm_time_crossover_charges_setup_and_both_panels() -> None:
    report = timing.analyze(timing.read())
    assert report["scope"] == "exploratory"
    bills = report["bills"]
    assert bills["discovery"]["setup_ns"] == 507_028_490
    assert bills["expert"]["setup_ns"] == 17_874_213
    rows = report["comparisons"]
    for phase, hot, setup, total, first, wins, ties in (
        ("qualification", 108.3880859375, 4_512_990, 4_359_128, -225.5, 2, 0),
        ("replication", 106.22119140625, 4_605_054, 4_448_053, -240, 0, 1),
    ):
        group = rows[phase]
        expert = group["expert"]
        assert expert["names"] == 40
        assert expert["setup_delta_ns"] == 489_154_277
        assert expert["total_delta_ns"] == 472_477_456
        assert expert["mean_warm_saved_ns"] == hot
        assert expert["warm_calls_for_setup"] == setup
        assert expert["warm_calls_for_total"] == total
        assert (setup - 1) * hot <= expert["setup_delta_ns"] < setup * hot
        assert (total - 1) * hot <= expert["total_delta_ns"] < total * hot
        assert expert["median_first_touch_saved_ns"] == first
        assert expert["first_touch_wins"] == wins
        assert expert["first_touch_ties"] == ties
        assert expert["first_touch_losses"] == 40 - wins - ties
        for control in ("adaptive", "alternative"):
            assert group[control]["same_artifact"] and group[control]["setup_delta_ns"] > 0
            assert "warm_calls_for_setup" not in group[control]
            assert "warm_calls_for_total" not in group[control]
    assert rows["qualification"]["adaptive"]["mean_warm_saved_ns"] > 0
    assert rows["replication"]["adaptive"]["mean_warm_saved_ns"] < 0


def test_payback_must_beat_the_fixed_cost_even_on_exact_ties() -> None:
    assert timing.crossing(3, Fraction(3, 2)) == 3
    assert timing.crossing(0, Fraction(1, 2)) == 1
    assert timing.crossing(1, Fraction(0)) is None
    assert timing.crossing(1, Fraction(-1, 2)) is None


def test_unpinned_or_inconsistent_observations_are_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "changed.zip"
    archive.write_bytes(b"unreviewed data")
    with pytest.raises(ValueError, match="unexpected study archive"):
        timing.read(archive)
    raw = timing.read()
    actor = raw["arms"]["expert"]
    actor["ns"] += 1
    with pytest.raises(ValueError, match="bill"):
        timing.analyze(raw)
    actor["ns"] -= 1
    first, second, *_ = [r for r in actor["attempts"] if r["phase"] == "replication"]
    name = first["entity"]
    first["entity"] = "unmatched"
    with pytest.raises(ValueError, match="unmatched"):
        timing.analyze(raw)
    first["entity"] = second["entity"]
    with pytest.raises(ValueError, match="reused"):
        timing.analyze(raw)
    first["entity"] = name
    first["details"]["samples_ns"].pop()
    with pytest.raises(ValueError, match="timing"):
        timing.analyze(raw)
