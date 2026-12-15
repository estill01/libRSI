"""Recheck the measured development panel without timing a codec or opening any packages."""

import pytest

from docs.implementation.audit.compression import verify


def test_cost_bounds_control_losses_and_clock_exception() -> None:
    results = verify.replay(verify.receipt())
    assert results["primary"]["mean_ms"]["oracle3"] == pytest.approx(6.660528)
    for scenario, summary in results.items():
        means = summary["mean_ms"]
        fixed = means[summary["fixed"]]
        assert means["oracle1"] <= fixed == means["best_prefix"] == means["best_one"]
        assert fixed < means["direct_knn"] and fixed < means["oracle2"] < means["oracle3"]
        assert summary["bounds"]["nominal-2"]["blocks_losing"] == 32
        assert all(summary["bounds"][f"{mode}-3"]["blocks_losing"] == 32 for mode in verify.ROUNDS)
        assert summary["bounds"]["envelope-3"]["exceptions"] == (
            ["fonttools-0"] if scenario == "many" else []
        )
    for arm in results["fast"]["sample_ms"].values():
        assert arm["fixed"] < min(arm["adaptive"], arm["neighbor"], arm["stump"])


def test_replay_rejects_a_substituted_trial_or_forgiven_probe() -> None:
    receipt = verify.receipt()
    trials = receipt["trials"]
    trials[0], trials[1] = trials[1], trials[0]
    with pytest.raises(ValueError, match="rotation"):
        verify.validate(receipt)
    trials[0], trials[1] = trials[1], trials[0]
    controls = receipt["controls"]["primary"]
    controls["losses"]["oracle3"]["botocore-0"] -= 1
    with pytest.raises(ValueError, match="oracle3 loss"):
        verify.replay(receipt)
