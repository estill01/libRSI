"""Exercise the handoffs from fitting to qualification and from runner names to replication."""

from collections.abc import Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from statistics import linear_regression
from typing import Any

import pytest

from librsi.autonomous import RSI, CalibratedEvaluator
from librsi.evaluators import EvaluatorResult, Proxy
from librsi.experimental import EvidenceLedger, Intervention, counterfactual
from librsi.fitting import Design, LinearSolver, Vector
from librsi.identity import FrozenMap, digest
from librsi.resources import Budget, Ledger
from tests.test_audit_computation import _study
from tests.test_calibrated_evaluation import request


def _fit(design: Design, targets: Vector) -> Vector:
    slope, intercept = linear_regression([row[1] for row in design], targets)
    return intercept, slope


def test_versioned_fitted_proxy_guides_development_only(tmp_path: Path) -> None:
    solver = LinearSolver("lab:linear-v1", _fit)
    report = _study(solver, Ledger(Budget()), EvidenceLedger())
    assert (
        report.proposed == report.active == Proxy("fit:lab:linear-v1:signal", {"signal": 2}, -0.5)
    )
    assert report.to_dict()["solver_identity"] == solver.identity
    assert report.evidence["exposures"][0]["recipient"] == "fit:lab:linear-v1"
    seen, final = [], []

    def signals(output, case):
        seen.append(case)
        return {"signal": 0.25 + output["n"] / 4}

    def direct(output, case):
        final.append(case)
        return {"quality": 1 - output["n"] / 2}

    evaluator = CalibratedEvaluator(report, signals, direct)
    args = request(evaluator)
    args["scorer_id"] = report.plan.reference_id
    result = RSI.open(tmp_path).improve(**args, run_id="fitted")
    assert result.best_candidate == {"n": 2} and result.active == {"n": 0}
    assert result.disposition == "rejected"
    assert seen == [1, 2] * 3 and final == [11, 12] * 2
    assert digest(result.calibration) == evaluator.root
    assert RSI.open(tmp_path).improve(**args, run_id="fitted") == result
    assert seen == [1, 2] * 3 and final == [11, 12] * 2


def test_fitter_binding_rejects_stale_exposures_and_substituted_solver() -> None:
    ledger = Ledger(Budget())
    evidence = EvidenceLedger()
    report: EvaluatorResult = _study(LinearSolver("lab-v1", _fit), ledger, evidence)
    before = ledger.usage["evaluations"]
    with pytest.raises(ValueError, match="sealed"):
        _study(LinearSolver("lab-v2", _fit), ledger, evidence)
    assert ledger.usage["evaluations"] == before

    def rebound(recipient: str, keep_old: bool = False) -> EvaluatorResult:
        data = report.evidence.to_dict()
        original = data["exposures"][0]
        data["exposures"][0] = dict(original, recipient=recipient)
        if keep_old:
            data["exposures"].insert(0, original)
        data.pop("root")
        data["root"] = digest(data)
        return replace(report, evidence=FrozenMap(data))

    def unused(*args: Any) -> Any:
        pytest.fail("binding must not invoke callbacks")

    for altered in (
        rebound("fit"),
        rebound("fit:lab-v2"),
        rebound("fit:lab-v2", keep_old=True),
        replace(rebound("fit:lab-v2"), solver_identity="lab-v2"),
        replace(rebound("fit"), solver_identity=None),
    ):
        with pytest.raises(ValueError, match="development evidence"):
            CalibratedEvaluator(altered, unused, unused)
        with pytest.raises(ValueError, match="development evidence"):
            altered.measure(plan=altered.plan, signals={"signal": 0.75}, direct={})
    with pytest.raises(ValueError, match="qualified calibration"):
        CalibratedEvaluator(replace(report, validation=report.validation[:-1]), unused, unused)


def test_replication_rejects_transparent_aliases_but_accepts_different_runners() -> None:
    class Runner:
        def score(self, config, case, environment, seed, *, factors=(1,)):
            return case + config["offset"] * factors[0]

        def __call__(self, config, case, environment, seed):
            return config["offset"] + case

    def experiment(first: Any, second: Any, account: Ledger) -> bool:
        runners: Mapping[str, Any] = {"first": first, "second": second}
        return counterfactual(
            Intervention("Offset increases score", {"offset": 0}, {"offset": 1}),
            [1, 2],
            runners,
            environments=["local"],
            ledger=account,
        ).replicated

    runner = Runner()
    bound: Any = runner.score
    ledger = Ledger(Budget())
    for first, second in (
        (runner, runner.__call__),
        (runner.score, partial(runner.score)),
        (runner.score, partial(bound.__call__)),
        (partial(runner.score, factors=[1]), partial(runner.score, factors=[1])),
    ):
        with pytest.raises(ValueError, match="distinct"):
            experiment(first, second, ledger)
    assert ledger.usage["evaluations"] == 0
    assert experiment(runner.score, Runner().score, ledger)
    assert experiment(runner, runner.score, ledger)
    assert experiment(
        partial(runner.score, factors=[1]), partial(runner.score, factors=[2]), ledger
    )
    assert ledger.usage["evaluations"] == 24
