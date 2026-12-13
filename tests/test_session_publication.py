"""Additional publication gates without repeating expensive provider work."""

from dataclasses import replace

import pytest

from librsi.resources import BudgetExceeded
from librsi.sessions import Policy, Request, Sessions
from librsi.sessions.publication import _Review
from librsi.sessions.store import SessionStore
from tests.test_goal_contracts import session_host


def automatic():
    adapter = session_host(two_candidates=True)

    # Compare escalation on every case with both the incumbent and a useful change.
    def evaluate(point, group):
        if point["depth"] == 1:
            return [{"accuracy": 0} for case in group.cases]
        return adapter.evaluate(point, group)

    return replace(adapter, evaluate=evaluate, allow_adoption=True)


def test_recovery_never_treats_local_proof_as_external_bill(tmp_path, monkeypatch):
    adapter = automatic()
    request = Request(mode="automatic_if_qualified")
    visits = []

    def govern(*_):
        visits.append("attempt")
        if len(visits) == 1:
            raise KeyboardInterrupt

    monkeypatch.setattr(_Review, "govern", govern)
    session = Sessions(tmp_path, adapter)
    with pytest.raises(KeyboardInterrupt):
        session.start("publish", request)
    receipt = session.report("publish")["receipts"][-1]
    assert receipt["stage"] == "adoption"
    with pytest.raises(ValueError, match="local adoption"):
        session.reconcile("publish", receipt["action_id"], {})
    with pytest.raises(KeyError):
        session.reconcile("publish", "unknown", {})

    def after_settlement(*args, **kwargs):
        settled = SessionStore.settle(session.store, *args, **kwargs)
        if settled["stage"] == "adoption":
            raise KeyboardInterrupt
        return settled

    monkeypatch.setattr(session.store, "settle", after_settlement)
    with pytest.raises(KeyboardInterrupt):
        session.start("publish", request)
    result = Sessions(tmp_path, adapter).start("publish", request)
    assert visits == ["attempt", "attempt"]
    assert result["publication"]["status"] == "native_rejected"
    assert result["active"] == result["baseline"]


@pytest.mark.parametrize("stop", [True, False])
def test_no_publication_without_comparators_and_support(tmp_path, stop):
    request = Request(mode="automatic_if_qualified", policy=Policy(on_target="stop"))
    original = automatic()

    def evaluate(point, group):
        if not stop and group.name == "audit" and point["depth"] == 2:
            return [{"accuracy": 0} for case in group.cases]
        return original.evaluate(point, group)

    adapter = replace(
        original,
        evaluate=evaluate,
        candidates=tuple(reversed(original.candidates)) if stop else original.candidates,
    )
    report = Sessions(tmp_path, adapter).start("auto", request)
    assert report["target_met"] and report["active"] == report["baseline"]
    assert report["audit_supported"] == stop
    assert report["publication"]["status"] == (
        "insufficient_native_finalists" if stop else "audit_not_supported"
    )
    assert "adoption" not in {r["stage"] for r in report["receipts"]}


def test_local_effect_checks_current_authority(tmp_path):
    now = [1]
    store = SessionStore(tmp_path / "account", clock=lambda: now[0])
    store.create(
        "s",
        target="system",
        binding="v1",
        state={},
        caps={"model_calls": 2},
        expires_at=50,
        cadence=5,
    )
    worker = store.claim_due("s", worker="a", ttl=2)
    with store.authorize("s", revision=0, lease=worker["token"], stage="monitoring"):
        pass
    now[0] = 4
    with (
        pytest.raises(ValueError, match="lease"),
        store.authorize("s", revision=0, lease=worker["token"], stage="monitoring"),
    ):
        pytest.fail("expired worker published")
    now[0] = 51
    with (
        pytest.raises(BudgetExceeded, match="expired"),
        store.authorize("s", revision=0, lease=worker["token"], stage="monitoring"),
    ):
        pytest.fail("expired grant published")
