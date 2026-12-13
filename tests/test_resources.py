from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from librsi import LocalLearningStore
from librsi.resources import (
    AllocationPolicy,
    Budget,
    BudgetExceeded,
    Cancelled,
    Ledger,
    Opportunity,
    Return,
)
from librsi.runtime import Action, ActionResult, Run, RuntimeEngine

from .test_adaptive_loop import SHADOW, TRAIN, loop
from .test_learning_history import Unproductive


def test_one_shared_budget_across_concurrent_nested_model_invocations():
    ledger = Ledger(Budget(model_calls=100, max_cost_usd=1, tokens=2000))

    def invoke(i):
        account = ledger.child("gepa").child(str(i % 4)).child("model")
        try:
            account.charge(model_calls=1, tokens=20, cost_usd=0.01)
            return 1
        except BudgetExceeded:
            return 0

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(invoke, range(200))) == 100
    assert ledger.usage["cost_usd"] == 1
    assert ledger.usage["tokens"] == 2000
    assert ledger.remaining_tokens == 0
    assert ledger.remaining_cost_usd == 0
    assert ledger.remaining_model_calls == 0
    assert ledger.child("gepa").usage["model_calls"] == 100
    assert sum(ledger.child("gepa").child(str(i)).usage["model_calls"] for i in range(4)) == 100


def test_nested_caps_rollback_and_durable_deduplication():
    ledger = Ledger(Budget(10, model_calls=20))
    assert ledger.remaining_seconds is ledger.remaining_tokens is ledger.remaining_cost_usd is None
    left = ledger.child("left", Budget(4, model_calls=4))
    right = ledger.child("right", Budget(20))
    assert left.charge(evaluations=3, operation_id="shared-work")
    assert not right.charge(evaluations=3, operation_id="shared-work")
    assert right.usage["evaluations"] == 0
    assert right.remaining_evaluations == 7
    with pytest.raises(ValueError, match="conflicting"):
        right.charge(evaluations=2, operation_id="shared-work")
    with pytest.raises(BudgetExceeded):
        left.charge(evaluations=2, model_calls=1)
    assert left.remaining_model_calls == 4
    assert ledger.remaining_model_calls == 20
    restored = Ledger.resume(json.loads(json.dumps(ledger.checkpoint())))
    assert not restored.child("right").charge(evaluations=3, operation_id="shared-work")
    assert restored.child("left").remaining_evaluations == 1
    with pytest.raises(ValueError, match="cannot change"):
        restored.child("left", Budget(100))
    with pytest.raises(BudgetExceeded):
        restored.child("right").charge(evaluations=8)
    assert restored.child("right").usage["evaluations"] == 0
    assert restored.usage["evaluations"] == 3


def test_ledger_clock_checkpoints_and_cancellation():
    now = [100]

    def clock():
        return now[0]

    ledger = Ledger(Budget(seconds=4), clock=clock)
    left = ledger.child("left", Budget(seconds=2))
    deep = left.child("deep")
    deep.charge(compute_units=1.5, memory_mb=40)
    left.charge(compute_units=1, memory_mb=10)
    now[0] += 1
    assert deep.remaining_seconds == 1
    assert ledger.usage["compute_units"] == 2.5
    assert ledger.usage["memory_mb"] == 40
    with pytest.raises(RuntimeError):
        deep.checkpoint()
    snapshot = ledger.checkpoint()
    now[0] += 30
    restored = Ledger.resume(snapshot, clock=clock)
    assert restored.remaining_seconds == 3
    assert restored.usage["seconds"] == 1
    now[0] += 1
    with pytest.raises(BudgetExceeded, match="seconds"):
        restored.child("left").child("deep").charge(model_calls=1)
    restored.child("left").cancel()
    with pytest.raises(Cancelled):
        Ledger.resume(restored.checkpoint()).child("left").child("deep").check()
    restored.child("right").check()
    restored.cancel()
    with pytest.raises(Cancelled):
        restored.child("right").check()
    snapshot["body"]["nodes"][0]["budget"]["seconds"] = 200
    with pytest.raises(ValueError, match="invalid"):
        Ledger.resume(snapshot)


def test_provider_reservations_include_simultaneous_work_and_settle_once():
    ledger = Ledger(Budget(model_calls=4, tokens=100, max_cost_usd=0.30, memory_mb=50))
    with ledger.child("jaz").reserve(model_calls=1, tokens=60, cost_usd=0.2, memory_mb=30) as r:
        assert ledger.remaining_tokens == 40
        with pytest.raises(RuntimeError):
            ledger.checkpoint()
        with pytest.raises(BudgetExceeded, match="memory_mb"):
            ledger.child("dspy").charge(memory_mb=21)
        with ledger.child("dspy").reserve(model_calls=1, tokens=40, cost_usd=0.1, memory_mb=20):
            assert ledger.remaining_cost_usd == 0
            assert ledger.remaining_tokens == 0
        r.settle(model_calls=1, tokens=15, cost_usd=0.09, memory_mb=10)
        with pytest.raises(ValueError, match="closed"):
            r.settle()
    assert ledger.remaining_cost_usd == 0.11
    assert ledger.remaining_tokens == 45
    assert ledger.usage["memory_mb"] == 20
    with pytest.raises(TimeoutError), ledger.reserve(model_calls=1, tokens=15):
        raise TimeoutError()
    assert ledger.usage["model_calls"] == 3
    assert ledger.usage["tokens"] == 70
    with pytest.raises(BudgetExceeded, match="actual"), ledger.reserve(model_calls=1) as r:
        r.settle(model_calls=2)
    assert ledger.usage["model_calls"] == 5
    with pytest.raises(Cancelled):
        ledger.check()


@pytest.mark.parametrize("invalid", [True, -1, -0.1, 1.1, float("nan"), None])
def test_nonnegative_counts_required(invalid):
    with pytest.raises((ValueError, TypeError)):
        Budget(evaluations=invalid)
    with pytest.raises((ValueError, TypeError)):
        Ledger(Budget()).charge(model_calls=invalid)


def test_resource_validation():
    with pytest.raises(TypeError):
        Ledger(None)
    with pytest.raises(ValueError):
        Budget(max_cost_usd=float("inf"))
    ledger = Ledger(Budget())
    assert ledger.remaining_model_calls is None
    with pytest.raises(ValueError):
        ledger.child(" ")
    with pytest.raises(ValueError):
        ledger.charge(operation_id="")
    with pytest.raises(ValueError):
        ledger.charge(tokens=-5)
    # Settlement still records the real bill when a deadline has elapsed.
    with ledger.reserve(tokens=10) as reservation:
        ledger.cancel()
        reservation.settle(tokens=6)
    assert ledger.usage["tokens"] == 6


def test_runtime_bridge_accepts_exact_native_usage_once_and_rejects_unknown_items():
    budget = Budget(model_calls=3, tokens=100, seconds=10, memory_mb=500)
    run = Run(run_id="nested", intent=TRAIN[0].record.ref, budget=budget.runtime_budget())
    assert run.budget.resource_limits == {"model_calls": 3, "tokens": 100, "evaluations": 32}
    action = Action(
        run=run.ref,
        action_id="propose",
        kind="reason",
        budget_reservation={"model_calls": 3, "tokens": 100},
    )
    result = ActionResult(
        action=action, disposition="succeeded", resource_usage={"model_calls": 2, "tokens": 88}
    )
    state = RuntimeEngine.request(RuntimeEngine.start(run).state, action).state
    state = RuntimeEngine.submit(state, result).state
    ledger = Ledger(budget)
    assert ledger.child("proposer").account_result(state.results[-1])
    assert not ledger.account_result(result)
    assert ledger.remaining_model_calls == 1
    assert ledger.remaining_tokens == 12
    for invalid in ({"tokens": 1.5}, {"credits": 1}):
        with pytest.raises(ValueError):
            ledger.account_result(replace(result, resource_usage=invalid))
    assert Ledger(budget).account_result(replace(result, resource_usage={"calls": 1}))


@pytest.mark.parametrize("scenario", ["success", "budget", "cancel"])
def test_adaptive_backend_ledger_is_separate_from_native_call_count(tmp_path, scenario):
    class Backend(Unproductive):
        ledger = Ledger(Budget(model_calls=1 if scenario == "budget" else 2))

        def respond(self, request):
            for _ in range(2):
                self.ledger.child(request.root).child("model").charge(model_calls=1, tokens=4)
            return super().respond(request)

    backend = Backend()
    if scenario == "cancel":
        backend.ledger.cancel()
    with LocalLearningStore(
        tmp_path, profile_id="ledger", initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, proposer=backend)
        for task in TRAIN:
            engine.run_task(task)
        result = engine.learn("ledger", shadow_cases=SHADOW)
        assert result.disposition == (
            "no-supported-revision" if scenario == "success" else "failed"
        )
        operation = engine.history()[0].operations[0]
        assert operation.resource_usage["calls"] == (0 if scenario == "cancel" else 1)
        expected = {"success": 2, "budget": 1, "cancel": 0}[scenario]
        assert operation.metadata["reasoning_usage"]["model_calls"] == expected
        assert operation.metadata["reasoning_usage"]["tokens"] == expected * 4
        if scenario != "success":
            assert operation.failure.classification == (
                "cancelled" if scenario == "cancel" else "budget-exhausted"
            )
        assert engine.learn("ledger", shadow_cases=SHADOW) == result
        assert backend.ledger.usage["model_calls"] == expected


def test_allocator_reallocates_on_new_evidence_and_stops_unproductive_search():
    policy = AllocationPolicy(periods=2, window=2, patience=2, depth_discount=0.5)
    original = Opportunity("task", "grid", (400, 100, 200), (), 4, 0.1)
    initial = policy.forecast(original)
    assert initial.future_uses == 300
    assert initial.expected_net == pytest.approx(-1)
    assert initial.decision == "low-value"
    cheaper = replace(original, strategy="simplify", returns=(Return(0, 0.2, 4, True),))
    recursive = replace(cheaper, target="selector", depth=1)
    assert policy.forecast(cheaper).expected_net == 26
    assert policy.forecast(recursive).expected_net == 11
    assert policy.choose([original, cheaper, recursive], available=20).opportunity == cheaper
    assert policy.choose([cheaper], available=3) is None
    failed = Return(100, 0, 5, False)
    stalled = replace(cheaper, returns=(*cheaper.returns, failed, failed))
    assert policy.forecast(stalled).decision == "stagnation"
    assert policy.forecast(stalled).historical_cost == 14
    assert policy.choose([original, stalled, recursive], available=20).opportunity == recursive


def test_allocator_validation():
    with pytest.raises(ValueError):
        Return(float("nan"), 0, 0, False)
    with pytest.raises(TypeError):
        Return(0, 0, 0, 1)
    with pytest.raises(ValueError):
        Opportunity("task", "grid", (), (), 1, 1)
    with pytest.raises(TypeError):
        Opportunity("task", "grid", (1,), (0,), 1, 1)
    with pytest.raises(ValueError):
        AllocationPolicy(window=0)
    with pytest.raises(ValueError):
        AllocationPolicy(initial_fraction=2)


def test_digest_alone_cannot_authorize_invalid_ledger_contents():
    from librsi.identity import digest

    account = Ledger(Budget(evaluations=5, compute_units=2.5))
    account.child("proposal").charge(evaluations=2, compute_units=1, operation_id="candidate-1")
    assert account.remaining_compute_units == 1.5
    assert Ledger(Budget()).remaining_compute_units is None
    for path, value in [
        ((0, "parent"), 1),
        ((1, "parent"), -1),
        ((1, "cancelled"), "yes"),
        ((0, "usage", "evaluations"), "1.5"),
        ((0, "usage", "evaluations"), "6"),
        ((0, "usage", "model_calls"), "NaN"),
        ((0, "usage", "memory_mb"), "-1"),
        ((0, "usage", "tokens"), "unknown"),
        ((0, "usage", "compute_units"), "0.5"),
    ]:
        checkpoint = account.checkpoint()
        node = checkpoint["body"]["nodes"]
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        checkpoint["digest"] = digest(checkpoint["body"])
        with pytest.raises(ValueError):
            Ledger.resume(checkpoint)


def test_excessive_charge_remains_auditable_and_cancelled_across_restart():
    account = Ledger(Budget(tokens=20))
    with pytest.raises(BudgetExceeded), account.reserve(tokens=20) as hold:
        hold.settle(tokens=30)
    restored = Ledger.resume(account.checkpoint())
    assert restored.usage["tokens"] == 30
    with pytest.raises(Cancelled):
        restored.check()
