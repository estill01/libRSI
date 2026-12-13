"""Only independent direct measurements may qualify a development proxy's winner."""

from dataclasses import replace

import pytest

from librsi.autonomous import RSI, Budget, CalibratedEvaluator, MaintenancePolicy, Objective, Target
from librsi.evaluators import EvaluatorPlan, Proxy, ReferenceCase, develop_evaluator
from librsi.experimental import EvidenceLedger
from librsi.identity import FrozenMap, digest
from librsi.resources import Ledger


def calibration(prefix="r", objective=None, count=64):
    def rows(stage, size):
        key = f"{prefix}-{stage}"
        return [
            ReferenceCase(
                f"{key}-{i}",
                [key, i],
                {"signal": i % 2, "length": 1 - i % 2},
                i % 2,
                f"{key}-family-{i}",
            )
            for i in range(size)
        ]

    return develop_evaluator(
        EvaluatorPlan(
            objective or Objective(maximize="score"),
            "score",
            "labels-v1",
            nuisance_signals=("length",),
        ),
        incumbent=Proxy("wrong", {"length": 1}),
        development=rows("train", 8),
        validation=rows("screen", 8),
        qualification=rows("confirm", count),
        ledger=Ledger(Budget()),
    )


def unused(*args):
    pytest.fail("unexpected evaluation")


def request(evaluator):
    return dict(
        target=Target("rank", {"n": 0}, {"n": [0, 1, 2]}),
        objective=evaluator.result.plan.objective,
        evaluator=evaluator,
        development_cases=(1, 2),
        qualification_cases=(11, 12),
        search="grid",
        budget=Budget(evaluations=12),
        scorer_id="labels-v1",
    )


def test_direct_measurements_reject_proxy_winner_and_replay_without_calls(tmp_path):
    predicted, measured = [], []

    def signals(output, case, *, ledger):
        ledger.charge(model_calls=1)
        predicted.append(case)
        return {"signal": output["n"] / 2}

    def direct(output, case, *, ledger):
        ledger.charge(model_calls=1)
        measured.append(case)
        return 1 - output["n"] / 2

    evaluator = CalibratedEvaluator(calibration(), signals, direct)
    args = request(evaluator)
    result = RSI.open(tmp_path).improve(**args, run_id="a")
    assert result.best_candidate == {"n": 2}
    assert result.disposition == "rejected"
    assert result.active == {"n": 0}
    assert result.improvements["qualification"]["metrics"]["score"]["mean"] == -1
    assert predicted == [1, 2] * 3 and measured == [11, 12] * 2
    assert result.resource_usage["model_calls"] == len(predicted) + len(measured)
    assert digest(result.calibration) == evaluator.root
    EvidenceLedger.from_dict(result.evidence)

    reopened = RSI.open(tmp_path)
    args["evaluator"] = replace(evaluator, signals=unused, direct=unused)
    assert reopened.improve(**args, run_id="a") == result
    assert reopened.history() == (result.to_dict(),)
    with pytest.raises(ValueError, match="criteria"):
        reopened.improve(**{**args, "scorer_id": "labels-v2"}, run_id="b")
    args["evaluator"] = replace(evaluator, result=calibration(prefix="new"))
    with pytest.raises(ValueError, match="different"):
        reopened.improve(**args, run_id="a")
    args.update(development_cases=(3, 4), qualification_cases=(13, 14))
    updated = reopened.improve(**args, run_id="b")
    assert digest(updated.calibration) == args["evaluator"].root != evaluator.root


def test_direct_constraints_validation_and_monitoring(tmp_path):
    objective = Objective(maximize="score", minimize="cost", constraints=["cost <= 1"])
    report = calibration(objective=objective)
    with pytest.raises(ValueError, match="protected"):
        CalibratedEvaluator(report, unused, unused)
    protected_cases, direct_cases = [], []

    def protected(output, case, *, ledger):
        protected_cases.append(case)
        return {"cost": output["n"]}

    def direct(output, case):
        direct_cases.append(case)
        return {"score": output["n"] / 2, "cost": 0}

    evaluator = CalibratedEvaluator(
        report, lambda output, case: {"signal": output["n"] / 2}, direct, protected
    )
    client = RSI.open(tmp_path)
    args = request(evaluator)
    result = client.improve(**args, validation_cases=[7, 8])
    assert result.disposition == "qualified"
    assert result.best_candidate == {"n": 1}
    assert protected_cases == [1, 2] * 3
    assert direct_cases == [7, 8] * 2 + [11, 12] * 2
    client.maintain(
        target=args["target"],
        objective=objective,
        evaluator=evaluator,
        policy=MaintenancePolicy([21, 22], now=1, scorer_id=args["scorer_id"]),
    )
    assert direct_cases[-2:] == [21, 22]


def test_calibration_disjoint_from_all_cases_and_families_before_calls(tmp_path):
    evaluator = CalibratedEvaluator(calibration(), unused, unused)
    args = request(evaluator)
    client = RSI.open(tmp_path)
    with pytest.raises(ValueError, match="objective"):
        client.plan(**{**args, "objective": Objective(minimize="score")})
    with pytest.raises(ValueError, match="objective"):
        client.maintain(
            target=args["target"],
            objective=Objective(minimize="score"),
            evaluator=evaluator,
            policy=MaintenancePolicy([31, 32], now=1),
        )
    for stage, repeated in (
        ("development_cases", {"id": "renamed", "payload": ["r-confirm", 0]}),
        ("validation_cases", {"id": "r-screen-1", "payload": "novel"}),
        ("qualification_cases", ["r-train", 0]),
        ("verification_cases", ["r-screen", 0]),
    ):
        with pytest.raises(ValueError, match="overlap evaluator"):
            client.plan(**{**args, stage: [repeated, "fresh"]})
    with pytest.raises(ValueError, match="families overlap"):
        client.plan(
            **{
                **args,
                "development_cases": [{"org": "a"}, {"org": "b"}],
                "qualification_cases": [{"org": "c"}, {"org": "r-confirm-family-7"}],
                "group_key": "org",
            }
        )
    for cases, key, reason in (
        ([["r-train", 2], "new"], None, "overlap"),
        ([{"org": "r-screen-family-1"}, {"org": "d"}], "org", "families overlap"),
        ([{"org": "new"}, {"other": 3}], "org", "group key"),
    ):
        with pytest.raises(ValueError, match=reason):
            client.maintain(
                target=args["target"],
                objective=args["objective"],
                evaluator=evaluator,
                policy=MaintenancePolicy(cases, now=1, group_key=key),
            )
    assert client.history() == ()


def test_calibration_requires_qualified_report_and_original_seals():
    report = calibration()
    with pytest.raises(ValueError, match="qualified"):
        CalibratedEvaluator(calibration(count=2), unused, unused)
    with pytest.raises(TypeError, match="callable"):
        CalibratedEvaluator(report, None, unused)
    incomplete = EvidenceLedger()
    with pytest.raises(ValueError, match="development evidence"):
        CalibratedEvaluator(
            replace(report, evidence=FrozenMap(incomplete.to_dict())),
            unused,
            unused,
        )
    incomplete.reserve("development", [1, 2])
    incomplete.expose("development", "fit", purpose="development")
    with pytest.raises(ValueError, match="sealed"):
        CalibratedEvaluator(
            replace(report, evidence=FrozenMap(incomplete.to_dict())), unused, unused
        )
    with pytest.raises(ValueError, match="sealed"):
        CalibratedEvaluator(
            replace(report, reference_roots=calibration(prefix="swapped").reference_roots),
            unused,
            unused,
        )
