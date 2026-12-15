"""Provider-free accounting and revocation regressions at the native dispatch boundary."""

from contextlib import contextmanager

import pytest

from librsi.discovery import routing
from librsi.providers import _model_sources as sources
from librsi.providers.connections import Completion, Connections, Provider
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger


def _session(tmp_path, invoke, *, cap=None, before=None):
    provider = Provider("fixture", "Synthetic", invoke, local=True)
    book = Connections(tmp_path / "settings.db", providers={"fixture": provider})
    added = book.update(dict(action="add", revision=book.view()["revision"], provider="fixture"))
    policy = dict(
        mode="auto",
        calls=2,
        tokens=2000,
        max_usd=1,
        output_tokens=8,
        escalate=True,
        models=[dict(provider="fixture", model=m, usd_per_million=1) for m in ("first", "second")],
    )
    state = book.update(dict(action="configure", revision=added["revision"], policy=policy))
    ledger = Ledger(cap or Budget())
    session = book.session(
        ledger, revision=state["revision"], roles=("planning",), disclosure=True, before_send=before
    )
    return book, ledger, session


def _allow(text):
    return text == "ok"


@pytest.mark.parametrize(
    ("usage", "charged"),
    [
        (dict(prompt_tokens=99, completion_tokens=7, total_tokens=1), 265),
        (dict(prompt_tokens=2, completion_tokens=6, total_tokens=20), 265),
        (dict(prompt_tokens=300, completion_tokens=4, total_tokens=2), 304),
    ],
)
def test_conflicting_counters_never_refund_or_escalate(tmp_path, usage, charged):
    calls = []

    def invoke(call):
        calls.append(call.model)
        return sources._answer(
            dict(
                choices=[dict(finish_reason="stop", message=dict(content="ok"))],
                model=call.model,
                usage=usage,
            ),
            "compatible",
        )

    _, ledger, session = _session(tmp_path, invoke)
    with pytest.raises(BudgetExceeded if charged > 265 else RuntimeError):
        session.complete("planning", "x", validate=_allow)
    assert calls == ["first"]
    (attempt,) = session.receipts[-1]["attempts"]
    assert attempt["status"] == "inconsistent usage"
    assert attempt["token_source"] == attempt["cost_source"] == "unknown"
    assert attempt["charged_tokens"] == ledger.usage["tokens"] == charged
    assert attempt["charged_usd"] == ledger.usage["cost_usd"] == charged / 1_000_000
    if charged > 265:
        with pytest.raises(Cancelled):
            ledger.check()


def test_output_overrun_inside_total_budget_bills_and_stops(tmp_path):
    def invoke(call):
        return sources._answer(
            dict(
                model=call.model,
                stop_reason="end_turn",
                content=[dict(type="text", text="ok")],
                usage=dict(input_tokens=5, output_tokens=9),
            ),
            "anthropic",
        )

    _, ledger, session = _session(tmp_path, invoke)
    with pytest.raises(BudgetExceeded):
        session.complete("planning", "x", validate=_allow)
    with pytest.raises(Cancelled):
        ledger.check()
    (attempt,) = session.receipts[-1]["attempts"]
    assert attempt["status"] == "overrun" and attempt["output_tokens"] == 9
    assert ledger.usage["model_calls"] == 1
    assert ledger.usage["tokens"] == 14 and ledger.usage["cost_usd"] == 0.000014
    assert not session.records[-1][1].served


def test_incomplete_message_inside_completed_envelope_is_not_an_answer(tmp_path):
    def invoke(call):
        message = dict(
            type="message", status="incomplete", content=[dict(type="output_text", text="ok")]
        )
        return sources._answer(
            dict(
                status="completed",
                output=[message],
                model=call.model,
                usage=dict(input_tokens=1, output_tokens=4, total_tokens=5),
            ),
            "openai",
        )

    _, ledger, session = _session(tmp_path, invoke)
    with pytest.raises(RuntimeError, match="admissible"):
        session.complete("planning", "x", validate=_allow)
    assert ledger.usage["tokens"] == 5 and ledger.usage["model_calls"] == 1
    assert session.receipts[-1]["attempts"][0]["status"] == "incomplete"


@pytest.mark.parametrize("stage", ["in-flight", "validation"])
def test_revocation_blocks_validation_or_withholds_native_success(tmp_path, stage):
    checked = []

    def disable():
        book.update(dict(action="disable", provider="fixture", revision=book.view()["revision"]))

    def invoke(call):
        if stage == "in-flight":
            disable()
        return Completion("ok", model=call.model, tokens=4)

    def validate(text):
        checked.append(text)
        if stage == "validation":
            disable()
        return True

    book, ledger, session = _session(tmp_path, invoke)
    with pytest.raises(PermissionError, match="changed"):
        session.complete("planning", "x", validate=validate)
    assert checked == ([] if stage == "in-flight" else ["ok"])
    assert ledger.usage["tokens"] == 4 and ledger.usage["model_calls"] == 1
    assert session.receipts[-1]["status"] == "revoked"
    assert not any(d.served for _, d in session.records)


@pytest.mark.parametrize("reason", ["tokens", "dollars", "revoked"])
def test_no_phantom_model_call_on_denied_fallback(tmp_path, reason):
    calls = []

    def invoke(call):
        calls.append(call.model)
        return Completion("bad", model=call.model, tokens=4)

    def before():
        if calls and reason == "revoked":
            raise PermissionError("withdrawn")

    # The first request reserves 1 + 256 + 8 tokens, then reports four.
    # A sibling attempt needs another 265, so 268 cannot fund both.
    caps = {"tokens": Budget(tokens=268), "dollars": Budget(max_cost_usd=0.000268)}
    _, ledger, session = _session(tmp_path, invoke, cap=caps.get(reason), before=before)
    with pytest.raises(Cancelled if reason == "revoked" else BudgetExceeded):
        session.complete("planning", "x", validate=_allow)
    assert calls == ["first"]
    (receipt,) = session.receipts
    assert (
        len(receipt["attempts"])
        == receipt["usage"]["model_calls"]
        == ledger.usage["model_calls"]
        == 1
    )
    assert ledger.usage["tokens"] == 4 and ledger.usage["cost_usd"] == 0.000004
    assert [a["charged"] for a in session.records[-1][1].attempts] == [True, False]
    ledger.checkpoint()  # no outstanding reservations


def test_native_admission_interruption_releases_invoice_and_preserves_exception():
    class Stop(BaseException):
        pass

    fault = Stop()
    ledger = Ledger(Budget(model_calls=1))
    expert = routing.Expert("one", "model", invoice={"model_calls": 1})
    router = routing.Router((expert,), (), "one", "one")
    called: list[str] = []
    paused = True

    @contextmanager
    def admit(_expert, account):
        assert account.remaining_model_calls == 0
        if paused:
            raise fault
        yield

    def invoke(_expert, _payload, _account):
        called.append("dispatched")
        return routing.Reply("ok")

    runtime = routing.Runtime(ledger, {expert.root: invoke}, admission=admit)
    with pytest.raises(Stop) as stopped:
        runtime.run(router, routing.Request("cancelled", {}))
    assert stopped.value is fault and not called
    assert ledger.remaining_model_calls == 1
    assert ledger.usage["compute_units"] == 1
    ledger.checkpoint()
    paused = False
    assert runtime.run(router, routing.Request("fresh", {})).served
    assert called == ["dispatched"] and ledger.usage["model_calls"] == 1


def test_native_admission_denial_cannot_trigger_second_expert():
    one, two = (
        routing.Expert(name, "model", invoice={"model_calls": 1}) for name in ("one", "two")
    )
    router = routing.Router((one, two), (), "one", "two")
    ledger = Ledger(Budget(model_calls=2))
    requested: list[str] = []

    @contextmanager
    def admit(expert, account):
        requested.append(expert.name)
        if expert == one:
            raise PermissionError("role no longer authorized")
        yield

    runtime = routing.Runtime(
        ledger, {e.root: lambda *_: routing.Reply("ok") for e in (one, two)}, admission=admit
    )
    decision = runtime.run(router, routing.Request("declined", {}))
    assert decision.status == "cancelled" and requested == ["one"]
    assert ledger.usage["model_calls"] == 0
