from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from threading import Barrier, Event

import pytest

from librsi.application import APPLY_CANDIDATE_ACTION_KIND
from librsi.distributed import (
    Experiment,
    ExperimentQueue,
    LostLease,
    RemoteCoordinator,
    Worker,
    handle_worker,
    native_experimenter,
    run_one,
    run_workers,
)
from librsi.identity import canonical_json
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.runtime import Action, ActionResult, Run
from tests.test_adaptive_loop import TRAIN
from tests.test_block16_application_lifecycle import context as context
from tests.test_block16_application_lifecycle import improvement as improvement
from tests.test_block16_application_lifecycle import rejected_result as rejected_result
from tests.test_block16_application_lifecycle import verified_result as verified_result

CPU = Worker("executor-1", "env-v1", ("score",), slots=2, capacity={"cpu": 4, "ram": 8})
TASK = Experiment("study", "1", "score", "env-v1", {"x": 1})


def invoice(**costs):
    account = Ledger(Budget())
    account.charge(evaluations=1, **costs)
    return account.usage


@pytest.fixture
def clock():
    class Time:
        now = 100

        def __call__(self):
            return self.now

    return Time()


@pytest.fixture
def queue(tmp_path, clock):
    state = ExperimentQueue(tmp_path / "results.db", lease_seconds=5, clock=clock)
    state.start("study", Budget(evaluations=10))
    return state


def test_claim_restart_stale_generation_and_exact_receipts(queue, clock):
    root = queue.submit(TASK)
    assert queue.submit(TASK) == root
    assert queue.inspect(root)["status"] == "ready"
    old = queue.claim(CPU)
    clock.now += 4
    reopened = ExperimentQueue(queue.path, lease_seconds=5, clock=clock)
    reopened.start("study", Budget(evaluations=10))
    assert reopened.renew(old) == 109
    clock.now += 1
    assert reopened.claim(CPU) is None
    assert queue.workers(max_age=1) == (CPU,)
    clock.now += 4
    with pytest.raises(LostLease):
        queue.finish(old, usage=invoice(), output={"stale": 1})
    assert queue.workers() == (CPU,) and not queue.workers(max_age=3)
    new = reopened.claim(CPU)
    assert new.attempt == 2 and old.token != new.token
    assert new.experiment.root == root
    with pytest.raises(LostLease):
        queue.renew(old)
    for forged in (
        replace(new, worker=replace(CPU, slots=3)),
        replace(new, token=old.token),
        replace(new, experiment=replace(TASK, inputs={"x": -1})),
    ):
        with pytest.raises(LostLease):
            queue.finish(forged, usage=invoice(), output={})
    usage = invoice()
    for coordinator in (queue, reopened):
        coordinator.finish(new, usage=usage, output={"score": 1})
    with pytest.raises(LostLease):
        queue.finish(new, usage=usage, output={"score": 2})
    assert reopened.claim(CPU) is None
    history = queue.inspect(root)
    assert history["status"] == "succeeded"
    expired, won = history["attempts"]
    assert expired["outcome"]["error"] == "lease expired"
    assert expired["outcome"]["usage"] is None
    assert won["worker"] == CPU.to_dict()
    assert won["outcome"]["output"] == {"score": 1}
    assert queue.usage("study")["charged"]["evaluations"] == 2


def test_scheduler_uses_capabilities_priority_and_concurrent_capacity(queue):
    cpu1 = replace(TASK, requirements={"cpu": 3, "ram": 2})
    cpu2 = replace(cpu1, task_id="2", priority=1)
    cpu3 = replace(cpu2, task_id="3", requirements={"cpu": 1}, priority=-1)
    gpu = replace(cpu1, task_id="gpu", capability="accelerator", priority=2)
    next_env = replace(cpu1, task_id="new", environment="env-v2")
    for job in (cpu1, cpu2, cpu3, gpu, next_env):
        queue.submit(job)
    assert queue.claim(CPU).experiment == cpu2
    assert queue.claim(CPU).experiment == cpu3
    assert queue.claim(CPU) is None
    assert (
        queue.claim(Worker("gpu", "env-v1", ("accelerator",), capacity=CPU.capacity)).experiment
        == gpu
    )
    assert queue.claim(replace(CPU, worker_id="cpu", environment="env-v2")).experiment == next_env
    assert queue.claim(replace(CPU, worker_id="cpu3")).experiment == cpu1


def test_concurrent_reservations_account_for_nested_spend_and_refund(queue):
    parent = Budget(evaluations=4, model_calls=3, tokens=30, memory_mb=10, max_cost_usd=0.3)
    queue.start("nested", parent)
    maximum = Budget(evaluations=1, model_calls=2, tokens=20, memory_mb=8, max_cost_usd=0.2)
    jobs = [replace(TASK, investigation="nested", task_id=str(i), budget=maximum) for i in range(3)]
    for job in jobs:
        queue.submit(job)
    lease = queue.claim(CPU)
    assert queue.claim(CPU) is None
    assert queue.usage("nested")["reserved"] == [maximum.limits()]
    assert queue.inspect(jobs[1].root)["status"] == "ready"
    with pytest.raises(BudgetExceeded):
        queue.finish(lease, usage=invoice(tokens=21), output={})
    queue.finish(
        lease, usage=invoice(tokens=10, model_calls=1, memory_mb=3, cost_usd=0.1), output={}
    )
    second = queue.claim(CPU)
    assert second.experiment == jobs[1]
    queue.finish(
        second, usage=invoice(tokens=18, model_calls=2, memory_mb=2, cost_usd=0.18), output={}
    )
    assert queue.claim(CPU) is None
    assert queue.inspect(jobs[2].root)["status"] == "budget-exhausted"
    assert queue.usage("nested")["charged"]["cost_usd"] == 0.28


def test_deadlines_expiration_and_cancellation_fence_results(queue, clock):
    queue.start("short", Budget(seconds=2))
    short = replace(TASK, investigation="short")
    queue.submit(short)
    lease = queue.claim(CPU)
    assert lease.expires_at == clock.now + 2
    assert queue.renew(lease) == clock.now + 2
    clock.now += 2
    assert queue.inspect(short.root)["status"] == "budget-exhausted"
    with pytest.raises(LostLease):
        queue.finish(lease, usage=invoice(), output={})
    with pytest.raises(BudgetExceeded):
        queue.submit(replace(short, task_id="2"))
    single = replace(TASK, budget=Budget(1, seconds=1), max_attempts=1)
    queue.submit(single)
    assert queue.claim(CPU).expires_at == clock.now + 1
    clock.now += 1
    assert queue.claim(CPU) is None
    assert queue.inspect(single.root)["status"] == "failed"
    pending = [queue.submit(replace(TASK, task_id=str(i))) for i in (2, 3)]
    active = queue.claim(CPU)
    queue.cancel("study")
    assert queue.claim(CPU) is None
    assert all(queue.inspect(key)["status"] == "cancelled" for key in pending)
    with pytest.raises(LostLease):
        queue.renew(active)
    assert queue.usage("study")["stopped"] == "cancelled"


def test_parallel_execution_across_investigations_and_readable_progress(queue):
    queue.start("other", Budget(5))
    jobs = [
        replace(TASK, investigation="other" if i % 2 else "study", task_id=str(i), inputs={"x": i})
        for i in range(10)
    ]
    for job in jobs:
        queue.submit(job)
    concurrent = Barrier(2)
    seen = set()

    def evaluate(job, ledger):
        assert queue.inspect(job.root)["status"] == "running"
        seen.add(job.root)
        concurrent.wait(timeout=10)
        ledger.child("model").charge(model_calls=2, tokens=300)
        return {"score": job.inputs["x"] ** 2}

    assert run_workers(queue, [CPU], {"score": evaluate}) == 10
    assert len(seen) == 10
    assert queue.usage("study")["charged"]["model_calls"] == 10
    assert queue.usage("other")["charged"]["tokens"] == 1500
    for i, job in enumerate(jobs):
        attempts = queue.inspect(job.root)["attempts"]
        assert len(attempts) == 1
        assert attempts[0]["outcome"]["output"] == {"score": i**2}


def test_parallel_coordinators_claim_same_identity_once(queue, clock):
    queue.submit(TASK)

    def competing_claim(i):
        owner = ExperimentQueue(queue.path, clock=clock)
        return owner.claim(replace(CPU, worker_id=str(i)))

    with ThreadPoolExecutor(8) as pool:
        assert sum(item is not None for item in pool.map(competing_claim, range(8))) == 1


def test_retry_transient_failure_terminal_failure_and_invalid_results(queue):
    queue.submit(TASK)
    calls = []

    def fail_once(job, ledger):
        calls.append(job.root)
        if len(calls) == 1:
            raise TimeoutError()
        raise ValueError("invalid case")

    assert run_workers(queue, [CPU], {"score": fail_once}) == 2
    assert calls == [TASK.root, TASK.root]
    history = queue.inspect(TASK.root)
    assert history["status"] == "failed"
    assert history["attempts"][0]["outcome"]["retryable"]
    assert not history["attempts"][1]["outcome"]["retryable"]
    root = queue.submit(replace(TASK, task_id="new"))
    assert run_one(queue, CPU, {"score": lambda *_: 99})
    assert queue.inspect(root)["status"] == "failed"


def test_cooperative_cancel_reaches_nested_work_before_lease_returns(queue):
    queue.submit(TASK)
    started = Event()
    cancelled = Event()

    def execute(job, ledger):
        started.set()
        try:
            for _ in range(200):
                cancelled.wait(0.01)
                ledger.child("sub").check()
        except Cancelled:
            cancelled.set()
            raise

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(run_one, queue, CPU, {"score": execute}, heartbeat_seconds=0.01)
        assert started.wait(5)
        queue.cancel("study")
        with pytest.raises(LostLease):
            future.result(timeout=5)
    assert cancelled.is_set()


def test_remote_rpc_round_trip_and_identity(queue):
    queue.submit(TASK)

    def request(message):
        body = json.loads(canonical_json(message))
        return json.loads(canonical_json(handle_worker(queue, CPU, body)))

    client = RemoteCoordinator(request)
    with pytest.raises(PermissionError):
        client.claim(replace(CPU, slots=99))
    lease = client.claim(CPU)
    assert client.renew(lease) == lease.expires_at
    with pytest.raises(PermissionError):
        client.renew(replace(lease, worker=replace(CPU, worker_id="other")))
    with pytest.raises(ValueError):
        request({"op": "cancel"})
    with pytest.raises(LostLease):
        RemoteCoordinator(lambda _: {"lease": lease.to_dict()}).claim(replace(CPU, slots=4))
    client.finish(lease, usage=invoice(), output={"remote": True})
    assert client.claim(CPU) is None
    assert queue.inspect(TASK.root)["attempts"][0]["outcome"]["output"]["remote"]


def test_existing_native_experimenter_handles_only_exact_readonly_action(queue):
    run = Run(run_id="unit", intent=TRAIN[0].record.ref)
    action = Action(run=run.ref, action_id="score", kind="measure")

    class Provider:
        def experiment(self, action):
            return ActionResult(
                action=action,
                disposition="succeeded",
                payload={"score": 3},
                resource_usage={"evaluations": 1, "model_calls": 1},
            )

    class Wrong:
        def experiment(self, action):
            return ActionResult(action=replace(action, action_id="other"), disposition="succeeded")

    task = replace(TASK, inputs={"action": action.to_dict()})
    queue.submit(task)
    evaluate = native_experimenter(Provider(), action_kind="measure")
    run_one(queue, CPU, {"score": evaluate})
    result = queue.inspect(task.root)["attempts"][0]["outcome"]
    assert result["output"] == Provider().experiment(action).to_dict()
    assert result["usage"]["evaluations"] == 1
    assert result["usage"]["model_calls"] == 1
    with pytest.raises(ValueError):
        native_experimenter(Provider(), action_kind=APPLY_CANDIDATE_ACTION_KIND)
    with pytest.raises(ValueError):
        native_experimenter(Provider(), action_kind="other")(task, Ledger(Budget()))
    with pytest.raises(ValueError):
        native_experimenter(Wrong(), action_kind="measure")(task, Ledger(Budget()))


def test_tampering_and_invalid_schema_are_detected(queue):
    queue.submit(TASK)
    run_one(queue, CPU, {"score": lambda *_: {"score": 1}})
    with closing(sqlite3.connect(queue.path)) as db, db:
        db.execute("UPDATE dist_attempts SET outcome='{}'")
    with pytest.raises(ValueError, match="receipt"):
        queue.inspect(TASK.root)
    with closing(sqlite3.connect(queue.path)) as db, db:
        db.execute(
            "UPDATE dist_jobs SET document=?",
            (canonical_json(replace(TASK, task_id="x").to_dict()),),
        )
    with pytest.raises(ValueError, match="identity"):
        queue.inspect(TASK.root)
    with closing(sqlite3.connect(queue.path)) as db, db:
        db.execute("UPDATE dist_schema SET version=99")
    with pytest.raises(ValueError, match="schema"):
        ExperimentQueue(queue.path)


@pytest.mark.slow
def test_application_fence_requires_native_resolution_across_process_restart(
    queue, verified_result, rejected_result
):
    request = verified_result.request
    prior = request.current_snapshot
    with pytest.raises(ValueError):
        queue.begin_application(request)
    queue.register_target(prior)
    assert queue.begin_application(rejected_result.request)
    reopened = ExperimentQueue(queue.path)
    assert not reopened.begin_application(rejected_result.request)
    with pytest.raises(ValueError):
        reopened.begin_application(request)
    with pytest.raises(ValueError):
        reopened.finish_application(verified_result)
    reopened.finish_application(rejected_result)
    assert reopened.begin_application(request)
    queue.finish_application(verified_result)
    reopened.finish_application(verified_result)
    assert not reopened.begin_application(request)
    with pytest.raises(ValueError):
        queue.register_target(prior)
    with pytest.raises(ValueError):
        queue.begin_application(None)
    with pytest.raises(ValueError):
        queue.finish_application(None)


def test_input_validation_and_idempotent_ownership(queue):
    with pytest.raises(ValueError):
        ExperimentQueue(":memory:")
    with pytest.raises(ValueError):
        ExperimentQueue(queue.path, lease_seconds=-1)
    for invalid in (
        {"capabilities": []},
        {"worker_id": ""},
        {"slots": 0},
        {"capacity": {"cpu": -1}},
    ):
        with pytest.raises(ValueError):
            replace(CPU, **invalid)
    for invalid in ({"priority": 1.5}, {"capability": APPLY_CANDIDATE_ACTION_KIND}):
        with pytest.raises(ValueError):
            replace(TASK, **invalid)
    with pytest.raises(TypeError):
        replace(TASK, inputs=[1])
    with pytest.raises(ValueError):
        queue.start("study", Budget(20))
    with pytest.raises(KeyError):
        queue.inspect("missing")
    with pytest.raises(KeyError):
        queue.cancel("unknown")
    queue.submit(TASK)
    with pytest.raises(ValueError):
        queue.submit(replace(TASK, environment="env-v2"))
    queue.start("limits", Budget(tokens=20))
    with pytest.raises(ValueError):
        queue.submit(replace(TASK, investigation="limits"))
    with pytest.raises(ValueError):
        run_workers(queue, [], {})
    with pytest.raises(ValueError):
        run_one(queue, CPU, {})
    with pytest.raises(ValueError):
        run_one(queue, CPU, {}, heartbeat_seconds=0)
    lease = queue.claim(CPU)
    with pytest.raises(ValueError):
        queue.claim(replace(CPU, slots=3))
    for args in ({"output": {}, "error": "x"}, {"output": {}, "retryable": True}):
        with pytest.raises(ValueError):
            queue.finish(lease, usage=invoice(), **args)
    for invalid in ({}, {**invoice(), "seconds": -1}, {**invoice(), "evaluations": 0}):
        with pytest.raises(ValueError):
            queue.finish(lease, usage=invalid, output={})


def test_authorized_investigation_scope_filters_claims(queue):
    queue.submit(TASK)
    with pytest.raises(ValueError, match="scope"):
        replace(CPU, investigations="study")
    limited = replace(CPU, investigations=("different",))
    assert queue.claim(limited) is None
    assert (
        queue.claim(replace(limited, worker_id="scoped", investigations=("study",))).experiment
        == TASK
    )


def test_deadline_and_benchmark_parity(queue):
    from benchmarks.worker_comparison import compare

    queue.submit(replace(TASK, budget=Budget(1, seconds=2)))
    with pytest.raises(BudgetExceeded):
        queue.finish(queue.claim(CPU), usage={**invoice(), "seconds": 2.1}, output={})
    assert compare(jobs=3, count=50)["arms"]["threads"]["units"] == 150


@pytest.mark.slow
def test_failed_application_needs_current_state_before_releasing_the_fence(
    queue, improvement, context
):
    from librsi import apply_improvement
    from tests.block16_support import DeterministicApplicationTarget, application_registry

    prior = context.baseline_snapshot
    result = apply_improvement(
        improvement,
        current_snapshot=prior,
        apply=True,
        registry=application_registry(DeterministicApplicationTarget(prior, fail_application=True)),
        application_id="failed-app",
    )
    assert result.disposition == "application-failed"
    queue.register_target(prior)
    assert queue.begin_application(result.request)
    with pytest.raises(ValueError, match="confirm"):
        queue.finish_application(result)
    with pytest.raises(ValueError, match="unexpected"):
        queue.finish_application(result, observed_snapshot=replace(prior, revision="different"))
    queue.finish_application(result, observed_snapshot=prior)
    assert not queue.begin_application(result.request)
