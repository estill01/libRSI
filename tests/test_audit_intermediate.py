"""Infer a diagnostic criterion from support workflow changes, entirely offline."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi import (
    CandidateSnapshot,
    CandidateTrialBatch,
    Constraint,
    DecisionRule,
    Evidence,
    ExperimentEvaluator,
    Guardrail,
    Hypothesis,
    ImprovementRequest,
    InterventionImplementationRequest,
    InterventionSpec,
    Measurement,
    Metric,
    Observation,
    TargetAdmission,
    TargetSnapshot,
    record_from_dict,
)
from librsi.experimental import EvidenceLedger
from librsi.intake import IntakeRequest
from librsi.intake.agent import IntakeAgent
from librsi.intake.store import SQLiteIntakeStore
from librsi.intermediate import Plan, Reading, study
from librsi.resources import Budget, BudgetExceeded, Ledger

from .test_goal_intake import Proposer, adapters, observed


@pytest.fixture(scope="module")
def plan():
    context = observed()
    constraint = Constraint(
        statement="Keep urgent escalations reliable", target=context.snapshot.target
    )
    miss = Metric(metric_id="urgent_miss", role="guardrail", direction="decrease", unit="fraction")
    guard = Guardrail.create(
        guardrail_id="urgent",
        metric=miss,
        semantics="must-satisfy",
        operator="<=",
        threshold=0.01,
        constraint=constraint,
    )
    context = replace(
        context,
        constraints=(constraint,),
        guardrails=(guard,),
        guardrail_measurements={"urgent_miss": 0.01},
    )
    host = adapters(lambda _: context)[0]
    agent = IntakeAgent(Proposer(), (host,), SQLiteIntakeStore())
    try:
        receipt = agent.prepare(
            IntakeRequest(
                "support",
                "Improve answer accuracy without missing urgent escalations",
                adapter_id=host.adapter_id,
            )
        )
    finally:
        agent.close()
    admission = record_from_dict(receipt["prepared"]["admission"])
    assert isinstance(admission, TargetAdmission)
    request = record_from_dict(receipt["prepared"]["request"])
    assert isinstance(request, ImprovementRequest) and not request.apply
    contract = request.contract
    assert admission.evaluation_contract == contract
    assert contract.objectives[0].minimum_effect == 0.05 and contract.guardrails == (guard,)
    return Plan(
        contract=contract,
        risk_policy=request.risk_policy,
        reference_version="blinded-resolution-v1",
        diagnostics=(
            Metric(metric_id="coverage", direction="increase", unit="percent", role="diagnostic"),
            Metric(metric_id="seconds", direction="decrease", unit="seconds", role="diagnostic"),
            Metric(metric_id="words", direction="increase", unit="words", role="diagnostic"),
        ),
        nuisance=("words",),
    )


def _reading(plan, key, *, covered, fast, long, family=None):
    original = plan.contract.baseline.snapshot
    claim = Hypothesis(statement="A matching guide may improve accuracy", target=original.target)
    evidence = Evidence(
        evidence_type="support",
        data={"guide": key},
        subject_refs=(claim.ref,),
        source_refs=(original.ref,),
        target_snapshot=original,
        weight=0.4,
    )
    intervention = InterventionSpec.create(
        intervention_id=key,
        baseline=original,
        kind="prompt.edit",
        specification={"guide": key},
        rationale=("Retrieve an applicable guide",),
        supporting_refs=(claim.ref,),
        evidence=(evidence,),
        expected_effects={"accuracy": "increase"},
        risks=("Missing an escalation",),
        constraints=plan.contract.constraints,
        validation_plan={"repetitions": 2},
        rollback_expectations={"restore": original.revision},
    )
    request = InterventionImplementationRequest.for_intervention(intervention, candidate_id=key)
    snapshot = TargetSnapshot(target=original.target, revision=key, state={"guide": key})
    candidate = CandidateSnapshot.prepared(request=request, snapshot=snapshot)

    def measurements(target, values):
        signal = Observation(
            kind="early.routing", target_snapshot=target, value={"panel": key, "values": values}
        )
        return tuple(
            Measurement(
                metric=m.metric_id,
                metric_ref=m.ref,
                unit=m.unit,
                value=value,
                target_snapshot=target,
                observation_refs=(signal.ref,),
            )
            for m, value in zip(plan.diagnostics, values, strict=True)
        )

    return Reading(
        candidate=candidate,
        family=family or key,
        baseline=measurements(original, (30, 90, 50)),
        proposed=measurements(
            snapshot, (65 if covered else 35, 35 if fast else 80, 150 if long else 60)
        ),
    )


def _direct(plan, reading, *, success, unsafe=False, leaked=(), incomplete=False):
    contract = plan.contract
    baseline = contract.baseline.snapshot
    current = reading.candidate.snapshot
    quality = contract.objectives[0].metric
    urgency = contract.guardrails[0].metric
    judge = ExperimentEvaluator()
    spec = judge.design(
        experiment_id=reading.case_id,
        subject=Hypothesis(statement="Improve response accuracy", target=current.target),
        kind="blinded-support",
        metrics=(quality, urgency),
        decision_rules=(
            DecisionRule(metric=quality.ref, kind="baseline_delta", minimum_effect=0.05),
            DecisionRule(metric=urgency.ref, kind="threshold", operator="<=", threshold=0.01),
        ),
        baseline_snapshot=baseline,
        candidate_snapshot=current,
        repetitions=2,
        inputs=reading.inputs(plan),
    )
    results = []
    for role, snapshot, values in (
        ("baseline", baseline, (0.5, 0.01)),
        ("candidate", current, (0.65 if success else 0.52, 0.04 if unsafe else 0.01)),
    ):
        for index in range(2):
            trial = judge.prepare_trial(
                spec, index=index, role="baseline" if role == "baseline" else "candidate"
            )
            if incomplete and role == "candidate" and index == 0:
                results.append(
                    judge.record_result(
                        spec, trial=trial, disposition="invalid", reason="outcome unavailable"
                    )
                )
                continue
            direct = Observation(
                kind="host.review",
                value={"panel": reading.family, "quality": values},
                target_snapshot=snapshot,
                source_refs=(trial.ref, *leaked),
            )
            measures = tuple(
                Measurement(
                    metric=m.metric_id,
                    metric_ref=m.ref,
                    unit=m.unit,
                    value=value,
                    target_snapshot=snapshot,
                    observation_refs=(direct.ref,),
                )
                for m, value in zip(spec.metrics, values, strict=True)
            )
            results.append(
                judge.record_result(
                    spec,
                    trial=trial,
                    disposition="valid",
                    observations=(direct,),
                    measurements=measures,
                )
            )
    return CandidateTrialBatch.create(
        contract=contract, candidate=reading.candidate, experiment=spec, results=results
    )


def _cohorts(plan, *, overfit=False, size=64):
    def reading(stage, i):
        wins = i % 2 == 1
        fast = (not wins if stage == "final" else wins) if overfit else True
        covered = not wins if overfit and stage != "final" else wins
        return _reading(plan, f"{stage}-{i}", covered=covered, fast=fast, long=wins)

    return dict(
        development=[reading("fit", i) for i in range(4)],
        validation=[reading("check", i) for i in range(4)],
        qualification=[reading("final", i) for i in range(size)],
    )


def _success(reading):
    return int(reading.case_id.split("-")[-1]) % 2 == 1


def test_intake_goal_infers_one_threshold_then_only_reorders_fresh_development(plan):
    cohorts = _cohorts(plan)
    ledger = Ledger(Budget(evaluations=72))
    registry = EvidenceLedger()
    opened = []

    def measure(row):
        proof = registry.to_dict()
        stage = proof["exposures"][-1]["stage"]
        assert set(proof["splits"]) == set(cohorts)
        opened.append(stage)
        if stage == "qualification":
            assert len(proof["seals"][stage]) == 2
        return _direct(plan, row, success=_success(row))

    report = study(plan, **cohorts, direct=measure, ledger=ledger, evidence=registry)
    assert opened == ["development"] * 4 + ["validation"] * 4 + ["qualification"] * 64
    assert ledger.remaining_evaluations == 0
    assert report.disposition == "development-only"
    substituted = replace(report, qualification=report.validation[0])
    assert substituted.disposition == "hold"
    with pytest.raises(PermissionError, match="independently supported"):
        substituted.prioritize(cohorts["validation"], plan=plan, expected_root=substituted.root)
    assert {r.criterion.signal for r in report.development} == {"coverage", "seconds"}
    review = report.qualification
    assert review is not None and review.criterion.signal == "coverage"
    assert review.criterion.minimum_change == 35 and review.criterion.direction == "increase"
    assert review.error.n == 64 and review.error.upper < plan.maximum_error
    assert (
        review.over_always.lower > plan.minimum_skill
        and review.over_never.lower > plan.minimum_skill
    )
    assert review.error.alpha == pytest.approx(plan.alpha / 3)
    assert report.evidence["seals"]["qualification"][1:] == (review.criterion.root,)
    slow = _reading(plan, "fresh-a", covered=False, fast=True, long=True)
    good = _reading(plan, "fresh-b", covered=True, fast=False, long=False)
    other = _reading(plan, "fresh-c", covered=False, fast=False, long=True)
    assert report.prioritize([slow, good, other], plan=plan, expected_root=report.root) == (
        good,
        slow,
        other,
    )
    with pytest.raises(ValueError, match="overlap"):
        report.prioritize([cohorts["qualification"][0]], plan=plan, expected_root=report.root)
    with pytest.raises(ValueError, match="changed study"):
        report.prioritize(
            [slow], plan=replace(plan, reference_version="other"), expected_root=report.root
        )


def test_fast_responses_overfit_then_fail_without_selecting_another_rule_on_holdout(plan):
    cohorts = _cohorts(plan, overfit=True)
    evidence = EvidenceLedger()
    ledger = Ledger(Budget(evaluations=72))
    report = study(
        plan,
        **cohorts,
        direct=lambda row: _direct(plan, row, success=_success(row)),
        ledger=ledger,
        evidence=evidence,
    )
    assert len(report.validation) == 1 and report.validation[0].error.mean == 0
    held = report.qualification
    assert held is not None and held.criterion == report.validation[0].criterion
    assert held.criterion.signal == "seconds" and held.criterion.direction == "decrease"
    assert held.criterion.minimum_change == 55
    # Coverage would classify every final case correctly. It cannot replace the
    # apparently successful speed rule after the separate outcomes are opened.
    assert all(
        (row.changes(plan)["coverage"] >= 35) == _success(row) for row in cohorts["qualification"]
    )
    assert held.error.mean == 1 and held.over_never.upper < 0 and held.over_always.upper < 0
    assert len(held.false_alarms) == len(held.missed) == 32
    assert report.disposition == "hold"
    with pytest.raises(PermissionError, match="independently supported"):
        report.prioritize(cohorts["validation"], plan=plan, expected_root=report.root)
    restored = EvidenceLedger.from_dict(report.evidence)
    with pytest.raises(ValueError, match="already opened"):
        study(
            plan,
            **cohorts,
            direct=lambda _: pytest.fail("repeated access"),
            ledger=ledger,
            evidence=restored,
        )


def test_one_urgent_miss_vetoes_a_predictor_with_good_aggregate_skill(plan):
    cohorts = _cohorts(plan)
    report = study(
        plan,
        **cohorts,
        ledger=Ledger(Budget(evaluations=72)),
        evidence=EvidenceLedger(),
        direct=lambda row: _direct(
            plan, row, success=_success(row), unsafe=row.case_id == "final-1"
        ),
    )
    held = report.qualification
    assert held is not None and held.error.upper < plan.maximum_error
    assert min(held.over_never.lower, held.over_always.lower) > plan.minimum_skill
    assert held.false_alarms == held.unsafe == ("final-1",)
    assert report.disposition == "hold"


def test_repeated_variants_in_two_groups_cannot_manufacture_predictive_confidence(plan):
    cohorts = _cohorts(plan, size=12)
    cohorts["qualification"] = [
        replace(row, family=f"team-{i % 2}") for i, row in enumerate(cohorts["qualification"])
    ]
    report = study(
        plan,
        **cohorts,
        direct=lambda row: _direct(plan, row, success=_success(row)),
        ledger=Ledger(Budget(evaluations=20)),
        evidence=EvidenceLedger(),
    )
    held = report.qualification
    assert held is not None and held.error.n == held.over_never.n == 2
    assert held.error.mean == 0 and held.error.upper > plan.maximum_error
    assert held.over_always.mean == held.over_never.mean == 0.5
    assert report.disposition == "hold"


@pytest.mark.parametrize("overlap", ["family", "renamed", "issued", "observations"])
def test_cross_stage_overlap_is_rejected_before_direct_labels_are_read(plan, overlap):
    cohorts = _cohorts(plan, size=4)
    early = cohorts["development"][0]
    final = cohorts["qualification"][0]
    if overlap == "family":
        duplicate = replace(final, family=early.family)
    elif overlap == "observations":
        duplicate = replace(final, baseline=early.baseline)
    elif overlap == "renamed":
        # Preserve the state under a different candidate id and a new snapshot.
        snapshot = replace(final.candidate.snapshot, state=early.payload)
        clone = CandidateSnapshot.prepared(request=final.candidate.request, snapshot=snapshot)
        duplicate = replace(
            final,
            candidate=clone,
            proposed=tuple(replace(m, target_snapshot=snapshot) for m in final.proposed),
        )
    else:
        duplicate = early
    cohorts["qualification"][0] = duplicate
    registry = EvidenceLedger()
    ledger = Ledger(Budget())
    with pytest.raises(ValueError, match="overlap"):
        study(
            plan,
            **cohorts,
            direct=lambda _: pytest.fail("opened a label"),
            ledger=ledger,
            evidence=registry,
        )
    assert not registry.exposures and ledger.usage["evaluations"] == 0


def test_validation_and_budget_guards_keep_unavailable_holdouts_closed(plan):
    cohorts = _cohorts(plan, size=4)
    registry = EvidenceLedger()
    ledger = Ledger(Budget(evaluations=8))

    def misleading(row):
        assert not row.case_id.startswith("final")
        success = _success(row)
        return _direct(
            plan, row, success=not success if row.case_id.startswith("check") else success
        )

    report = study(plan, **cohorts, direct=misleading, ledger=ledger, evidence=registry)
    assert report.disposition == "no-proposal" and report.validation[0].error.mean == 1
    assert report.qualification is None and "qualification" not in report.references
    assert [entry.stage for entry in registry.exposures] == ["development", "validation"]
    registry = EvidenceLedger()
    ledger = Ledger(Budget(evaluations=11))
    with pytest.raises(BudgetExceeded):
        study(
            plan,
            **cohorts,
            direct=lambda row: _direct(plan, row, success=_success(row)),
            ledger=ledger,
            evidence=registry,
        )
    assert ledger.usage["evaluations"] == 8
    assert [entry.stage for entry in registry.exposures] == ["development", "validation"]


def test_direct_goal_and_diagnostics_cannot_be_rebound_or_inferred_from_labels(plan):
    cohorts = _cohorts(plan, size=4)
    row = cohorts["development"][0]
    alias = replace(plan.diagnostics[0], metric_id="ACCURACY")
    with pytest.raises(ValueError, match="distinct from direct"):
        replace(plan, diagnostics=(alias, *plan.diagnostics[1:]))
    with pytest.raises(ValueError, match="diagnostics"):
        replace(plan, diagnostics=(plan.contract.objectives[0].metric,))
    stale = replace(row, proposed=(replace(row.proposed[0], unit="seconds"), *row.proposed[1:]))
    with pytest.raises(ValueError, match="diagnostic"):
        stale.changes(plan)
    # The direct batch commits the pre-outcome readings. Changing a number
    # after measurement breaks the binding even for the same candidate.
    changed = replace(row, proposed=(replace(row.proposed[0], value=99), *row.proposed[1:]))
    ledger = Ledger(Budget())
    registry = EvidenceLedger()
    with pytest.raises(ValueError, match="direct trial evidence"):
        study(
            plan,
            **cohorts,
            direct=lambda _: _direct(plan, changed, success=True),
            ledger=ledger,
            evidence=registry,
        )
    assert ledger.usage["evaluations"] == 1 and len(registry.exposures) == 1


def test_measurement_protocol_changes_and_feedback_from_the_signal_are_rejected(plan):
    cohorts = _cohorts(plan, size=4)
    row = cohorts["development"][0]
    old = replace(plan, reference_version="unblinded-review-v0")
    with pytest.raises(ValueError, match="direct trial evidence"):
        study(
            plan,
            **cohorts,
            ledger=Ledger(Budget()),
            evidence=EvidenceLedger(),
            direct=lambda r: _direct(old, r, success=True),
        )
    with pytest.raises(ValueError, match="reuse the diagnostic"):
        study(
            plan,
            **cohorts,
            ledger=Ledger(Budget()),
            evidence=EvidenceLedger(),
            direct=lambda r: _direct(
                plan, r, success=True, leaked=row.proposed[0].observation_refs
            ),
        )
    with pytest.raises(ValueError, match="separate early observations"):
        replace(row, baseline=row.proposed)


def test_incomplete_goal_evidence_cannot_be_dropped_from_the_screen(plan):
    cohorts = _cohorts(plan, size=4)
    report = study(
        plan,
        **cohorts,
        ledger=Ledger(Budget()),
        evidence=EvidenceLedger(),
        direct=lambda row: _direct(
            plan, row, success=_success(row), incomplete=row.case_id == "check-0"
        ),
    )
    # The missing outcome occurs on a predicted loss. Counting it as an ordinary
    # negative would make the validation accuracy look perfect.
    assert report.validation[0].inconclusive == ("check-0",)
    assert report.disposition == "no-proposal" and report.qualification is None
    assert "qualification" not in report.references
