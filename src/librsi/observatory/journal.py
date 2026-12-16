"""Single-host, append-only runs. Reading a prefix never invokes application code."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from collections import OrderedDict, deque
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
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
# One optional request to stop followed by exactly one closing transition.
MAX_HISTORY = MAX_EVENTS + 2
SCHEMA = "librsi.observatory/v1"
_MAX_SUMMARY_BYTES = 8 * 1024 * 1024
_MAX_SUMMARIES = 200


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


def _bodies(db: sqlite3.Connection, row: sqlite3.Row) -> Iterator[bytes]:
    """Always read each position in this SQLite snapshot, including on a cache hit."""
    count = 0
    _verify(type(row["seq"]) is int and 0 < row["seq"] <= MAX_HISTORY)
    for item in db.execute("SELECT seq,body FROM events WHERE run=? ORDER BY seq", (row["id"],)):
        count += 1
        _verify(item["seq"] == count <= row["seq"] and type(item["body"]) is bytes)
        yield item["body"]
    _verify(count == row["seq"])


def _has_capacity(seq: int, state: str, old: str, kind: str) -> bool:
    """Keep the final charge possible without admitting another observation."""
    return seq <= MAX_EVENTS or (
        seq <= MAX_HISTORY
        and state != old
        and (
            (state == "completed" and kind == "result")
            or (kind == "status" and (state == "cancelling" or state in TERMINAL - {"completed"}))
        )
    )


def _check_link(event: Document, seq: int, previous: str, old: str) -> str:
    """The event transition contract is shared by the writer's reader and file exports."""
    _verify(
        type(event.get("seq")) is int and event["seq"] == seq and event.get("previous") == previous
    )
    state = event.get("state")
    kind = event.get("kind")
    _verify(
        old not in TERMINAL
        and isinstance(kind, str)
        and isinstance(state, str)
        and (state == old or state in STATE_CHANGES.get(old, ()))
        and _has_capacity(seq, state, old, kind)
    )
    _verify((state == "completed") == ("outcome" in event))
    return str(state)


def _events(
    db: sqlite3.Connection, row: sqlite3.Row, *, capture: list[bytes] | None = None
) -> Iterator[Document]:
    """Check the entire chain in this transaction, including hidden events.

    Heads alone cannot vouch for older observations. A streaming reader
    avoids retaining every experiment when listing many investigations.
    """
    previous = row["root"]
    old = "queued"
    size = 0
    for count, body in enumerate(_bodies(db, row), 1):
        event = _load(body)
        state = _check_link(event, count, previous, old)
        previous = hashlib.sha256(body).hexdigest()
        if capture is not None:
            size += len(body)
            if size <= _MAX_SUMMARY_BYTES:
                capture.append(body)
            else:
                capture.clear()
                capture = None
        yield {**event, "revision": previous}
        old = state
    _verify(old == row["state"] and previous == row["tail"])


class _Account:
    """Fold confirmed meter patches and the latest connection checkpoint together."""

    def __init__(self) -> None:
        self.usage: Document = {}
        self.pending = False

    def observe(self, event: Document) -> None:
        patch = event.get("usage", {})
        _verify(type(patch) is dict)
        self.usage.update(patch)
        if event["kind"] == "routing" and event.get("source") == "Connections":
            evidence = event.get("evidence", {})
            _verify(type(evidence) is dict)
            self.pending = (
                evidence.get("schema") == "librsi.model-request/v1"
                and evidence.get("status") == "pending"
            )

    def fields(self) -> Document:
        # Even a confirmed zero is only a subtotal while a request is pending.
        return dict(usage=self.usage, **({"unconfirmed_model_use": True} if self.pending else {}))


def _checkpoint(head: Document, last: Document, account: _Account) -> Document:
    """The public fields at one saved step, without later totals or outcomes."""
    return dict(
        **head,
        state=last["state"],
        updated=last["at"],
        seq=last["seq"],
        revision=last["revision"],
        outcome=last.get("outcome"),
        **account.fields(),
    )


@dataclass(frozen=True, slots=True)
class _CheckedSummary:
    seal: str
    bodies: tuple[bytes, ...]
    encoded: bytes
    size: int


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
        self._summaries: OrderedDict[str, _CheckedSummary] = OrderedDict()
        self._summary_size = 0
        self._summary_lock = Lock()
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
            new = state or old
            n = row["seq"] + 1
            if not _has_capacity(n, new, old, event["kind"]):
                raise Conflict("Observation limit reached")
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

    def _remember(self, row: sqlite3.Row, bodies: list[bytes], summary: Document) -> None:
        if not bodies:
            return
        encoded = canonical(summary)
        size = len(encoded) + sum(map(len, bodies))
        if size > _MAX_SUMMARY_BYTES:
            return
        entry = _CheckedSummary(row["seal"], tuple(bodies), encoded, size)
        with self._summary_lock:
            previous = self._summaries.pop(row["id"], None)
            if previous is not None:
                self._summary_size -= previous.size
            self._summaries[row["id"]] = entry
            self._summary_size += size
            while self._summary_size > _MAX_SUMMARY_BYTES or len(self._summaries) > _MAX_SUMMARIES:
                self._summary_size -= self._summaries.popitem(last=False)[1].size

    def _summary(self, db: sqlite3.Connection, row: sqlite3.Row) -> Document:
        """Reuse a projection only after the header and every event still match."""
        with self._summary_lock:
            checked = self._summaries.get(row["id"])
            if checked is not None:
                if checked.seal == row["seal"] and len(checked.bodies) == row["seq"]:
                    self._summaries.move_to_end(row["id"])
                else:
                    del self._summaries[row["id"]]
                    self._summary_size -= checked.size
                    checked = None
        if checked is not None:
            for index, body in enumerate(_bodies(db, row)):
                _verify(body == checked.bodies[index])
            # No mutable data can pass between callers or parallel readers.
            return json.loads(checked.encoded)

        capture: list[bytes] = []
        findings: deque[Document] = deque(maxlen=16)
        count = 0
        account = _Account()
        last: Document = {}
        for last in _events(db, row, capture=capture):
            account.observe(last)
            # Earlier findings can be provisional or superseded. Keep their
            # event pointers without retaining an unbounded list of details.
            if last["kind"] in {"finding", "decision"}:
                count += 1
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
        summary = dict(
            updated=last["at"],
            latest=last["title"],
            findings=list(findings),
            finding_count=count,
            outcome=last.get("outcome"),
            **account.fields(),
        )
        self._remember(row, capture, summary)
        return summary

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
                    result.append(
                        dict(
                            **head,
                            state=row["state"],
                            seq=row["seq"],
                            revision=row["tail"],
                            cursor=row["rowid"],
                            **self._summary(db, row),
                        )
                    )
                except (CorruptHistory, KeyError):
                    result.append(
                        dict(id=row["id"], mode=self.mode, state="unavailable", cursor=row["rowid"])
                    )
        return result

    def read(
        self, run_id: str, *, through: int | None = None, include_count: bool = False
    ) -> Document:
        """Return one consistent snapshot. A prefix carries no later decision or totals."""
        with self._db() as db:
            row = _get(db, run_id)
            head = _header(row)
            n = row["seq"] if through is None else through
            require(type(n) is int and 0 < n <= row["seq"], "Invalid replay position")
            events = []
            account = _Account()
            for event in _events(db, row):
                if event["seq"] <= n:
                    account.observe(event)
                    events.append(event)
            return dict(
                **_checkpoint(head, events[-1], account),
                events=events,
                **({"event_count": row["seq"]} if include_count else {}),
            )
