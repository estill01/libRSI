"""Measurement development is separate from the objective and final authority."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from librsi.evaluators import EvaluatorPlan, Proxy, ReferenceCase, develop_evaluator, evaluate_proxy
from librsi.experimental import EvidenceLedger
from librsi.objectives import Objective
from librsi.resources import Budget, BudgetExceeded, Ledger

GOAL = Objective(
    maximize="useful",
    minimize="effort",
    constraints=("latency <= 1",),
    description="Provide useful answers efficiently",
)
PLAN = EvaluatorPlan(GOAL, "useful", "external-labels-v1", nuisance_signals=("length",))
OLD = Proxy("quantity", {"length": 1})


def _cases(prefix, count=64, *, misleading=False):
    rows = []
    for i in range(count):
        reference = float(i % 2)
        signals = {
            "length": reference if misleading else 1 - reference,
            "outcome_predictor": 0.25 + 0.5 * (reference if not misleading else 1 - reference),
            "noise": (i // 2) % 2,
        }
        rows.append(
            ReferenceCase(
                f"{prefix}-{i}",
                {"item": f"{prefix}-{i}"},
                signals,
                reference,
                f"{prefix}-cluster-{i // 2}",
            )
        )
    return rows


def _study(**changes):
    defaults = {
        "plan": PLAN,
        "incumbent": OLD,
        "development": _cases("past", 8),
        "validation": _cases("next", 8),
        "qualification": _cases("new"),
        "ledger": Ledger(Budget()),
    }
    return develop_evaluator(**(defaults | changes))


def test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases():
    ledger = Ledger(Budget())
    evidence = EvidenceLedger()
    result = _study(ledger=ledger, evidence=evidence, alternatives=[replace(OLD, name="renamed")])
    assert result.disposition == "qualified"
    assert result.active == result.proposed and result.active != OLD
    assert "length" not in result.active.weights
    assert not any(item.name == "renamed" for item in result.candidates)
    assert result.improvement.n == 32 and result.improvement.lower > PLAN.minimum_gain
    assert result.improvement.method == "hoeffding"
    assert result.qualification[0].predictive_skill < 0
    assert result.qualification[1].predictive_skill == pytest.approx(1)
    assert result.qualification[0].disagreement == 1 and result.qualification[1].disagreement == 0
    assert result.qualification[0].calibration_error == 1
    assert result.qualification[1].calibration_error == pytest.approx(0)
    assert result.qualification[0].sensitivity == 1
    assert {issue.finding for issue in result.qualification[0].counterexamples} == {
        "nuisance-exploit",
        "reference-error",
    }
    assert not result.qualification[1].counterexamples
    assert ledger.usage["evaluations"] == 4 + len(result.candidates) + 2
    serialized = json.loads(json.dumps(result.to_dict()))
    restored = EvidenceLedger.from_dict(serialized["evidence"])
    assert [entry.stage for entry in restored.exposures] == [
        "development",
        "validation",
        "qualification",
    ]
    assert serialized["active"] == result.active.root
    changed = _cases("new")
    changed[-1] = replace(changed[-1], outcome=0)
    with pytest.raises(ValueError, match="sealed"):
        _study(evidence=restored, qualification=changed)


def test_failed_qualification_keeps_incumbent_and_does_not_rerank():
    valid = _study()
    study = _study(qualification=_cases("independent", misleading=True))
    assert study.proposed == valid.proposed
    assert study.disposition == "qualification-failed" and study.active == OLD
    assert study.improvement.upper < PLAN.minimum_gain
    assert len(study.qualification) == 2
    weak = _study(qualification=_cases("too-few", 4))
    assert weak.improvement.mean == pytest.approx(1)
    assert weak.disposition == "qualification-failed"


def test_no_valid_challenger_skips_qualification():
    result = _study(incumbent=Proxy("accurate", {"outcome_predictor": 2}, -0.5))
    assert result.disposition == "insufficient-validation"
    assert result.improvement is None and result.qualification == ()
    assert result.to_dict()["proposed"] is None
    assert all(r["stage"] != "qualification" for r in result.evidence["exposures"])


def test_protected_metrics_cannot_be_proxy_qualified_or_silently_redefined():
    result = _study()
    signals = {"length": 0, "outcome_predictor": 0.75, "noise": 0}
    measured = {"effort": 0.4, "latency": 2}
    estimated = result.measure(plan=PLAN, signals=signals, direct=measured)
    assert estimated["useful"] == pytest.approx(1)
    assert PLAN.objective.violations(estimated) == ("latency",)
    assert (
        result.measure(plan=PLAN, signals=signals, direct={**measured, "useful": 0.3})["useful"]
        == 0.3
    )
    with pytest.raises(ValueError, match="missing objective"):
        result.measure(plan=PLAN, signals=signals, direct=measured, qualification=True)
    with pytest.raises(TypeError):
        result.measure(plan=PLAN, signals=signals, direct=measured, qualification="False")
    altered = replace(PLAN, objective=replace(GOAL, constraints=["useful >= 0.6"]))
    with pytest.raises(ValueError, match="changed"):
        result.measure(plan=altered, signals=signals, direct=measured)
    protected = _study(plan=altered)
    with pytest.raises(ValueError, match="missing objective"):
        protected.measure(plan=altered, signals=signals, direct=measured)


def test_inadequate_information_or_overlap_rejects_before_fit():
    ledger = Ledger(Budget())
    wrong = _cases("a", 6)
    wrong[0] = replace(wrong[0], family="new-cluster-1")
    with pytest.raises(ValueError, match="overlap"):
        _study(ledger=ledger, validation=wrong)
    assert ledger.usage["evaluations"] == 0
    with pytest.raises(ValueError, match="independent"):
        _study(validation=_cases("b", 2))
    wrong[0] = replace(wrong[0], family=None, signals={"length": 0})
    with pytest.raises(ValueError, match="same signals"):
        _study(development=wrong)
    with pytest.raises(ValueError, match="available signals"):
        _study(plan=replace(PLAN, nuisance_signals=("absent",)))
    with pytest.raises(BudgetExceeded):
        _study(ledger=Ledger(Budget(evaluations=1)))


def test_external_review_and_preconditions():
    cases = _cases("a", 4)
    with pytest.raises(ValueError):
        ReferenceCase("x", "input", {}, 0)
    with pytest.raises(ValueError):
        replace(cases[0], outcome=2)
    with pytest.raises(ValueError):
        replace(PLAN, minimum_gain=0)
    with pytest.raises(ValueError):
        replace(PLAN, metric="invented")
    with pytest.raises(ValueError):
        replace(PLAN, nuisance_signals="length")
    with pytest.raises(ValueError):
        OLD.predict({})
    with pytest.raises(ValueError):
        evaluate_proxy(OLD, [], plan=PLAN)
    with pytest.raises(ValueError, match="nuisance"):
        evaluate_proxy(OLD, cases, plan=replace(PLAN, nuisance_signals=("missing",)))
    assert evaluate_proxy(OLD, cases[:1], plan=PLAN).predictive_skill is None
    only = [replace(row, signals={"length": row.signals["length"]}) for row in cases]
    assert _study(development=only).disposition == "insufficient-validation"
