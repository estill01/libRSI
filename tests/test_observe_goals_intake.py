"""Thresholds and implied durations must come from the host's measured contract."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi import (
    CapabilityBinding,
    Constraint,
    Guardrail,
    ImprovementRequest,
    Metric,
    TargetRef,
    TargetSnapshot,
    record_from_dict,
)
from librsi.intake import (
    GroundedIntake,
    IntakeAdapter,
    IntakeAgent,
    IntakeContext,
    IntakeMetric,
    IntakeRequest,
    SQLiteIntakeStore,
)


def _host(name="accuracy", *, unit="fraction", operator=">=", threshold=0.98):
    target = TargetRef(target_id="screen", kind="procedure")
    snapshot = TargetSnapshot(target=target, revision="initial", state={"index": 0})
    constraint = Constraint(target=target, statement="Keep the registered minimum quality")
    guard = Guardrail.create(
        guardrail_id="quality",
        semantics="must-satisfy",
        constraint=constraint,
        operator=operator,
        threshold=threshold,
        metric=Metric(metric_id=name, unit=unit, role="guardrail", direction="increase"),
    )
    return IntakeContext(
        snapshot=snapshot,
        metrics=(
            IntakeMetric(
                Metric(metric_id="cost", unit="probes", direction="decrease"), 8, 1, "Search work"
            ),
        ),
        alternatives={"Sample": {"index": 1}, "Cache": {"index": 2}},
        constraints=(constraint,),
        guardrails=(guard,),
        guardrail_measurements={name: 1},
    )


def _prepare(context, goal):
    adapter = IntakeAdapter(
        "classify",
        "Classification workflow using batch processing",
        lambda _: context,
        (
            CapabilityBinding(
                action_kind="improvement-cycle", family="reasoner", posture="external"
            ),
        ),
        workflows=("improvement",),
    )
    agent = IntakeAgent(GroundedIntake(), (adapter,), SQLiteIntakeStore())
    try:
        return agent.prepare(IntakeRequest("ask", goal))
    finally:
        agent.close()


_START = "Reduce the cost of my classification workflow while maintaining at least "


def test_percentage_constraints_preserve_registered_floor_and_direction():
    ctx = _host()
    for wording in ("98% accuracy.", "97.5 percent accuracy"):
        result = _prepare(ctx, _START + wording)
        request = record_from_dict(result["prepared"]["request"])
        assert isinstance(request, ImprovementRequest)
        assert request.contract.guardrails == ctx.guardrails
        assert request.contract.constraints == ctx.constraints
        assert request.contract.objectives[0].metric.metric_id == "cost"
        assert not request.apply
    for end in (
        "98.00001% accuracy",
        "98% accuracy on downloads",
        "98% accuracy and deploy",
        "98% speed",
        "0% accuracy",
        "98% accuracy while keeping at least 97% accuracy",
    ):
        blocked = _prepare(ctx, _START + end)["result"]
        assert blocked["questions"] and blocked["run_id"] is None


@pytest.mark.parametrize(
    "context",
    [
        _host(operator="<="),
        _host(unit="percent"),
        _host("precision"),
        replace(_host(), guardrail_measurements={}),
    ],
)
def test_unregistered_constraint_does_not_create_a_new_contract(context):
    receipt = _prepare(context, _START + "98% accuracy")
    assert "guardrail" in receipt["result"]["questions"][0]
    assert "prepared" not in receipt


def test_faster_requires_a_registered_duration_and_preserves_extra_constraints():
    ctx = _host()
    goal = "Investigate whether this application's batch processing can be made faster"
    for unit in ("ms", "dollars"):
        metric = Metric(metric_id="processing_time", unit=unit, direction="decrease")
        live = replace(ctx, metrics=(IntakeMetric(metric, 8, 1, "Batch time"),))
        result = _prepare(live, goal)
        if unit == "ms":
            request = record_from_dict(result["prepared"]["request"])
            assert isinstance(request, ImprovementRequest)
            assert request.contract.objectives[0].metric == metric and not request.apply
        else:
            assert "duration" in result["result"]["questions"][0]
        unclear = _prepare(live, goal + " without increasing its memory requirements.")
        assert "guardrail" in unclear["result"]["questions"][0]
