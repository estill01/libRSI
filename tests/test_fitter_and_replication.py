"""Exercise the handoffs from fitting to qualification and from runner names to replication."""

import json
import subprocess
import sys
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
from librsi.identity import FrozenMap, canonical_json, digest
from librsi.resources import Budget, Ledger
from librsi.sessions import Request, Sessions
from librsi.sessions.studies import ScorerPreparation
from tests.test_audit_computation import _reference, _study
from tests.test_calibrated_evaluation import request
from tests.test_delegated_inputs import _cohorts, _fit_inputs, _paid_host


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


def _preparation(directory: Path, solver: LinearSolver) -> ScorerPreparation:
    args = _fit_inputs(_cohorts())
    args.update(
        plan=replace(args["plan"], nuisance_signals=()),
        incumbent=Proxy("inverse", {"signal": -2}, 1.5),
        development=_reference("development", 4),
        validation=_reference("validation", 6),
        qualification=_reference("qualification", 16),
        signals=lambda config, payload: {"signal": 0.25 + 0.5 * config["n"]},
    )
    return ScorerPreparation(directory=directory / "private", solver=solver, **args)


def _reopen(directory: Path) -> str:
    def no_refit(*args: Any) -> Vector:
        raise AssertionError("reopening a saved scorer must not run the solver")

    restored = _preparation(directory, LinearSolver("linear-v1", no_refit))
    ledger = Ledger(Budget(evaluations=0))
    restored.prepare(ledger=ledger)
    assert ledger.usage["evaluations"] == 0
    with Sessions(directory / "study", _paid_host(restored)) as sessions:
        result = sessions.start("calibrate", Request())
    return digest([restored.scorer.root, result])


def test_registered_solver_survives_process_restart_and_rejects_rebinding(tmp_path: Path) -> None:
    preparation = _preparation(tmp_path, LinearSolver("linear-v1", _fit))
    with Sessions(tmp_path / "study", _paid_host(preparation)) as sessions:
        result = sessions.start("calibrate", Request())
    assert result["active"] == {"n": 0} and result["recommended"] is None
    assert preparation.scorer.calibration.result.active.name == "fit:linear-v1:signal"
    restart = subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            "import sys, pathlib; sys.path[:0] = ['.', 'src']; "
            "from tests.test_fitter_and_replication import _reopen; "
            "print(_reopen(pathlib.Path(sys.argv[1])))",
            str(tmp_path),
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert restart.returncode == 0, restart.stderr
    assert restart.stdout.strip() == digest([preparation.scorer.root, result])

    default = replace(preparation, solver=None)
    other = replace(preparation, solver=LinearSolver("linear-v2", _fit))
    assert len({p.path for p in (preparation, default, other)}) == 3
    default.prepare(ledger=Ledger(Budget()))
    assert "solver_identity" not in default.scorer.calibration.result.to_dict()
    assert default.scorer.calibration.result.evidence["exposures"][0]["recipient"] == "fit"

    event = json.loads(preparation.path.read_bytes())
    event["binding"] = other.root
    event["digest"] = digest([other.root, event["report"]])
    other.path.write_text(canonical_json(event))
    with pytest.raises(ValueError, match="solver identity changed"):
        _ = other.scorer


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
