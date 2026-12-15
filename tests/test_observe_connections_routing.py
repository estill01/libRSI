"""No provider traffic. Exercise native authorization, routing and accounting."""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from librsi.providers import _model_sources as sources
from librsi.providers.codex import CodexAppServerBackend
from librsi.providers.connections import (
    Completion,
    Connections,
    Inference,
    Provider,
    backend_provider,
)
from librsi.reasoning import ReasoningRequest
from librsi.records import Observation
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger

type Row = dict[str, Any]

_PROPOSAL = '{"content":{"summary":"Follow up","observations":["recent"],"open_questions":[]}}'
_FAST = dict(provider="fixture", model="quick", quality=0.65, latency_ms=8)
_DEEP = dict(provider="fixture", model="deep", quality=0.94, latency_ms=80, usd_per_million=1)
_SECOND = dict(provider="other", model="manual", quality=1, reliability=0.7, usd_per_million=2)


def _request() -> ReasoningRequest:
    observation = Observation(kind="fixture", value={"n": 1})
    return ReasoningRequest(
        request_id="private-case",
        kind="reflection",
        instruction="Reflect on this case",
        input_refs=(observation.ref,),
        lineage=(observation.ref,),
    )


def _configure(book: Connections, **policy: Any) -> str:
    defaults = dict(mode="auto", models=[_FAST, _DEEP], calls=5, max_usd=1)
    return str(
        book.update(
            dict(action="configure", revision=book.view()["revision"], policy=defaults | policy)
        )["revision"]
    )


def _book(path: Path, *providers: Provider) -> Connections:
    book = Connections(path / "models.db", providers={p.id: p for p in providers})
    for p in providers:
        book.update(dict(action="add", revision=book.view()["revision"], provider=p.id))
    return book


def _local(invoke: Callable[[Inference], Completion]) -> Provider:
    return Provider("fixture", "Protocol fixture", invoke, local=True, efforts=("default", "high"))


def _allow(reply: str) -> bool:
    return reply == "ok"


def test_off_role_restrictions_missing_evidence_and_manual_typed_lineage(tmp_path: Path) -> None:
    calls = []
    checkpoints = []

    def invoke(task: Inference) -> Completion:
        calls.append(task)
        return Completion(_PROPOSAL, model="deep", effort="high", tokens=25)

    book = _book(tmp_path, _local(invoke))
    ledger = Ledger(Budget(model_calls=1, compute_units=2, tokens=4096, max_cost_usd=0.01))
    roles = ("reflection",)
    with pytest.raises(PermissionError, match="off"):
        book.session(ledger, revision=book.view()["revision"], roles=roles, disclosure=True)
    revision = _configure(book, mode="manual", models=[_DEEP | {"effort": "high"}, _FAST])
    with pytest.raises(PermissionError):
        book.session(ledger, revision=revision, roles=roles)
    session = book.session(
        ledger,
        revision=revision,
        disclosure=True,
        roles=roles,
        before_send=lambda: checkpoints.append("authorized"),
    )
    with pytest.raises(PermissionError, match="role"):
        session.complete("planning", "Another role", validate=_allow)
    with pytest.raises(PermissionError, match="structured"):
        session.complete("reflection", "Bypass schema", validate=_allow)
    request = _request()
    with pytest.raises(PermissionError, match="missing"):
        session.respond(request, missing_evidence=True)
    assert ledger.usage["model_calls"] == 0 and not calls and not checkpoints
    proposal = session.respond(request)
    assert proposal.request == request and proposal.lineage == (request.ref, *request.input_refs)
    assert proposal.content["summary"] == "Follow up"
    assert len(calls) == len(checkpoints) == 1
    assert calls[0].request == request and calls[0].effort == "high"
    assert json.loads(calls[0].prompt)["task"] == request.to_dict()
    (receipt,) = session.receipts
    assert receipt["selection"] == "manual" and receipt["status"] == "answer"
    assert receipt["usage"]["compute_units"] == 2
    assert receipt["usage"]["model_calls"] == 1
    assert receipt["usage"]["tokens"] == ledger.usage["tokens"] == 25
    assert receipt["usage"]["cost_usd"] == ledger.usage["cost_usd"] == 0.000025
    (attempt,) = receipt["attempts"]
    assert attempt["requested"]["model"] == "deep"
    assert attempt["reported"]["provider"] is None
    assert attempt["reported"]["effort"] == "high"
    assert attempt["cost_source"] == "estimated" and attempt["cost_usd"] is None
    assert attempt["token_source"] == "measured"
    assert all(
        x not in repr((session.receipts, session.records))
        for x in ("private-case", "Reflect on", "Follow up")
    )
    assert session.records[0][1].policy == receipt["policy"]
    receipt["attempts"].clear()
    assert len(session.receipts[0]["attempts"]) == 1
    with pytest.raises(BudgetExceeded):
        session.respond(request)
    assert len(calls) == 1


def test_automatic_selection_multiple_accounts_capability_preference_and_role_pin(
    tmp_path: Path,
) -> None:
    calls = []

    def invoke(task: Inference) -> Completion:
        calls.append((task.provider, task.model))
        return Completion("ok", model=task.model, provider=task.provider, tokens=5, cost_usd=0)

    book = _book(tmp_path, _local(invoke), Provider("other", "External", invoke))
    ledger = Ledger(Budget())
    models = [_FAST, _DEEP, _SECOND]
    revision = _configure(book, models=models, roles={"repair": 2})
    session = book.session(ledger, revision=revision, roles=("planning", "repair"), disclosure=True)
    for role, complexity in [("planning", 0.1), ("planning", 0.8), ("repair", 0.1)]:
        assert session.complete(role, "Question", validate=_allow, complexity=complexity) == "ok"
    assert calls == [("fixture", "quick"), ("fixture", "deep"), ("other", "manual")]
    assert [r["selection"] for r in session.receipts] == ["balanced", "balanced", "pinned role"]
    attempt = session.receipts[-1]["attempts"][0]
    assert attempt["reported"]["provider"] == "other" and attempt["cost_source"] == "measured"
    assert attempt["cost_usd"] == attempt["charged_usd"] == 0
    choices: list[tuple[Row, str]] = [
        (dict(preference="economy"), "quick"),
        (dict(preference="quality"), "deep"),
        (dict(minimum_quality=0.95), "manual"),
        (dict(preference="latency"), "quick"),
        (dict(models=[_FAST | {"context": 512}, _DEEP]), "deep"),
    ]
    for choice, expected in choices:
        revision = _configure(book, **({"models": models} | choice))
        selected = book.session(ledger, revision=revision, roles=("planning",), disclosure=True)
        selected.complete("planning", "Question", validate=_allow)
        assert calls[-1][1] == expected
    count = len(calls)
    for change in (
        dict(preference="local"),
        dict(models=[_SECOND | {"usd_per_million": 0}]),
        dict(max_usd=0),
        dict(tokens=512),
        dict(output_tokens=8192),
    ):
        revision = _configure(book, **({"mode": "manual", "models": [_SECOND, _FAST]} | change))
        restricted = book.session(ledger, revision=revision, roles=("planning",), disclosure=True)
        with pytest.raises((PermissionError, BudgetExceeded)):
            restricted.complete("planning", "Question", validate=_allow)
    assert len(calls) == count


def test_authorized_escalation_only_on_confirmed_inadequate_proposal(tmp_path: Path) -> None:
    calls = []
    checkpoints = []

    def invoke(task: Inference) -> Completion:
        calls.append(task.model)
        text = (
            '{"content":{},"content":{"irrelevant":true}}' if task.model == "quick" else _PROPOSAL
        )
        return Completion(text, model=task.model, tokens=35)

    book = _book(tmp_path, _local(invoke))
    ledger = Ledger(Budget())
    request = _request()
    restrictions: list[Row] = [
        dict(),
        dict(mode="manual", escalate=True),
        dict(roles={"reflection": 0}, escalate=True),
        dict(calls=1, escalate=True),
    ]
    for settings in restrictions:
        revision = _configure(book, **settings)
        refused = book.session(ledger, revision=revision, disclosure=True, roles=("reflection",))
        with pytest.raises((RuntimeError, BudgetExceeded)):
            refused.respond(request)
    assert calls == ["quick"] * 4
    revision = _configure(book, escalate=True)
    approved = book.session(
        ledger,
        revision=revision,
        disclosure=True,
        roles=("reflection",),
        before_send=lambda: checkpoints.append(len(calls)),
    )
    assert approved.respond(request).content["summary"] == "Follow up"
    assert calls[-2:] == ["quick", "deep"] and checkpoints == [4, 5]
    (receipt,) = approved.receipts
    assert [x["status"] for x in receipt["attempts"]] == ["invalid proposal", "proposed"]
    assert receipt["usage"]["model_calls"] == 2 and receipt["usage"]["tokens"] == 70
    assert receipt["usage"]["cost_usd"] == 0.000035


@pytest.mark.parametrize(
    "different",
    [
        {"model": "other"},
        {"provider": "other"},
        {"revision": "old"},
        {"effort": "low"},
    ],
)
def test_changed_identity_stops_without_substitution(tmp_path: Path, different: Row) -> None:
    calls = []

    def invoke(task: Inference) -> Completion:
        calls.append(task.model)
        metadata: Row = dict(
            model=task.model, provider="fixture", revision="current", effort="high"
        )
        return Completion("ok", tokens=25, **(metadata | different))

    book = _book(tmp_path, _local(invoke))
    revision = _configure(
        book, models=[_FAST | dict(effort="high", revision="current"), _DEEP], escalate=True
    )
    session = book.session(
        Ledger(Budget()), revision=revision, disclosure=True, roles=("planning",)
    )
    with pytest.raises(RuntimeError, match="admissible"):
        session.complete("planning", "Question", validate=_allow)
    assert calls == ["quick"]
    (attempt,) = session.receipts[0]["attempts"]
    assert attempt["status"] == "identity mismatch" and attempt["charged_tokens"] == 25
    assert different.items() <= attempt["reported"].items()


def test_transport_failure_is_uncertain_billed_once_without_fallback_or_error_text(
    tmp_path: Path,
) -> None:
    calls = []

    def invoke(task: Inference) -> Completion:
        calls.append(task)
        raise RuntimeError("private transport diagnostic")

    book = _book(tmp_path, _local(invoke))
    ledger = Ledger(Budget())
    revision = _configure(book, preference="quality", escalate=True)
    session = book.session(ledger, revision=revision, disclosure=True, roles=("planning",))
    with pytest.raises(RuntimeError, match="admissible") as exc:
        session.complete("planning", "Question", validate=_allow)
    (attempt,) = session.receipts[0]["attempts"]
    assert ledger.usage["model_calls"] == len(calls) == 1
    assert ledger.usage["tokens"] == calls[0].token_ceiling == attempt["charged_tokens"]
    assert ledger.usage["cost_usd"] == calls[0].cost_ceiling_usd == attempt["charged_usd"]
    assert attempt["status"] == "unconfirmed"
    assert attempt["cost_source"] == attempt["token_source"] == "unknown"
    assert "private transport diagnostic" not in repr((exc, session.receipts, session.records))


def test_revoke_before_or_during_dispatch_and_overruns_keep_actual_bill(tmp_path: Path) -> None:
    calls = []

    def invoke(task: Inference) -> Completion:
        calls.append(task)
        if len(calls) == 1:
            book.update(
                dict(action="disable", provider=task.provider, revision=book.view()["revision"])
            )
            return Completion("ok", tokens=4)
        return Completion("ok", tokens=task.token_ceiling + 1, cost_usd=task.cost_ceiling_usd + 1)

    book = _book(tmp_path, _local(invoke))
    ledger = Ledger(Budget())
    revision = _configure(book, mode="manual", models=[_DEEP, _FAST])
    session = book.session(ledger, revision=revision, disclosure=True, roles=("planning",))
    with pytest.raises(PermissionError, match="changed"):
        session.complete("planning", "Question", validate=_allow)
    assert ledger.usage["tokens"] == 4 and session.receipts[0]["status"] == "revoked"
    with pytest.raises(PermissionError, match="changed"):
        session.complete("planning", "Question", validate=_allow)
    disabled = book.session(
        ledger, revision=book.view()["revision"], disclosure=True, roles=("planning",)
    )
    with pytest.raises(PermissionError, match="unavailable"):
        disabled.complete("planning", "Question", validate=_allow)
    assert len(calls) == 1
    state = book.update(dict(action="enable", provider="fixture", revision=book.view()["revision"]))
    new = book.session(ledger, revision=state["revision"], disclosure=True, roles=("planning",))
    with pytest.raises(BudgetExceeded):
        new.complete("planning", "Question", validate=_allow)
    assert ledger.usage["tokens"] == 4 + calls[1].token_ceiling + 1
    assert new.receipts[0]["attempts"][0]["status"] == "overrun"
    assert new.receipts[0]["usage"]["cost_usd"] == calls[1].cost_ceiling_usd + 1
    with pytest.raises(Cancelled):
        ledger.check()


def test_concurrent_sessions_share_one_budget_and_checkpoints_precede_calls(tmp_path: Path) -> None:
    start, release = Event(), Event()

    def invoke(task: Inference) -> Completion:
        start.set()
        assert release.wait(3)
        return Completion("ok", tokens=15)

    book = _book(tmp_path, _local(invoke))
    revision = _configure(book, calls=1)
    ledger = Ledger(Budget(model_calls=3))

    def stop() -> None:
        raise PermissionError("revoked")

    def run(checkpoint: Callable[[], None] | None = None) -> str:
        s = book.session(
            ledger, revision=revision, disclosure=True, roles=("planning",), before_send=checkpoint
        )
        return s.complete("planning", "Question", validate=_allow)

    with pytest.raises(PermissionError):
        run(stop)
    assert ledger.usage["model_calls"] == 0 and not start.is_set()
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(run)
        try:
            assert start.wait(3)
            with pytest.raises(BudgetExceeded):
                run()
        finally:
            release.set()
        assert future.result(timeout=5) == "ok"
    assert ledger.usage["tokens"] == 15 and ledger.usage["model_calls"] == 1
    with pytest.raises(BudgetExceeded):
        run()


def test_responses_and_messages_inference_distinguish_alias_effort_and_reported_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    key = "synthetic-key-for-fixtures"
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, key)

    def fetch(url: str, headers: dict[str, str], timeout: float, *, body: Row, local: bool) -> Row:
        if url == "https://api.openai.com/v1/responses":
            calls.append(
                ("responses", headers.get("Authorization") == f"Bearer {key}", local, body)
            )
            return dict(
                status="completed",
                model="model-2026",
                reasoning={"effort": "high"},
                output=[dict(type="message", content=[dict(type="output_text", text="ok")])],
                usage=dict(input_tokens=8, output_tokens=12, total_tokens=20),
            )
        calls.append((url, headers.get("x-api-key") == key, local, body))
        return dict(
            stop_reason="end_turn",
            model="message-1",
            content=[dict(type="text", text="ok")],
            usage=dict(
                input_tokens=5,
                output_tokens=7,
                cache_read_input_tokens=8,
                cache_creation_input_tokens=3,
            ),
        )

    monkeypatch.setattr(sources, "_fetch", fetch)
    book = Connections(tmp_path / "db")
    for provider in ("openai", "anthropic"):
        book.update(dict(action="add", provider=provider, revision=book.view()["revision"]))
    models = [
        dict(
            provider="openai",
            model="model",
            revision="model-2026",
            effort="high",
            usd_per_million=10,
        ),
        dict(provider="anthropic", model="message-1", usd_per_million=2),
    ]
    revision = _configure(
        book, mode="manual", models=models, roles={"repair": 1}, output_tokens=200
    )
    session = book.session(
        Ledger(Budget()), revision=revision, disclosure=True, roles=("planning", "repair")
    )
    for role in ("planning", "repair"):
        assert session.complete(role, "Question", validate=_allow) == "ok"
    assert calls == [
        (
            "responses",
            True,
            False,
            dict(
                model="model",
                input="Question",
                reasoning={"effort": "high"},
                max_output_tokens=200,
                store=False,
            ),
        ),
        (
            "https://api.anthropic.com/v1/messages",
            True,
            False,
            dict(
                model="message-1", messages=[dict(role="user", content="Question")], max_tokens=200
            ),
        ),
    ]
    first, second = session.receipts
    assert first["usage"]["tokens"] == 20 and first["usage"]["cost_usd"] == 0.0002
    assert second["usage"]["tokens"] == 23 and second["usage"]["cost_usd"] == 0.000046
    attempt = first["attempts"][0]
    assert (
        attempt["requested"]["model"] == "model"
        and attempt["requested"]["revision"] == "model-2026"
    )
    assert attempt["reported"] == dict(
        model="model-2026", provider=None, revision=None, effort="high"
    )
    assert second["attempts"][0]["reported"]["effort"] is None
    assert key not in repr((book.view(), session.receipts, session.records))
    assert key.encode() not in book.path.read_bytes()


def test_codex_host_binding_accepts_only_registered_model_and_typed_requests(
    tmp_path: Path,
) -> None:
    calls = []

    class Executor:
        def complete(self, request: ReasoningRequest) -> str:
            calls.append(request)
            return _PROPOSAL

    p = backend_provider(
        "lab", "Host session", CodexAppServerBackend(Executor()), model="m", revision="lab-v2"
    )
    book = _book(tmp_path, p)
    with pytest.raises(ValueError, match="unsupported model"):
        _configure(book, models=[dict(provider="lab", model="other")])
    revision = _configure(book, models=[dict(provider="lab", model="m", usd_per_million=5)])
    session = book.session(
        Ledger(Budget()), revision=revision, disclosure=True, roles=("reflection", "planning")
    )
    with pytest.raises(PermissionError, match="unsupported"):
        session.complete("planning", "Question", validate=_allow)
    request = _request()
    assert session.respond(request).request == request
    assert calls == [request]
    (receipt,) = session.receipts
    (attempt,) = receipt["attempts"]
    assert attempt["requested"]["provider_revision"] == "lab-v2"
    assert all(v is None for v in attempt["reported"].values())
    assert attempt["token_source"] == attempt["cost_source"] == "unknown"
    assert attempt["charged_tokens"] == receipt["eligibility"]["token_ceiling"]
    assert attempt["charged_usd"] == receipt["usage"]["cost_usd"] > 0


def test_native_qualified_router_overrides_auto_prior_and_suspension_restores_incumbent(
    tmp_path: Path,
) -> None:
    """An artificial census exercises protocol behavior only."""
    from librsi.discovery import routing
    from librsi.sessions.metrics import Criterion, Goal, Metric

    calls = []

    def invoke(task: Inference) -> Completion:
        calls.append(task.model)
        return Completion("ok", model=task.model, tokens=12)

    book = _book(tmp_path, _local(invoke))
    revision = _configure(book, preference="economy", escalate=True)
    ledger = Ledger(Budget())
    seed = book.session(ledger, revision=revision, disclosure=True, roles=("planning",))
    experts = seed.experts

    def label(n: int) -> str:
        return "model-0" if n <= 6 else "model-1"

    traces = [
        routing.Trace(
            f"dev-{n}",
            {"complexity": n / 10},
            {
                e.name: routing.Observation(int(e.name == label(n)), 1, e.name == label(n))
                for e in experts
            },
        )
        for n in range(1, 11)
    ]
    fit = routing.learn_router(
        traces, features={"complexity": 0}, routes=experts, fallback="model-0"
    )
    cases = [routing.Request(f"hold-{n}", {"complexity": n / 10}) for n in range(1, 11)]

    def arm(policy: routing.Router) -> routing.Arm:
        runtime = routing.Runtime(
            ledger,
            {e.root: lambda e, p, account: routing.Reply(e.name) for e in experts},
            checks={"proposal-envelope-v1": lambda p, v, account: v in {"model-0", "model-1"}},
        )
        return routing.Arm(
            policy,
            [
                routing.Outcome(d, d.output == label(i))
                for i, d in enumerate(runtime.run_many(policy, cases), 1)
            ],
        )

    metric = Metric(
        "accuracy", "fraction", "maximize", "correct", "all", "paired", "direct", aggregation="rate"
    )
    evidence = routing.qualify(
        Goal((Criterion(metric),)),
        cases,
        candidate=arm(fit),
        incumbent=arm(routing.Router(experts, (), "model-0", "model-0")),
        static=arm(routing.Router(experts, (), "model-0", "model-0")),
        simple=arm(
            routing.Router(
                experts,
                (routing.Rule("complexity", "le", 0.3, "model-0"),),
                "model-1",
                "model-0",
                {"complexity": 0},
            )
        ),
        alpha=0.01,
        census=True,
    )
    monitor = routing.RouteMonitor(tmp_path / "route.db")
    monitor.register(evidence, fallback_evidence="fixture-incumbent", accuracy_floor=1)
    live = book.session(
        ledger, revision=revision, disclosure=True, roles=("planning",), monitor=monitor
    )
    assert live.complete("planning", "Hard", complexity=0.9, validate=_allow) == "ok"
    assert calls == ["deep"] and live.receipts[-1]["selection"] == "qualified policy"
    request, decision = live.records[-1]
    assert live.complete("planning", "Hard", complexity=0.9, validate=_allow) == "ok"
    repeated, duplicate = live.records[-1]
    assert repeated.case == request.case
    with pytest.raises(ValueError):
        monitor.observe(
            [request, repeated], [routing.Outcome(decision, True), routing.Outcome(duplicate, True)]
        )

    def suspend_while_paused() -> None:
        result = monitor.observe([request], [routing.Outcome(decision, False)])
        assert result["suspended"] and result["reasons"] == ("accuracy",)

    paused = book.session(
        ledger,
        revision=revision,
        disclosure=True,
        roles=("planning",),
        monitor=monitor,
        before_send=suspend_while_paused,
    )
    with pytest.raises(PermissionError, match="monitored selection changed"):
        paused.complete("planning", "Pause during planning", complexity=0.9, validate=_allow)
    assert calls == ["deep", "deep"] and not paused.receipts
    assert live.complete("planning", "Another hard case", complexity=0.9, validate=_allow) == "ok"
    assert (
        calls == ["deep", "deep", "quick"] and live.records[-1][1].policy == evidence.incumbent.root
    )
    changed = _configure(book, models=[_FAST | {"context": 9000}, _DEEP], escalate=True)
    rebound = book.session(
        ledger, revision=changed, disclosure=True, roles=("planning",), monitor=monitor
    )
    with pytest.raises(PermissionError, match="changed experts"):
        rebound.complete("planning", "Question", validate=_allow)
    assert calls == ["deep", "deep", "quick"]


@pytest.mark.parametrize(
    "status", ["incomplete", "refused", "identity mismatch", "missing identity"]
)
def test_http_nonanswers_retain_reported_usage_and_never_escalate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key-for-fixtures")
    calls = []

    def fetch(url: str, headers: dict[str, str], timeout: float, *, body: Row, local: bool) -> Row:
        calls.append(body["model"])
        item = (
            dict(type="refusal", refusal="private reason")
            if status == "refused"
            else dict(type="output_text", text="ok")
        )
        return dict(
            status="incomplete" if status == "incomplete" else "completed",
            model=None if status == "missing identity" else body["model"],
            provider="unexpected" if status == "identity mismatch" else "openai",
            output=[dict(type="message", content=[item])],
            usage=dict(total_tokens=49),
        )

    monkeypatch.setattr(sources, "_fetch", fetch)
    book = Connections(tmp_path / "db")
    book.update(dict(action="add", provider="openai", revision=book.view()["revision"]))
    models = [dict(provider="openai", model=m, usd_per_million=1) for m in ("primary", "backup")]
    revision = _configure(book, models=models, escalate=True)
    session = book.session(
        Ledger(Budget()), revision=revision, disclosure=True, roles=("planning",)
    )
    with pytest.raises(RuntimeError, match="admissible"):
        session.complete("planning", "Question", validate=_allow)
    assert calls == ["primary"]
    (attempt,) = session.receipts[0]["attempts"]
    assert attempt["status"] == status and attempt["charged_tokens"] == 49
    assert attempt["charged_usd"] == 0.000049 and attempt["cost_source"] == "estimated"
    assert "private reason" not in repr(session.receipts)


def test_hard_interruption_keeps_conservative_invoice_and_propagates(tmp_path: Path) -> None:
    class Stop(BaseException):
        pass

    def interrupt(task: Inference) -> Completion:
        raise Stop("private cancellation details")

    book = _book(tmp_path, _local(interrupt))
    revision = _configure(book, preference="quality", escalate=True)
    ledger = Ledger(Budget())
    session = book.session(ledger, revision=revision, disclosure=True, roles=("planning",))
    with pytest.raises(Stop):
        session.complete("planning", "Question", validate=_allow)
    (receipt,) = session.receipts
    assert receipt["status"] == "interrupted" and receipt["usage"] is None
    (attempt,) = receipt["attempts"]
    assert ledger.usage["model_calls"] == 1
    assert (
        attempt["charged_tokens"]
        == ledger.usage["tokens"]
        == receipt["eligibility"]["token_ceiling"]
    )
    assert attempt["charged_usd"] == ledger.usage["cost_usd"] > 0
    assert "private cancellation details" not in repr(receipt)


def test_shorter_request_cannot_expand_reviewed_model_scope(tmp_path: Path) -> None:
    called: list[str] = []

    def invoke(task: Inference) -> Completion:
        called.append(task.model)
        return Completion(_PROPOSAL, model=task.model, tokens=23, cost_usd=0)

    book = _book(tmp_path, _local(invoke))
    revision = _configure(book, models=[_FAST, _DEEP], escalate=True)
    sizing = book.preview_reasoning(_request(), revision=revision)
    assert sizing["primary"] == 0 and sizing["fallback"] == 1 and not called
    revision = _configure(book, models=[_FAST | {"context": sizing["token_ceiling"]}, _DEEP])
    from dataclasses import replace

    longer = replace(_request(), instruction="Explain the next investigation in detail.")
    scope = book.preview_reasoning(longer, revision=revision)
    assert scope["choices"] == [1] and scope["primary"] == 1 and scope["fallback"] is None
    session = book.session(
        Ledger(Budget()),
        revision=revision,
        roles=("reflection",),
        disclosure=True,
        allowed_choices=scope["choices"],
    )
    scope["choices"].append(0)
    session.respond(_request())
    assert called == ["deep"] and session.receipts[0]["eligibility"]["eligible"] == 1

    revision = _configure(book, roles={"reflection": 0})
    with pytest.raises(PermissionError, match="reviewed scope"):
        book.session(
            Ledger(Budget()),
            revision=revision,
            roles=("reflection",),
            disclosure=True,
            allowed_choices=[1],
        ).respond(_request())
    assert called == ["deep"]
