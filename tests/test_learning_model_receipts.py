"""Scoped model accounting through native learning actions, without provider traffic."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier, local

import pytest

from librsi import LocalLearningStore
from librsi.facade.learning_reasoning import check_model_receipt
from librsi.identity import canonical_json, digest
from librsi.providers.connections import Completion, Provider
from librsi.resources import Budget, Cancelled, Ledger

from .test_adaptive_loop import SHADOW, TRAIN, Proposer, loop
from .test_learning_followup import FRESH, failed
from .test_observe_connections_routing import _PROPOSAL, _book, _configure

_ACCOUNT = "host-private-fixture"
_MODEL = "host-private-model"


def _session(path, generate, *, calls=1, escalate=False, check=None):
    provider = Provider(_ACCOUNT, "Private account", generate, local=True)
    book = _book(path, provider)
    model = dict(provider=_ACCOUNT, model=_MODEL, context=100_000, usd_per_million=1)
    revision = _configure(
        book,
        models=[model, model | dict(model="larger", usd_per_million=2)] if escalate else [model],
        calls=calls,
        tokens=100_000,
        output_tokens=1024,
        escalate=escalate,
    )
    ledger = Ledger(Budget(model_calls=calls, tokens=100_000, compute_units=2 * calls))
    session = book.session(
        ledger,
        revision=revision,
        roles=("hypothesis-generation", "reflection"),
        disclosure=True,
        before_send=check,
    )
    return ledger, session


def _open(path):
    return LocalLearningStore(path, profile_id="ideas", initial_configuration={"offsets": [1]})


def _train(store, session):
    engine = loop(store, proposer=session)
    for task in TRAIN:
        engine.run_task(task)
    return engine


def _completion(call):
    content = Proposer().respond(call.request).content
    return Completion(
        canonical_json({"content": content}),
        provider=call.provider,
        model=call.model,
        tokens=128,
        cost_usd=0.0001,
    )


def test_session_charge_survives_crash_before_submission_and_exact_replay(tmp_path):
    ledger, session = _session(tmp_path, _completion)
    with _open(tmp_path) as store:
        engine = _train(store, session)
        remember = store.remember

        def interrupt(pass_id, key, record):
            remember(pass_id, key, record)
            if key.startswith("action:") and record.action.action_id == "run:ideas":
                raise KeyboardInterrupt()

        store.remember = interrupt
        with pytest.raises(KeyboardInterrupt):
            engine.learn("run", shadow_cases=SHADOW)
        assert len(session.receipts) == 1
    with LocalLearningStore(tmp_path, profile_id="ideas") as store:
        engine = loop(store, proposer=session)
        result = engine.learn("run", shadow_cases=SHADOW)
        assert result.disposition == "activation-disabled"
        assert engine.learn("run", shadow_cases=SHADOW) == result
        (attempt,) = engine.history()
        assert len(attempt.measurements) == 6
        assert attempt.proposal.request.root == session.receipts[0]["request_root"]
        op = attempt.operations[0]
        assert op.resource_usage == {"calls": 1}
        report = attempt.report()
        (usage,) = report["reasoning_usage"]
        (receipt,) = report["model_receipts"]
        assert receipt["request_root"] == attempt.proposal.request.root
        assert receipt["usage"] == usage == op.metadata["reasoning_usage"]
        assert usage["model_calls"] == len(session.receipts) == 1
        assert usage["tokens"] == ledger.usage["tokens"] == 128
        assert usage["compute_units"] == ledger.usage["compute_units"] == 2
        assert usage["cost_usd"] == ledger.usage["cost_usd"] == 0.0001
        (route,) = receipt["attempts"]
        assert route["requested"]["provider"] == route["reported"]["provider"] == digest(_ACCOUNT)
        assert route["requested"]["model"] == route["reported"]["model"] == digest(_MODEL)
        assert route["cost_source"] == route["token_source"] == "measured"
        assert "host-private" not in repr((op.metadata, report, attempt.feedback.value))
        assert "model_receipts" not in attempt.feedback.value
        assert digest(_ACCOUNT) not in repr(attempt.feedback.value)
        # A workflow wrapper can carry inclusive telemetry. Its charges
        # cannot be added to those of the direct action a second time.
        nested = replace(attempt.operations[1], metadata=op.metadata)
        copied = replace(attempt, operations=(op, nested))
        assert copied.report()["model_receipts"] == (receipt,)
        assert copied.feedback.value["reasoning_usage"] == (usage,)
        for change in (dict(status="cancelled"), dict(request_root="other")):
            altered = {**op.metadata, "model_receipt": {**receipt, **change}}
            with pytest.raises(ValueError, match="model receipt"):
                check_model_receipt(replace(op, metadata=altered), attempt.proposal.request)


@pytest.mark.parametrize("scenario", ["ambiguous", "cancelled", "before-send"])
def test_failures_keep_only_incurred_debits_and_no_diagnostics(tmp_path, scenario):
    sent = []

    def check():
        if scenario == "before-send":
            raise Cancelled("private refusal")

    def generate(call):
        sent.append(call)
        if scenario == "ambiguous":
            raise RuntimeError("private transport")
        ledger.cancel()
        return Completion("private completion", model=call.model, tokens=43)

    ledger, session = _session(tmp_path, generate, calls=2, escalate=True, check=check)
    with _open(tmp_path) as store:
        engine = _train(store, session)
        result = engine.learn("run", shadow_cases=SHADOW)
        assert result.disposition == "failed"
        assert engine.learn("run", shadow_cases=SHADOW) == result
        (attempt,) = engine.history()
        assert attempt.proposal is None and not attempt.measurements
        (op,) = attempt.operations
        assert "private" not in repr((op.failure, op.metadata, attempt.feedback.value))
        report = attempt.report()
        if scenario == "before-send":
            assert not sent and not session.receipts
            assert not report["model_receipts"] and not report["reasoning_usage"]
            assert ledger.usage["model_calls"] == 0 and op.failure.classification == "cancelled"
            return
        (receipt,) = report["model_receipts"]
        (route,) = receipt["attempts"]
        (usage,) = report["reasoning_usage"]
        assert usage["model_calls"] == ledger.usage["model_calls"] == len(sent) == 1
        assert usage["tokens"] == ledger.usage["tokens"] == route["charged_tokens"]
        if scenario == "ambiguous":
            assert route["status"] == "unconfirmed"
            assert route["token_source"] == route["cost_source"] == "unknown"
            assert route["tokens"] is route["cost_usd"] is None
            assert usage["tokens"] == sent[0].token_ceiling
            assert usage["cost_usd"] == sent[0].cost_ceiling_usd
        else:
            assert receipt["status"] == op.failure.classification == "cancelled"
            assert route["token_source"] == "measured" and usage["tokens"] == 43
            assert route["cost_source"] == "estimated" and route["cost_usd"] is None


def test_reflection_then_escalation_count_separate_route_decisions(tmp_path):
    def generate(call):
        if call.request.kind == "reflection":
            return Completion(_PROPOSAL, tokens=19)
        if call.model == _MODEL:
            return Completion("bad answer", tokens=17)
        return _completion(call)

    ledger, session = _session(tmp_path, generate, calls=3, escalate=True)
    with _open(tmp_path) as store:
        failed(store, reflect_on_failure=True)
        engine = loop(store, proposer=session, reflect_on_failure=True)
        engine.learn("second", follow_up_to="first", shadow_cases=FRESH)
        first, second = engine.history()
        assert not first.report()["model_receipts"]
        reflected, proposed = second.report()["model_receipts"]
        assert reflected["request_root"] == second.reflection.request.root
        assert proposed["request_root"] == second.proposal.request.root
        assert proposed["role"] == "hypothesis-generation" and reflected["role"] == "reflection"
        assert [x["status"] for x in proposed["attempts"]] == ["invalid proposal", "proposed"]
        usage = second.report()["reasoning_usage"]
        assert [row["model_calls"] for row in usage] == [1, 2]
        assert [row["tokens"] for row in usage] == [19, 17 + 128]
        assert ledger.usage["model_calls"] == 3 and ledger.usage["tokens"] == 164


def test_concurrent_identical_requests_bill_only_their_own_attempt(tmp_path):
    barrier = Barrier(2)
    thread = local()

    def generate(call):
        barrier.wait(timeout=10)
        return Completion("invalid", tokens=thread.tokens)

    ledger, session = _session(tmp_path, generate, calls=2)

    def worker(tokens):
        thread.tokens = tokens
        with _open(tmp_path / str(tokens)) as store:
            engine = _train(store, session)
            engine.learn("same", shadow_cases=SHADOW)
            (report,) = engine.history()[0].report()["model_receipts"]
            return report

    with ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.map(worker, (31, 79))
    assert left["request_root"] == right["request_root"]
    assert left["usage"]["tokens"] == 31 and right["usage"]["tokens"] == 79
    assert left["usage"]["model_calls"] == right["usage"]["model_calls"] == 1
    assert ledger.usage["tokens"] == 110 and ledger.usage["model_calls"] == 2


def test_scoped_metering_never_bypasses_host_override(tmp_path, monkeypatch):
    ledger, session = _session(tmp_path, _completion)

    def deny(request):
        raise Cancelled("private owner decision")

    monkeypatch.setattr(session, "respond", deny)
    with _open(tmp_path) as store:
        engine = _train(store, session)
        assert engine.learn("denied", shadow_cases=SHADOW).disposition == "failed"
        (attempt,) = engine.history()
        assert attempt.operations[0].failure.classification == "cancelled"
        assert not attempt.report()["model_receipts"]
        assert not session.receipts and ledger.usage["model_calls"] == 0
