"""Attempt prices must leave room for each promised retry and survive replay."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal, Inexact, Rounded, localcontext
from pathlib import Path

import pytest

from librsi import (
    ImprovementBudget,
    ImprovementRequest,
    ImprovementWorkflow,
    RunBudget,
    RunState,
    cycle_request_from_action,
    deserialize_record,
    make_cycle_failure,
    make_cycle_result,
    serialize_record,
)
from librsi.protocol.controller import _within_limits
from tests.block14_support import comparison_context
from tests.block15_support import cycle_proposal, improvement_request
from tests.block20_support import controller, target_admission, workflow_cases


@pytest.mark.parametrize(
    ("cap", "price"), [(0.3, 0.1), (1.1, 0.36666666666666664), (10, 3.333333333333333)]
)
def test_three_full_quotes_fit_and_survive_each_retry(cap, price):
    context = comparison_context()
    request = improvement_request(context, max_resource_units=cap, max_retries=2)
    options = {"current_snapshot": context.baseline_snapshot}
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        step = ImprovementWorkflow().start(request, **options)
    for index in (1, 2, 3):
        state = deserialize_record(serialize_record(step.progress.state))
        assert isinstance(state, RunState)
        workflow = ImprovementWorkflow()
        progress = workflow.resume(request, state, **options).progress
        assert progress.state.status == "waiting"
        (action,) = progress.state.pending_actions
        assert action.attempt == index
        assert action.budget_reservation == {"units": price}
        assert cycle_request_from_action(action).resource_units_per_attempt == price
        if index < 3:
            response = make_cycle_failure(
                action=action, message="interrupted", resource_units=price
            )
        else:
            proposal = cycle_proposal(action, context=context, accepted=True)
            response = make_cycle_result(action=action, proposal=proposal, resource_units=price)
        step = workflow.submit(progress, response, **options)
    result = step.progress.result
    assert result is not None and result.budget_usage["retries"] == 2
    total = Decimal(str(price)) * 3
    assert result.settled_state.exact_resource_usage["units"] == total <= Decimal(str(cap))
    assert result.budget_usage["resource_units"] == float(total)
    assert workflow.resume(request, step.progress.state, **options).progress.result == result


def test_prior_quoted_attempt_remains_identifiable_and_replayable():
    context = comparison_context()
    q = improvement_request(context, max_resource_units=10, max_retries=2)
    previous = replace(q.budget, allocation_version=1)
    assert previous.root == "b93f55ae2a503c929692520941bc7894a7bc282d615ee161b79dd9fb61ecc7d6"
    assert "allocation_version" not in previous.to_dict()["data"]
    assert deserialize_record(serialize_record(previous)) == previous
    old = replace(q, budget=previous, lineage=(*q.lineage[:-1], previous.ref))
    assert (
        old.root == "452833a260f3dd4be5f9bf8e29a4afd52f063c042be237405cae1a5129247dca"
        and q.root != old.root
    )
    workflow = ImprovementWorkflow()
    step = workflow.start(old, current_snapshot=context.baseline_snapshot)
    prior = step.progress.state.pending_actions[0]
    assert prior.root == "bdd5486099b236c61b89a905c26f632926658faf146e0f9140b3fb858e9f6dee"
    assert (
        workflow.resume(
            old, step.progress.state, current_snapshot=context.baseline_snapshot
        ).progress
        == step.progress
    )
    with pytest.raises(ValueError):
        workflow.resume(q, step.progress.state, current_snapshot=context.baseline_snapshot)
    with pytest.raises(ValueError):
        replace(previous, allocation_version=True)


def test_managed_provider_cannot_round_its_claim_down_to_match_the_authorized_cap():
    context = comparison_context()
    cap = 2**53
    q = improvement_request(context, max_resource_units=cap, max_retries=0)
    opts = {"current_snapshot": context.baseline_snapshot}
    w = ImprovementWorkflow()
    progress = w.start(q, **opts).progress

    class Provider:
        def resource_claim(self, _action):
            return cap + 1

        def improve_cycle(self, _action):
            raise AssertionError("effect before confirming the price")

    with pytest.raises(ValueError, match="per-attempt cap"):
        w.run_managed(progress, provider=Provider(), current_snapshot=context.baseline_snapshot)
    action = progress.state.pending_actions[0]
    with pytest.raises(ValueError, match="allowance"):
        make_cycle_failure(action=action, message="wrong", resource_units=cap + 1)


def test_controller_checks_distinct_large_amounts_before_creating_a_run(tmp_path: Path):
    fixture = next(row for row in workflow_cases() if row.command == "improve")
    cap = 2**53
    q = fixture.request
    assert isinstance(q, ImprovementRequest)
    large = replace(q.budget, max_resource_units=cap + 1)
    q = replace(q, budget=large, lineage=(*q.lineage[:-1], large.ref))
    admission = replace(
        fixture.admission, resource_limits=dict(fixture.admission.resource_limits, units=cap)
    )
    host = controller(tmp_path / "admit")
    try:
        host.submit_target(admission)
        with pytest.raises(ValueError, match="exceeds"):
            host.start(q, admission_id=admission.admission_id)
        assert host.runtime_store.load(q.canonical_run().run_id) is None
        assert large.max_resource_units == cap + 1
        sufficient = replace(
            admission,
            admission_id="larger",
            resource_limits=dict(admission.resource_limits, units=cap + 1),
        )
        host.submit_target(sufficient)
        host.start(q, admission_id=sufficient.admission_id)
        state = host.runtime_store.resume(q.canonical_run().run_id)
        assert state is not None and state.run.budget.resource_limits["units"] == cap + 1
    finally:
        host.close()


def test_resource_names_cannot_mask_a_limit():
    owner = target_admission()
    with pytest.raises(ValueError, match="exceeds"):
        _within_limits(RunBudget(max_actions=101, resource_limits={"max_actions": 1}), owner)
    with pytest.raises(ValueError, match="duplicate"):
        replace(owner, resource_limits={**owner.resource_limits, " units ": 10})
    with pytest.raises(ValueError, match="representable"):
        ImprovementBudget(max_resource_units=5e-324, max_retries=1)


def test_second_cycle_takes_its_remainder_from_real_charges():
    context = comparison_context()
    request = improvement_request(context, max_resource_units=0.8, max_retries=0, patience=3)
    snapshot = context.baseline_snapshot
    w = ImprovementWorkflow()
    initial = w.start(request, current_snapshot=snapshot).progress
    (action,) = initial.state.pending_actions
    first = make_cycle_result(
        action=action,
        proposal=cycle_proposal(action, context=context, accepted=False),
        resource_units=0.1,
    )
    more = w.submit(initial, first, current_snapshot=snapshot).progress
    resume = w.resume(request, more.state, current_snapshot=snapshot).progress
    (next_action,) = resume.state.pending_actions
    # Raw float subtraction here gives 0.7000000000000001, which cannot fit.
    assert next_action.budget_reservation == {"units": 0.7}
    final = make_cycle_result(
        action=next_action,
        proposal=cycle_proposal(next_action, context=context, accepted=False),
        resource_units=0.7,
    )
    settled = w.submit(resume, final, current_snapshot=snapshot).progress
    assert settled.result is not None
    assert settled.result.stop_reason == "resource budget exhausted"
    assert settled.result.budget_usage["resource_units"] == 0.8
    assert settled.state.exact_resource_usage["units"] == Decimal(".8")


def test_decimal_exponent_does_not_grant_extra_units_at_admission():
    # The nearest binary64 value happens to be 905,969,664 units higher.
    admission = target_admission()
    owner = replace(admission, resource_limits=dict(admission.resource_limits, units=1e25))
    _within_limits(RunBudget(resource_limits={"units": 10**25}), owner)
    with pytest.raises(ValueError, match="exceeds"):
        _within_limits(RunBudget(resource_limits={"units": 10**25 + 1}), owner)
    assert owner.resource_limits["units"] == 10**25
