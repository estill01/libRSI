"""Fenced due-work leases. Host workers bring their own clock and execution loop."""

from __future__ import annotations

import secrets
import sqlite3
from decimal import Decimal

from ..identity import canonical_json, digest
from ._account import Record, future_tick, label, number, require, snapshot
from ._session_db import SessionDatabase, checked, remember


def _lease(db: sqlite3.Connection, target: str) -> Record | None:
    row = db.execute("SELECT body,root FROM session_leases WHERE target=?", (target,)).fetchone()
    return checked(row, target)


def _save_lease(db: sqlite3.Connection, lease: Record) -> None:
    target = lease["target"]
    db.execute(
        """INSERT INTO session_leases VALUES (?,?,?)
           ON CONFLICT(target) DO UPDATE SET body=excluded.body,root=excluded.root""",
        (target, canonical_json(lease), digest([target, lease])),
    )


def valid_lease(db: sqlite3.Connection, account: Record, token: str) -> Record:
    current = _lease(db, account["target"])
    if (
        current is None
        or current["token"] != label(token)
        or current["session_id"] != account["session_id"]
        or current["expires_at"] <= account["now"]
    ):
        raise ValueError("stale or expired scheduling lease")
    return current


def check_worker(db: sqlite3.Connection, account: Record, token: str | None) -> None:
    if token is not None:
        valid_lease(db, account, token)
    elif account["scheduled"] or account["run"] or account["triggers"]:
        raise ValueError("scheduled work requires its current lease")


def _advance_run(account: Record, token: str) -> None:
    next_at, interval = account["next_at"], account["cadence"]
    if next_at is not None and next_at <= account["now"]:
        # Coalesce missed intervals instead of sending a burst on restart.
        account["next_at"] = None
        if interval is not None:
            first, span = Decimal(str(next_at)), Decimal(str(interval))
            elapsed = Decimal(str(account["now"])) - first
            account["next_at"] = future_tick(account["now"], first + (1 + elapsed // span) * span)
    account["last_finished"] = token
    account["run"] = None


def stop_worker(db: sqlite3.Connection, account: Record) -> None:
    """Fence previous workers even if a user reauthorizes before their lease expires."""
    current = _lease(db, account["target"])
    if current is not None and current["session_id"] == account["session_id"]:
        if account["open"] == 0:
            _advance_run(account, current["token"])
        db.execute("DELETE FROM session_leases WHERE target=?", (account["target"],))


def _until(account: Record, ttl: float) -> float:
    end = number(account["now"] + number(ttl, positive=True))
    if end <= account["now"]:
        raise ValueError("lease interval is below clock precision")
    return end if account["expires_at"] is None else min(end, account["expires_at"])


class Scheduler(SessionDatabase):
    """Schedule periodic checks or one-off, idempotently triggered work."""

    def trigger(self, session_id: str, trigger_id: str) -> Record:
        """Enqueue a named source event once, even across process restarts."""
        with self._change(session_id) as (db, account):
            if remember(db, session_id, "trigger", trigger_id, digest(trigger_id)):
                require(account, "monitoring")
                account["triggers"].append({"trigger_id": trigger_id, "due_at": account["now"]})
            return snapshot(account)

    def claim_due(self, session_id: str, *, worker: str, ttl: float) -> Record | None:
        """Return a new fencing token, preserving the run identity across lease expiry."""
        label(worker)
        number(ttl, positive=True)
        with self._change(session_id, with_state=False) as (db, a):
            if a["status"] in ("paused", "cancelled") or a["expired"]:
                return None
            if a["now"] < a.get("defer_until", 0):
                return None
            current = _lease(db, a["target"])
            if current is not None and current["expires_at"] > a["now"]:
                return None
            if not a["run"]:
                if a["triggers"]:
                    due = a["triggers"].pop(0)
                elif a["next_at"] is not None and a["next_at"] <= a["now"]:
                    due = {"due_at": a["next_at"], "trigger_id": None}
                else:
                    return None
                a["run"] = {**due, "run_id": digest([session_id, due])}
            lease = dict(
                a["run"],
                target=a["target"],
                session_id=session_id,
                worker=worker,
                token=secrets.token_hex(24),
                expires_at=_until(a, ttl),
            )
            _save_lease(db, lease)
            return lease

    def renew(self, session_id: str, lease: str, *, ttl: float) -> Record:
        with self._change(session_id, with_state=False) as (db, a):
            require(a, "monitoring")
            row = valid_lease(db, a, lease)
            row["expires_at"] = max(row["expires_at"], _until(a, ttl))
            _save_lease(db, row)
            return row

    def finish(self, session_id: str, lease: str) -> Record:
        """Release a completed slot. Do not advance past a disputed or missing bill."""
        with self._change(session_id) as (db, a):
            if label(lease) != a["last_finished"]:
                valid_lease(db, a, lease)
                if a["open"]:
                    raise ValueError("reconcile outstanding actions before finishing a run")
                _advance_run(a, lease)
                db.execute("DELETE FROM session_leases WHERE target=?", (a["target"],))
            return snapshot(a)
