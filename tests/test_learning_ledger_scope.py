"""Attribution and recovery of ordinary AdaptiveLoop reasoning invocations."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from threading import Barrier, local

import pytest

from librsi import LocalLearningStore, Observation, ReasoningResult, Transition, record_from_dict
from librsi.facade import learning_reasoning
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.service import Service
from librsi.resources import Budget, Ledger

from .test_adaptive_loop import SHADOW, TRAIN, Proposer, loop
from .test_learning_followup import FRESH, failed
from .test_learning_legacy import FIXTURES
from .test_learning_model_receipts import _session


class Rule:
    """A metered local rule. Deliberate failures keep the test at the reasoning boundary."""

    def __init__(self, run, ledger=None):
        self.ledger = ledger or Ledger(Budget())
        self.run = run
        self.calls = []

    def respond(self, request):
        self.calls.append(request)
        self.run(self.ledger.child(request.root))
        raise ValueError("private rejection")


def _open(path):
    return LocalLearningStore(
        path, profile_id="same", initial_configuration={"offsets": [1]}, compress=True
    )


def _train(store, rule):
    engine = loop(store, proposer=rule)
    for task in TRAIN:
        engine.run_task(task)
    return engine


def _run(path, rule):
    with _open(path) as store:
        engine = _train(store, rule)
        assert engine.learn("pass", shadow_cases=SHADOW).disposition == "failed"
        (attempt,) = engine.history()
        assert "private rejection" not in str(attempt.operations)
        return attempt.report()


def _watched(path):
    reader = Native(path)
    (key,) = [r["id"] for r in reader.view()["journals"] if r["kind"] == "learning"]
    view = reader.read(key)
    (event,) = [
        row for row in view["events"] if row["evidence"].get("stage") == "hypothesis-generation"
    ]
    assert not reader.read(key, through=1)["usage"]
    return view["usage"], event["evidence"], view["events"][-1]["evidence"]["decision"]


def test_repeated_request_costs_only_its_own_postings_and_retains_prior_caps(tmp_path):
    now = [0.0]
    ledger = Ledger(Budget(compute_units=14, tokens=40, max_cost_usd=0.04), clock=lambda: now[0])
    peaks = iter([30, 8])

    def nested(account):
        level = next(peaks)
        account.charge(compute_units=2)
        with account.child("child").reserve(compute_units=5, tokens=30, cost_usd=0.03) as bill:
            bill.settle(compute_units=5, tokens=10, cost_usd=0.01)
        account.charge(memory_mb=level)
        now[0] += 2.0

    rule = Rule(nested, ledger)
    first = _run(tmp_path / "a", rule)
    now[0] += 50.0
    second = _run(tmp_path / "b", rule)
    assert rule.calls[0] == rule.calls[1]
    assert first["reasoning_accounts"] == second["reasoning_accounts"]
    assert first["reasoning_accounts"][0] == dict(
        scope="invocation", request_root=rule.calls[0].root, calls=1, usage_index=0
    )
    for path, bill, peak in (("a", first, 30), ("b", second, 8)):
        (amount,) = bill["reasoning_usage"]
        assert amount["compute_units"] == 7 and amount["seconds"] == 2.0
        assert amount["tokens"] == 10 and amount["cost_usd"] == 0.01
        assert amount["memory_mb"] == peak
        usage, step, decision = _watched(tmp_path / path)
        assert step["reasoning_usage_scope"] == "invocation"
        assert usage == amount and decision["unknown_charges"] == 0
        assert _run(tmp_path / path, rule) == bill
    assert len(rule.calls) == 2 and ledger.remaining_compute_units == 0
    assert ledger.usage["tokens"] == 20 and ledger.usage["cost_usd"] == 0.02
    assert ledger.usage["seconds"] == 54 and ledger.usage["memory_mb"] == 30
    ledger.cancel()
    denied = _run(tmp_path / "denied", rule)
    assert not any(denied["reasoning_usage"][0].values()) and len(rule.calls) == 2
    assert denied["reasoning_accounts"][0]["calls"] == 0


def test_interleaved_identical_requests_retained_reservations_and_named_caps(tmp_path):
    barrier = Barrier(2)
    worker = local()

    def nested(account):
        with account.child("child").reserve(tokens=100, model_calls=1) as bill:
            barrier.wait(timeout=10)
            if worker.tokens == 100:
                raise TimeoutError("lost response")
            bill.settle(tokens=31, model_calls=1)

    rule = Rule(nested, Ledger(Budget(tokens=200, model_calls=2)))

    def run(n):
        worker.tokens = n
        result = _run(tmp_path / str(n), rule)
        return result["reasoning_usage"][0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, lost = pool.map(run, (31, 100))
    assert rule.calls[0] == rule.calls[1]
    assert (first["tokens"], lost["tokens"]) == (31, 100)
    assert first["model_calls"] == lost["model_calls"] == 1
    assert rule.ledger.usage["tokens"] == 131 and rule.ledger.remaining_model_calls == 0


@pytest.mark.parametrize("source", ["worker", "open", "outside", "deduplicated"])
def test_unassignable_charges_never_become_a_zero_or_partial_invoice(tmp_path, source):
    ledger = Ledger(Budget())
    with ExitStack() as stack:
        if source == "deduplicated":
            ledger.charge(tokens=7, operation_id="existing")
        if source == "outside":
            # A backend using the parent account bypasses the request-level contract.
            ledger.charge(tokens=7)

        def post(account):
            if source == "outside":
                ledger.charge(tokens=5)
            elif source == "deduplicated":
                assert not account.charge(tokens=7, operation_id="existing")
            else:
                account.charge(tokens=2)
                if source == "open":
                    stack.enter_context(account.reserve(tokens=5))
                else:
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        pool.submit(account.charge, tokens=5).result()

        result = _run(tmp_path, Rule(post, ledger))
        assert result["reasoning_usage"] == ()
        (account,) = result["reasoning_accounts"]
        assert account["scope"] == "unattributed" and account["usage_index"] is None
        usage, step, decision = _watched(tmp_path)
        assert "tokens" not in usage and step["reasoning_usage_scope"] == "unattributed"
        assert decision["unknown_charges"] == decision["reasoning_calls"] == 1
    assert ledger.usage["tokens"] == (12 if source == "outside" else 7)


def test_historical_account_balance_stays_in_history_without_new_pass_credit(tmp_path, monkeypatch):
    recorded = learning_reasoning.recorded_action

    def legacy(store, key, action, execute):
        def historical(item):
            result = execute(item)
            return replace(result, metadata={"reasoning_usage": {"tokens": 600}})

        return recorded(store, key, action, historical)

    monkeypatch.setattr(learning_reasoning, "recorded_action", legacy)
    rule = Rule(lambda account: account.charge(tokens=4))
    old = _run(tmp_path, rule)
    assert old["reasoning_accounts"][0]["scope"] == "legacy-account"
    assert old["reasoning_usage"] == ({"tokens": 600},)
    usage, event, decision = _watched(tmp_path)
    assert event["reasoning_usage_scope"] == "legacy-account"
    assert "tokens" not in usage and decision["unknown_charges"] == 1
    with _open(tmp_path) as store:
        (row,) = loop(store, proposer=rule).history()
        assert row.feedback.value["reasoning_usage"] == old["reasoning_usage"]
        assert "reasoning_accounts" not in row.feedback.value


@pytest.mark.parametrize("phase", ["pending", "completed"])
def test_v1_native_recordings_still_open_without_inferred_dispatch(tmp_path, phase):
    fixture = FIXTURES["fixtures"][phase]
    path = tmp_path / "saved"
    with LocalLearningStore(
        path, profile_id=fixture["profile_id"], initial_configuration={"offsets": [1]}
    ) as store:
        for item in fixture["feedback"]:
            observation = record_from_dict(item)
            assert isinstance(observation, Observation)
            store.record_feedback(observation)
        inputs = record_from_dict(fixture["inputs"])
        assert isinstance(inputs, Observation)
        store.begin_pass(inputs)
        for row in fixture["transitions"]:
            step = record_from_dict(row)
            assert isinstance(step, Transition)
            if result := step.event.result:
                store.remember("legacy", f"action:{result.action.root}", result)
            state = store.runtime.append(step)
        assert state.root == fixture["state_root"]
        if phase == "completed":
            store.finish_pass("legacy", record_from_dict(fixture["native"]))
    with Observatory(tmp_path / "empty", readonly=True) as db:
        reader = Native(path)
        (key,) = [r["id"] for r in reader.view()["journals"] if r["kind"] == "learning"]
        snapshot = Service(db, native=reader).read(key)
        assert not snapshot["usage"]
        (step,) = [
            e["evidence"]
            for e in snapshot["events"]
            if e["evidence"].get("stage") == "hypothesis-generation"
        ]
        assert step["reasoning_usage_scope"] == ("unreported" if phase == "completed" else None)
        assert snapshot["events"][-1]["evidence"]["decision"]["pending"] == (phase == "pending")


def test_reflection_and_proposal_add_exact_counts_but_keep_the_peak(tmp_path):
    class Follow:
        ledger = Ledger(Budget())

        def respond(self, request):
            account = self.ledger.child(request.root)
            if request.kind == "reflection":
                account.charge(compute_units=2**53, memory_mb=7)
                return ReasoningResult.propose(
                    request=request,
                    content={
                        "summary": "Earlier pass failed.",
                        "observations": ["No proposal was accepted."],
                        "open_questions": [],
                    },
                )
            account.charge(compute_units=1, memory_mb=4)
            raise ValueError("unavailable")

    follow = Follow()
    with _open(tmp_path) as store:
        failed(store, reflect_on_failure=True)
        engine = loop(store, proposer=follow, reflect_on_failure=True)
        assert (
            engine.learn("next", shadow_cases=FRESH, follow_up_to="first").disposition == "failed"
        )
        accounts = engine.history(limit=1)[0].report()["reasoning_accounts"]
        assert [r["scope"] for r in accounts] == ["invocation", "invocation"]
        assert [r["usage_index"] for r in accounts] == [0, 1]
    reader = Native(tmp_path)
    (view,) = [
        result
        for journal in reader.view()["journals"]
        if journal["kind"] == "learning"
        and (result := reader.read(journal["id"]))["events"][0]["evidence"]["sequence"] == 2
    ]
    assert view["usage"]["compute_units"] == follow.ledger.usage["compute_units"] == 2**53 + 1
    assert view["usage"]["memory_mb"] == follow.ledger.usage["memory_mb"] == 7


@pytest.mark.parametrize("phase", ["after-marker", "before-cache", "after-cache"])
def test_dispatch_only_never_permits_another_send_or_an_invented_bill(tmp_path, phase):
    rule = Rule(lambda account: account.charge(compute_units=7))
    with _open(tmp_path) as store:
        engine = _train(store, rule)
        save = store.remember

        def crash(pass_id, key, record):
            if phase == "before-cache" and key.startswith("action:"):
                raise KeyboardInterrupt
            save(pass_id, key, record)
            if (phase == "after-marker" and key.startswith("reasoning-dispatch:")) or (
                phase == "after-cache" and key.startswith("action:")
            ):
                raise KeyboardInterrupt

        store.remember = crash
        with pytest.raises(KeyboardInterrupt):
            engine.learn("pass", shadow_cases=SHADOW)
    usage, step, decision = _watched(tmp_path)
    assert step["reasoning_usage_scope"] == "pending" and not usage
    assert decision["reasoning_calls"] is None and decision["pending"]
    # A different backend under the same host identity cannot bypass a saved intent.
    replacement = Proposer()
    result = _run(tmp_path, replacement)
    assert _run(tmp_path, rule) == result and not replacement.calls
    assert len(rule.calls) == int(phase != "after-marker")
    assert rule.ledger.usage["compute_units"] == (0 if phase == "after-marker" else 7)
    usage, step, decision = _watched(tmp_path)
    if phase == "after-cache":
        assert step["reasoning_usage_scope"] == "invocation"
        assert usage["compute_units"] == 7 and decision["reasoning_calls"] == 1
    else:
        assert step["reasoning_usage_scope"] == "interrupted"
        assert decision["reasoning_calls"] is decision["provider_attempts"] is None
        assert "compute_units" not in usage and decision["unknown_charges"] == 1
        assert not result["reasoning_usage"] and result["reasoning_accounts"][0]["calls"] is None


@pytest.mark.parametrize("committed", [False, True])
def test_storage_error_before_dispatch_must_propagate_before_any_provider_work(tmp_path, committed):
    rule = Rule(lambda account: account.charge(compute_units=7))
    with _open(tmp_path) as store:
        engine = _train(store, rule)
        save = store.remember

        def lost(pass_id, key, record):
            if key.startswith("reasoning-dispatch:"):
                if committed:
                    save(pass_id, key, record)
                raise OSError("private storage path")
            save(pass_id, key, record)

        store.remember = lost
        with pytest.raises(OSError, match="private storage"):
            engine.learn("pass", shadow_cases=SHADOW)
        assert store.pending_pass == "pass" and not rule.calls
        assert not engine.history()[0].operations
    result = _run(tmp_path, rule)
    assert len(rule.calls) == int(not committed)
    assert result["reasoning_accounts"][0]["scope"] == (
        "interrupted" if committed else "invocation"
    )


@pytest.mark.parametrize("scoped", [False, True])
def test_propagated_interrupt_keeps_the_failing_attempt_before_resume(tmp_path, scoped):
    calls = []

    def interrupt(call):
        calls.append(call)
        if not scoped:
            call.charge(compute_units=7)
        raise KeyboardInterrupt("private interruption")

    if scoped:
        ledger, proposer = _session(tmp_path, interrupt)
    else:
        ledger = Ledger(Budget())
        proposer = Rule(interrupt, ledger)
    with _open(tmp_path) as store:
        engine = _train(store, proposer)
        with pytest.raises(KeyboardInterrupt, match="private interruption"):
            engine.learn("pass", shadow_cases=SHADOW)
    result = _run(tmp_path, proposer)
    assert len(calls) == 1 and "private interruption" not in str(result)
    if scoped:
        (receipt,) = result["model_receipts"]
        assert receipt["status"] == "interrupted" and receipt["usage"] is None
        assert receipt["attempts"][0]["charged_tokens"] == ledger.usage["tokens"] > 0
        assert ledger.usage["model_calls"] == 1
        usage, step, decision = _watched(tmp_path)
        assert not usage and step["reasoning_usage_scope"] == "model-receipt"
        assert decision["unknown_charges"] == 1 and decision["provider_attempts"] == 1
    else:
        assert result["reasoning_usage"][0]["compute_units"] == ledger.usage["compute_units"] == 7
