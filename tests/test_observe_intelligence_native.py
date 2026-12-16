"""Ordinary AdaptiveLoop calls use the same history for supervision and recovery."""

from contextlib import contextmanager
from dataclasses import replace

import pytest

from librsi import LocalLearningStore
from librsi.facade.learning_reasoning import check_model_receipt
from librsi.identity import digest
from librsi.intelligence.adapters import AdvisoryBackend
from librsi.intelligence.contracts import Reply, adapter
from librsi.intelligence.native import _binding, verify_consultation
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.reports import report
from librsi.observatory.service import Service
from librsi.resources import Budget, Ledger

from .test_adaptive_loop import SHADOW, TRAIN, Proposer, loop
from .test_intelligence_dispatch import _advisor, _consent, _route
from .test_observe_adaptive import _decision, _keys, _public
from .test_observe_intelligence import _consultation, _selection
from .test_observe_portable import _copy, _every_step


def _backend(mode, calls, receipts):
    def suggest(question):
        calls.append(question)
        if mode == "uncertain":
            raise TimeoutError("private-transport")
        offsets = question.fields["differences"]
        return Reply(
            request_root=question.root,
            status="answered",
            actual={"cost_usd": 1, "compute_units": 5},
            expires_at=150,
            content={
                "hypotheses": [
                    dict(
                        statement="private-proposal",
                        causal_model={"configuration": {"offsets": group}},
                        predictions=[{"loss": "decrease"}],
                        confidence=0.6,
                    )
                    for group in (offsets, [max(offsets)])
                ]
            },
        )

    route = replace(
        _route(
            adapter(suggest), name="private-source", kind="knowledge", stage="hypothesis-generation"
        ),
        fields=("differences",),
    )
    return AdvisoryBackend(
        _advisor(route, authorize=_consent if mode != "held" else lambda *_: None),
        context={"task": "private-problem"},
        on_receipt=receipts.append,
        project=lambda request: {
            "differences": sorted(
                row["case"]["target"] - row["case"]["base"] for row in request.context["feedback"]
            )
        },
    )


class _Host(Proposer):
    """Exercise missing and invalid receipts independently of a particular transport."""

    def __init__(self, mode):
        super().__init__()
        self.ledger = Ledger(Budget(max_cost_usd=5, compute_units=20))
        self.mode = mode
        self.receipt = replace(_consultation(_selection()), stage="hypothesis-generation")

    @contextmanager
    def _capture_intelligence(self, request, receive):
        self.receive = receive
        try:
            yield
        finally:
            self.receive = None

    def respond(self, request):
        account = self.ledger.child(request.root)
        proposal = super().respond(request)
        row = self.receipt
        with account.reserve(**row.maximum) as reservation:
            bill = dict(row.actual)
            if self.mode == "undercharged":
                bill["cost_usd"] = 0.5
            reservation.settle(**bill)
        if self.mode == "wrong-stage":
            self.receive(replace(row, stage="reflection"))
        elif self.mode != "missing":
            self.receive(row)
            if self.mode == "duplicate":
                self.receive(row)
        return proposal


def _investigate(path, backend):
    with LocalLearningStore(
        path, profile_id="private-project", initial_configuration={"offsets": [1]}, compress=True
    ) as store:
        engine = loop(store, proposer=backend)
        for task in TRAIN:
            engine.run_task(task)
        outcome = engine.learn("private-test", shadow_cases=SHADOW)
    with LocalLearningStore(path, profile_id="private-project") as store:
        recovered = loop(store, proposer=backend)
        assert recovered.learn("private-test", shadow_cases=SHADOW) == outcome
        (attempt,) = recovered.history()
    return attempt


def _proposal(view):
    (item,) = [e for e in view["events"] if e["evidence"].get("stage") == "hypothesis-generation"]
    return item


def test_bound_consultation_survives_restart_without_relaunch_or_history_leak(tmp_path):
    calls, receipts = [], []
    host = _backend("answered", calls, receipts)
    path = tmp_path / "owner"
    attempt = _investigate(path, host)
    (private,) = receipts
    (question,) = calls
    assert question.root == private.request_root and question.fields["differences"] == (3, 4)
    request = attempt.proposal.request
    action = attempt.operations[0]
    verify_consultation(action, request, receipt=private)
    with pytest.raises(ValueError, match="owner record"):
        verify_consultation(
            action, request, receipt=replace(private, grant_root=digest("elsewhere"))
        )
    (receipt,) = attempt.report()["intelligence_receipts"]
    assert receipt["consultation_root"] == private.root
    assert receipt["question_root"] == private.request_root != request.root
    assert "intelligence_receipts" not in attempt.feedback.value
    assert private.root not in repr(attempt.feedback.value)
    assert "private-" not in repr(action.metadata)
    native = Native(path)
    (key,) = _keys(native)
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        service = Service(reader, native=native)
        view = service.read(key)
        _public(view)
        event = _proposal(view)
        call = event["evidence"]["intelligence"]
        assert call["kind"] == "knowledge" and call["eligible"] == call["count"] == 1
        assert call["receipt_root"] == action.metadata["intelligence_receipt_root"]
        assert call["covered"] and call["actual"]["cost_usd"] == view["usage"]["cost_usd"] == 1
        assert view["usage"]["compute_units"] == host.ledger.usage["compute_units"] == 5
        assert _decision(view)["unknown_charges"] == _decision(view)["model_receipts"] == 0
        assert _decision(view)["provider_attempts"] == _decision(view)["intelligence_receipts"] == 1
        assert _decision(view)["training_measurements"] == 6
        html = _copy(service, view)
        assert b"private-" not in html and private.root in report(view)
        snapshots = _every_step(service, html, key, view["seq"])
        start = snapshots[event["seq"] - 2]
        assert private.root not in report(start)
        assert private.root.encode() not in _copy(service, start)
        assert not start["usage"]
    assert calls == [question] and receipts == [private]
    # A new digest cannot make a free-form field, contradictory role or malformed charge safe.
    for change in (
        dict(debug="private-diagnostic"),
        dict(stage="reflection"),
        dict(actual={"cost_usd": 1, "private-secret": 3}),
        dict(actual=None),
        dict(status="private-status"),
        dict(eligible=True),
    ):
        altered = {**receipt, **change}
        metadata = {
            **action.metadata,
            "intelligence_receipt": altered,
            "intelligence_receipt_root": _binding(action, altered),
        }
        with pytest.raises(ValueError):
            check_model_receipt(replace(action, metadata=metadata), request)
    for change in (
        dict(intelligence_receipt_root=digest("swapped")),
        dict(reasoning_usage={"cost_usd": 0}),
    ):
        altered = {**action.metadata, **change}
        with pytest.raises(ValueError):
            check_model_receipt(replace(action, metadata=altered), request)


def test_no_eligible_route_sends_nothing_and_needs_no_spend_reconciliation(tmp_path):
    calls = []
    attempt = _investigate(tmp_path, _backend("held", calls, []))
    assert not calls and attempt.disposition == "failed"
    reader = Native(tmp_path)
    view = reader.read(_keys(reader)[0])
    call = _proposal(view)["evidence"]["intelligence"]
    assert call["kind"] is None and call["reason"] == "no_eligible_offer"
    assert not call["dispatched"] and not call["used"]
    assert call["actual"]["cost_usd"] == view["usage"]["cost_usd"] == 0
    decision = _decision(view)
    assert decision["reasoning_calls"] == 1 and decision["intelligence_receipts"] == 1
    assert decision["unknown_charges"] == decision["provider_attempts"] == 0


@pytest.mark.parametrize(
    "mode", ["uncertain", "undercharged", "missing", "duplicate", "wrong-stage"]
)
def test_unconfirmed_or_inconsistent_calls_retain_ledger_and_withhold_proposal(tmp_path, mode):
    calls = []
    host = _backend(mode, calls, []) if mode == "uncertain" else _Host(mode)
    attempt = _investigate(tmp_path, host)
    assert (
        len(calls if mode == "uncertain" else host.calls) == 1 and attempt.disposition == "failed"
    )
    reader = Native(tmp_path)
    with Observatory(tmp_path / "reader", readonly=True) as observer:
        view = Service(observer, native=reader).read(_keys(reader)[0])
    assert "private-" not in _public(view)
    action = _proposal(view)["evidence"]
    assert action["action_status"] == "failed" and action["result_root"] is None
    assert _decision(view)["unknown_charges"] == 1 and _decision(view)["hypotheses"] == 0
    assert view["usage"]["cost_usd"] == host.ledger.usage["cost_usd"]
    if mode == "uncertain":
        call = action["intelligence"]
        assert call["actual"] is None and call["covered"]
        assert call["maximum"]["cost_usd"] == view["usage"]["cost_usd"] == 2
        assert "Charge unknown" in report(view)
    elif mode == "undercharged":
        assert not action["intelligence"]["covered"]
        assert action["intelligence"]["actual"]["cost_usd"] == 1
        assert view["usage"]["cost_usd"] == 0.5
    else:
        assert "intelligence" not in action and action["intelligence_incomplete"]
        assert _decision(view)["provider_attempts"] is None
        assert view["usage"]["cost_usd"] == 1
