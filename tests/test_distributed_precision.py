"""Carry decimal resource totals through local and JSON worker settlement."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import localcontext
from pathlib import Path
from typing import Any

import pytest

from librsi.distributed import (
    Experiment,
    ExperimentQueue,
    LostLease,
    RemoteCoordinator,
    Worker,
    handle_worker,
    run_one,
)
from librsi.resources import Budget, BudgetExceeded, Ledger

WORKER = Worker("evaluator", "v1", ("score",), investigations=("study",))
JOB = Experiment("study", "a", "score", "v1", {}, budget=Budget(evaluations=1, max_cost_usd=1))


def test_remote_overrun_fences_siblings_and_replays_one_exact_invoice(tmp_path: Path) -> None:
    path = tmp_path / "queue.sqlite"
    queue = ExperimentQueue(path)
    queue.start("study", Budget(evaluations=3, max_cost_usd=3))
    sibling = queue.submit(replace(JOB, task_id="running"))
    assert queue.claim(replace(WORKER, worker_id="other")) is not None
    queue.submit(JOB)
    pending = queue.submit(replace(JOB, task_id="later"))
    receipts: list[str] = []
    entered = []

    def send(message: dict[str, Any]) -> dict[str, Any]:
        wire = json.dumps(message)
        reply = handle_worker(queue, WORKER, json.loads(wire))
        if message["op"] == "finish":
            receipts.append(wire)
            if len(receipts) == 1:
                message["usage"]["exact"].clear()
                raise TimeoutError("reply lost after settlement")
        return json.loads(json.dumps(reply))

    def evaluate(job: Experiment, ledger: Ledger) -> dict[str, int]:
        entered.append(job.task_id)
        ledger.charge(cost_usd=0.85)
        # The second item arrives as 0.15000000000000002. The ledger counts
        # the stated amounts, although the total displays as exactly 1.0.
        ledger.account_usage(cost_usd=3 * 0.05)
        pytest.fail("worker failed to notice the actual overrun")

    with localcontext() as context:
        context.prec = 3
        assert run_one(RemoteCoordinator(send), WORKER, {"score": evaluate})
    assert entered == ["a"] and len(receipts) == 2 and receipts[0] == receipts[1]
    queue = ExperimentQueue(path)
    (attempt,) = queue.inspect(JOB.root)["attempts"]
    outcome = attempt["outcome"]
    assert outcome["status"] == "failed" and outcome["usage"]["cost_usd"] == 1
    assert outcome["exact_usage"] == {"cost_usd": "1.00000000000000002"}
    assert (
        queue.inspect(sibling)["status"] == queue.inspect(pending)["status"] == "budget-exhausted"
    )
    summary = queue.usage("study")
    assert summary["stopped"] == "budget-exhausted" and not summary["reserved"]
    assert summary["charged"]["evaluations"] == 2
    assert summary["exact_charged"] == {"cost_usd": "2.00000000000000002"}
    changed = json.loads(receipts[0])
    changed["usage"]["exact"]["cost_usd"] = "1.00000000000000003"
    with pytest.raises(LostLease):
        handle_worker(queue, WORKER, changed)
    assert queue.claim(WORKER) is None


@pytest.mark.parametrize(
    ("last", "exact", "affordable"),
    [
        (0.15000000000000002, "1.00000000000000002", False),
        (0.14999999999999997, "0.99999999999999997", True),
    ],
)
def test_successful_receipt_controls_the_next_reservation_after_restart(
    tmp_path: Path, last: float, exact: str, affordable: bool
) -> None:
    path = tmp_path / "queue.sqlite"
    queue = ExperimentQueue(path)
    queue.start("study", Budget(evaluations=2, compute_units=2))
    job = replace(JOB, budget=Budget(evaluations=1, compute_units=1.25))
    queue.submit(job)
    pending = queue.submit(replace(job, task_id="b", budget=replace(job.budget, compute_units=1)))

    def score(_job: Experiment, ledger: Ledger) -> dict[str, int]:
        ledger.charge(compute_units=0.85)
        ledger.child("second").charge(compute_units=last)
        return {"score": 9}

    assert run_one(queue, WORKER, {"score": score})
    restored = ExperimentQueue(path)
    summary = restored.usage("study")
    assert summary["stopped"] is None and summary["charged"]["compute_units"] == 1
    assert summary["exact_charged"] == {"compute_units": exact}
    assert restored.inspect(job.root)["status"] == "succeeded"
    assert (restored.claim(WORKER) is not None) is affordable
    assert restored.inspect(pending)["status"] == ("running" if affordable else "budget-exhausted")


def test_precision_requires_every_numeric_meter_and_a_matching_nonredundant_decimal(
    tmp_path: Path,
) -> None:
    queue = ExperimentQueue(tmp_path / "queue.sqlite")
    queue.start("study", JOB.budget)
    queue.submit(JOB)
    lease = queue.claim(WORKER)
    assert lease is not None
    ledger = Ledger(JOB.budget)
    ledger.charge(evaluations=1, cost_usd=1)
    usage = ledger.usage
    for invalid in (
        {},
        {"cost_usd": "1"},
        {"cost_usd": "1.000000000000000020"},
        {"cost_usd": "1.01"},
        {"cost_usd": "NaN"},
        {"cost_usd": "1e1"},
        {"cost_usd": "1." + "0" * 324 + "1"},
        {"tokens": "0.00000000000000001"},
        {"seconds": "1"},
    ):
        with pytest.raises(ValueError, match="exact worker charge"):
            queue.finish(lease, usage=usage, exact_usage=invalid, output={})
    valid = {"cost_usd": "1.00000000000000002"}
    with pytest.raises(ValueError, match="complete usage"):
        queue.finish(lease, usage={"evaluations": 1}, exact_usage=valid, output={})
    with pytest.raises(BudgetExceeded):
        queue.finish(lease, usage=usage, exact_usage=valid, output={})
    assert queue.usage("study")["charged"]["evaluations"] == 0
    queue.finish(lease, usage=usage, exact_usage=valid, error="overspent", retryable=True)
    assert queue.usage("study")["stopped"] == "budget-exhausted"
    assert queue.inspect(JOB.root)["status"] == "failed"


def test_legacy_coordinator_receives_ordinary_invoices_and_never_a_rounded_substitute(
    tmp_path: Path,
) -> None:
    queue = ExperimentQueue(tmp_path / "queue.sqlite")
    queue.start("study", Budget(evaluations=2, max_cost_usd=2))
    queue.submit(JOB)
    queue.submit(replace(JOB, task_id="b"))
    received = []

    class Legacy:
        claim = queue.claim
        renew = queue.renew

        def finish(self, lease, **fields):
            received.append(set(fields))
            queue.finish(lease, **fields)

    def score(job: Experiment, ledger: Ledger) -> dict[str, int]:
        ledger.charge(cost_usd=0.85)
        ledger.charge(cost_usd=0.15 if job.task_id == "a" else 0.14999999999999997)
        return {"score": 1}

    assert run_one(Legacy(), WORKER, {"score": score})
    assert "exact_charged" not in queue.usage("study")
    assert "exact_usage" not in queue.inspect(JOB.root)["attempts"][0]["outcome"]
    with pytest.raises(TypeError, match="exact_usage"):
        run_one(Legacy(), WORKER, {"score": score})
    assert received == [{"usage", "output", "error", "retryable"}]
    assert queue.usage("study")["reserved"] == [JOB.budget.limits()]
