"""Qualification is a contract and a reproducibility check, never a required win."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from benchmarks.qualification import (
    COMPARISONS,
    REPEATS,
    _audit,
    check,
    plan,
    run,
    summarize,
    write,
)
from benchmarks.study import ARMS, EFFORT, MAINTENANCE, Trial, effect
from benchmarks.workloads import FAMILIES, SIZE, Workload
from librsi.resources import Budget, Ledger


@pytest.mark.parametrize("family", FAMILIES)
def test_every_workload_has_matched_inputs_and_separate_admission_and_final_splits(family):
    problem = Workload(family, 5)
    cases = [key for stage in problem.stages for key in problem.samples(stage)]
    assert len(set(cases)) == SIZE * len(problem.stages)
    assert "verification" in problem.stages and "qualification" in problem.stages
    ledger = Ledger(Budget())
    for stage in problem.stages:
        assert problem.scores(140, stage, ledger) == problem.scores(140, stage, ledger)
    assert ledger.usage["model_calls"] == 2 * len(problem.stages) * int(family == "dspy")


def test_deliberately_misleading_proxy_cannot_change_the_reference():
    row = Trial(Workload("evaluator", 11), "adaptive").run()
    assert row["selected"] != 0 and row["retained"] == 0
    assert effect(row["validation"])["mean"] < 0
    assert _audit(row, True)["accepted"] == 0


@pytest.mark.parametrize("rollback", [True, False])
def test_qualification_cannot_retroactively_choose_a_better_policy(monkeypatch, rollback):
    def measure(self, x, stage, account):
        if not x:
            return [0.5] * SIZE
        decline = "verification" if rollback else "qualification"
        return [0.2 if stage == decline else 0.9] * SIZE

    monkeypatch.setattr(Workload, "scores", measure)
    row = Trial(Workload("numerical", 4), "fixed").run()
    metrics = _audit(row, False)
    assert metrics["accepted"]
    assert bool(metrics["rolled_back"]) == rollback
    assert metrics["gain"] == pytest.approx(0 if rollback else -0.3)
    assert bool(metrics["regressed"]) != rollback


def test_reuse_and_masked_control_pay_identical_discovery_costs():
    problem = Workload("transfer", 4)
    transferred = Trial(problem, "recursive-transfer").run()
    masked = Trial(problem, "masked-transfer").run()
    assert transferred["discovery"]["cost"] == masked["discovery"]["cost"]
    assert transferred["discovery"]["history"] == masked["discovery"]["history"]
    assert transferred["discovery"]["revision"] != masked["discovery"]["revision"]
    assert _audit(transferred, True)["reused"] == 1
    assert _audit(masked, True)["reused"] == 0
    assert transferred["initial_effort"] <= EFFORT
    assert masked["initial_effort"] <= EFFORT


def test_recovery_after_objective_change_requires_new_evidence():
    result = Trial(Workload("drift", 0), "adaptive").run()
    after = result["maintenance"]
    assert after["detected"]
    assert after["retained"] != result["retained"]
    assert _audit(result, True)["future"] > 0.65
    assert effect(after["qualification"])["lower"] > 0
    assert result["usage"]["evaluations"] <= EFFORT + MAINTENANCE
    assert (
        len(
            {
                after[key]["binding"]
                for key in ("monitor", "validation", "verification", "qualification")
            }
        )
        == 4
    )


def test_tampering_detected_without_exposing_a_final_split_to_optimization():
    record = Trial(Workload("numerical", 4), "recursive").run()
    for path, value in [
        (("evidence",), "changed"),
        (("cohorts", "qualification"), "development"),
        (("verification", "binding"), record["validation"]["binding"]),
        (("usage", "model_calls"), 1),
        (("discovery", "cost"), 0),
        (("qualification", "candidate"), [0.0] * SIZE),
        (("trace", 0, "mean"), 9.0),
        (("trace", 0, "effort"), -1),
        (("discovery", "source", 1), "different-task"),
    ]:
        copy = deepcopy(record)
        node = copy
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        with pytest.raises(ValueError):
            _audit(copy, True)


@pytest.mark.slow
def test_full_arm_set_can_be_regenerated_and_is_hash_checked(tmp_path):
    study = run(plan(["numerical"], repeats=2))
    assert len(study["rows"]) == len(ARMS) * 2
    write(study, tmp_path)
    assert check(tmp_path, replay=True) == summarize(study)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert len(summary["comparisons"]) == len(COMPARISONS)
    assert summary["aggregate"]["adaptive"]["gain"] > 0
    study["rows"].pop()
    with pytest.raises(ValueError, match="missing"):
        summarize(study)
    (tmp_path / "trials.json.gz").write_bytes(b"tamper")
    with pytest.raises(ValueError, match="digest"):
        check(tmp_path)


@pytest.mark.slow
def test_retained_qualification_replays_all_scores_and_paired_costs():
    root = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "qualification"
    publication = check(root, replay=True)
    assert publication["plan"]["families"] == list(FAMILIES)
    assert publication["plan"]["arms"] == list(ARMS)
    assert publication["plan"]["seeds"] == list(range(REPEATS))
    assert publication["aggregate"]["original"]["gain"] == 0
    assert all(item["n"] == REPEATS for item in publication["comparisons"].values())
    assert all(item["n"] == len(FAMILIES) * REPEATS for item in publication["aggregate"].values())


def test_study_rejects_missing_or_duplicated_design_units():
    for families in ([], ["unknown"], ["agent", "agent"]):
        with pytest.raises(ValueError):
            plan(families)
    with pytest.raises(ValueError):
        plan(repeats=1)
    with pytest.raises(ValueError):
        Trial(Workload("numerical", 1), "unknown")
