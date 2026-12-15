"""Run the same failure cases on threads and real, optional local Dask processes."""

from __future__ import annotations

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from threading import Event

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
from librsi.identity import canonical_json
from librsi.resources import Budget, Cancelled

WORKER = Worker("executor", "v1", ("measure",), slots=2, investigations=("study",))


@pytest.fixture(scope="module", params=["native", pytest.param("dask", marks=pytest.mark.slow)])
def drivers(request):
    if request.param == "native":
        with ThreadPoolExecutor(2) as pool:
            yield lambda slot, fn, *args: pool.submit(fn, *args), Event
        return
    dask = pytest.importorskip("distributed")
    with (
        dask.LocalCluster(
            n_workers=2,
            threads_per_worker=1,
            processes=True,
            dashboard_address=None,
            host="127.0.0.1",
            scheduler_kwargs={"dashboard_address": "127.0.0.1:0"},
        ) as cluster,
        dask.Client(cluster) as client,
    ):
        addresses = sorted(client.scheduler_info()["workers"])

        def submit(slot, fn, *args):
            return client.submit(fn, *args, workers=[addresses[slot]], pure=False)

        pids = {submit(i, os.getpid).result(timeout=10) for i in (0, 1)}
        assert len(pids) == 2 and os.getpid() not in pids
        yield submit, dask.Event


@pytest.fixture
def queue(tmp_path):
    queue = ExperimentQueue(tmp_path / "control.sqlite")
    queue.start("study", Budget(evaluations=2, compute_units=6))
    return queue


def _job(name="one"):
    return Experiment("study", name, "measure", "v1", {}, Budget(evaluations=1, compute_units=3))


def _deliver(path, assignment, entered=None, release=None):
    """Simulate delayed or repeated delivery of a valid claim response."""
    queue = ExperimentQueue(path)
    calls = []

    def request(message):
        if message["op"] == "claim":
            return {"lease": assignment}
        return handle_worker(queue, WORKER, message)

    def evaluate(job, ledger):
        calls.append("entered")
        child = ledger.child("model")
        if entered is not None:
            entered.set()
            if release is not None:
                assert release.wait(timeout=10)
            else:
                try:
                    for _ in range(500):
                        Event().wait(0.01)
                        child.check()
                except Cancelled:
                    calls.append("cancelled")
                    raise
                raise AssertionError("child did not stop")
        return {"score": 3}

    try:
        settled = run_one(
            RemoteCoordinator(request), WORKER, {"measure": evaluate}, heartbeat_seconds=0.02
        )
    except LostLease:
        settled = False
    return calls, settled


def test_duplicate_delivery_never_enters_second_evaluator(queue, drivers):
    submit, event = drivers
    root = queue.submit(_job())
    assignment = queue.claim(WORKER).to_dict()
    entered, release = event(), event()
    owner = submit(0, _deliver, queue.path, assignment, entered, release)
    try:
        assert entered.wait(timeout=10)
        duplicate = submit(1, _deliver, queue.path, assignment)
        assert duplicate.result(timeout=10) == ([], False)
    finally:
        release.set()
    assert owner.result(timeout=10) == (["entered"], True)
    assert queue.inspect(root)["status"] == "succeeded"
    assert queue.usage("study")["charged"]["evaluations"] == 1
    assert submit(1, _deliver, queue.path, assignment).result(timeout=10) == ([], False)


def test_cancel_reaches_live_child_and_blocks_delayed_delivery(queue, drivers):
    submit, event = drivers
    roots = [queue.submit(_job(name)) for name in ("active", "delayed")]
    first, delayed = [queue.claim(WORKER).to_dict() for _ in roots]
    entered = event()
    owner = submit(0, _deliver, queue.path, first, entered)
    assert entered.wait(timeout=10)
    queue.cancel("study")
    assert owner.result(timeout=10) == (["entered", "cancelled"], False)
    assert submit(1, _deliver, queue.path, delayed).result(timeout=10) == ([], False)
    assert all(queue.inspect(root)["status"] == "cancelled" for root in roots)
    usage = queue.usage("study")
    assert not usage["reserved"] and usage["charged"]["compute_units"] == 6


def _host_attempt(path, worker_id):
    """The host atomically commits an effect and its receipt, then loses its first reply."""

    def evaluate(job, ledger):
        with (
            closing(sqlite3.connect(path.with_name("host.sqlite"))) as db,
            db,
            ledger.reserve(compute_units=3) as invoice,
        ):
            db.execute("CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, score INTEGER)")
            changed = db.execute("INSERT OR IGNORE INTO effects VALUES (?, 11)", (job.root,))
            (score,) = db.execute("SELECT score FROM effects WHERE id=?", (job.root,)).fetchone()
            invoice.settle(compute_units=3 if changed.rowcount else 0)
        if changed.rowcount:
            raise TimeoutError("lost reply after commit")
        return {"score": score}

    return run_one(
        ExperimentQueue(path), replace(WORKER, worker_id=worker_id), {"measure": evaluate}
    )


def test_retry_on_another_worker_uses_one_host_effect(queue, drivers):
    submit, _ = drivers
    root = queue.submit(_job())
    assert submit(0, _host_attempt, queue.path, "first").result(timeout=10)
    assert queue.inspect(root)["status"] == "ready"
    assert submit(1, _host_attempt, queue.path, "second").result(timeout=10)
    assert not submit(0, _host_attempt, queue.path, "first").result(timeout=10)
    with closing(sqlite3.connect(queue.path.with_name("host.sqlite"))) as db:
        assert db.execute("SELECT * FROM effects").fetchall() == [(root, 11)]
    first, second = queue.inspect(root)["attempts"]
    assert (first["worker"]["worker_id"], second["worker"]["worker_id"]) == ("first", "second")
    assert first["outcome"]["retryable"] and second["outcome"]["output"] == {"score": 11}
    usage = queue.usage("study")["charged"]
    assert usage["evaluations"] == 2 and usage["compute_units"] == 3


@pytest.mark.parametrize("after_commit", [False, True])
def test_retry_identical_invoice_without_rerunning_evaluator(queue, after_commit):
    root = queue.submit(_job())
    messages, calls = [], []

    def request(message):
        if message["op"] == "finish":
            messages.append(canonical_json(message))
            if len(messages) == 1:
                if after_commit:
                    handle_worker(queue, WORKER, message)
                message["output"].clear()
                raise ConnectionError("dropped settlement")
        return handle_worker(queue, WORKER, message)

    def evaluate(job, ledger):
        calls.append(job.root)
        ledger.charge(compute_units=2)
        return {"score": 7}

    assert run_one(RemoteCoordinator(request), WORKER, {"measure": evaluate})
    assert calls == [root] and len(messages) == 2 and messages[0] == messages[1]
    assert queue.inspect(root)["status"] == "succeeded"
    assert queue.usage("study")["charged"]["compute_units"] == 2


def test_cached_start_reply_cannot_admit_a_second_call(queue):
    queue.submit(_job())
    lease = queue.claim(WORKER)
    cached = handle_worker(
        queue, WORKER, {"op": "begin", "lease": lease.to_dict(), "nonce": "earlier"}
    )

    def request(message):
        if message["op"] == "claim":
            return {"lease": lease.to_dict()}
        return cached

    with pytest.raises(LostLease, match="unconfirmed"):
        run_one(RemoteCoordinator(request), WORKER, {"measure": lambda *_: pytest.fail()})


def test_three_method_custom_coordinator_rechecks_liveness(queue):
    queue.submit(_job())

    class Custom:
        def claim(self, worker):
            lease = queue.claim(worker)
            queue.cancel("study")
            return lease

        def renew(self, lease):
            return queue.renew(lease)

        def finish(self, *args, **kwargs):
            pytest.fail("unexpected settlement")

    with pytest.raises(LostLease):
        run_one(Custom(), WORKER, {"measure": lambda *_: pytest.fail()})


@pytest.mark.parametrize("maximum", [1, 2])
def test_started_attempt_expires_under_the_declared_retry_limit(tmp_path, maximum):
    now = 100
    queue = ExperimentQueue(tmp_path / "queue.db", lease_seconds=2, clock=lambda: now)
    queue.start("study", Budget(evaluations=2, compute_units=6))
    root = queue.submit(replace(_job(), max_attempts=maximum))
    original = queue.claim(WORKER)
    assert original is not None
    queue.begin_attempt(original)
    now += 3
    with pytest.raises(LostLease):
        queue.begin_attempt(original)
    assert run_one(queue, WORKER, {"measure": lambda *_: {"score": 5}}) == (maximum == 2)
    history = queue.inspect(root)
    assert len(history["attempts"]) == maximum
    assert history["status"] == ("succeeded" if maximum == 2 else "failed")
    assert queue.usage("study")["charged"]["compute_units"] == 3


def test_unavailable_settlement_stops_after_one_replay(queue):
    root = queue.submit(_job())
    calls = []

    def request(message):
        if message["op"] == "finish":
            calls.append("finish")
            raise TimeoutError("unreachable")
        return handle_worker(queue, WORKER, message)

    def measure(job, ledger):
        calls.append("entered")
        return {"score": 2}

    with pytest.raises(TimeoutError, match="unreachable"):
        run_one(RemoteCoordinator(request), WORKER, {"measure": measure})
    assert calls == ["entered", "finish", "finish"]
    assert queue.inspect(root)["status"] == "running"


@pytest.mark.slow
def test_two_process_dask_matches_native_cost_and_outputs():
    pytest.importorskip("distributed")
    from benchmarks.worker_comparison import compare

    arms = compare(jobs=4, count=25, dask=True)["arms"]
    assert set(arms) == {"serial", "threads", "dask"}
    assert {item["units"] for item in arms.values()} == {100}
    assert len({item["outputs"] for item in arms.values()}) == 1
