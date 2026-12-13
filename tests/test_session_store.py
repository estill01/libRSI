"""Focused crash, concurrency, accounting and scheduler acceptance checks."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from typing import Any

import pytest

from librsi.resources import BudgetExceeded, Cancelled
from librsi.sessions.store import SessionStore


def admit(store, sid="s", **kwargs):
    return store.create(
        sid,
        **{
            "target": "rank",
            "binding": "goal-v1",
            "state": {"next": ["trial"]},
            "caps": {"dollars": 100},
            **kwargs,
        },
    )


def race(call):
    """Compete using separate connections from the same barrier, without sleeps."""
    ready = threading.Barrier(2)

    def run(index):
        ready.wait(timeout=5)
        return call(index)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return tuple(pool.map(run, (0, 1)))


def pay(store, key, cost, **kwargs):
    store.reserve("s", key, {"dollars": cost}, stage="trial", **kwargs)
    assert store.dispatch("s", key, lease=kwargs.get("lease"))
    return store.settle("s", key, {"dollars": cost})


def test_ext_014_budget(tmp_path):
    path = tmp_path / "account.sqlite"
    store = SessionStore(path)
    admit(store, mandatory={"dollars": 15})

    def compete(index):
        try:
            return SessionStore(path).reserve("s", f"trial-{index}", {"dollars": 60}, stage="trial")
        except BudgetExceeded:
            return None

    winners = [receipt for receipt in race(compete) if receipt is not None]
    assert len(winners) == 1
    action = winners[0]["action_id"]
    assert sorted(race(lambda _: SessionStore(path).dispatch("s", action))) == [False, True]
    renewed = SessionStore(path)
    assert renewed.load("s")["reserved"] == {"dollars": 60}
    assert not renewed.dispatch("s", action)
    with pytest.raises(ValueError, match="invoice"):
        renewed.release("s", action)
    with pytest.raises(BudgetExceeded, match="dollars"):
        renewed.reserve("s", "other", {"dollars": 26}, stage="search")
    paid = renewed.settle("s", action, {"dollars": 60}, failed=True)
    assert paid["status"] == "failed"
    assert store.settle("s", action, {"dollars": 60}, failed=True) == paid
    with pytest.raises(ValueError, match="conflicting"):
        store.settle("s", action, {"dollars": 59}, failed=True)

    pay(store, "nested", 20)
    with pytest.raises(BudgetExceeded):
        store.reserve("s", "next", {"dollars": 6}, stage="search")
    with pytest.raises(BudgetExceeded):
        store.reserve("s", "next", {"dollars": 5}, stage="search", protect={"dollars": 1})
    pay(store, "next", 5)
    final = store.reserve("s", "audit", {"dollars": 15}, stage="audit", final=True)
    assert final["credit"] == {"dollars": 15}
    assert store.dispatch("s", "audit")
    store.settle("s", "audit", {"dollars": 13}, result={"verified": True})
    token, receipts = store.snapshot("s")
    assert [row["action_id"] for row in receipts] == [action, "nested", "next", "audit"]
    assert store.receipts("s") == receipts
    assert token["spent"] == {"dollars": 98}
    assert token["available"] == token["remaining"] == {"dollars": 2}
    assert token["open"] == 0 and token["reserved"] == {"dollars": 0}


def test_lazy_inspection_revision_and_identity(tmp_path):
    path = tmp_path / "never" / "created.sqlite"
    store = SessionStore(path)
    with pytest.raises(KeyError):
        store.load("s")
    assert not path.parent.exists()
    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE other(name TEXT)")
    before = path.read_bytes()
    with pytest.raises(KeyError):
        store.receipts("s")
    assert path.read_bytes() == before
    initial = admit(store)
    revision = initial["revision"]
    initial["state"]["next"].clear()
    assert store.load("s", binding="goal-v1")["state"]["next"] == ["trial"]
    saved = store.cas("s", revision, {"next": "review"}, status="running", mandatory={"dollars": 3})
    assert saved["revision"] == revision + 1
    assert saved["available"] == {"dollars": 97}
    with pytest.raises(ValueError, match="stale"):
        store.cas("s", revision, {"next": "test"})
    with pytest.raises(ValueError, match="binding"):
        store.load("s", binding="goal-v2")
    with pytest.raises(ValueError, match="different plan"):
        admit(store, binding="changed")
    assert admit(store)["state"] == {"next": "review"}
    with pytest.raises(TypeError, match="mapping"):
        invalid: Any = "bogus"
        store.cas("s", saved["revision"], invalid)
    with pytest.raises(KeyError):
        store.load("other")


def test_pause_requires_checkpoint_and_exact_increment(tmp_path):
    path = tmp_path / "store.sqlite"
    store = SessionStore(path)
    admit(store)
    pay(store, "first", 68)
    paused = store.pause("s")
    revision = paused["revision"]
    assert paused["available"] == {"dollars": 32}
    assert store.pause("s")["revision"] == revision
    for status in ("completed", "running"):
        with pytest.raises(ValueError, match="approval"):
            store.cas("s", revision, {}, status=status)
    with pytest.raises(BudgetExceeded, match="paused"):
        store.reserve("s", "trial", {"dollars": 1}, stage="search")
    with pytest.raises(ValueError, match="stale"):
        store.resume("s", revision=revision - 1, approval_id="approve")
    approval = dict(
        revision=revision,
        approval_id="approve",
        increment={"dollars": 10},
        state={"next": "more"},
        mandatory={"dollars": 3},
    )
    for bad in ({"increment": {"dollars": 33}}, {"mandatory": {"dollars": 11}}):
        with pytest.raises(BudgetExceeded):
            store.resume("s", **{**approval, **bad})
    assert store.load("s")["status"] == "paused"
    accepted = store.resume("s", **approval)
    assert accepted["state"] == {"next": "more"}
    assert accepted["remaining"] == {"dollars": 32}
    assert accepted["allowance"] == {"dollars": 78}
    assert accepted["available"] == {"dollars": 7}
    with pytest.raises(BudgetExceeded):
        pay(store, "unapproved", 8)
    pay(store, "approved", 7)
    with pytest.raises(ValueError, match="different request"):
        store.resume("s", **{**approval, "increment": {"dollars": 20}})
    with pytest.raises(ValueError, match="paused"):
        store.resume("s", revision=accepted["revision"], approval_id="new")
    store.pause("s")
    replay = SessionStore(path).resume("s", **approval)
    assert replay["status"] == "paused" and replay["available"] == {"dollars": 0}
    assert replay["remaining"] == {"dollars": 25}


@pytest.mark.parametrize("dispatch", [False, True])
def test_approval_cannot_spend_unused_parts_of_prior_holds(tmp_path, dispatch):
    path = tmp_path / "prior.sqlite"
    store = SessionStore(path)
    caps = {"dollars": 100, "memory_mb": 100, "evaluations": 50, "tokens": 100}
    admit(store, caps=caps)
    store.reserve(
        "s",
        "old",
        {"dollars": 60, "memory_mb": 50, "evaluations": 12, "tokens": 20},
        stage="search",
    )
    assert store.dispatch("s", "old")
    store.reserve("s", "waiting", {"dollars": 15, "memory_mb": 20}, stage="search")
    increment = {"dollars": 10, "memory_mb": 15, "evaluations": 2}
    paused = store.pause("s")
    approval = dict(
        revision=paused["revision"],
        approval_id="approve",
        increment=increment,
        mandatory={"dollars": 3},
    )
    assert store.resume("s", **approval)["available"] == {**increment, "dollars": 7, "tokens": 80}
    recovered = SessionStore(path)
    if dispatch:
        # Rechecking this exact hold at dispatch must not refund it twice.
        assert recovered.dispatch("s", "waiting")
        recovered.settle("s", "waiting", {"dollars": 2, "memory_mb": 10})
    else:
        recovered.release("s", "waiting")
    recovered.settle(
        "s", "old", {"dollars": 20, "memory_mb": 30, "evaluations": 6, "tokens": 5}, failed=True
    )
    token = store.resume("s", **approval)
    assert token["available"] == {**increment, "dollars": 7, "tokens": 95}
    assert token["remaining"] == {
        "dollars": 78 if dispatch else 80,
        "memory_mb": 100,
        "evaluations": 44,
        "tokens": 95,
    }
    assert token["caps"] == caps
    for key in ("dollars", "evaluations", "memory_mb"):
        with pytest.raises(BudgetExceeded, match=key):
            store.reserve("s", "over", {key: token["available"][key] + 1}, stage="search")
    pay(store, "new", 7)
    pay(store, "audit", 3, final=True)
    assert store.load("s")["available"]["dollars"] == 0


def test_missing_receipt_blocks_reapproval_and_duplicate_dispatch(tmp_path):
    path = tmp_path / "damaged.sqlite"
    store = SessionStore(path)
    admit(store)
    store.reserve("s", "open", {"dollars": 8}, stage="trial")
    assert store.dispatch("s", "open")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM session_receipts WHERE session='s'")
    reopened = SessionStore(path)
    with pytest.raises(ValueError, match="missing session receipt"):
        reopened.snapshot("s")
    with pytest.raises(ValueError, match="missing session receipt"):
        reopened.reserve("s", "open", {"dollars": 8}, stage="trial")
    # A pre-key account still carries the number of outstanding obligations.
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM session_keys WHERE session='s' AND kind='action'")
    paused = reopened.pause("s")
    with pytest.raises(ValueError, match="missing session reservation"):
        reopened.resume(
            "s", revision=paused["revision"], approval_id="yes", increment={"dollars": 1}
        )
    assert reopened.load("s")["status"] == "paused"


def test_reservation_identity_checks_are_compatible_with_pre_key_receipts(tmp_path):
    path = tmp_path / "old.sqlite"
    store = SessionStore(path)
    admit(store)
    original = pay(store, "legacy", 1)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM session_keys WHERE session='s' AND kind='action'")
    assert store.receipts("s") == (original,)
    pay(store, "current", 1)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE session_keys SET identity='other' WHERE kind='action'")
    with pytest.raises(ValueError, match="identity mismatch"):
        store.receipts("s")


def test_partial_invoice_only_moves_up_and_reconciles_once():
    with SessionStore(":memory:") as store:
        admit(store, caps={"dollars": 10, "tokens": 20})
        store.reserve("s", "probe", {"dollars": 3, "tokens": 10}, stage="search")
        with pytest.raises(ValueError, match="dispatch"):
            store._record_minimum("s", "probe", {"dollars": 1})
        store.dispatch("s", "probe")
        store._record_minimum("s", "probe", {"dollars": 2, "tokens": 5})
        store._record_minimum("s", "probe", {"dollars": 1, "tokens": 6})
        held = store.receipt("s", "probe")
        assert held is not None and held["minimum"] == {"dollars": 2, "tokens": 6}
        with pytest.raises(ValueError, match="explicit dollar"):
            store.settle("s", "probe", {"tokens": 6})
        with pytest.raises(ValueError, match="recorded tokens"):
            store.settle("s", "probe", {"dollars": 3, "tokens": 5})
        store._record_minimum("s", "probe", {"dollars": 4})
        assert store.load("s")["status"] == "cancelled"
        final = store.settle("s", "probe", {"dollars": 4})
        assert final["actual"] == {"dollars": 4, "tokens": 6} and final["overrun"]
        assert store.settle("s", "probe", {"dollars": 4}) == final
        assert store.load("s")["spent"] == final["actual"]


def test_receipt_recovery_cancellation_and_late_bill(tmp_path):
    path = tmp_path / "session.sqlite"
    store = SessionStore(path)
    token = admit(store)
    quote = dict(
        stage="prepare", maximum={"dollars": 11}, request={"version": 1}, revision=token["revision"]
    )
    assert store.receipt("s", "prepare") is None
    held = store.reserve("s", "prepare", **quote)
    assert SessionStore(path).reserve("s", "prepare", **quote) == held
    with pytest.raises(ValueError, match="different reservation"):
        store.reserve("s", "prepare", **{**quote, "maximum": {"dollars": 12}})
    with pytest.raises(ValueError, match="stale"):
        store.dispatch("s", "prepare", revision=1)
    assert store.dispatch("s", "prepare", revision=0)
    store.reserve("s", "planned", {"dollars": 3}, stage="future")
    cancelled = SessionStore(path).cancel("s")
    assert cancelled["reserved"] == {"dollars": 11} and cancelled["open"] == 1
    with pytest.raises(Cancelled):
        store.dispatch("s", "planned")
    with pytest.raises(Cancelled):
        store.reserve("s", "more", {}, stage="prepare")
    with pytest.raises(ValueError):
        store.pause("s")
    released = store.release("s", "planned")
    assert released["released_reason"] == "cancelled"
    assert store.release("s", "planned") == released
    assert not store.dispatch("s", "prepare")
    late = store.settle("s", "prepare", {"dollars": 8}, result={"bill": 1})
    late["result"].clear()
    recorded = store.receipt("s", "prepare")
    assert recorded is not None and recorded["result"] == {"bill": 1}
    assert store.load("s")["reserved"] == {"dollars": 0}
    assert store.load("s")["spent"] == {"dollars": 8}
    with pytest.raises(KeyError):
        store.dispatch("s", "unknown")


def test_uncapped_meters_hard_dollar_authority_and_provider_overrun():
    with SessionStore(":memory:") as store:
        admit(store, caps={"evaluations": 2})
        with pytest.raises(BudgetExceeded, match="dollar cap"):
            store.reserve("s", "paid", {"dollars": 1}, stage="trial")
        store.reserve("s", "free", {"evaluations": 1}, stage="preparation")
        assert store.dispatch("s", "free")
        bill = store.settle("s", "free", {"evaluations": 1, "tokens": 1024, "dollars": 0})
        assert not bill["overrun"] and store.load("s")["spent"]["tokens"] == 1024
        store.reserve("s", "excess", {"evaluations": 1}, stage="trial")
        assert store.dispatch("s", "excess")
        excess = store.settle("s", "excess", {"evaluations": 2, "dollars": 4})
        assert excess["status"] == "failed" and excess["overrun"]
        token = store.load("s")
        assert token["spent"] == {"evaluations": 3, "tokens": 1024, "dollars": 4}
        assert token["status"] == "cancelled" and token["remaining"] == {"evaluations": 0}
    with pytest.raises(KeyError):
        store.load("s")


def test_atomic_evidence_protection_across_sessions_and_releases(tmp_path):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path)
    admit(store)
    admit(store, "other")
    store.claim_evidence("s", "train", [], development=["input-a"])
    store.claim_evidence("other", "train", [], development=["input-a"])
    store.claim_evidence("s", "held", ["case-id", "case-family"])
    store.claim_evidence("s", "held", ["case-family", "case-id", "case-id"])
    with pytest.raises(ValueError, match="different request"):
        store.claim_evidence("s", "held", ["case-id"])
    for kw in (
        {"evidence": ["input-a"]},
        {"development": ["case-family"]},
        {"evidence": ["aaa", "case-id"]},
        {"development": ["mixed"], "evidence": ["mixed"]},
    ):
        with pytest.raises(ValueError, match="evidence"):
            SessionStore(path).reserve(
                "other",
                "held",
                {"dollars": 1},
                stage="audit",
                evidence=kw.get("evidence", []),
                development=kw.get("development", []),
            )
    # Even the first key of a rejected multi-key claim stays available.
    assert store.receipt("other", "held") is None
    assert store.load("other")["open"] == 0
    store.reserve("other", "held", {"dollars": 1}, stage="audit", evidence=["aaa", "mixed"])
    store.release("other", "held")
    assert not store.dispatch("other", "held")
    store.reserve("other", "held", {"dollars": 1}, stage="audit", evidence=["aaa", "mixed"])
    with pytest.raises(ValueError, match="evidence"):
        store.claim_evidence("s", "another", ["aaa"])
    with pytest.raises(TypeError, match="sequence"):
        store.claim_evidence("s", "batch", "text")


def test_exact_decimal_peak_memory_and_reserved_verification():
    with SessionStore(":memory:") as store:
        admit(store, caps={"dollars": 0.3, "memory_mb": 8}, mandatory={"memory_mb": 8})
        offer = {"dollars": 0.1, "memory_mb": 8}
        store.reserve("s", "one", offer, stage="search", protect={"memory_mb": 8, "dollars": 0.2})
        with pytest.raises(BudgetExceeded, match="memory"):
            store.reserve("s", "overlap", {"memory_mb": 1}, stage="search")
        store.reserve("s", "other", {"dollars": 0.01}, stage="overhead")
        with pytest.raises(BudgetExceeded, match="dollars"):
            store.dispatch("s", "one")
        store.release("s", "other")
        assert store.dispatch("s", "one")
        store.settle("s", "one", offer)
        second = {"dollars": 0.2, "memory_mb": 6}
        store.reserve("s", "two", second, stage="verify")
        assert store.dispatch("s", "two")
        store.settle("s", "two", second)
        token = store.load("s")
        assert token["spent"] == {"dollars": 0.3, "memory_mb": 8}
        assert token["available"] == {"dollars": 0, "memory_mb": 8}
        paused = store.pause("s")
        renewed = store.resume(
            "s",
            revision=paused["revision"],
            approval_id="resume",
            increment={"memory_mb": 4},
            mandatory={},
        )
        assert renewed["available"]["memory_mb"] == 4
        admit(store, "other", caps={"dollars": 1})
        store.reserve("other", "tiny", {"dollars": 1e-18}, stage="fee")
        with pytest.raises(BudgetExceeded):
            store.reserve("other", "full", {"dollars": 1}, stage="trial")


def test_ext_025_continuous(tmp_path):
    clock = [0.0]
    path = tmp_path / "sessions.sqlite"

    def connect():
        return SessionStore(path, clock=lambda: clock[0])

    store = connect()
    options = dict(
        cadence=10,
        start_at=1,
        period_seconds=20,
        period_caps={"dollars": 15},
        caps={"dollars": 25},
        expires_at=45,
    )
    admit(store, **options)
    admit(store, "other", **options)
    assert store.claim_due("s", worker="early", ttl=2) is None
    clock[0] = 1
    claims = race(lambda i: connect().claim_due("s", worker=str(i), ttl=2))
    (first,) = [c for c in claims if c is not None]
    assert store.claim_due("other", worker="same-target", ttl=5) is None
    token = first["token"]
    assert store.renew("s", token, ttl=4)["expires_at"] == 5
    with pytest.raises(ValueError, match="lease"):
        store.reserve("s", "check", {"dollars": 12}, stage="monitoring")
    store.reserve(
        "s", "check", {"dollars": 12}, stage="monitoring", lease=token, evidence=["cohort-a"]
    )
    assert store.dispatch("s", "check", lease=token)
    clock[0] = 5
    next_worker = connect().claim_due("s", worker="recover", ttl=5)
    assert next_worker["run_id"] == first["run_id"]
    assert next_worker["token"] != token
    with pytest.raises(ValueError, match="lease"):
        store.cas("s", 0, {}, lease=token)
    with pytest.raises(ValueError, match="lease"):
        store.renew("s", token, ttl=5)
    token = next_worker["token"]
    assert not store.dispatch("s", "check", lease=token)
    with pytest.raises(ValueError, match="reconcile"):
        store.finish("s", token)
    store.settle("s", "check", {"dollars": 12})
    assert store.finish("s", token)["next_at"] == 11
    assert store.finish("s", token)["next_at"] == 11
    store.trigger("s", "drift")
    store.trigger("s", "drift")
    drift = store.claim_due("s", worker="drift", ttl=4)
    assert drift["trigger_id"] == "drift"
    with pytest.raises(BudgetExceeded):
        pay(store, "too-much", 4, lease=drift["token"])
    pay(store, "monitor", 3, lease=drift["token"], evidence=["cohort-b"])
    store.finish("s", drift["token"])
    assert store.claim_due("s", worker="early", ttl=8) is None

    clock[0] = 20
    third = store.claim_due("s", worker="next-period", ttl=3)
    assert third["run_id"] not in (first["run_id"], drift["run_id"])
    assert store.load("s")["period"] == 1
    assert store.load("s")["available"] == {"dollars": 10}
    with pytest.raises(ValueError, match="evidence"):
        pay(store, "reuse", 1, lease=third["token"], evidence=["cohort-a"])
    pay(store, "last", 10, lease=third["token"], evidence=["cohort-c"])
    assert store.finish("s", third["token"])["next_at"] == 21
    clock[0] = 40
    fourth = store.claim_due("s", worker="last", ttl=30)
    assert fourth["expires_at"] == 45
    with pytest.raises(BudgetExceeded):
        pay(store, "lifetime", 1, lease=fourth["token"])
    clock[0] = 45
    assert store.claim_due("s", worker="expired", ttl=2) is None
    with pytest.raises(BudgetExceeded, match="expired"):
        store.renew("s", fourth["token"], ttl=5)
    result = admit(store, **options)
    assert result["expired"] and result["spent"] == {"dollars": 25}
    assert len(store.receipts("s")) == 3


def test_expiry_after_reservation_and_previous_period_disputed_bill():
    clock = [0]
    with SessionStore(":memory:", clock=lambda: clock[0]) as store:
        admit(store, period_seconds=10, period_caps={"dollars": 10}, expires_at=25)
        store.reserve("s", "old", {"dollars": 8}, stage="search")
        assert store.dispatch("s", "old")
        clock[0] = 10
        assert store.load("s")["available"] == {"dollars": 2}
        store.settle("s", "old", {"dollars": 7})
        assert store.load("s")["period_spent"] == {"dollars": 0}
        assert store.load("s")["remaining"] == {"dollars": 93}
        store.reserve("s", "next", {"dollars": 10}, stage="audit")
        clock[0] = 25
        with pytest.raises(BudgetExceeded, match="expired"):
            store.dispatch("s", "next")
        store.release("s", "next")


def test_expiry_refund_visible_in_read_only_views_and_preserves_unresolved_debt(tmp_path):
    clock = [1]
    path = tmp_path / "funds.sqlite"
    store = SessionStore(path, clock=lambda: clock[0])
    admit(store, expires_at=10, mandatory={"dollars": 3})
    store.reserve("s", "unknown", {"dollars": 4}, stage="search")
    store.dispatch("s", "unknown")
    reserved = store.reserve("s", "later", {"dollars": 3}, stage="audit", final=True)
    assert store.receipt("s", "later") == reserved
    before = path.read_bytes()
    clock[0] = 10
    token, receipts = store.snapshot("s")
    assert token["open"] == 1 and token["reserved"] == {"dollars": 4}
    assert token["mandatory"] == {"dollars": 3}
    assert store.receipt("s", "later") == receipts[1]
    assert receipts[1]["status"] == "released" and receipts[1]["released_reason"] == "expired"
    assert store.load("s")["remaining"] == {"dollars": 96}
    assert path.read_bytes() == before
    store.settle("s", "unknown", {"dollars": 2}, failed=True)
    assert store.load("s")["open"] == 0
    assert store.receipt("s", "later") == receipts[1]


def test_one_shot_schedule_persists_checkpoint_without_creating_a_second_slot():
    with SessionStore(":memory:", clock=lambda: 10) as store:
        start = admit(store, start_at=10)
        claim = store.claim_due("s", worker="w", ttl=2)
        assert claim is not None
        checkpoint = store.cas(
            "s", start["revision"], {"seen": claim["run_id"]}, lease=claim["token"]
        )
        assert store.finish("s", claim["token"])["state"] == checkpoint["state"]
        assert store.claim_due("s", worker="w", ttl=2) is None


def test_scheduled_pause_fences_worker_and_preserves_monitor_only_authority():
    clock = [0]
    with SessionStore(":memory:", clock=lambda: clock[0]) as store:
        admit(store, cadence=10)
        initial = store.claim_due("s", worker="a", ttl=30)
        assert initial is not None
        store.cas("s", 0, {"best": {"n": 1}}, status="completed", lease=initial["token"])
        store.finish("s", initial["token"])
        clock[0] = 10
        later = store.claim_due("s", worker="b", ttl=20)
        assert later is not None
        with pytest.raises(BudgetExceeded, match="monitoring"):
            pay(store, "search", 1, lease=later["token"])
        store.reserve("s", "live", {"dollars": 1}, stage="monitoring", lease=later["token"])
        paused = store.pause("s")
        assert store.claim_due("s", worker="b", ttl=20) is None
        with pytest.raises(BudgetExceeded, match="paused"):
            store.trigger("s", "event")
        now = store.resume("s", revision=paused["revision"], approval_id="approved")
        assert now["status"] == "completed"
        restored = store.claim_due("s", worker="c", ttl=10)
        assert restored is not None
        assert restored["run_id"] == later["run_id"]
        with pytest.raises(ValueError, match="lease"):
            store.dispatch("s", "live", lease=later["token"])
        assert store.dispatch("s", "live", lease=restored["token"])
        store.settle("s", "live", {"dollars": 1})
        store.pause("s")
        assert store.finish("s", restored["token"])["status"] == "paused"
        assert store.cancel("s")["status"] == "cancelled"


def test_record_integrity_is_checked_on_reopen(tmp_path):
    path = tmp_path / "state.db"
    store = SessionStore(path)
    admit(store)
    pay(store, "one", 1)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE session_receipts SET body='{}'")
    with pytest.raises(ValueError, match="integrity"):
        SessionStore(path).snapshot("s")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE session_accounts SET body='{}'")
    with pytest.raises(ValueError, match="integrity"):
        SessionStore(path).load("s")


@pytest.mark.parametrize(
    "bad",
    [
        {"caps": {}},
        {"caps": {"dollars": -1}},
        {"caps": {"evaluations": 1.5}},
        {"allowance": {"dollars": 110}},
        {"caps": {"tokens": True}},
        {"period_seconds": 40},
        {"period_caps": {"calls": 5}},
        {"target": " "},
        {"caps": {"dollars": float("nan")}},
        {"cadence": 0},
        {"mandatory": {"dollars": 101}},
        {"expires_at": 1},
    ],
)
def test_reject_malformed_or_unfunded_plans(bad):
    with (
        SessionStore(":memory:", clock=lambda: 2) as store,
        pytest.raises((ValueError, BudgetExceeded)),
    ):
        admit(store, **bad)


def test_reject_uncertain_invoice_and_unsafe_meter_defaults():
    with SessionStore(":memory:", clock=lambda: 10**20) as store:
        admit(store, cadence=2)
        with pytest.raises(ValueError, match="precision"):
            store.claim_due("s", worker="w", ttl=1.0)
        absent: Any = None
        malformed: Any = []
        for quote in (absent, malformed):
            with pytest.raises(TypeError):
                store.reserve("s", "bad", quote, stage="other")
        with pytest.raises(TypeError):
            store.settle("s", "bad", absent)


def test_renewal_and_cadence_never_repeat_a_completed_tick():
    now = [10**20]
    with SessionStore(":memory:", clock=lambda: now[0]) as store:
        first = admit(store, cadence=2, period_seconds=2, period_caps={"dollars": 1})
        assert first["renews_at"] > now[0]
        lease = store.claim_due("s", worker="one", ttl=1e6)
        assert lease is not None
        pay(store, "job", 1, lease=lease["token"])
        finished = store.finish("s", lease["token"])
        assert finished["next_at"] == first["renews_at"]
        assert store.claim_due("s", worker="two", ttl=1e6) is None
        now[0] = finished["next_at"]
        second = store.claim_due("s", worker="two", ttl=1e6)
        assert second is not None and second["run_id"] != lease["run_id"]
        assert store.load("s")["available"] == {"dollars": 1}
