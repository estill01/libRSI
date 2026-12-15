"""Small independent SQLite transactions shared by session control and scheduling."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import localcontext
from pathlib import Path
from typing import Self

from ..identity import canonical_json, digest
from ..resources.ledger import _ACCOUNTING
from ._account import Record, advance, decode, encode, label, refund

_CHECKPOINT_SCHEMA = """
CREATE TABLE IF NOT EXISTS session_checkpoints (
    session TEXT PRIMARY KEY REFERENCES session_accounts(id), body BLOB NOT NULL)
"""
_CHECKPOINT_TAG = "librsi.session.checkpoint.v1"
_CHECKPOINT_BYTES = 32 * 1024

_SCHEMA = """
CREATE TABLE IF NOT EXISTS session_accounts (
    id TEXT PRIMARY KEY, body TEXT NOT NULL, root TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS session_receipts (
    session TEXT REFERENCES session_accounts(id), action TEXT NOT NULL,
    body TEXT NOT NULL, root TEXT NOT NULL, PRIMARY KEY(session,action));
CREATE TABLE IF NOT EXISTS session_keys (
    session TEXT REFERENCES session_accounts(id), kind TEXT NOT NULL, id TEXT NOT NULL,
    identity TEXT NOT NULL, PRIMARY KEY(session,kind,id));
CREATE TABLE IF NOT EXISTS session_evidence (
    key TEXT PRIMARY KEY, protected INTEGER NOT NULL CHECK (protected IN (0,1)));
CREATE TABLE IF NOT EXISTS session_leases (
    target TEXT PRIMARY KEY, body TEXT NOT NULL, root TEXT NOT NULL);
"""


def _encoded(body: Record, sid: str, *extra: str) -> tuple[str, str]:
    """Store the same canonical body and digest([sid, *extra, body]) as before."""
    text = canonical_json(body)
    # The canonical list encoder uses commas without whitespace. Replace
    # only the outer closing bracket to append the already validated body.
    prefix = canonical_json([sid, *extra])[:-1]
    envelope = f"{prefix},{text}]"
    return text, hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def checked(row: tuple[str, str] | None, *key: str) -> Record | None:
    if row is None:
        return None
    body = json.loads(row[0])
    # json.loads returns plain JSON containers with string keys. Native
    # encoding suffices here. Re-encode even historical noncanonical rows
    # so the commitment always covers the decoded value and its exact key.
    envelope = [*key, body]
    try:
        text = json.dumps(
            envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except (RecursionError, ValueError):
        # Preserve the stack-safe encoder and rejection of non-finite numbers.
        text = canonical_json(envelope)
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != row[1]:
        raise ValueError("session record integrity check failed")
    return body


def remember(db: sqlite3.Connection, sid: str, kind: str, key: str, identity: str) -> bool:
    """Claim an idempotency key inside the operation's own transaction."""
    row = db.execute(
        "SELECT identity FROM session_keys WHERE session=? AND kind=? AND id=?",
        (sid, kind, label(key)),
    ).fetchone()
    if row is not None:
        if row[0] != identity:
            raise ValueError(f"{kind} id already has a different request")
        return False
    db.execute("INSERT INTO session_keys VALUES (?,?,?,?)", (sid, kind, key, identity))
    return True


def fingerprints(values: Sequence[str]) -> tuple[str, ...]:
    if not isinstance(values, Sequence) or isinstance(values, str | bytes):
        raise TypeError("supply a sequence of evidence fingerprints")
    return tuple(sorted({label(item) for item in values}))


def claim(
    db: sqlite3.Connection,
    sid: str,
    action: str,
    protected: tuple[str, ...],
    development: tuple[str, ...],
) -> None:
    if not remember(db, sid, "evidence", action, digest([protected, development])):
        return
    for protected_flag, keys in enumerate((development, protected)):
        for key in keys:
            prior = db.execute(
                "SELECT protected FROM session_evidence WHERE key=?", (key,)
            ).fetchone()
            if prior is not None:
                if protected_flag or prior[0]:
                    raise ValueError("evidence already used, supply a fresh independent cohort")
            else:
                db.execute("INSERT INTO session_evidence VALUES (?,?)", (key, protected_flag))


def receipt_row(db: sqlite3.Connection, sid: str, action: str) -> Record | None:
    return checked(
        db.execute(
            "SELECT body,root FROM session_receipts WHERE session=? AND action=?",
            (sid, label(action)),
        ).fetchone(),
        sid,
        action,
    )


def put_receipt(db: sqlite3.Connection, receipt: Record) -> None:
    sid, action = receipt["session_id"], receipt["action_id"]
    db.execute(
        """INSERT INTO session_receipts VALUES (?,?,?,?)
           ON CONFLICT(session,action) DO UPDATE SET body=excluded.body,root=excluded.root""",
        (sid, action, *_encoded(receipt, sid, action)),
    )


def release_unused(db: sqlite3.Connection, account: Record, *, persist: bool) -> dict[str, Record]:
    """Release undispatched work only. A read-only snapshot projects the same releases."""
    if not account["open"]:
        return {}
    sid = account["session_id"]
    updates = {}
    rows = db.execute("SELECT action,body,root FROM session_receipts WHERE session=?", (sid,))
    for action, body, root in rows:
        receipt = checked((body, root), sid, action)
        assert receipt is not None
        if receipt["status"] != "reserved":
            continue
        refund(account, receipt)
        account["open"] -= 1
        receipt.update(
            status="released",
            released_at=account["expires_at"] if account["expired"] else account["now"],
            released_reason="expired" if account["expired"] else "cancelled",
        )
        updates[action] = receipt
    if persist:
        for receipt in updates.values():
            put_receipt(db, receipt)
    return updates


@dataclass(frozen=True, slots=True)
class _StateRef:
    """Non-JSON sentinel for a verified checkpoint a metering operation cannot edit."""

    root: str
    phase: str | None


def _state_root(sid: str, raw: bytes) -> str:
    commitment = hashlib.sha256(canonical_json([_CHECKPOINT_TAG, sid]).encode())
    commitment.update(raw)
    return commitment.hexdigest()


def _read_account(db: sqlite3.Connection, sid: str, *, with_state: bool) -> Record:
    row = db.execute("SELECT body,root FROM session_accounts WHERE id=?", (label(sid),)).fetchone()
    # Read-only inspection must also work on files predating the side table.
    checkpoint = None
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_checkpoints'"
    ).fetchone():
        checkpoint = db.execute(
            "SELECT body FROM session_checkpoints WHERE session=?", (sid,)
        ).fetchone()
    if row is None:
        if checkpoint is not None:
            raise ValueError("orphaned session checkpoint")
        raise KeyError(sid)
    # Bind the account to its storage format. Adding or dropping a checkpoint
    # cannot turn a reference into inline application state. Older readers
    # likewise reject a split account under the original digest key.
    account = checked(row, sid, _CHECKPOINT_TAG, "account") if checkpoint else checked(row, sid)
    assert account is not None
    if checkpoint:
        raw = checkpoint[0]
        ref = _StateRef(**account["state"])
        if not isinstance(raw, bytes) or _state_root(sid, raw) != ref.root:
            raise ValueError("session checkpoint integrity check failed")
        if with_state:
            state = json.loads(raw)
            if state.get("phase") != ref.phase:
                raise ValueError("session checkpoint phase mismatch")
            account["state"] = state
        else:
            account["state"] = ref
    return account


def save(db: sqlite3.Connection, account: Record) -> None:
    sid = account["session_id"]
    body = encode(account)
    state = body["state"]
    raw = None
    document = None
    if not isinstance(state, _StateRef):
        # Avoid encoding the entire account twice in steady state. Try the
        # previous representation first, including for legacy inline rows.
        if not db.execute("SELECT 1 FROM session_checkpoints WHERE session=?", (sid,)).fetchone():
            document = _encoded(body, sid)
        if document is None or len(document[0].encode()) >= _CHECKPOINT_BYTES:
            candidate = canonical_json(state).encode()
            if len(candidate) >= _CHECKPOINT_BYTES:
                raw = candidate
                state = _StateRef(_state_root(sid, raw), state.get("phase"))
            elif document is None:
                document = _encoded(body, sid)
                db.execute("DELETE FROM session_checkpoints WHERE session=?", (sid,))
    if isinstance(state, _StateRef):
        # Include the phase in the account digest for cross-session application fences.
        body["state"] = {"root": state.root, "phase": state.phase}
        document = _encoded(body, sid, _CHECKPOINT_TAG, "account")
    assert document is not None
    db.execute(
        """INSERT INTO session_accounts VALUES (?,?,?)
           ON CONFLICT(id) DO UPDATE SET body=excluded.body,root=excluded.root""",
        (sid, *document),
    )
    if raw is not None:
        db.execute(
            """INSERT INTO session_checkpoints VALUES (?,?)
               ON CONFLICT(session) DO UPDATE SET body=excluded.body
               WHERE body<>excluded.body""",
            (sid, raw),
        )


class SessionDatabase:
    """File storage opens on demand. Only explicit creation can make a database."""

    def __init__(self, path: str | Path, *, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path) if str(path) != ":memory:" else None
        self.clock = clock
        self._lock = threading.Lock()
        self._memory: sqlite3.Connection | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            if self._memory is not None:
                self._memory.close()
                self._memory = None

    @contextmanager
    def _db(self, *, create: bool = False, read: bool = False) -> Iterator[sqlite3.Connection]:
        with self._lock, localcontext(_ACCOUNTING):
            if self.path is None:
                if self._memory is None:
                    if not create:
                        raise KeyError("no session database")
                    self._memory = sqlite3.connect(":memory:", check_same_thread=False)
                db = self._memory
            else:
                if create:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                elif not self.path.exists():
                    raise KeyError("no session database")
                mode = "ro" if read else "rwc" if create else "rw"
                db = sqlite3.connect(
                    self.path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=15
                )
            try:
                db.execute("PRAGMA foreign_keys=ON")
                if create:
                    db.executescript(_SCHEMA)
                elif not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_accounts'"
                ).fetchone():
                    raise KeyError("no session database")
                with db:
                    db.execute("BEGIN" if read else "BEGIN IMMEDIATE")
                    if not read:
                        db.execute(_CHECKPOINT_SCHEMA)
                    yield db
            finally:
                if self.path is not None:
                    db.close()

    def _read(
        self,
        db: sqlite3.Connection,
        sid: str,
        *,
        persist: bool = False,
        releases: dict[str, Record] | None = None,
        with_state: bool = True,
    ) -> Record:
        account = _read_account(db, sid, with_state=with_state)
        advance(decode(account), self.clock())
        if account["expired"]:
            updates = release_unused(db, account, persist=persist)
            if releases is not None:
                releases.update(updates)
        return account

    @contextmanager
    def _change(
        self, sid: str, *, with_state: bool = True
    ) -> Iterator[tuple[sqlite3.Connection, Record]]:
        with self._db() as db:
            account = self._read(db, sid, persist=True, with_state=with_state)
            yield db, account
            save(db, account)
