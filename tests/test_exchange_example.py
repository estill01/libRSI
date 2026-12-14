"""Prove one owner can share, qualify and retire a method across applications."""

from __future__ import annotations

from pathlib import Path

import pytest

from examples.shared_learning import demonstrate


def test_packing_uses_exact_scores_and_honors_the_counterexample(tmp_path: Path) -> None:
    report = demonstrate(tmp_path, http=True)
    assert report["transport"] == "loopback"
    assert report["groups_per_study"] == 512
    assert report["publisher_gain"] == pytest.approx(0.24839816)
    assert report["north_gain"] == pytest.approx(0.24097206)
    assert report["east_gain"] == pytest.approx(-0.91557731)
    assert report["net_scenario_usd"] == pytest.approx(38.93559624)
    assert report["ordinary_run"]["first"] == "value"
    assert not report["ordinary_run"]["exchange_attribution"]
    assert report["approved_run"]["first"] == "density"
    assert report["approved_run"]["exchange_attribution"]
    assert report["internal_reports"] == 2 and report["external_reports"] == 0
    assert report["after_disagreement"] == "hold" and "nonpositive_gain" in report["reasons"]
    assert report["publisher_revoked"] == "withdrawn" and report["remaining"] == 0
    normal = report["paired_final"]["uniform"]
    shifted = report["paired_final"]["one_large_item"]
    assert normal["cohort"] != shifted["cohort"]
    assert normal["lower"] > 0 and shifted["upper"] < 0
    assert normal["gain"] == pytest.approx(0.26166433)
    assert shifted["gain"] == pytest.approx(-0.91607618)
    assert (normal["wins"], normal["ties"], normal["losses"]) == (435, 39, 38)
    assert shifted["losses"] == normal["groups"] == shifted["groups"] == 512
    assert not normal["breaches"] and not shifted["breaches"]
    assert report["study_costs_usd"] == {
        "publisher": 5.12,
        "north": 5.12,
        "east": 5.12,
        "paired_final": 10.24,
    }
