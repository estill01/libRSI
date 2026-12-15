"""Exact native admission and compatibility with the existing v1 runtime history."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal, Inexact, Rounded, localcontext
from pathlib import Path

import pytest

from librsi import (
    Action,
    ActionResult,
    Goal,
    RSITransitionError,
    Run,
    RunBudget,
    RuntimeEngine,
    RuntimeFailure,
    SQLiteRuntimeStore,
)
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger


def run(cap: float) -> Run:
    return Run(
        run_id="compat",
        intent=Goal(statement="check").ref,
        budget=RunBudget(resource_limits={"units": cap}),
    )


def attempt(r: Run, label: int, units: float) -> Action:
    return Action(
        run=r.ref,
        action_id=f"a{label}",
        kind="measure",
        budget_reservation={"units": units},
    )


def done(action: Action, units: float) -> ActionResult:
    return ActionResult(action=action, disposition="succeeded", resource_usage={"units": units})


def interrupted(action: Action, units: float) -> ActionResult:
    return ActionResult(
        action=action,
        disposition="failed",
        resource_usage={"units": units},
        failure=RuntimeFailure(classification="transient", message="Interrupted", retryable=True),
    )


@pytest.mark.parametrize("compression", [True, False])
def test_parallel_charges_and_owner_restart_share_the_decimal_limit(tmp_path: Path, compression):
    database = tmp_path / "run.db"
    r = run(0.3)
    a = attempt(r, 0, 0.1)
    b = attempt(r, 1, 0.2)
    with localcontext() as ctx, SQLiteRuntimeStore(database, compress=compression) as store:
        ctx.prec = 1
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        start = RuntimeEngine.start(r)
        left = RuntimeEngine.request(start.state, a)
        right = RuntimeEngine.request(left.state, b)
        paid = RuntimeEngine.submit(right.state, done(b, 0.2))
        for update in start, left, right, paid:
            assert update.transition is not None
            assert store.append(update.transition) == update.state
    with SQLiteRuntimeStore(database) as store:
        reopened = store.resume(r.run_id)
        assert reopened is not None and reopened.pending_actions == (a,)
        result = done(a, 0.1)
        settled = RuntimeEngine.submit(reopened, result)
        assert settled.transition is not None
        assert store.append(settled.transition).resource_usage == {"units": 0.3}
        final = store.resume(r.run_id)
        assert final is not None and final.exact_resource_usage == {"units": Decimal(".30")}
        assert RuntimeEngine.submit(final, result).duplicate
        with pytest.raises(RSITransitionError, match="resource budget"):
            RuntimeEngine.request(final, attempt(r, 2, 5e-324))


@pytest.mark.parametrize(("cap", "excess"), [(2**53, 1), (1, 1e-24), (0.3, 1e-20)])
def test_neither_pending_nor_reported_work_can_round_below_the_cap(cap, excess):
    r = run(cap)
    a, b = attempt(r, 0, cap), attempt(r, 1, excess)
    waiting = RuntimeEngine.request(RuntimeEngine.start(r).state, a).state
    with pytest.raises(RSITransitionError, match="resource budget"):
        RuntimeEngine.request(waiting, b)
    free = attempt(r, 2, 0)
    both = RuntimeEngine.request(waiting, free).state
    with pytest.raises(RSITransitionError, match="resource budget"):
        RuntimeEngine.submit(both, done(free, excess))
    paid = RuntimeEngine.submit(both, done(a, cap)).state
    with pytest.raises(RSITransitionError, match="resource budget"):
        RuntimeEngine.submit(paid, done(free, excess))
    assert paid.results == (done(a, cap),)


def test_retry_is_issued_at_exact_limit_and_refused_one_increment_above():
    for cap, price, actual, expected in ((0.3, 0.2, 0.1, "waiting"), (1, 1, 1e-23, "failed")):
        r = run(cap)
        a = attempt(r, 0, price)
        requested = RuntimeEngine.request(RuntimeEngine.start(r).state, a)
        update = RuntimeEngine.submit(requested.state, interrupted(a, actual))
        assert update.state.status == expected
        assert update.state.resource_usage == {"units": actual}
        if expected == "waiting":
            assert update.state.pending_actions[0].attempt == 2
        else:
            assert not update.state.pending_actions
            failure = update.state.failures[-1]
            assert failure.classification == "budget-exhausted"
            assert failure.details["reserved"]["units"] == 1
            assert Decimal(failure.details["exact_reserved"]["units"]) == Decimal(
                "1.00000000000000000000001"
            )


def test_result_detail_survives_an_unchanged_v1_summary_and_governs_the_next_action():
    r = run(1)
    state = RuntimeEngine.start(r).state
    for k, v in enumerate((0.1, 0.2)):
        a = attempt(r, k, v)
        sent = RuntimeEngine.request(state, a)
        update = RuntimeEngine.submit(sent.state, done(a, v))
        state = update.state
    # The historical materialized state and transition are byte-bound in SQLite.
    assert state.root == "35999a01a4ae9b4c21f0f1256bcae63047cba793c52b04ae3fad3f3b602e911f"
    assert update.transition is not None
    assert (
        update.transition.root == "c560215ade6897bda7a90d84960face2fa80500df8dce2b86d95f5a5bf48cf8a"
    )
    assert state.exact_resource_usage["units"] == Decimal(".3")
    # An actual charge too small to change the float summary still counts.
    tiny = attempt(r, 2, 1e-21)
    state = RuntimeEngine.submit(RuntimeEngine.request(state, tiny).state, done(tiny, 1e-21)).state
    assert state.exact_resource_usage["units"] == Decimal("0.300000000000000000001")
    with pytest.raises(RSITransitionError):
        RuntimeEngine.request(state, attempt(r, 3, 0.7))
    with pytest.raises(ValueError, match="usage"):
        replace(state, resource_usage={"units": 0})


def test_integer_native_bill_import_keeps_the_last_token_and_its_action_identity():
    cap = 2**53
    owner = Ledger(Budget(tokens=cap))
    r = replace(run(1), budget=owner.budget.runtime_budget())
    assert r.budget != Budget(tokens=cap + 1).runtime_budget()
    first = Action(run=r.ref, action_id="ask", kind="measure", budget_reservation={"tokens": cap})
    extra = replace(first, budget_reservation={"tokens": cap + 1})
    assert extra.root != first.root
    start = RuntimeEngine.start(r).state
    with pytest.raises(RSITransitionError):
        RuntimeEngine.request(start, extra)
    waiting = RuntimeEngine.request(start, first)
    report = ActionResult(action=first, disposition="succeeded", resource_usage={"tokens": cap + 1})
    with pytest.raises(RSITransitionError):
        RuntimeEngine.submit(waiting.state, report)
    with pytest.raises(BudgetExceeded, match="actual"):
        owner.account_result(report)
    restored = Ledger.resume(json.loads(json.dumps(owner.checkpoint())))
    assert restored.usage["tokens"] == cap + 1 and not restored.account_result(report)
    with pytest.raises(Cancelled):
        restored.check()


def test_budget_and_bills_reject_colliding_normalized_names():
    with pytest.raises(ValueError, match="duplicate"):
        RunBudget(resource_limits={"compute": 1, " compute ": 2})
    with pytest.raises(ValueError, match="duplicate"):
        ActionResult(
            action=attempt(run(1), 0, 0.1),
            disposition="succeeded",
            resource_usage={"units": 1, "units ": 0},
        )


def test_exact_meter_appears_on_a_persisted_large_aggregate(tmp_path):
    # Neither individual invoice needs a large integer representation.
    r = run(2**53 + 1)
    with SQLiteRuntimeStore(tmp_path / "two.sqlite") as store:
        first = RuntimeEngine.start(r)
        assert first.transition is not None
        state = store.append(first.transition)
        for index, value in enumerate((2**53, 1)):
            action = attempt(r, index, value)
            sent = RuntimeEngine.request(state, action)
            assert sent.transition is not None
            state = store.append(sent.transition)
            accepted = RuntimeEngine.submit(state, done(action, value))
            assert accepted.transition is not None
            state = store.append(accepted.transition)
    with SQLiteRuntimeStore(tmp_path / "two.sqlite") as reopened:
        paid = reopened.load(r.run_id)
        assert paid and paid.resource_usage["units"] == 2**53 + 1
        assert paid.exact_resource_usage["units"] == 2**53 + 1
        assert RuntimeEngine.replay(r, reopened.events(r.run_id)) == paid
        with pytest.raises(RSITransitionError):
            RuntimeEngine.request(paid, attempt(r, 3, 1))
