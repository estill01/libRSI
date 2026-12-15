"""Read old native meter receipts exactly while enforcing today's admission rules."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal, Inexact, Rounded, localcontext
from pathlib import Path

import pytest

from librsi import (
    Action,
    ActionResult,
    ApplicationGovernanceRequirement,
    CapabilityBinding,
    Event,
    Goal,
    ImprovementWorkflow,
    Outcome,
    RSITransitionError,
    Run,
    RunBudget,
    RuntimeEngine,
    RuntimeFailure,
    SQLiteRuntimeStore,
    TargetAdmission,
    Transition,
    make_cycle_failure,
    serialize_record,
)
from librsi.identity import digest
from librsi.improvement.actions import validate_cycle_action_result
from librsi.protocol.controller import _within_limits
from tests.block13_support import intent_context
from tests.block14_support import comparison_context
from tests.block15_support import improvement_request

# SHA-256 of each complete ordered list of canonical transition strings
# recorded with the original v1 SQLite writer, before 65c6a2c.
V1 = {
    "cap": "daae13e20bb0127a21bbf69881a18b04a7d48e9a78921875fc939ea64a4db5c7",
    "large_exact": "3ff64ec43c554da5d75f3c34d4eb60790054878a5e4278a1aba6c05e68813be5",
    "large_limit": "c1f2e456f5ae3db851177669922957568198af6df04d84496872c6138ee244d3",
    "large_sum": "d0bcdd6d50d2a66364522e70db0d9061b9c343993bb527e810a5a65a0a5a861d",
    "mixed": "b7017af12157ce8036fa32bd630d161da33571ac41057ce74746891de53d6b60",
    "normal": "49049419038e70322b46c50d2641bed9ae22fb2c26842e8bb07bc248fd8d0c47",
    "original-rounded": "20179ed1d09e0739011383746723582e03c6c1542552ce2078ca655db0cf709b",
    "overrun": "9615f325ee1bc277e3e10b134f53a31d3b07f362380b91cbc687fbda531b6bd4",
    "subtle": "b53eca35c4741a81d2e42ec27dc926a2b109152945285b197549b183eb2b92da",
}


def _install(path: Path, trace: list[Transition]) -> None:
    """Install authenticated old rows directly, bypassing current admission."""
    run = trace[0].next_state.run
    assert digest([serialize_record(t) for t in trace]) == V1[run.run_id]
    with SQLiteRuntimeStore(path):
        pass
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "INSERT INTO runtime_runs VALUES (?,?,?)",
            (run.run_id, run.root, serialize_record(run)),
        )
        for item in trace:
            event, state = item.event, item.next_state
            db.execute(
                "INSERT INTO runtime_events VALUES (?,?,?,?)",
                (run.run_id, event.sequence, event.root, serialize_record(event)),
            )
            db.execute(
                "INSERT INTO runtime_states VALUES (?,?,?,?)",
                (state.root, run.run_id, state.sequence, serialize_record(state)),
            )
            db.execute(
                "INSERT INTO runtime_transitions VALUES (?,?,?,?,?,?,?)",
                (
                    item.root,
                    run.run_id,
                    event.sequence,
                    event.root,
                    item.prior_state.root if item.prior_state else None,
                    state.root,
                    serialize_record(item),
                ),
            )
        last = trace[-1]
        db.execute(
            "INSERT INTO runtime_current VALUES (?,?,?,?)",
            (run.run_id, last.next_state.root, last.event.sequence, last.root),
        )


def _run(case: str, limit: float | None) -> Run:
    return Run(
        run_id=case,
        intent=Goal(statement="measure").ref,
        budget=RunBudget(resource_limits={} if limit is None else {"units": limit}),
    )


def _action(run: Run, index: int, price: float) -> Action:
    return Action(
        run=run.ref,
        kind="sample",
        action_id=f"a{index}",
        budget_reservation={"units": price},
    )


def _original_trace(run: Run, prices: tuple[float, ...]) -> list[Transition]:
    start = RuntimeEngine.start(run)
    assert start.transition
    trace = [start.transition]
    usage: dict[str, float] = {}
    for index, price in enumerate(prices):
        action = _action(run, index, float(price))
        prior = trace[-1].next_state
        sent = Event(
            run=run.ref,
            kind="action_requested",
            sequence=prior.sequence + 1,
            previous_event=prior.last_event,
            action=action,
            emitted_actions=(action,),
        )
        waiting = replace(
            prior,
            sequence=sent.sequence,
            last_event=sent.ref,
            status="waiting",
            actions=(*prior.actions, action),
            action_count=index + 1,
            pending_actions=(action,),
        )
        trace.append(Transition(prior_state=prior.ref, event=sent, next_state=waiting))
        result = ActionResult(
            action=action, disposition="succeeded", resource_usage={"units": float(price)}
        )
        receipt = Event(
            run=run.ref,
            kind="action_succeeded",
            sequence=sent.sequence + 1,
            previous_event=sent.ref,
            result=result,
        )
        usage["units"] = usage.get("units", 0.0) + float(price)
        paid = replace(
            waiting,
            sequence=receipt.sequence,
            last_event=receipt.ref,
            status="active",
            pending_actions=(),
            results=(*prior.results, result),
            resource_usage=usage,
        )
        trace.append(Transition(prior_state=waiting.ref, event=receipt, next_state=paid))
    return trace


@pytest.mark.parametrize(
    ("case", "limit", "prices"),
    [
        ("normal", 1.0, (0.1, 0.2)),
        ("large_limit", float(2**54), (1,)),
        ("large_exact", None, (2**53 + 2,)),
        ("large_sum", None, (2**53, 2)),
        ("original-rounded", None, (2**53, 1)),
        ("mixed", None, (10**17, 100, 0.3)),
        ("subtle", None, (1e23, 0.1)),
    ],
)
def test_original_v1_prefix_resumes_exactly_and_accepts_a_current_append(
    tmp_path: Path, case: str, limit: float | None, prices: tuple[float, ...]
) -> None:
    path = tmp_path / "prior.sqlite"
    run = _run(case, limit)
    trace = _original_trace(run, prices)
    _install(path, trace)
    expected = sum((Decimal(str(price)) for price in prices), Decimal())
    with SQLiteRuntimeStore(path, compress=True) as store:
        resumed = store.resume(case)
        assert resumed and resumed == trace[-1].next_state
        assert resumed.exact_resource_usage["units"] == expected
        assert store.append(trace[-1]) == resumed
        assert store.transitions(case) == tuple(trace)
        sent = RuntimeEngine.request(resumed, _action(run, len(prices), 0))
        assert sent.transition and sent.transition.prior_state == resumed.ref
        assert store.append(sent.transition) == sent.state
    with SQLiteRuntimeStore(path) as reopened:
        assert reopened.resume(case) == sent.state
        assert reopened.transitions(case) == (*trace, sent.transition)


def test_historical_binary_summary_never_grants_an_overrun_on_resume(tmp_path: Path) -> None:
    path = tmp_path / "overrun.sqlite"
    trace = _original_trace(_run("overrun", float(2**53)), (2**53, 1))
    _install(path, trace)
    with SQLiteRuntimeStore(path) as store:
        with pytest.raises(RSITransitionError, match="resource budget"):
            store.resume("overrun")
        with pytest.raises(RSITransitionError, match="resource budget"):
            store.append(trace[-1])


def _refusal(limit: float = 0.3) -> list[Transition]:
    run = _run("cap", limit)
    start = RuntimeEngine.start(run)
    action = _action(run, 0, 0.2)
    sent = RuntimeEngine.request(start.state, action)
    assert start.transition and sent.transition
    failure = RuntimeFailure(classification="transient", message="off", retryable=True)
    result = ActionResult(
        action=action, disposition="failed", resource_usage={"units": 0.1}, failure=failure
    )
    reason = RuntimeFailure(
        classification="budget-exhausted",
        message="runtime resource budget prevents retry",
        details={"reserved": {"units": 0.1 + 0.2}, "limits": run.budget.resource_limits},
    )
    outcome = Outcome(
        intent=run.intent,
        status="failed",
        unresolved=(reason.message,),
        lineage=(result.ref, reason.ref),
    )
    event = Event(
        run=run.ref,
        sequence=2,
        previous_event=sent.state.last_event,
        kind="action_failed",
        result=result,
        failure=reason,
        outcome=outcome,
    )
    stopped = replace(
        sent.state,
        sequence=2,
        last_event=event.ref,
        status="failed",
        results=(result,),
        failures=(failure, reason),
        resource_usage=result.resource_usage,
        pending_actions=(),
        outcome=outcome,
    )
    return [
        start.transition,
        sent.transition,
        Transition(prior_state=sent.state.ref, event=event, next_state=stopped),
    ]


def test_terminal_v1_rounding_refusal_can_only_replay_the_original_stop(tmp_path: Path) -> None:
    path = tmp_path / "refusal.sqlite"
    trace = _refusal()
    _install(path, trace)
    run = trace[0].next_state.run
    with SQLiteRuntimeStore(path) as store:
        stopped = store.resume("cap")
        assert stopped and stopped.status == "failed" and not stopped.pending_actions
        assert store.transitions("cap") == tuple(trace)
        assert RuntimeEngine.replay(run, store.events("cap")) == stopped
        with pytest.raises(RSITransitionError, match="terminal"):
            RuntimeEngine.request(stopped, _action(run, 1, 0))
    with SQLiteRuntimeStore(tmp_path / "today.sqlite") as store:
        store.append(trace[0])
        pending = store.append(trace[1])
        with pytest.raises(RSITransitionError):
            store.append(trace[-1])
        result = trace[-1].event.result
        assert result
        retry = RuntimeEngine.submit(pending, result)
        assert retry.transition and store.append(retry.transition).pending_actions[0].attempt == 2
    events = [item.event for item in trace]
    with pytest.raises(RSITransitionError):
        RuntimeEngine.replay(run, [*events[:2], replace(events[2], metadata={"modified": True})])
    affordable = _refusal(1.0)
    with pytest.raises(RSITransitionError):
        RuntimeEngine.replay(affordable[0].next_state.run, [item.event for item in affordable])


@pytest.mark.parametrize(
    ("prices", "limit"),
    [
        ((10**17, 100, 0.3), 10**17 + 101),
        ((10**23, 0.1), 10**23 + 1),
        ((2**53, 2), 2**53 + 2),
    ],
)
def test_modern_mixed_invoices_preserve_exact_remainder_across_restart(
    tmp_path: Path, prices: tuple[float, ...], limit: int
) -> None:
    path = tmp_path / "current.sqlite"
    run = _run("typed", limit)
    expected = sum((Decimal(str(value)) for value in prices), Decimal())
    remaining = Decimal(limit) - expected
    with localcontext() as ctx, SQLiteRuntimeStore(path, compress=True) as store:
        ctx.prec = 2
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        start = RuntimeEngine.start(run)
        assert start.transition
        state = store.append(start.transition)
        for index, price in enumerate(prices):
            action = _action(run, index, price)
            sent = RuntimeEngine.request(state, action)
            assert sent.transition
            waiting = store.append(sent.transition)
            result = ActionResult(
                action=action, disposition="succeeded", resource_usage={"units": price}
            )
            settled = RuntimeEngine.submit(waiting, result)
            assert settled.transition
            state = store.append(settled.transition)
        assert state.exact_resource_usage["units"] == expected
    with SQLiteRuntimeStore(path) as reopened:
        paid = reopened.resume("typed")
        assert paid and paid.root == state.root and paid.exact_resource_usage["units"] == expected
        if expected == limit:
            assert type(paid.resource_usage["units"]) is int
        with pytest.raises(RSITransitionError, match="resource budget"):
            RuntimeEngine.request(paid, _action(run, len(prices), float(remaining) + 0.01))
        fits = RuntimeEngine.request(paid, _action(run, len(prices), float(remaining)))
        assert fits.transition and reopened.append(fits.transition) == fits.state


def test_external_limits_compare_the_decimal_amount_of_an_existing_large_float() -> None:
    context = intent_context()
    admission = TargetAdmission.create(
        admission_id="operator",
        target_snapshot=context.snapshot,
        objective=context.objective,
        evaluation_contract=context.contract,
        capabilities=[
            CapabilityBinding(
                action_kind="validation-evidence", family="experimenter", posture="external"
            )
        ],
        application_requirement=ApplicationGovernanceRequirement(
            requirement_id="review",
            authority_record_type="external_application_authority",
            target_snapshot=context.snapshot,
            governing_refs=(context.contract.ref,),
            lineage=(context.snapshot.ref, context.contract.ref),
        ),
        resource_limits={"max_actions": 100, "max_failures": 100, "max_retries": 10},
    )
    for exponent in (23, 25):
        exact = 10**exponent
        budget = RunBudget(resource_limits={"units": float(exact)})
        assert type(budget.resource_limits["units"]) is float
        owner = replace(admission, resource_limits={**admission.resource_limits, "units": exact})
        _within_limits(budget, owner)
        less = replace(owner, resource_limits={**owner.resource_limits, "units": exact - 1})
        with pytest.raises(ValueError, match="exceeds"):
            _within_limits(budget, less)


def test_large_float_result_cannot_round_down_to_the_providers_integer_cap() -> None:
    limit = 10**23 - 1
    context = comparison_context()
    request = improvement_request(context, max_resource_units=limit, max_retries=0)
    workflow = ImprovementWorkflow()
    progress = workflow.start(request, current_snapshot=context.baseline_snapshot).progress
    action = progress.state.pending_actions[0]
    assert action.budget_reservation["units"] == limit
    invoice = replace(
        make_cycle_failure(action=action, message="stopped", retryable=False),
        resource_usage={"units": 1e23},
    )
    with pytest.raises(ValueError, match="authorized per-attempt cap"):
        validate_cycle_action_result(invoice)

    class Provider:
        def resource_claim(self, action: Action) -> int:
            return limit

        def improve_cycle(self, action: Action) -> ActionResult:
            return invoice

    with pytest.raises(ValueError, match="exceeded its declared resource claim"):
        workflow.run_managed(
            progress, provider=Provider(), current_snapshot=context.baseline_snapshot
        )
