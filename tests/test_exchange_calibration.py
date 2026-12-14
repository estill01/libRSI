"""Independent adjudication of feasible, provisional development candidates."""

from __future__ import annotations

import pytest

from librsi.autonomous import RSI, Budget, CalibratedEvaluator, Objective
from tests.test_calibrated_evaluation import calibration, request, unused


@pytest.fixture(scope="module")
def report():
    return calibration(
        objective=Objective(maximize="score", minimize="cost", constraints=["cost <= 1"])
    )


def _options(report, direct, protected):
    return request(
        CalibratedEvaluator(
            report, lambda output, case: {"signal": output["n"] / 2}, direct, protected
        )
    )


def _cost(output, case):
    return {"cost": output["n"]}


@pytest.mark.parametrize(
    ("problem", "decision", "direct_counts"),
    [
        ("validation", "validation-rejected", 4),
        ("qualification", "rejected", 8),
        ("neither", "qualified", 8),
    ],
)
def test_provisional_choice_needs_two_direct_checks(
    tmp_path, report, problem, decision, direct_counts
):
    calls = []

    def direct(output, case):
        n = output["n"]
        calls.append((n, case))
        stage = "validation" if case < 10 else "qualification"
        # A cost increase of one stays within the hard cap but fails
        # the independent directional condition on either direct panel.
        return {"score": n / 2, "cost": n if stage == problem else 0}

    opts = _options(report, direct, _cost)
    result = RSI.open(tmp_path).improve(**opts, validation_cases=[7, 8])
    assert result.disposition == decision and result.best_candidate == {"n": 1}
    assert result.frontier == () and not result.adopted and result.active == {"n": 0}
    # n=2 is above the absolute cap and must never consume direct cases.
    assert len(set(calls)) == len(calls) == direct_counts and {n for n, _ in calls} == {0, 1}
    assert ("qualification" in result.improvements) == (problem != "validation")
    assert all(t["reward"] == 0 for t in result.experiments)
    assert result.experiments[0]["scores"] == (0, 0.5, -1)
    assert any("secondary" in warning for warning in result.remaining_uncertainties)
    assert RSI.open(tmp_path).improve(**opts, validation_cases=[7, 8]) == result
    assert len(calls) == direct_counts


@pytest.mark.parametrize("mode", ["no-validation", "automatic", "hard-loss", "uncalibrated"])
def test_provisional_choice_cannot_bypass_authority(tmp_path, report, mode):
    def protected(output, case):
        return {"cost": output["n"] * (2 if mode == "hard-loss" else 1)}

    opts = _options(report, unused, protected)
    if mode != "no-validation":
        opts["validation_cases"] = [7, 8]
    if mode == "automatic":
        opts.update(adoption="automatic_if_qualified", budget=Budget(), verification_cases=[21, 22])
    if mode == "uncalibrated":

        def direct(output, case):
            assert case in (1, 2)
            return {"score": output["n"] / 2, "cost": output["n"]}

        opts["evaluator"] = direct
    result = RSI.open(tmp_path).improve(**opts)
    assert result.disposition == "no-eligible-proposal"
    assert result.best_candidate is None and result.frontier == ()
    assert not result.improvements and result.active == {"n": 0}


def test_supported_candidate_always_precedes_provisional_choice(tmp_path, report):
    evaluated = []

    def direct(output, case):
        evaluated.append(output["n"])
        return {"score": output["n"] / 2, "cost": 0}

    opts = _options(report, direct, lambda output, case: {"cost": int(output["n"] == 2)})
    result = RSI.open(tmp_path).improve(**opts, validation_cases=[7, 8])
    assert result.disposition == "qualified" and result.best_candidate == {"n": 1}
    assert result.frontier == ({"n": 1},) and 2 not in evaluated
    assert not any("secondary" in warning for warning in result.remaining_uncertainties)
