"""Focused regressions for symbolic proofs and distributed work boundaries."""

from __future__ import annotations

from dataclasses import replace
from threading import Event

import pytest

from librsi.distributed import (
    Experiment,
    ExperimentQueue,
    Lease,
    LostLease,
    RemoteCoordinator,
    Worker,
    handle_worker,
    run_one,
    run_workers,
)
from librsi.resources import Budget
from librsi.symbolic import Expression, verify


@pytest.mark.parametrize("source", ["0.10000000000000001", "9007199254740993.0", "1e-324"])
def test_exact_verification_rejects_silently_rounded_literals(source):
    # Python's AST rounds these to 0.1, 9007199254740992 and 0 respectively.
    # Neither a formula nor its domain may acquire a proof after that change.
    with pytest.raises(ValueError, match="precision"):
        Expression(source)
    x = Expression("x")
    with pytest.raises(ValueError, match="precision"):
        verify(x, x, assumptions=(f"x > {source}",))
    with pytest.raises(ValueError, match="precision"):
        verify(x, x, invariants=(f"value > {source}",))


def test_exact_decimal_proof_and_domain_witness():
    original = Expression("x * 1.0e-1 + 0.2_0")
    candidate = Expression("(x+2)/10")
    assert verify(original, candidate).status == "verified"
    invalid = verify(original, Expression("x/10"), assumptions=("x == 0",))
    assert invalid.status == "counterexample"
    assert float(invalid.counterexample["x"]) == 0
    with pytest.raises(ValueError, match="verified"):
        invalid.replacement()
    with pytest.raises(ValueError, match="expansion"):
        verify(original, candidate, assumptions=("(x+x+x)**8 > 0",))


def test_remote_assignment_is_checked_against_capacity_and_authorized_scope():
    worker = Worker("owner", "v1", ("evaluate",), capacity={"gpu": 1}, investigations=("red",))
    task = Experiment("red", "candidate", "evaluate", "v1", {}, requirements={"gpu": 1})
    calls = []

    class Misrouted:
        assignment: Lease

        def claim(self, worker):
            return self.assignment

        def finish(self, *args, **kwargs):
            calls.append("finish")

        def renew(self, lease):
            calls.append("renew")
            return 100.0

    endpoint = Misrouted()
    client = RemoteCoordinator(lambda _: {"lease": endpoint.assignment.to_dict()})

    def evaluate(*_):
        calls.append("executed")
        return {}

    for job in (
        replace(task, requirements={"gpu": 2}),
        replace(task, investigation="blue"),
        replace(task, capability="unbound"),
        replace(task, environment="v2"),
    ):
        endpoint.assignment = Lease(job, worker, 1, "attempt", 100.0)
        with pytest.raises(LostLease):
            client.claim(worker)
        with pytest.raises(LostLease):
            run_one(endpoint, worker, {"evaluate": evaluate})
        with pytest.raises(LostLease):
            handle_worker(endpoint, worker, {"op": "claim", "worker": worker.to_dict()})
        for op in ("renew", "finish"):
            with pytest.raises(PermissionError):
                handle_worker(endpoint, worker, {"op": op, "lease": endpoint.assignment.to_dict()})
    assert calls == []


def test_invalid_remote_lease_fields_do_not_authorize_work(tmp_path):
    queue = ExperimentQueue(tmp_path / "queue.db")
    queue.start("study", Budget(evaluations=1))
    job = Experiment("study", "example", "run", "v1", {})
    queue.submit(job)
    worker = Worker("trusted", "v1", ("run",))
    current = queue.claim(worker)
    assert current is not None
    for invalid in (
        {"attempt": True},
        {"attempt": 1.0},
        {"attempt": 0},
        {"attempt": job.max_attempts + 1},
        {"expires_at": float("nan")},
        {"expires_at": False},
        {"token": ""},
    ):
        message = {"op": "renew", "lease": {**current.to_dict(), **invalid}}
        with pytest.raises(ValueError):
            handle_worker(queue, worker, message)
    assert len(queue.inspect(job.root)["attempts"]) == 1
    assert queue.renew(current) >= current.expires_at


def test_heterogeneous_workers_revisit_work_blocked_by_a_reservation(tmp_path):
    reserved, observed = Event(), Event()
    first = Worker("worker1", "env", ("a",))
    second = Worker("worker2", "env", ("b",))

    class OrderedQueue(ExperimentQueue):
        def claim(self, worker):
            if worker == second:
                assert reserved.wait(5)
            lease = super().claim(worker)
            if worker == second and not observed.is_set():
                assert lease is None
                observed.set()
            return lease

    queue = OrderedQueue(tmp_path / "queue.db")
    queue.start("shared", Budget(evaluations=2))
    active = Experiment("shared", "one", "a", "env", {}, budget=Budget(evaluations=2))
    pending = Experiment("shared", "two", "b", "env", {})
    for job in (active, pending):
        queue.submit(job)

    def hold_reservation(*_):
        reserved.set()
        assert observed.wait(5)
        return {"first": True}

    bindings = {"a": hold_reservation, "b": lambda *_: {"second": True}}
    assert run_workers(queue, [first, second], bindings) == 2
    assert queue.usage("shared")["charged"]["evaluations"] == 2
    for job in (active, pending):
        history = queue.inspect(job.root)
        assert history["status"] == "succeeded"
        assert len(history["attempts"]) == 1


@pytest.mark.parametrize("resource", ["worker", "investigation"])
def test_fractional_concurrent_capacity_is_exact_at_the_limit(tmp_path, resource):
    queue = ExperimentQueue(tmp_path / "queue.db")
    worker = Worker("worker", "env", ("score",), slots=3, capacity={"cpu": 0.3})
    queue.start("study", Budget(evaluations=3, memory_mb=0.3))
    jobs = [
        Experiment(
            "study",
            str(i),
            "score",
            "env",
            {},
            requirements={"cpu": amount if resource == "worker" else 0},
            budget=Budget(evaluations=1, memory_mb=amount if resource == "investigation" else 0),
        )
        for i, amount in enumerate((0.1, 0.2, 0.01))
    ]
    for job in jobs:
        queue.submit(job)
    for job in jobs[:2]:
        lease = queue.claim(worker)
        assert lease is not None and lease.experiment == job
    assert queue.claim(worker) is None
    assert queue.inspect(jobs[2].root)["status"] == "ready"
    queue.cancel("study")
    assert queue.usage("study")["charged"]["evaluations"] == 2
    assert queue.usage("study")["reserved"] == []


def test_installed_offline_example_crosses_cli_http_and_mcp(tmp_path, capsys):
    """This test also runs from a standalone copy against an isolated wheel."""
    import asyncio
    import json

    from fastapi.testclient import TestClient
    from mcp import Client

    from librsi.cli import main
    from librsi.cli.autonomous import offline_binding
    from librsi.http import HTTPTokenPolicy, create_http_app
    from librsi.mcp import create_mcp_server
    from librsi.service import LibRSIService

    def cli(operation, *args):
        assert main(["--data-dir", str(tmp_path), "autonomous", operation, *args]) == 0
        return json.loads(capsys.readouterr().out)

    run_id = "same-investigation"
    plan = cli("plan")
    assert plan["data"]["ready"] and plan["data"]["budget"]["max_cost_usd"] == 0
    assert cli("history")["data"]["total"] == 0
    run = cli("improve", "--run-id", run_id)
    data = run["data"]
    assert data["best_candidate"] == {"offset": 2} and data["active"] == {"offset": 0}
    assert data["resource_usage"]["model_calls"] == 0
    assert data["experiments"] and data["discoveries"] and data["disposition"] == "qualified"
    history = cli("history")
    assert history["data"] == {"items": [data], "total": 1}
    maintenance = cli("maintain")
    expected = {"plan": plan, "improve": run, "history": history, "maintain": maintenance}

    binding = offline_binding()
    with LibRSIService.local(tmp_path, improvement_bindings=(binding,)) as service:
        policy = HTTPTokenPolicy.from_tokens(read_token="observer", mutate_token="operator")
        with TestClient(create_http_app(service, token_policy=policy, close_service=False)) as http:
            prefix = "/v1/autonomous/offline/"
            http.headers.update({"authorization": "Bearer operator"})
            payload = {"run_id": run_id}
            assert http.post(prefix + "improve", json={**payload, "adopt": True}).status_code == 403
            for op, document in expected.items():
                response = (
                    http.get(prefix + op)
                    if op == "history"
                    else http.post(prefix + op, json=payload if op == "improve" else {})
                )
                assert response.status_code == 200
                assert response.json() == document

        async def replay():
            async with Client(create_mcp_server(service)) as client:
                for op, document in expected.items():
                    args = {"name": "offline"}
                    if op == "improve":
                        args["run_id"] = run_id
                    answer = await client.call_tool("librsi_autonomous_" + op, args)
                    assert not answer.is_error and answer.structured_content == document

        asyncio.run(replay())
    assert cli("history") == history


def test_serving_continues_during_remote_evaluation_and_cancellation(tmp_path):
    import json
    from concurrent.futures import ThreadPoolExecutor

    from librsi.autonomous import RSI, Target

    target = Target.function(
        lambda x, delta: x + delta,
        name="offset",
        initial={"delta": 0},
        space={"delta": [0, 1, 2]},
        version="1",
    )
    profile = RSI.open(tmp_path / "profile")
    assert profile.execute(target, 40) == 40
    queue = ExperimentQueue(tmp_path / "queue.db")
    queue.start("study", Budget(evaluations=1))
    task = Experiment("study", "offset-2", "score", target.root, {"delta": 2})
    queue.submit(task)
    worker = Worker("observer", target.root, ("score",), investigations=("study",))
    started, finish = Event(), Event()

    def request(message):
        return json.loads(json.dumps(handle_worker(queue, worker, json.loads(json.dumps(message)))))

    def evaluate(job, ledger):
        candidate = target.execute(job.inputs, 40, ledger)
        started.set()
        assert finish.wait(5)
        return {"candidate": candidate}

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(run_one, RemoteCoordinator(request), worker, {"score": evaluate})
        try:
            assert started.wait(5)
            assert queue.inspect(task.root)["status"] == "running"
            assert profile.execute(target, 41) == 41
            queue.cancel("study")
            assert profile.execute(target, 42) == 42
        finally:
            finish.set()
        with pytest.raises(LostLease):
            future.result(timeout=5)
    assert queue.inspect(task.root)["status"] == "cancelled"
    assert queue.usage("study")["charged"]["evaluations"] == 1
    assert profile.history() == () and profile.active(target) == target.initial


def test_host_decimal_precision_cannot_overbook_workers_or_investigations(tmp_path):
    from decimal import localcontext

    for dimension in ("cpu", "memory"):
        queue = ExperimentQueue(tmp_path / f"{dimension}.db")
        queue.start("group", Budget(evaluations=2, memory_mb=0.3))
        worker = Worker("executor", "v1", ("measure",), slots=2, capacity={"cpu": 0.3})
        for amount in (0.14, 0.17):
            queue.submit(
                Experiment(
                    "group",
                    str(amount),
                    "measure",
                    "v1",
                    {},
                    budget=Budget(evaluations=1, memory_mb=amount if dimension == "memory" else 0),
                    requirements={"cpu": amount if dimension == "cpu" else 0},
                )
            )
        with localcontext() as context:
            context.prec = 1
            assert queue.claim(worker) is not None
            assert queue.claim(worker) is None
        assert len(queue.usage("group")["reserved"]) == 1
