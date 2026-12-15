"""Admission may fail. Already incurred native usage still belongs on the bill."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.distributed import (
    Experiment,
    ExperimentQueue,
    LostLease,
    Worker,
    native_experimenter,
    run_one,
)
from librsi.identity import digest
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.runtime import Action, ActionResult, Run
from tests.test_adaptive_loop import TRAIN


def invoice(**usage: float) -> ActionResult:
    run = Run(run_id="sweep", intent=TRAIN[0].record.ref)
    action = Action(run=run.ref, action_id="case", kind="measure")
    return ActionResult(action=action, disposition="succeeded", resource_usage=usage)


@pytest.mark.parametrize("expired", [False, True])
def test_late_action_is_recorded_once_before_stopping(expired: bool):
    clock = [0]
    root = Ledger(Budget(tokens=10), clock=lambda: clock[0])
    worker = root.child("worker", Budget(seconds=2, tokens=8))
    report = invoice(tokens=6, cost_usd=0.12, evaluations=1, calls=1)
    if expired:
        clock[0] += 2
    else:
        worker.cancel()
    with pytest.raises(BudgetExceeded if expired else Cancelled):
        worker.account_result(report)
    assert worker.usage["tokens"] == 6 and root.remaining_tokens == 4
    assert root.usage["cost_usd"] == 0.12 and root.usage["model_calls"] == 0
    with pytest.raises(BudgetExceeded):
        worker.charge(tokens=1)
    saved = Ledger.resume(json.loads(json.dumps(root.checkpoint())))
    assert not saved.child("elsewhere").account_result(report)
    with pytest.raises(ValueError, match="conflicting"):
        saved.account_result(invoice(tokens=7))
    assert saved.child("elsewhere").charge(tokens=4)
    assert saved.remaining_tokens == 0


@pytest.mark.parametrize("over", [{"tokens": 6}, {"evaluations": 3}, {"memory_mb": 8.25}])
def test_overrun_blocks_authority_without_losing_other_meters(over):
    root = Ledger(Budget(evaluations=7))
    worker = root.child("host", Budget(evaluations=2, tokens=5, memory_mb=8))
    report = invoice(**over, cost_usd=0.1)
    with pytest.raises(BudgetExceeded):
        worker.account_result(report)
    assert worker.usage["cost_usd"] == root.usage["cost_usd"] == 0.1
    for ledger in (worker, root):
        assert {k: ledger.usage[k] for k in over} == over
    checkpoint = root.checkpoint()
    restored = Ledger.resume(checkpoint)
    assert not restored.account_result(report)
    with pytest.raises(Cancelled):
        restored.child("new").charge(evaluations=1)
    checkpoint["body"]["nodes"][0]["cancelled"] = False
    checkpoint["digest"] = digest(checkpoint["body"])
    with pytest.raises(ValueError, match="uncancelled"):
        Ledger.resume(checkpoint)


def test_concurrent_retries_do_not_reopen_a_late_invoice():
    ledger = Ledger(Budget(tokens=6))
    ledger.cancel()
    report = invoice(tokens=3)

    def import_result(index: int) -> str:
        try:
            assert not ledger.child(str(index)).account_result(report)
        except Cancelled:
            return "late"
        return "duplicate"

    with ThreadPoolExecutor(max_workers=5) as pool:
        states = list(pool.map(import_result, range(12)))
    assert states.count("duplicate") == 11 and states.count("late") == 1
    assert sum(ledger.child(str(i)).usage["tokens"] for i in range(12)) == 3
    assert ledger.remaining_tokens == 3


def test_worker_failure_reconciles_overrun_and_freezes_siblings(tmp_path: Path):
    path = tmp_path / "owner.db"
    queue = ExperimentQueue(path)
    queue.start("sweep", Budget(evaluations=3, tokens=12))
    action = invoice().action
    first = Experiment(
        "sweep",
        "other",
        "score",
        "v1",
        {"action": action.to_dict()},
        budget=Budget(evaluations=1, tokens=4),
    )
    second, waiting = replace(first, task_id="expensive"), replace(first, task_id="later")
    worker = Worker("cpu", "v1", ("score",), slots=2)
    for job in (first, second, waiting):
        queue.submit(job)
    lease = queue.claim(worker)
    assert lease is not None and lease.experiment == first

    class Provider:
        def experiment(self, action):
            return invoice(tokens=10, evaluations=1, cost_usd=0.4)

    run_one(queue, worker, {"score": native_experimenter(Provider(), action_kind="measure")})
    reboot = ExperimentQueue(path)
    receipt = reboot.inspect(second.root)["attempts"][0]["outcome"]
    assert receipt["status"] == "failed" and receipt["output"] is None
    assert receipt["usage"]["tokens"] == 10
    assert reboot.inspect(first.root)["status"] == "budget-exhausted"
    assert reboot.inspect(waiting.root)["status"] == "budget-exhausted"
    assert reboot.claim(worker) is None
    with pytest.raises(LostLease):
        reboot.renew(lease)
    summary = reboot.usage("sweep")
    assert summary["charged"]["tokens"] == 14
    assert summary["charged"]["evaluations"] == 2
    assert summary["charged"]["cost_usd"] == 0.4
    assert summary["stopped"] == "budget-exhausted" and summary["reserved"] == []


def test_replayed_overrun_failure_cannot_reopen_or_retry(tmp_path: Path) -> None:
    queue = ExperimentQueue(tmp_path / "receipts.db")
    queue.start("run", Budget(evaluations=10, tokens=40))
    task = Experiment(
        "run", "x", "score", "v1", {}, budget=Budget(evaluations=1, tokens=2), max_attempts=2
    )
    queue.submit(task)
    worker = Worker("local", "v1", ("score",))
    lease = queue.claim(worker)
    assert lease is not None
    actual = dict(Ledger(Budget()).usage, tokens=3, evaluations=1)
    with pytest.raises(BudgetExceeded):
        queue.finish(lease, usage=actual, output={"win": True})
    with pytest.raises(ValueError):
        queue.finish(lease, usage={**actual, "evaluations": 0}, error="invalid")
    with pytest.raises(ValueError):
        queue.finish(lease, usage={**actual, "tokens": -1}, error="invalid")
    assert queue.usage("run")["charged"]["tokens"] == 0
    for _ in range(2):
        queue.finish(lease, usage=actual, error="downstream failed", retryable=True)
    with pytest.raises(LostLease):
        queue.finish(lease, usage={**actual, "tokens": 2}, output={})
    assert queue.inspect(task.root)["status"] == "failed"
    assert queue.usage("run")["charged"]["tokens"] == 3
    assert queue.claim(worker) is None
