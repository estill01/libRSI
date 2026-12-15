"""Planning must neither send a prompt nor widen its reviewed scope."""

import pytest

from librsi.providers.connections import Completion, Provider
from librsi.resources import Budget, BudgetExceeded, Ledger

from .test_observe_connections_routing import _DEEP, _FAST, _allow, _book, _configure, _local

_ROLES = (
    "planning",
    "candidate-generation",
    "evaluation",
    "independent-review",
    "repair",
    "strategy-selection",
)


def test_preview_matches_text_dispatch_for_all_roles_at_reviewed_complexity(tmp_path):
    sent = []

    def invoke(task):
        sent.append(task)
        return Completion("ok", model=task.model, tokens=9)

    book = _book(tmp_path, _local(invoke))
    revision = _configure(book, calls=len(_ROLES), roles={"evaluation": 1}, escalate=True)
    prompt = "private β"
    ledger = Ledger(Budget())
    previews = [
        book.preview_completion(role, prompt, revision=revision, complexity=i % 2)
        for i, role in enumerate(_ROLES)
    ]
    assert not sent and ledger.usage["tokens"] == 0
    assert prompt not in repr((book.view(), previews))
    assert [p["primary"] for p in previews] == [0, 1, 1, 1, 0, 1]
    assert [p["fallback"] for p in previews] == [1, 0, None, 0, 1, 0]
    assert previews[2]["choices"] == [1]
    with pytest.raises(PermissionError):
        book.session(ledger, revision=revision, roles=_ROLES)
    session = book.session(ledger, revision=revision, roles=_ROLES, disclosure=True)
    for i, (role, preview) in enumerate(zip(_ROLES, previews, strict=True)):
        assert session.complete(role, prompt, validate=_allow, complexity=i % 2) == "ok"
        actual = session.receipts[i]
        assert sent[i].model == (_FAST, _DEEP)[preview["primary"]]["model"]
        assert actual["selection"] == preview["selection"]
        assert actual["eligibility"]["eligible"] == len(preview["choices"])
        assert sent[i].token_ceiling == preview["token_ceiling"] == len(prompt.encode()) + 256 + 512
    assert ledger.usage["tokens"] == len(_ROLES) * 9


def test_preview_refuses_wrong_role_kind_revision_context_and_allowance(tmp_path):
    sent = []

    def invoke(task):
        sent.append(task)
        return Completion("ok")

    fixture = _local(invoke)
    typed = Provider("typed", "Structured only", invoke, typed_only=True, local=True)
    book = _book(tmp_path, fixture, typed)
    with pytest.raises(PermissionError, match="off"):
        book.preview_completion("planning", "hello", revision=book.view()["revision"])
    revision = _configure(book)
    for role in ("reflection", "hypothesis-generation", "other"):
        with pytest.raises(PermissionError):
            book.preview_completion(role, "hello", revision=revision)
    for prompt in ("", " ", 123):
        with pytest.raises(ValueError):
            book.preview_completion("planning", prompt, revision=revision)  # type: ignore[arg-type]
    for complexity in (True, 2, float("nan")):
        with pytest.raises(ValueError):
            book.preview_completion("planning", "hello", revision=revision, complexity=complexity)
    with pytest.raises(TypeError, match="ReasoningRequest"):
        book.preview_reasoning("plain text", revision=revision)  # type: ignore[arg-type]
    for policy, error, detail in (
        (dict(models=[_FAST | dict(provider="typed")]), PermissionError, "unsupported"),
        (dict(models=[_FAST | dict(context=769)]), PermissionError, "context"),
        (dict(tokens=769), BudgetExceeded, "allowance"),
        (dict(models=[_DEEP], max_usd=0), BudgetExceeded, "allowance"),
    ):
        current = _configure(book, **policy)
        with pytest.raises(error, match=detail):
            book.preview_completion("planning", "β", revision=current)
        with pytest.raises(error, match=detail):
            session = book.session(
                Ledger(Budget()), revision=current, roles=("planning",), disclosure=True
            )
            session.complete("planning", "β", validate=_allow)
    with pytest.raises(PermissionError, match="changed"):
        book.preview_completion("planning", "hello", revision=revision)
    assert not sent
