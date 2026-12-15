"""Deterministic providers only. Reflection is separate from independent scoring."""

from __future__ import annotations

import json

import pytest

from librsi.observatory.contracts import Context
from librsi.observatory.goals import DEMO, Goals
from librsi.observatory.reports import _model_receipt
from librsi.providers.connections import Completion, Connections, Provider

_REPLY = (
    '{"content":{"summary":"broaden-cases","observations":["model-only-text"],"open_questions":[]}}'
)


def _book(tmp_path, invoke):
    account = Provider("fixture", "Fixture", invoke, local=True)
    book = Connections(tmp_path / "settings", providers={"fixture": account})
    added = book.update(dict(action="add", provider="fixture", revision=book.view()["revision"]))
    book.update(
        dict(
            action="configure",
            revision=added["revision"],
            policy=dict(mode="manual", models=[dict(provider="fixture", model="test")]),
        )
    )
    return book


def test_model_authority_is_explicit_pinned_and_checked_before_start(tmp_path):
    book = _book(tmp_path, lambda _: pytest.fail("unexpected inference"))
    host = Goals(tmp_path, connections=book)
    request = dict(goal=DEMO.objective)
    no_model = host.preview(request)
    assert no_model["ready"] and no_model["limits"]["model_calls"] == 0
    assert not host.preview(dict(**request, reflect=True))["ready"]
    assert not host.preview(dict(**request, reflect=1))["ready"]
    revision = book.view()["revision"]
    approved = dict(**request, reflect=True, revision=revision)
    preview = host.preview(approved)
    assert preview["ready"] and preview["root"] != no_model["root"]
    context = Context("first", tmp_path, lambda _: pytest.fail("unexpected work"), lambda: None)
    with pytest.raises(ValueError, match="changed"):
        host.run(dict(**approved, root=no_model["root"]), context)
    book.update(dict(action="disable", revision=revision, provider="fixture"))
    assert not host.preview(approved)["ready"]
    with pytest.raises(ValueError, match="review"):
        host.run(dict(**approved, root=preview["root"]), context)


@pytest.mark.parametrize("revoke", [False, True])
def test_optional_reflection_sees_only_approved_aggregates_and_never_changes_result(
    tmp_path, revoke
):
    calls: list = []

    def answer(call):
        calls.append(call)
        if revoke:
            book.update(
                dict(action="disable", provider="fixture", revision=book.view()["revision"])
            )
        return Completion(_REPLY, model=call.model, tokens=42, cost_usd=0)

    book = _book(tmp_path, answer)
    host = Goals(tmp_path, connections=book)
    request = dict(
        target="classifier", goal=DEMO.objective, reflect=True, revision=book.view()["revision"]
    )
    view = host.preview(request)
    assert view["ready"] and not calls
    assert view["limits"] == dict(
        evaluations=18, compute_units=20, tokens=8192, model_calls=1, cost_usd=0
    )
    events: list[dict] = []
    result = host.run(
        dict(**request, root=view["root"]), Context("first", tmp_path, events.append, lambda: None)
    )
    assert len(calls) == 1 and result.decision == "qualified"
    assert result.usage == dict(
        evaluations=18, compute_units=20, tokens=42, model_calls=1, cost_usd=0
    )
    request = calls[0].request
    assert request.kind == "reflection" and request.target_snapshot is None
    assert request.context.to_dict() == dict(
        decision="qualified", checks=[dict(pairs=3, result="passed")] * 2
    )
    assert not any(
        s in calls[0].prompt
        for s in (
            "classification",
            "accuracy",
            "warehouse",
            "inbox",
            result.evidence["contract"],
            result.evidence["candidate"],
            result.evidence["result_root"],
        )
    )
    assert events[-1]["usage"] == result.usage
    assert events[-1]["disposition"] == ("hold" if revoke else "proposed")
    assert "model-only-text" not in json.dumps([events, result.to_dict()])
    if revoke:
        assert result.evidence["model_proposal"] is None
    else:
        assert result.evidence["model_proposal"].startswith("Add fresh cases")
    receipt = result.evidence["model_receipt"]
    assert receipt["role"] == "reflection" and receipt["attempts"][0]["charged_tokens"] == 42
    text = "\n".join(_model_receipt(receipt))
    assert "selection  manual" in text and "Requested  fixture / test" in text
    assert "Token debit  42 · usage measured" in text and "cost measured" in text
    assert "model-only-text" not in text


@pytest.mark.parametrize("block", ["disabled", "insufficient", "quality", "context"])
def test_preview_checks_actual_model_menu_without_disclosure(tmp_path, block):
    book = _book(tmp_path, lambda _: pytest.fail("unexpected inference"))
    host = Goals(tmp_path, connections=book)
    state = book.view()
    payload = dict(goal=DEMO.objective, reflect=True, revision=state["revision"])
    preflight = host.preview(payload)
    assert preflight["model_check"]["choices"] == [0]
    assert preflight["model_check"]["selection"] == "manual"
    assert preflight["model_check"]["token_ceiling"] > 512
    assert book.view() == state
    if block == "disabled":
        changed = book.update(
            dict(action="disable", provider="fixture", revision=state["revision"])
        )
    else:
        policy = state["policy"]
        if block == "insufficient":
            policy["tokens"] = 800
        elif block == "quality":
            policy["minimum_quality"] = 0.9
        else:
            policy["models"][0]["context"] = 512
        changed = book.update(dict(action="configure", revision=state["revision"], policy=policy))
    payload["revision"] = changed["revision"]
    denied = host.preview(payload)
    assert not denied["ready"] and "Connections" in denied["questions"][0]
    assert host.preview(dict(payload, reflect=False))["ready"]
    assert book.view() == changed


@pytest.mark.parametrize("stage", ["answer", "receipt"])
def test_revoke_at_return_checkpoint_drops_advice_and_keeps_bill(tmp_path, stage):
    events: list[dict] = []
    returned = False

    def answer(call):
        nonlocal returned
        returned = True
        return Completion(_REPLY, model=call.model, tokens=19, cost_usd=0)

    book = _book(tmp_path, answer)
    host = Goals(tmp_path, connections=book)
    revision = book.view()["revision"]
    request = dict(goal=DEMO.objective, reflect=True, revision=revision)
    preview = host.preview(request)

    def boundary():
        nonlocal returned
        if returned and (stage == "answer" or events[-1]["title"] == "Model suggestion"):
            returned = False
            book.update(dict(action="off", revision=revision))

    result = host.run(
        dict(request, root=preview["root"]), Context("example", tmp_path, events.append, boundary)
    )
    assert result.evidence["model_proposal"] is None
    assert result.evidence["model_receipt"]["publication"] == "withheld"
    assert result.decision == "qualified" and result.usage["tokens"] == 19
    assert book.view()["policy"]["mode"] == "off"
    if stage == "answer":
        assert not any(e["title"] == "Model suggestion" for e in events)


def test_overrun_preserves_account_and_actual_cost_after_pending_request(tmp_path):
    from dataclasses import replace

    from librsi.observatory import Observatory
    from librsi.observatory.reports import report

    def answer(call):
        return Completion(_REPLY, model=call.model, tokens=32, output_tokens=6, cost_usd=0.25)

    book = _book(tmp_path, answer)
    host = Goals(tmp_path, connections=book)
    request = dict(goal=DEMO.objective, reflect=True, revision=book.view()["revision"])
    preview = host.preview(request)
    job = replace(
        DEMO,
        limits=preview["limits"],
        run=lambda ctx: host.run(dict(request, root=preview["root"]), ctx),
    )
    with Observatory(tmp_path / "runs") as owner:
        rid = owner.submit(job, submission="overrun")
        result = owner.wait(rid, timeout=40)
        pending = next(
            e for e in result["events"] if e["title"] == "Request a follow-up suggestion"
        )
        early = owner.read(rid, through=pending["seq"])
        assert early["unconfirmed_model_use"] and "Model use unconfirmed" in report(early)
        assert "unconfirmed_model_use" not in result
        assert result["state"] == "failed" and result["outcome"] is None
        assert result["usage"]["cost_usd"] == 0.25
        receipt = result["events"][-2]
        assert receipt["disposition"] == "hold"
        assert receipt["evidence"]["attempts"][0]["status"] == "overrun"
        text = report(result)
        assert "Requested  fixture / test" in text and "USD debit  0.25" in text
        assert "Reported output tokens  6" in text
        assert "model-only-text" not in text
