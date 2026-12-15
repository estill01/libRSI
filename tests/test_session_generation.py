"""Exercise the same metered preparation used by ordinary application sessions."""

from dataclasses import replace

import pytest

from examples.session_generation import local_fixture, registration
from librsi.providers.connections import Completion
from librsi.sessions import Request, Sessions


def _registered(path, invoke, **options):
    book, revision = local_fixture(path, invoke=invoke)
    return registration(connections=book, revision=revision, disclosure=True, **options)


def test_paid_generation_is_pure_until_admitted_and_reopens_without_send(tmp_path):
    sent = []

    def generate(call):
        sent.append(call)
        return Completion("2", model=call.model, tokens=128, cost_usd=0.000128)

    provider = _registered(tmp_path, generate)
    with Sessions(tmp_path / "study", provider) as sessions:
        plan = sessions.plan(Request())
        quote = plan["projected_cost"]["preparation"]
        assert quote == {"meter": "ledger", "maximum": provider.costs["preparation"]}
        denied = sessions.start("low", Request(caps={"tokens": 200}))
        assert denied["status"] == "needs-information" and not sent
        request = Request(expected_plan=plan["root"])
        result = sessions.start("measured", request)
        assert len(sent) == 1 and sent[0].request is None
        assert "routed development" in sent[0].prompt
        for secret in ("Please help", "audit-", "trial-", "verify-", "accuracy"):
            assert secret not in sent[0].prompt
        receipt = sessions.store.receipt("measured", "preparation")
        assert receipt is not None
        assert (
            receipt["actual"]
            == receipt["minimum"]
            == {
                "compute_units": 602,
                "model_calls": 1,
                "tokens": 128,
                "dollars": 0.000128,
            }
        )
        assert receipt["maximum"] == quote["maximum"]
        assert receipt["result"]["candidates"] == [{"dictionary_depth": 2}]
        assert result["receipts"][0]["meter"] == "ledger"
        assert result["receipts"][0]["actual"] == receipt["actual"]
        assert result["spent"] == {**receipt["actual"], "dollars": 13.000128}
        assert not any(result["reserved"].values())
    with Sessions(tmp_path / "study", provider) as reopened:
        assert reopened.start("measured", request) == result
        assert len(sent) == 1
    with Sessions(tmp_path / "direct", registration()) as direct:
        control = direct.start("direct", Request())
        assert control["spent"] == dict(compute_units=600, dollars=13, tokens=0, model_calls=0)
        for report in (control, result):
            assert report["audit_supported"] and report["target_met"]
            measured = report["audit"]["metrics"]["accuracy"]
            assert [measured[k] for k in ("baseline", "candidate", "n")] == [0.8, 0.9, 50]
            assert report["active"] == {"dictionary_depth": 0}
            assert report["recommended"] == {"dictionary_depth": 2}


def test_valid_alternative_changes_evaluated_candidate_and_audit(tmp_path):
    host = _registered(tmp_path, lambda call: Completion("1", tokens=19))
    with Sessions(tmp_path, host) as sessions:
        result = sessions.start("other", Request())
        assert result["recommended"] == {"dictionary_depth": 1}
        assert result["audit"]["metrics"]["accuracy"]["candidate"] == 0.88
        assert result["spent"]["tokens"] == 19


def test_grant_refusal_before_send_leaves_only_local_work(tmp_path):
    sent = []

    def reject():
        raise PermissionError("private denial")

    def generate(call):
        sent.append(call)
        return Completion("2")

    host = _registered(tmp_path, generate, before_send=reject)
    with Sessions(tmp_path, host) as sessions:
        first = sessions.start("denied", Request())
        assert first["reason"] == "preparation_failed"
        assert first["spent"] == dict(compute_units=600, dollars=0, tokens=0, model_calls=0)
        assert "private" not in repr(sessions.store.receipt("denied", "preparation"))
        assert sessions.start("denied", Request()) == first and not sent


@pytest.mark.parametrize(
    "changed", ["cancel", "pause", "resume", "expire", "provider", "malformed"]
)
def test_post_send_withholding_keeps_the_invoice(tmp_path, changed):
    now = [0]
    sent = []

    def generate(call):
        sent.append(call)
        if changed == "cancel":
            sessions.store.cancel("x")
        elif changed in ("pause", "resume"):
            paused = sessions.store.pause("x")
            if changed == "resume":
                sessions.store.resume("x", revision=paused["revision"], approval_id="replacement")
        elif changed == "expire":
            now[0] = 11
        elif changed == "provider":
            book.update(dict(action="disable", provider=call.provider, revision=revision))
        return Completion("private answer" if changed == "malformed" else "2", tokens=17)

    book, revision = local_fixture(tmp_path, invoke=generate)
    host = registration(connections=book, revision=revision, disclosure=True)
    with Sessions(tmp_path, replace(host, expires_at=10), clock=lambda: now[0]) as sessions:
        result = sessions.start("x", Request())
        receipt = sessions.store.receipt("x", "preparation")
        assert receipt is not None
        assert receipt["status"] == "failed" and "candidates" not in receipt["result"]
        assert "private answer" not in repr(receipt)
        if changed in ("cancel", "pause", "resume", "expire"):
            assert receipt["result"] == {"error": "grant_changed"}
        assert not result["rounds"] and result["recommended"] is None
        assert result["spent"]["dollars"] == 0.000017
        assert result["spent"]["tokens"] == 17 and not any(result["reserved"].values())
        assert sessions.start("x", Request())["spent"] == result["spent"] and len(sent) == 1


@pytest.mark.parametrize("failure", ["unconfirmed", "missing-usage", "before-settlement"])
def test_pending_receipt_does_not_redispatch_or_forget_floor(tmp_path, failure, monkeypatch):
    sent = []

    def generate(call):
        sent.append(call)
        if failure == "unconfirmed":
            raise TimeoutError("private transport failure")
        if failure == "missing-usage":
            return Completion("unusable")
        return Completion("2", tokens=91, cost_usd=0.00008)

    host = _registered(tmp_path, generate)
    with Sessions(tmp_path, host) as sessions:
        if failure == "before-settlement":

            def crash(*args, **kwargs):
                raise KeyboardInterrupt

            monkeypatch.setattr(sessions.store, "settle", crash)
            with pytest.raises(KeyboardInterrupt):
                sessions.start("uncertain", Request())
        else:
            assert sessions.start("uncertain", Request())["reason"] == "pending_receipt"
    with Sessions(tmp_path, host) as reopened:
        report = reopened.start("uncertain", Request())
        assert report["reason"] == "pending_receipt" and not any(report["spent"].values())
        (pending,) = report["receipts"]
        assert pending["status"] == "dispatched" and pending["actual"] is None
        assert pending["maximum"] == report["reserved"]
        bill = pending["minimum"]
        assert len(sent) == bill["model_calls"] == 1
        if failure in ("unconfirmed", "missing-usage"):
            assert bill["tokens"] == sent[0].token_ceiling
            assert bill["dollars"] == sent[0].cost_ceiling_usd
        else:
            assert bill["tokens"] == 91 and bill["dollars"] == 0.00008
        with pytest.raises(ValueError, match="below the recorded"):
            reopened.reconcile("uncertain", "preparation", {**bill, "tokens": 0})
        reopened.reconcile("uncertain", "preparation", bill)
        final = reopened.start("uncertain", Request())
        assert final["reason"] == "preparation_failed" and final["spent"] == bill
        assert final["recommended"] is None and len(sent) == 1


def test_overrun_cancels_remaining_authority_and_keeps_the_bill(tmp_path):
    def excess(call):
        return Completion("2", tokens=5300, cost_usd=0.02)

    with Sessions(tmp_path, _registered(tmp_path, excess)) as sessions:
        report = sessions.start("overrun", Request())
        assert report["status"] == "cancelled" and report["rounds"] == []
        assert report["spent"]["tokens"] == 5300 and report["spent"]["dollars"] == 0.02
        receipt = sessions.store.receipt("overrun", "preparation")
        assert receipt is not None and receipt["overrun"] and receipt["status"] == "failed"


def test_cancelled_preparation_ledger_cannot_release_a_candidate(tmp_path):
    def cancel(*, ledger):
        ledger.charge(compute_units=8)
        ledger.cancel()
        return {"candidates": [{"dictionary_depth": 1}]}

    with Sessions(tmp_path, replace(registration(), prepare=cancel)) as sessions:
        report = sessions.start("cancelled", Request())
        assert report["reason"] == "preparation_failed" and not report["rounds"]
        assert report["spent"]["compute_units"] == 8


def test_opt_in_changes_binding_and_requires_accountable_preparation(tmp_path):
    host = registration()
    with pytest.raises(ValueError, match="preparation callback"):
        replace(host, prepare=None)
    with pytest.raises(ValueError, match="fixed or ledger"):
        replace(host, preparation_meter="guess")
    with pytest.raises(TypeError, match="ledger by keyword"):
        replace(host, prepare=lambda: {})
    with pytest.raises(ValueError, match="unsupported ledger meter"):
        replace(host, costs={**host.costs, "preparation": {"custom": 1}})

    def decline(*, ledger):
        raise PermissionError("declined")

    costs = {**host.costs, "preparation": {"dollars": 1}}
    metered = replace(host, prepare=decline, costs=costs)
    fixed = replace(metered, preparation_meter="fixed")
    assert metered.root != fixed.root
    with Sessions(tmp_path, fixed) as sessions:
        fixed_plan = sessions.plan(Request())
        assert "preparation" not in fixed_plan["projected_cost"]
        assert sessions.start("fixed", Request())["spent"]["dollars"] == 1
    with Sessions(tmp_path, metered) as sessions:
        assert sessions.plan(Request())["root"] != fixed_plan["root"]
        assert sessions.start("ledger", Request())["spent"]["dollars"] == 0
