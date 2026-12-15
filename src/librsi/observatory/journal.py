"""Single-host, append-only runs. Reading a prefix never invokes application code."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .contracts import KINDS, Document, canonical, digest, require

TERMINAL = frozenset(("completed", "failed", "interrupted", "cancelled"))
STATE_CHANGES = {
    "queued": frozenset(("running", "cancelled", "interrupted")),
    "running": frozenset(
        ("pausing", "cancelling", "cancelled", "completed", "failed", "interrupted")
    ),
    "pausing": frozenset(
        ("paused", "running", "cancelling", "cancelled", "completed", "failed", "interrupted")
    ),
    "paused": frozenset(("running", "cancelling", "failed", "interrupted")),
    "cancelling": frozenset(("cancelled", "interrupted", "failed")),
}
MAX_EVENTS = 1500
SCHEMA = "librsi.observatory/v1"


class Conflict(ValueError):
    """The requested operation is not valid for this run or submission."""


class CorruptHistory(ValueError):
    """A run must be checked against an intact copy before reuse."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _verify(ok: object) -> None:
    if not ok:
        raise CorruptHistory("Inconsistent run history. Check an intact backup before continuing.")


def _load(raw: bytes) -> Document:
    try:
        doc = json.loads(raw)
        _verify(type(doc) is dict and canonical(doc) == raw)
        return dict(doc)
    except (ValueError, TypeError, RecursionError) as exc:
        raise CorruptHistory("Unreadable observation") from exc


def _header(row: sqlite3.Row) -> Document:
    data = _load(row["header"])
    _verify(
        data.get("id") == row["id"]
        and data.get("schema") == SCHEMA
        and data.get("mode") == row["mode"]
    )
    _verify(digest([data, row["key"], row["binding"]]) == row["root"])
    _verify(digest([row["root"], row["seq"], row["state"], row["tail"]]) == row["seal"])
    return data


def _tail(db: sqlite3.Connection, row: sqlite3.Row) -> Document:
    last = db.execute(
        "SELECT seq,body FROM events WHERE run=? ORDER BY seq DESC LIMIT 1", (row["id"],)
    ).fetchone()
    _verify(last and last["seq"] == row["seq"])
    item = _load(last["body"])
    _verify(
        item.get("state") == row["state"]
        and item.get("seq") == row["seq"]
        and digest(item) == row["tail"]
    )
    return item


def _events(db: sqlite3.Connection, row: sqlite3.Row) -> Iterator[Document]:
    """Check the entire chain in this transaction, including hidden events.

    Heads alone cannot vouch for older observations. A streaming reader
    avoids retaining every experiment when listing many investigations.
    """
    previous = row["root"]
    old = "queued"
    count = 0
    _verify(0 < row["seq"] <= MAX_EVENTS + 2)
    for r in db.execute("SELECT seq,body FROM events WHERE run=? ORDER BY seq", (row["id"],)):
        count += 1
        event = _load(r["body"])
        _verify(
            event.get("seq") == r["seq"] == count <= row["seq"]
            and event.get("previous") == previous
        )
        state = event.get("state")
        _verify(state == old or state in STATE_CHANGES.get(old, ()))
        _verify((state == "completed") == ("outcome" in event))
        previous = hashlib.sha256(r["body"]).hexdigest()
        yield {**event, "revision": previous}
        old = str(state)
    _verify(count == row["seq"] and old == row["state"] and previous == row["tail"])


def _submission(db: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    require(
        type(key) is str and re.fullmatch("[a-zA-Z0-9._-]{1,120}", key),
        "Supply a stable submission ID",
    )
    row = db.execute("SELECT * FROM runs WHERE key=?", (digest(key),)).fetchone()
    if row is not None:
        _header(row)
        for _ in _events(db, row):
            pass
    return row


def _get(db: sqlite3.Connection, run_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if row is None:
        raise KeyError("Unknown investigation")
    _header(row)
    return row


class Journal:
    """The two modes have separate databases and separate scratch directories."""

    def __init__(self, folder: Path, mode: str, *, readonly: bool = False) -> None:
        require(mode in ("demo", "live"), "Invalid mode")
        self.mode = mode
        self.folder = folder
        self.file = folder / "activity.sqlite3"
        self.readonly = readonly
        require(
            not folder.is_symlink() and not self.file.is_symlink(),
            "Use a dedicated local workspace",
        )
        if not readonly:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with self._db(write=True) as db:
                _verify(db.execute("PRAGMA user_version").fetchone()[0] in (0, 1))
                db.execute(
                    "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, key TEXT NOT NULL UNIQUE,"
                    "binding TEXT NOT NULL, mode TEXT NOT NULL, header BLOB NOT NULL, root TEXT NOT NULL,"
                    "seq INTEGER NOT NULL,state TEXT NOT NULL,tail TEXT NOT NULL,seal TEXT NOT NULL)"
                )
                db.execute(
                    "CREATE TABLE IF NOT EXISTS events(run TEXT NOT NULL REFERENCES runs(id),"
                    "seq INTEGER NOT NULL,body BLOB NOT NULL,PRIMARY KEY(run,seq)) WITHOUT ROWID"
                )
                db.execute("PRAGMA user_version=1")
            self.file.chmod(0o600)

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        if write and self.readonly:
            raise PermissionError("Read-only workspace")
        if self.folder.is_symlink() or self.file.is_symlink():
            raise PermissionError("Invalid journal location")
        if self.readonly and not self.file.exists():
            raise KeyError("Unknown investigation")
        uri = self.file.absolute().as_uri() + ("?mode=rwc" if write else "?mode=ro")
        db = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()

    def submitted(self, key: str, binding: Mapping[str, Any] | None) -> str | None:
        """Recover an exact retry even when host facts have since changed."""
        with self._db() as db:
            row = _submission(db, key)
            if row is None:
                return None
            if row["binding"] != digest([_header(row)["plan"], binding]):
                raise Conflict("This submission ID is already bound to a different request")
            return str(row["id"])

    def submit(
        self, meta: Document, key: str, binding: str, *, capacity: bool = True
    ) -> tuple[str, bool]:
        with self._db(write=True) as db:
            previous = _submission(db, key)
            if previous is not None:
                if previous["binding"] != binding:
                    raise Conflict("This submission ID is already bound to a different request")
                return previous["id"], False
            if not capacity:
                raise Conflict("Local queue is full")
            run_id = self.mode + "-" + uuid.uuid4().hex
            stamp = now()
            header = dict(id=run_id, mode=self.mode, schema=SCHEMA, started=stamp, plan=meta)
            root = digest([header, digest(key), binding])
            event = dict(
                kind="status",
                title="Investigation queued",
                detail=meta["objective"],
                at=stamp,
                seq=1,
                state="queued",
                previous=root,
            )
            tail = digest(event)
            db.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    run_id,
                    digest(key),
                    binding,
                    self.mode,
                    canonical(header),
                    root,
                    1,
                    "queued",
                    tail,
                    digest([root, 1, "queued", tail]),
                ),
            )
            db.execute("INSERT INTO events VALUES (?,?,?)", (run_id, 1, canonical(event)))
            return run_id, True

    def append(
        self, run_id: str, event: Document, *, state: str | None = None, expected: str | None = None
    ) -> str:
        """Commit an event and head together. Workers must name the state they saw."""
        require(
            event.get("kind") in KINDS | {"status", "result"}
            and isinstance(event.get("title"), str)
            and event["title"].strip()
            and isinstance(event.get("detail"), str)
            and ((state == "completed") == ("outcome" in event))
            and ((state == "completed") == (event["kind"] == "result")),
            "Incomplete observation",
        )
        with self._db(write=True) as db:
            row = _get(db, run_id)
            _tail(db, row)
            old = row["state"]
            if expected is not None and expected != old:
                raise Conflict("The investigation changed. Refresh and try again.")
            if old in TERMINAL or (state and state not in STATE_CHANGES.get(old, ())):
                raise Conflict("The investigation cannot make that transition")
            if state is None and old not in {"running", "pausing", "cancelling"}:
                raise Conflict("This investigation is not running")
            if row["seq"] >= MAX_EVENTS and state not in TERMINAL and state != "cancelling":
                raise Conflict("Observation limit reached")
            new = state or old
            n = row["seq"] + 1
            body = {**event, "at": now(), "seq": n, "state": new, "previous": row["tail"]}
            tail = digest(body)
            db.execute("INSERT INTO events VALUES (?,?,?)", (run_id, n, canonical(body)))
            db.execute(
                "UPDATE runs SET state=?,seq=?,tail=?,seal=? WHERE id=?",
                (new, n, tail, digest([row["root"], n, new, tail]), run_id),
            )
            return str(new)

    def state(self, run_id: str) -> str:
        with self._db() as db:
            row = _get(db, run_id)
            _tail(db, row)
            return str(row["state"])

    def pending(self) -> list[str]:
        with self._db() as db:
            return [
                r["id"]
                for r in db.execute("SELECT id,state FROM runs")
                if r["state"] not in TERMINAL
            ]

    def recent(self, *, before: int | None = None, limit: int = 100) -> list[Document]:
        if self.readonly and not self.file.exists():
            return []
        require(type(limit) is int and 0 < limit <= 200, "Invalid history limit")
        result = []
        with self._db() as db:
            rows = db.execute(
                "SELECT rowid,* FROM runs WHERE rowid < ? ORDER BY rowid DESC LIMIT ?",
                (before if before is not None else 2**63 - 1, limit),
            )
            for row in rows:
                try:
                    head = _header(row)
                    # A finding may be provisional, superseded or present even
                    # when a later check failed. Preserve its event pointer.
                    findings = []
                    last = {}
                    for last in _events(db, row):
                        if last["kind"] in {"finding", "decision"}:
                            findings.append(
                                dict(
                                    seq=last["seq"],
                                    title=last["title"],
                                    detail=last["detail"][:360],
                                    at=last["at"],
                                    disposition=last.get("disposition", ""),
                                    actor=last.get("actor", ""),
                                )
                            )
                    result.append(
                        dict(
                            **head,
                            state=row["state"],
                            seq=row["seq"],
                            revision=row["tail"],
                            updated=last["at"],
                            latest=last["title"],
                            cursor=row["rowid"],
                            findings=findings[-16:],
                            finding_count=len(findings),
                            outcome=last.get("outcome"),
                        )
                    )
                except (CorruptHistory, KeyError):
                    result.append(
                        dict(id=row["id"], mode=self.mode, state="unavailable", cursor=row["rowid"])
                    )
        return result

    def read(self, run_id: str, *, through: int | None = None) -> Document:
        """Return one consistent snapshot. A prefix carries no later decision or totals."""
        with self._db() as db:
            row = _get(db, run_id)
            head = _header(row)
            n = row["seq"] if through is None else through
            require(type(n) is int and 0 < n <= row["seq"], "Invalid replay position")
            events = []
            usage = {}
            for event in _events(db, row):
                if event["seq"] <= n:
                    usage.update(event.get("usage", {}))
                    events.append(event)
            previous = events[-1]["revision"]
            last = events[-1]
            model: Document = next(
                (
                    e.get("evidence", {})
                    for e in reversed(events)
                    if e["kind"] == "routing" and e.get("source") == "Connections"
                ),
                {},
            )
            # A previous zero is a confirmed subtotal, never a final receipt
            # for an operation that may already have reached the provider.
            pending = (
                model.get("schema") == "librsi.model-request/v1"
                and model.get("status") == "pending"
            )
            return dict(
                **head,
                state=last["state"],
                updated=last["at"],
                seq=n,
                revision=previous,
                events=events,
                outcome=last.get("outcome"),
                usage=usage,
                **({"unconfirmed_model_use": True} if pending else {}),
            )
