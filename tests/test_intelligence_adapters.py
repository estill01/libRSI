"""Use both ends of the same contract with an ordinary reasoning application."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from typing import Any, cast

import pytest

from librsi.identity import digest
from librsi.intelligence.adapters import AdvisoryBackend, reasoning_transport
from librsi.intelligence.contracts import Question, Reply, adapter
from librsi.intelligence.dispatch import Advisor, CallBook, Consent, Consultation, Route
from librsi.intelligence.selection import Offer
from librsi.providers.connections import Completion
from librsi.reasoning import REASONING_KINDS, ReasoningBackend, ReasoningResult
from librsi.resources import Budget, Ledger
from tests.test_block9_reasoning_records import VALID_CONTENT, _context
from tests.test_observe_connections_routing import _DEEP, _PROPOSAL, _book, _configure, _local

PROPOSALS = cast(dict[str, dict[str, Any]], VALID_CONTENT)
SERVICE: dict[str, Any] = {
    "contract": "ideas/v1",
    "sources": ("service-1",),
    "fields": ("aggregate",),
}
LIMITS = dict(compute_units=3)
RIGHTS = ("observe", "disclose", "consult", "spend")


def _advisor(send, *, book=None, limits=None, kind="advice", expires=110):
    route = Route(
        offer=Offer("source", kind, SERVICE["sources"], 3, 0.2),
        send=send,
        stages=tuple(sorted(REASONING_KINDS)),
        fields=SERVICE["fields"],
        contract=SERVICE["contract"],
        terms=digest("terms"),
        expires_at=expires,
        limits=limits or LIMITS,
    )
    return Advisor(
        [route],
        ledger=Ledger(Budget(max_cost_usd=2)),
        book=book,
        clock=lambda: 100,
        authorize=lambda r, stage: Consent(r.root, "v1", expires, RIGHTS),
    )


def _backend(advisor, observer=None) -> AdvisoryBackend:
    return AdvisoryBackend(
        advisor,
        context=lambda request: {"local": True},
        project=lambda request: {"aggregate": 4, "raw": "private"},
        on_receipt=observer,
    )


@pytest.mark.parametrize("kind", sorted(REASONING_KINDS))
def test_all_structured_stages_rebind_to_the_owner_only_after_validation(kind, tmp_path):
    _, snapshot, original = _context(kind)
    received = []

    def build(meter):
        class Agent:
            def respond(self, scoped):
                received.append(scoped)
                meter.charge(cost_usd=0.1, compute_units=2)
                return ReasoningResult.propose(
                    request=scoped, content=PROPOSALS[scoped.kind], narration="provider only"
                )

        return Agent()

    bound = reasoning_transport(
        build, **SERVICE, instructions={kind: "Study the count"}, clock=lambda: 100
    )
    receipts: list[Consultation] = []
    file = tmp_path / "budget.sqlite"
    with CallBook(file, profile="app", limit_usd=1) as book:
        agent = _backend(_advisor(bound, book=book), receipts.append)
        assert isinstance(agent, ReasoningBackend)
        response = agent.respond(original)
        assert response.request == original and response.lineage == (
            original.ref,
            *original.input_refs,
        )
        assert response.narration is None and not response.metadata
        assert digest(response.content) == digest(PROPOSALS[kind])
        assert agent.ledger.usage["cost_usd"] == 0.1 and book.remaining_usd == 0.9
        assert agent.ledger.child(original.root).usage["compute_units"] == 2
    with (
        CallBook(file, profile="app", limit_usd=1) as reopened,
        pytest.raises(ValueError, match="already admitted"),
    ):
        _backend(_advisor(bound, book=reopened)).respond(original)
    (request,) = received
    (receipt,) = receipts
    assert request.target_snapshot is None and snapshot.ref not in request.lineage
    assert request.context == {"aggregate": 4} and request.kind == original.kind
    assert request.instruction == "Study the count"
    assert (
        request.request_id == receipt.operation
        and request.input_refs[0].root == receipt.request_root
    )


def test_native_connections_charge_one_real_session_to_one_request(tmp_path):
    invocations = []

    def invoke(call):
        invocations.append(call)
        return Completion(_PROPOSAL, model="deep", tokens=25, cost_usd=0.0001)

    catalog = _book(tmp_path, _local(invoke))
    revision = _configure(catalog, models=[_DEEP], calls=1, tokens=4096, output_tokens=256)

    def build(meter):
        return catalog.session(meter, revision=revision, roles=("reflection",), disclosure=True)

    _, _, task = _context("reflection")
    receipts: list[Consultation] = []
    owner = _advisor(
        reasoning_transport(
            build, **SERVICE, instructions={"reflection": "Review totals"}, clock=lambda: 100
        ),
        limits={"model_calls": 1, "tokens": 4096, "compute_units": 2},
        kind="model",
    )
    result = _backend(owner, receipts.append).respond(task)
    assert result.content["summary"] == "Follow up"
    (called,) = invocations
    assert called.request.context == {"aggregate": 4}
    assert called.request.target_snapshot is None
    assert task.instruction not in called.prompt and task.input_refs[0].root not in called.prompt
    (receipt,) = receipts
    assert (
        receipt.used
        and receipt.actual is not None
        and receipt.actual["model_calls"] == 1
        and receipt.actual["tokens"] == 25
    )
    assert receipt.actual["cost_usd"] == 0.0001
    assert all(owner.ledger.usage[k] == v for k, v in receipt.actual.items())


def test_concurrent_calls_have_scoped_observers_without_tail_reads():
    barrier = Barrier(2)

    def serve(q: Question):
        barrier.wait(timeout=5)
        return Reply(
            request_root=q.root,
            status="answered",
            content=PROPOSALS[q.stage],
            actual={"compute_units": 1, "cost_usd": 0.1},
            expires_at=q.expires_at,
        )

    agent = _backend(_advisor(adapter(serve)))

    def ask(kind):
        _, _, task = _context(kind)
        observations: list[Consultation] = []
        with agent._capture_intelligence(task, observations.append):
            agent.respond(task)
        (one,) = observations
        assert one.stage == kind
        return one.operation

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(ask, ["reflection", "explanation"]))
    assert len(set(results)) == 2 and agent.ledger.usage["cost_usd"] == 0.2


def test_unpinned_service_or_misattributed_result_retains_uncertainty():
    _, _, other = _context("reflection")

    class Wrong:
        def respond(self, q):
            return ReasoningResult.propose(request=other, content=PROPOSALS["reflection"])

    server = reasoning_transport(
        lambda ledger: Wrong(), **SERVICE, instructions={"reflection": "Review"}, clock=lambda: 100
    )
    advisor = _advisor(server)
    private = _backend(advisor).advise(other)
    assert private.receipt.status == "uncertain" and advisor.ledger.usage["cost_usd"] == 0.2
    with pytest.raises(PermissionError):
        private.read()
    for key, val in (
        ("sources", ("different",)),
        ("contract", "v2"),
        ("fields", {"private": 1}),
        ("stage", "explanation"),
        ("expires_at", 99),
    ):
        q = Question(
            operation=digest("id"),
            stage="reflection",
            contract=SERVICE["contract"],
            sources=SERVICE["sources"],
            fields={"aggregate": 4},
            terms=digest("t"),
            expires_at=110,
            maximum={"cost_usd": 0.2},
        )
        with pytest.raises(PermissionError):
            change: dict[str, Any] = {key: val}
            server(replace(q, **change).encode())
