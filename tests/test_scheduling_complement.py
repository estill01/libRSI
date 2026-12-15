"""Source-only dispatch comparison and a counterexample to universal equivalence."""

from fractions import Fraction

import pytest

from docs.implementation.audit.scheduling import complement


def test_greedy_recovers_the_exhaustive_pair_and_only_one_source_job_improves():
    source = complement.read()
    assert source.keys() == {"development", "order", "evaluations", "compute_units", "cpu_ns"}
    report = complement.check(source)
    assert report["historical"] == ("ready-fraction", "ready-tail")
    assert report["historical_second_adds"] == 0
    assert report["greedy"] == ("ready-fraction", "ready-steps")
    assert report["same_two_rules"] and report["greedy"] == report["exhaustive"][::-1]
    assert report["greedy_extensions"] == 13 and report["exhaustive_pairs"] == 91
    assert report["mean_gain"] == report["oracle_gain"] == Fraction(3625, 48212)
    assert report["over_leader_after_extra_probe"] == report["mean_gain"] - Fraction(1, 10)
    assert {k: v for k, v in report["per_job_gain"].items() if v} == {
        "ta03": 8 * report["mean_gain"]
    }
    assert all(not row["gain"] for row in report["leave_one_out"].values())
    assert report["leave_one_out"]["ta03"]["pair"] == ("ready-long", "ready-fraction")
    assert report["setup"] == Fraction("31.147745080")
    assert report["direct_acquisition"] == Fraction("12.185113073")
    assert report["uses_if_gap_repeats"] == {"free_history": 415, "paid_history": 253}


def test_changed_source_receipt_missing_probe_and_wrong_pair_score_are_rejected(tmp_path):
    path = tmp_path / "changed.gz"
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="source receipt"):
        complement.read(path)
    source = complement.read()
    source["order"]["table"][0]["score"] += 1
    with pytest.raises(ValueError, match="pair scores"):
        complement.check(source)
    source["development"]["ta03"]["arms"]["matrix"]["calls"].pop()
    with pytest.raises(ValueError, match="rule"):
        complement.check(source)


def test_an_optimal_pair_can_exclude_the_best_individual():
    rows = {
        "left": {"general": Fraction(6), "a": Fraction(10), "b": Fraction(0)},
        "right": {"general": Fraction(6), "a": Fraction(0), "b": Fraction(10)},
    }
    history, greedy, exhaustive = complement.choices(rows)
    assert history == greedy == ("general", "a")
    assert exhaustive == ("a", "b")
    assert sum(complement.value(row, greedy) for row in rows.values()) == 16
    assert sum(complement.value(row, exhaustive) for row in rows.values()) == 20
