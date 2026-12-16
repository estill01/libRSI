"""A native worker can recommend a candidate. The owner tests and prices it."""

from __future__ import annotations

import json
import multiprocessing
from dataclasses import replace

import pytest

from librsi.distributed import ExperimentQueue, LostLease, RemoteCoordinator, Worker, run_one
from librsi.identity import digest
from librsi.intelligence.contracts import Question, Reply
from librsi.intelligence.delegation import Commission
from librsi.intelligence.dispatch import Advisor, Consent, Route
from librsi.intelligence.selection import Offer
from librsi.resources import Budget, Cancelled, Ledger

FIELDS = {"samples": [3, 4, 5]}
RIGHTS = ("consult", "observe", "disclose", "spend", "commission", "experiment")


def _service(path, **kwargs):
    return Commission(
        ExperimentQueue(path),
        contract="predict/v1",
        environment="fit/v1",
        clock=lambda: 100,
        **kwargs,
    )


def _owner(service, authorize=None):
    route = Route(
        offer=Offer("fit", "research", ("fitter/v1",), 8, 2, verification=1),
        send=service,
        stages=("research",),
        fields=("samples",),
        contract=service.contract,
        terms=digest("two"),
        expires_at=200,
        limits={"evaluations": 1, "compute_units": 3},
    )
    return Advisor(
        [route],
        ledger=Ledger(Budget(max_cost_usd=10, evaluations=3, compute_units=8)),
        authorize=authorize or (lambda r, s: Consent(r.root, "owner", 150, RIGHTS)),
        clock=lambda: 100,
    )


def _ask(owner):
    return owner.consult(
        "research",
        {**FIELDS, "protected": [1, 2, 3]},
        operation_id="one",
        context={"application": "test"},
        check=lambda value: set(value) == {"candidate"} and type(value["candidate"]) is int,
    )


def _fit(job, ledger):
    assert set(job.inputs) == {"request_root", "fields"}
    assert job.inputs["fields"] == {"samples": (3, 4, 5)}
    assert job.budget.model_calls == job.budget.tokens == 0
    assert job.max_attempts == 1 and ledger.usage["evaluations"] == 1
    values = job.inputs["fields"]["samples"]
    ledger.charge(compute_units=len(values), cost_usd=0.1)
    ledger.charge(cost_usd=0.2)
    return {"candidate": min(values, key=lambda x: sum(abs(x - v) for v in values))}


def _process(channel):
    """This worker receives a scoped identity and protocol messages, no queue or owner."""
    worker = Worker(**json.loads(channel.recv_bytes()))

    def rpc(message):
        channel.send_bytes(json.dumps(message).encode())
        return json.loads(channel.recv_bytes())

    assert run_one(RemoteCoordinator(rpc), worker, {worker.capabilities[0]: _fit})


def test_independent_process_uses_the_worker_protocol_without_the_queue(tmp_path):
    def launch(worker, request):
        context = multiprocessing.get_context("spawn")
        host, child = context.Pipe()
        process = context.Process(target=_process, args=(child,))
        process.start()
        child.close()
        try:
            host.send_bytes(json.dumps(worker.to_dict()).encode())
            while True:
                assert host.poll(10)
                message = json.loads(host.recv_bytes())
                host.send_bytes(json.dumps(request(message)).encode())
                if message["op"] == "finish":
                    break
            process.join(10)
            assert process.exitcode == 0
        finally:
            host.close()
            if process.is_alive():
                process.terminate()
                process.join(10)

    service = _service(tmp_path / "jobs.sqlite", launch=launch)
    owner = _owner(service)
    response = _ask(owner)
    assert response.read()["candidate"] == 4
    evidence = service.inspect(response.receipt, fields=FIELDS, expires_at=150)
    assert evidence["answer_checked"] and evidence["actual"]["cost_usd"] == 0.3


def test_worker_proposal_is_bound_once_and_can_lose_local_comparison(tmp_path):
    path = tmp_path / "jobs.sqlite"
    service = _service(path, evaluate=_fit)
    owner = _owner(service)
    response = _ask(owner)
    receipt = response.receipt
    assert response.read() == {"candidate": 4}
    assert receipt.actual == {"cost_usd": 0.3, "evaluations": 1, "compute_units": 3}
    assert owner.ledger.remaining_cost_usd == owner.book.remaining_usd == 9.7
    assert owner.ledger.usage["evaluations"] == 1
    assert owner.ledger.usage["compute_units"] == 3

    protected = [1, 2, 3]
    loss = [sum(abs(x - v) for v in protected) for x in (2, response.read()["candidate"])]
    owner.ledger.charge(cost_usd=0.1, evaluations=1)
    result = response.assess(
        disposition="rejected",
        measured=True,
        benefit=loss[0] - loss[1],
        cost=0.4,
        uncertainty=0,
        comparison_root=digest([protected, loss]),
    )
    assert result.net == -4.4 and owner.ledger.remaining_cost_usd == 9.6
    assert owner.book.remaining_usd == 9.7
    with pytest.raises(ValueError, match="already admitted"):
        _ask(owner)

    # Both ends can reopen independently. No new dispatch or worker answer.
    restored = _service(path, evaluate=lambda *_: pytest.fail("duplicate execution"))
    evidence = restored.inspect(receipt, fields=FIELDS, expires_at=150)
    assert evidence["answer_checked"] and evidence["status"] == "succeeded"
    assert evidence["actual"] == receipt.actual and "candidate" not in str(evidence)
    assert evidence["attempt_root"]
    with pytest.raises(ValueError, match="charge"):
        restored.inspect(
            replace(receipt, actual={**receipt.actual, "cost_usd": 0.2}), fields=FIELDS
        )
    with pytest.raises(ValueError, match="answer"):
        restored.inspect(receipt, fields=FIELDS, expires_at=149)
    with pytest.raises(KeyError):
        restored.inspect(receipt, fields={"samples": [4]})
    route = owner.routes[0]
    question = Question(
        operation=receipt.operation,
        stage=receipt.stage,
        contract=route.contract,
        sources=route.offer.sources,
        terms=route.terms,
        fields=FIELDS,
        maximum=route.maximum,
        expires_at=150,
    )
    assert question.root == receipt.request_root
    with pytest.raises(LostLease):
        restored(question.encode())
    with pytest.raises(ValueError, match="another experiment"):
        restored(replace(question, fields={"samples": [1]}).encode())
    for changes in ({"stage": "retrieval"}, {"contract": "other"}, {"maximum": {"cost_usd": 2}}):
        denied = Reply.from_json(restored(replace(question, **changes).encode()))
        assert denied.status == "denied" and not any(denied.actual.values())
    assert restored.inspect(receipt, fields=FIELDS, expires_at=150) == evidence


@pytest.mark.parametrize("lose", ["none", "first", "both"])
def test_remote_protocol_scopes_worker_and_reuses_only_final_receipt(tmp_path, lose):
    messages = []
    retained = []

    def launch(worker, request):
        retained.append(request)
        assert len(worker.investigations) == 1
        with pytest.raises(PermissionError):
            request({"op": "claim", "worker": replace(worker, investigations=None).to_dict()})

        def rpc(message):
            messages.append(json.loads(json.dumps(message)))
            response = request(messages[-1])
            if message["op"] == "finish" and (
                lose == "both" or (lose == "first" and len(messages) == 3)
            ):
                raise TimeoutError("lost after commit")
            return json.loads(json.dumps(response))

        run_one(RemoteCoordinator(rpc), worker, {worker.capabilities[0]: _fit})

    service = _service(tmp_path / "jobs.sqlite", launch=launch)
    owner = _owner(service)
    response = _ask(owner)
    assert response.read()["candidate"] == 4
    assert owner.ledger.usage["cost_usd"] == 0.3
    assert [m["op"] for m in messages] == ["claim", "begin", "finish"] + ["finish"] * (
        lose != "none"
    )
    if lose != "none":
        assert messages[2] == messages[3]
    with pytest.raises(LostLease):
        retained[0](messages[0])


@pytest.mark.parametrize("mode", ["disconnected", "unconfirmed", "expired", "rollback"])
def test_no_implicit_retry_after_ambiguous_worker_delivery(tmp_path, mode):
    now = 100

    def launch(worker, request):
        nonlocal now
        if mode == "disconnected":
            raise ConnectionError("launcher disconnected")
        coordinator = RemoteCoordinator(request)
        lease = coordinator.claim(worker)
        assert lease is not None
        if mode == "unconfirmed":
            with pytest.raises(LostLease, match="unconfirmed"):
                coordinator.finish(lease, usage=Ledger(lease.experiment.budget).usage, output={})
            return
        now = 150 if mode == "expired" else 99
        with pytest.raises(LostLease, match="expired"):
            coordinator.begin_attempt(lease)
        now = 101
        with pytest.raises(LostLease, match="expired"):
            coordinator.begin_attempt(lease)

    service = replace(_service(tmp_path / "jobs.sqlite", launch=launch), clock=lambda: now)
    owner = _owner(service)
    receipt = _ask(owner).receipt
    assert receipt.status == "uncertain" and owner.book.remaining_usd == 8
    state = service.queue.usage("commission/" + receipt.operation)
    assert state["stopped"] == "cancelled" and not state["reserved"]
    assert state["charged"]["cost_usd"] == (0 if mode == "disconnected" else 2)
    with pytest.raises(ValueError, match="already admitted"):
        _ask(owner)


@pytest.mark.parametrize(
    "output, expected", [({}, "abstained"), ({"bad name": True}, "unavailable")]
)
def test_no_encodable_recommendation_still_settles_a_confirmed_bill(tmp_path, output, expected):
    def evaluate(job, ledger):
        _fit(job, ledger)
        return output

    service = _service(tmp_path / "jobs.sqlite", evaluate=evaluate)
    owner = _owner(service)
    receipt = _ask(owner).receipt
    assert receipt.status == expected
    assert receipt.actual["cost_usd"] == 0.3
    assert service.inspect(receipt, fields=FIELDS, expires_at=150)["answer_checked"]


@pytest.mark.parametrize("missing", ["commission", "experiment"])
def test_consulting_does_not_grant_commission_or_experimental_authority(tmp_path, missing):
    service = _service(tmp_path / "jobs.sqlite", evaluate=lambda *_: pytest.fail())
    rights = tuple(r for r in RIGHTS if r != missing)
    owner = _owner(service, lambda r, s: Consent(r.root, "owner", 150, rights))
    assert _ask(owner).receipt.status == "held"
    assert not service.queue.workers() and owner.book.remaining_usd == 10


@pytest.mark.parametrize(
    "mode",
    ["revoked", "withdraw", "late-read", "timeout", "precision", "overrun", "invalid", "error"],
)
def test_withdrawal_ambiguity_and_overrun_are_different_from_a_failed_proposal(tmp_path, mode):
    active = True

    def evaluate(job, ledger):
        nonlocal active
        if mode == "withdraw":
            service.withdraw(next(iter(owner.book.history())))
        if mode == "revoked":
            active = False
        if mode == "overrun":
            ledger.account_usage(cost_usd=3)
        if mode == "precision":
            ledger.charge(cost_usd=0.85)
            ledger.charge(cost_usd=0.15000000000000002)
            return {"candidate": 1}
        recommendation = _fit(job, ledger)
        if mode == "timeout":
            raise TimeoutError("no final bill")
        if mode == "error":
            raise ValueError("known cost of failed trial")
        if mode == "invalid":
            return {"deploy": True}
        return recommendation

    service = _service(tmp_path / "jobs.sqlite", evaluate=evaluate)
    owner = _owner(service, lambda r, s: Consent(r.root, "owner", 150, RIGHTS) if active else None)
    response = _ask(owner)
    receipt = response.receipt
    active = False
    with pytest.raises(PermissionError):
        response.read()
    evidence = service.inspect(receipt, fields=FIELDS, expires_at=150)
    if mode in ("withdraw", "timeout", "precision"):
        assert receipt.status == "uncertain" and receipt.actual is evidence["actual"] is None
        assert owner.ledger.usage["cost_usd"] == 2 and owner.book.remaining_usd == 8
        assert owner.book.history()[receipt.operation]["unresolved"]
        if mode == "precision":
            assert evidence["exact_usage"] == {"cost_usd": "1.00000000000000002"}
        if mode == "withdraw":
            assert evidence["status"] == "cancelled" and evidence["usage"] is None
    elif mode == "overrun":
        assert receipt.status == "overrun" and evidence["status"] == "failed"
        assert owner.ledger.usage["cost_usd"] == 3 and owner.book.remaining_usd == 7
        with pytest.raises(Cancelled):
            owner.ledger.check()
    else:
        assert receipt.status == {"late-read": "answered", "error": "unavailable"}.get(mode, mode)
        assert owner.ledger.usage["cost_usd"] == 0.3 and owner.book.remaining_usd == 9.7
