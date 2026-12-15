"""Large controller checkpoints stay inseparable from their billing authority."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from types import SimpleNamespace

import pytest

from librsi.identity import canonical_json, digest
from librsi.resources import BudgetExceeded
from librsi.sessions import _session_db
from librsi.sessions.store import SessionStore


def _state(phase="search", *, step=1):
    return {
        "phase": phase,
        "step": step,
        "rounds": [{"index": i, "evidence": [digest([i, j]) for j in range(8)]} for i in range(70)],
    }


def _create(store, state, *, sid="one", **kwargs):
    return store.create(
        sid, target="target", state=state, binding="contract", caps={"dollars": 10}, **kwargs
    )


def test_billing_never_reencodes_or_updates_large_controller_state(tmp_path, monkeypatch):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path, clock=lambda: 100)
    state = _state()
    _create(store, state)
    with closing(sqlite3.connect(path)) as db, db:
        text, root = db.execute("SELECT body,root FROM session_accounts").fetchone()
        assert len(text) < 2000 and "rounds" not in text
        # Earlier releases must reject a compact header, even though it still
        # carries the phase used by the cross-session application fence.
        with pytest.raises(ValueError, match="integrity"):
            _session_db.checked((text, root), "one")
        for operation in ("INSERT", "DELETE", "UPDATE"):
            db.execute(
                f"""CREATE TRIGGER freeze_{operation} BEFORE {operation} ON session_checkpoints
                    BEGIN SELECT RAISE(ABORT, 'checkpoint touched'); END"""
            )

    def small_only(raw):
        assert len(raw) < 2_000
        return json.loads(raw)

    with monkeypatch.context() as patch:
        patch.setattr(_session_db, "json", SimpleNamespace(loads=small_only, dumps=json.dumps))
        store.reserve("one", "a", {"dollars": 4}, stage="search")
        assert store.dispatch("one", "a")
        store._record_minimum("one", "a", {"dollars": 2})
        with pytest.raises(ValueError, match="below"):
            store.settle("one", "a", {"dollars": 1})
        paid = store.settle("one", "a", {"dollars": 3})
        assert store.settle("one", "a", {"dollars": 3}) == paid
        store.reserve("one", "b", {"dollars": 2}, stage="search")
        store.release("one", "b")
    restored = SessionStore(path).load("one")
    assert restored["state"] == state and restored["open"] == 0
    assert restored["spent"] == {"dollars": 3}


def test_legacy_inline_snapshot_migrates_only_on_successful_write(tmp_path):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path, clock=lambda: 100)
    state = _state()
    initial = _create(store, state)
    with closing(sqlite3.connect(path)) as db, db:
        account = json.loads(db.execute("SELECT body FROM session_accounts").fetchone()[0])
        account["state"] = state
        db.execute("DROP TABLE session_checkpoints")
        db.execute(
            "UPDATE session_accounts SET body=?,root=?",
            (json.dumps(account, indent=2), digest(["one", account])),
        )
    prior = path.read_bytes()
    assert store.load("one") == initial
    assert path.read_bytes() == prior
    with pytest.raises(BudgetExceeded):
        store.reserve("one", "a", {"dollars": 11}, stage="search")
    with closing(sqlite3.connect(path)) as db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='session_checkpoints'"
        ).fetchone()
    store.reserve("one", "a", {"dollars": 4}, stage="search")
    with closing(sqlite3.connect(path)) as db:
        (raw,) = db.execute("SELECT body FROM session_checkpoints").fetchone()
        assert raw == canonical_json(state).encode()
    store.release("one", "a")
    small = store.cas("one", 0, {"phase": "finish"})
    with closing(sqlite3.connect(path)) as db:
        text, root = db.execute("SELECT body,root FROM session_accounts").fetchone()
        assert root == digest(["one", json.loads(text)])
        assert not db.execute("SELECT 1 FROM session_checkpoints").fetchone()
    assert SessionStore(path, clock=lambda: 100).load("one") == small


@pytest.mark.parametrize("damage", ["overwrite", "missing", "swap", "orphan"])
def test_checkpoint_damage_blocks_dispatch_and_replacement(tmp_path, damage):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path)
    state = _state()
    _create(store, state)
    _create(store, _state(step=2), sid="two")
    store.reserve("one", "job", {"dollars": 1}, stage="search")
    changes = {
        "overwrite": "UPDATE session_checkpoints SET body=x'7b7d' WHERE session='one'",
        "missing": "DELETE FROM session_checkpoints WHERE session='one'",
        "swap": """UPDATE session_checkpoints SET body=(
            SELECT body FROM session_checkpoints WHERE session='two'
        ) WHERE session='one'""",
        "orphan": "DELETE FROM session_accounts WHERE id='one'",
    }
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(changes[damage])
    for action in (
        lambda: store.load("one"),
        lambda: store.dispatch("one", "job"),
        lambda: _create(store, state),
    ):
        with pytest.raises(ValueError, match="integrity|orphaned"):
            action()
    with closing(sqlite3.connect(path)) as db:
        (text,) = db.execute("SELECT body FROM session_receipts WHERE session='one'").fetchone()
        assert json.loads(text)["status"] == "reserved"


def test_failed_checkpoint_change_rolls_back_account_and_preserves_target_fence(tmp_path):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path, clock=lambda: 100)
    initial = _create(store, _state("application"))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TRIGGER stop_update AFTER UPDATE ON session_checkpoints
                      BEGIN SELECT RAISE(ABORT, 'write interrupted'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
        store.cas("one", 0, _state("finish"))
    assert store.load("one") == initial
    with pytest.raises(ValueError, match="recovery"):
        _create(store, {}, sid="other")


def test_lease_renewal_and_owner_cas_preserve_each_other(tmp_path):
    path = tmp_path / "sessions.sqlite"
    now = 100
    store = SessionStore(path, clock=lambda: now)
    _create(store, _state(), cadence=10)
    first = store.claim_due("one", worker="worker", ttl=2)
    assert first is not None
    token = first["token"]
    start = Barrier(2)
    replacement = _state(step=2)

    def competing(change):
        with SessionStore(path, clock=lambda: now) as other:
            start.wait(timeout=5)
            if change:
                return other.cas("one", 0, replacement, lease=token)
            return other.renew("one", token, ttl=10)

    with ThreadPoolExecutor(2) as owner:
        changed, renewed = owner.map(competing, (True, False))
    assert changed["revision"] == 1 and renewed["expires_at"] == 110
    now = 103
    assert store.claim_due("one", worker="other", ttl=10) is None
    store.reserve("one", "a", {"dollars": 3}, stage="search", lease=token, revision=1)
    now = 111
    second = store.claim_due("one", worker="other", ttl=10)
    assert second is not None
    assert second["run_id"] == first["run_id"]
    with pytest.raises(ValueError, match="stale"):
        store.dispatch("one", "a", lease=token)
    assert store.dispatch("one", "a", lease=second["token"])
    store.settle("one", "a", {"dollars": 2})
    finished = store.finish("one", second["token"])
    assert finished["state"] == replacement and finished["spent"] == {"dollars": 2}
