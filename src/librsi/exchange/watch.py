"""Opt-in local polling for Exchange changes. No worker, callback or implicit action."""

from __future__ import annotations

import re
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

from ..identity import canonical_json, digest
from ._database import ExchangeError, _new_file
from .contracts import (
    DESTINATION,
    MAX_REPORTS,
    Record,
    Release,
    Row,
    decode,
    fingerprint,
    identifier,
    integer,
    nested,
    one_of,
    timestamp,
)
from .portable import Publication
from .registry import Batch, Identity
from .scoring import Profile, assess


class _Cancelled(Exception):
    pass


class _ClockError(Exception):
    pass


class WatchIntegrityError(ValueError):
    """The local subscription cannot safely advance or deliver changes."""


class _Source(Protocol):
    def identity(self) -> Identity: ...
    def evidence(self, family: str, *, before: int | None, limit: int) -> Batch: ...
    def get(self, root: str) -> Release: ...
    def knowledge(self, package: str) -> Publication: ...


@dataclass(frozen=True, slots=True)
class Snapshot(Record):
    """Local summary at observation time, without payloads or profile values."""

    package: str
    publisher: str
    name: str
    version: int
    expires_at: int
    release: str
    retracted: int
    knowledge: str | None
    decision: str
    reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        fingerprint(self.package)
        identifier(self.publisher)
        identifier(self.name)
        integer(self.version, 1)
        timestamp(self.expires_at)
        fingerprint(self.release)
        integer(self.retracted, 0, MAX_REPORTS)
        if self.knowledge is not None:
            fingerprint(self.knowledge)
        one_of(self.decision, ("trial", "hold", "incompatible"))
        if (
            not isinstance(self.reasons, (list, tuple))
            or any(not isinstance(reason, str) or not reason for reason in self.reasons)
            or (self.decision == "trial") == bool(self.reasons)
        ):
            raise ValueError("inconsistent watch assessment")
        object.__setattr__(self, "reasons", tuple(self.reasons))


@dataclass(frozen=True, slots=True)
class Change(Record):
    """At-least-once notification. Recheck the release and local policy before use."""

    id: str
    observed_at: int
    package: str
    causes: tuple[str, ...]
    before: Snapshot | None
    after: Snapshot | None

    def __post_init__(self) -> None:
        fingerprint(self.id)
        timestamp(self.observed_at)
        fingerprint(self.package)
        object.__setattr__(self, "causes", tuple(self.causes))
        if self.before is not None:
            object.__setattr__(self, "before", nested(Snapshot, self.before))
        if self.after is not None:
            object.__setattr__(self, "after", nested(Snapshot, self.after))
        if self.after is None:
            if (
                self.before is None
                or self.before.package != self.package
                or self.causes not in (("expired",), ("withdrawn",), ("superseded",))
            ):
                raise ValueError("inconsistent watch retirement")
        elif (
            self.after.package != self.package
            or not self.causes
            or any(
                cause not in ("new", "updated", "evidence", "revoked", "knowledge", "eligibility")
                for cause in self.causes
            )
            or (self.before is None and self.causes != ("new",))
            or (
                self.before is not None
                and self.before.package != self.package
                and (
                    self.causes != ("updated",)
                    or self.before.publisher != self.after.publisher
                    or self.before.name != self.after.name
                )
            )
        ):
            raise ValueError("inconsistent watch change")


@dataclass(frozen=True, slots=True)
class Poll(Record):
    status: str
    reason: str | None = None
    inspected: int = 0
    enqueued: int = 0


_SCHEMA = """
CREATE TABLE watch_v1 (
  id TEXT PRIMARY KEY, pin TEXT NOT NULL, phase TEXT NOT NULL DEFAULT 'scan' CHECK(phase IN ('scan','verify','cancelled')),
  cursor INTEGER, generation INTEGER NOT NULL DEFAULT 1,
  revision INTEGER NOT NULL DEFAULT 0, checked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE active (
  package TEXT PRIMARY KEY, series TEXT NOT NULL, seen INTEGER NOT NULL,
  announced INTEGER NOT NULL, document TEXT NOT NULL
);
CREATE INDEX unseen ON active(seen,package);
CREATE INDEX previous ON active(series,announced);
CREATE TABLE changes (
  seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, document TEXT NOT NULL, acknowledged INTEGER
);
CREATE INDEX pending ON changes(acknowledged,seq);
"""


def _pin(identifier: str, destination: str, profile: Profile) -> str:
    if not isinstance(destination, str) or not re.fullmatch(DESTINATION, destination):
        raise ValueError("pin an exact registry destination")
    if not isinstance(profile, Profile):
        raise ValueError("supply a local Exchange profile")
    return digest(["librsi.exchange.watch.v1", identifier, destination, profile.to_dict()])


# A row checksum alone cannot detect a missing row. Invalidate a single
# commit marker whenever SQLite changes a table. Only a successful Watch
# transaction restores it, without recounting or rehashing either collection.
_VERSION = 2
_TRIGGERS = tuple(
    f"CREATE TRIGGER watch_{table}_{op} AFTER {op} ON {table} BEGIN DELETE FROM watch_guard; END"
    for table in ("active", "changes")
    for op in ("INSERT", "UPDATE", "DELETE")
)
_FIELDS = {
    "active": ("package", "series", "seen", "announced", "document"),
    "changes": ("seq", "id", "document", "acknowledged"),
}


def _stamp(meta: sqlite3.Row, table: str, *values: object) -> str:
    return digest(["librsi.exchange.watch.v2", meta["pin"], table, *values])


def _commit_state(db: sqlite3.Connection) -> None:
    meta = db.execute("SELECT * FROM watch_v1").fetchone()
    db.execute(
        "INSERT OR REPLACE INTO watch_guard VALUES(1,?)",
        (_stamp(meta, "state", dict(meta)),),
    )


def _read(meta: sqlite3.Row, row: sqlite3.Row, table: str, *, legacy: bool) -> Row:
    document = row["document"]
    if not legacy and row["seal"] != _stamp(meta, table, *(row[k] for k in _FIELDS[table])):
        raise WatchIntegrityError("watch row checksum mismatch")
    if not isinstance(document, str):
        raise WatchIntegrityError("invalid watch document")
    return decode(document.encode())


def _stored(meta: sqlite3.Row, row: sqlite3.Row, *, legacy: bool = False) -> Snapshot:
    try:
        item = Snapshot.from_dict(_read(meta, row, "active", legacy=legacy))
        integer(row["seen"], 1, meta["generation"])
        integer(row["announced"], 0, 1)
        if (
            row["package"] != item.package
            or row["series"] != digest([item.publisher, item.name])
            or (item.decision == "trial" and not row["announced"])
            or meta["phase"] == "cancelled"
            or row["document"] != canonical_json(item.to_dict())
        ):
            raise ValueError("invalid active release")
        return item
    except (ValueError, TypeError) as exc:
        raise WatchIntegrityError("damaged active watch record") from exc


def _change(meta: sqlite3.Row, row: sqlite3.Row, *, legacy: bool = False) -> Change:
    try:
        event = Change.from_dict(_read(meta, row, "changes", legacy=legacy))
        integer(row["seq"], 1, 2**63 - 1)
        acknowledged = row["acknowledged"]
        if (
            event.id != row["id"]
            or event.observed_at > meta["checked"]
            or (acknowledged is not None and timestamp(acknowledged) < event.observed_at)
            or (acknowledged is not None and not legacy and acknowledged > meta["checked"])
            or row["document"] != canonical_json(event.to_dict())
        ):
            raise ValueError("inconsistent event identity or time")
        return event
    except (ValueError, TypeError) as exc:
        raise WatchIntegrityError("damaged watch change") from exc


def _upgrade(db: sqlite3.Connection, meta: sqlite3.Row) -> None:
    """Seal a trusted legacy subscription once, in bounded batches under one write lock."""
    try:
        fingerprint(meta["id"])
        integer(meta["revision"], 0, 2**63 - 1)
        integer(meta["generation"], 1, meta["revision"] + 1)
        one_of(meta["phase"], ("scan", "verify", "cancelled"))
        if meta["cursor"] is not None:
            integer(meta["cursor"], 1)
            one_of(meta["phase"], ("scan",))
        if meta["checked"] != 0:
            timestamp(meta["checked"])
    except ValueError as exc:
        raise WatchIntegrityError("inconsistent watch metadata") from exc
    checked = meta["checked"]
    for table, fields in _FIELDS.items():
        if tuple(r["name"] for r in db.execute(f"PRAGMA table_info({table})")) != fields:
            raise WatchIntegrityError("unexpected watch schema")
        db.execute(f"ALTER TABLE {table} ADD COLUMN seal TEXT NOT NULL DEFAULT ''")
        key = fields[0]
        cursor: str | int | None = None
        while True:
            where = "" if cursor is None else f"WHERE {key}>?"
            rows = db.execute(
                f"SELECT * FROM {table} {where} ORDER BY {key} LIMIT 128",
                () if cursor is None else (cursor,),
            ).fetchall()
            if not rows:
                break
            for row in rows:
                if table == "active":
                    _stored(meta, row, legacy=True)
                else:
                    _change(meta, row, legacy=True)
                    checked = max(checked, row["acknowledged"] or 0)
                cursor = row[key]
                db.execute(
                    f"UPDATE {table} SET seal=? WHERE {key}=?",
                    (_stamp(meta, table, *(row[k] for k in fields)), cursor),
                )
    # Legacy acknowledgements did not advance the poll clock.
    db.execute("UPDATE watch_v1 SET checked=?", (checked,))
    db.execute(
        "CREATE TABLE watch_guard(slot INTEGER PRIMARY KEY CHECK(slot=1), root TEXT NOT NULL)"
    )
    for statement in _TRIGGERS:
        db.execute(statement)
    db.execute(f"PRAGMA user_version={_VERSION}")
    _commit_state(db)


def _save(
    db: sqlite3.Connection,
    meta: sqlite3.Row,
    now: int,
    package: str,
    current: Snapshot | None,
    retired: str | None,
) -> int:
    row = db.execute("SELECT * FROM active WHERE package=?", (package,)).fetchone()
    before = _stored(meta, row) if row else None
    announced = bool(row and row["announced"])
    causes: list[str] = []
    previous_version = None
    if current is None:
        assert retired
        db.execute("DELETE FROM active WHERE package=?", (package,))
        if announced:
            causes.append(retired)
    else:
        series = digest([current.publisher, current.name])
        if not announced and current.decision == "trial":
            prior = db.execute(
                "SELECT * FROM active WHERE series=? AND announced=1 ORDER BY seen DESC LIMIT 1",
                (series,),
            ).fetchone()
            if prior:
                previous_version = _stored(meta, prior)
            causes.append("updated" if prior else "new")
            announced = True
        if before and announced:
            if current.release != before.release:
                causes.append("evidence")
            if current.retracted > before.retracted:
                causes.append("revoked")
            if current.knowledge != before.knowledge:
                causes.append("knowledge")
            if (current.decision, current.reasons) != (before.decision, before.reasons):
                causes.append("eligibility")
        values = (
            package,
            series,
            meta["generation"],
            int(announced),
            canonical_json(current.to_dict()),
        )
        db.execute(
            """INSERT INTO active VALUES (?,?,?,?,?,?) ON CONFLICT(package) DO UPDATE SET
            seen=excluded.seen, announced=excluded.announced,
            document=excluded.document, seal=excluded.seal""",
            (*values, _stamp(meta, "active", *values)),
        )
    if not causes:
        return 0
    before = before or previous_version
    key = digest(
        [
            "librsi.exchange.watch.change.v1",
            meta["id"],
            meta["revision"],
            package,
            causes,
            before.to_dict() if before else None,
            current.to_dict() if current else None,
        ]
    )
    event = Change(key, now, package, tuple(causes), before, current)
    document = canonical_json(event.to_dict())
    seq = db.execute("INSERT INTO changes(id,document) VALUES (?,?)", (key, document)).lastrowid
    db.execute(
        "UPDATE changes SET seal=? WHERE seq=?",
        (_stamp(meta, "changes", seq, key, document, None), seq),
    )
    return 1


class Watch:
    """One durable local subscription to one audience, workload family and profile."""

    @classmethod
    def create(
        cls,
        path: str | Path,
        *,
        destination: str,
        profile: Profile,
        clock: Callable[[], float] = time.time,
    ) -> Self:
        """Opt in and exclusively create an empty queue without contacting a server."""
        key = secrets.token_hex(32)
        pin = _pin(key, destination, profile)
        with _new_file(Path(path)) as db:
            db.row_factory = sqlite3.Row
            db.executescript(_SCHEMA)
            db.execute("INSERT INTO watch_v1(id,pin) VALUES(?,?)", (key, pin))
            _upgrade(db, db.execute("SELECT * FROM watch_v1").fetchone())
        return cls(path, destination=destination, profile=profile, clock=clock)

    def __init__(
        self,
        path: str | Path,
        *,
        destination: str,
        profile: Profile,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._path = Path(path).resolve(strict=True)
        self._destination = destination
        self._profile = profile
        self._clock = clock
        self._id: str | None = None
        with self._db() as (_, row):
            self._id = row["id"]

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[tuple[sqlite3.Connection, sqlite3.Row]]:
        uri = self._path.as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            migrate = self._id is None and db.execute("PRAGMA user_version").fetchone()[0] == 0
            db.execute("BEGIN IMMEDIATE" if write or migrate else "BEGIN")
            rows = db.execute("SELECT * FROM watch_v1 LIMIT 2").fetchall()
            if (
                len(rows) != 1
                or (self._id is not None and rows[0]["id"] != self._id)
                or rows[0]["pin"] != _pin(rows[0]["id"], self._destination, self._profile)
            ):
                raise WatchIntegrityError("watch identity, destination or profile changed")
            meta = rows[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if migrate and version == 0:
                _upgrade(db, meta)
                meta = db.execute("SELECT * FROM watch_v1").fetchone()
            elif version != _VERSION:
                raise WatchIntegrityError("unsupported watch schema")
            triggers = db.execute(
                "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name GLOB 'watch_*'"
            )
            if {row["sql"] for row in triggers} != set(_TRIGGERS):
                raise WatchIntegrityError("watch change tracking is incomplete")
            guard = db.execute("SELECT root FROM watch_guard WHERE slot=1").fetchone()
            if guard is None or guard["root"] != _stamp(meta, "state", dict(meta)):
                raise WatchIntegrityError("watch state changed outside a committed transaction")
            yield db, meta
            if write and db.total_changes:
                _commit_state(db)
            db.commit()

    def _now(self) -> int:
        try:
            value = self._clock()
            if type(value) not in (int, float):
                raise ValueError("expected a numeric clock")
            return timestamp(int(value))
        except (ValueError, TypeError, OverflowError, OSError) as exc:
            raise _ClockError from exc

    def _check_active(self) -> None:
        # A request already in flight may finish. Check again before the next one.
        with self._db() as (_, meta):
            if meta["phase"] == "cancelled":
                raise _Cancelled

    def _snapshot(self, source: _Source, item: Release, now: int) -> Snapshot:
        self._check_active()
        # Query the same public slots for the entire family, before local filtering.
        try:
            publication = source.knowledge(item.root)
        except ExchangeError as exc:
            if exc.status != 404:
                raise
            # Only a confirmed current parent makes a missing graph meaningful.
            self._check_active()
            if source.get(item.root) != item:
                raise ValueError("inconsistent release snapshot") from None
            knowledge = None
        else:
            if (
                not isinstance(publication, Publication)
                or publication.state != "published"
                or publication.release != item
            ):
                raise ValueError("inconsistent graph snapshot")
            if publication.submitted_at > now:
                raise _ClockError
            knowledge = publication.root
        score = assess(item, self._profile, now=now)
        return Snapshot(
            item.root,
            item.publisher,
            item.package.name,
            item.package.version,
            item.package.expires_at,
            digest(item.to_dict()),
            item.retracted,
            knowledge,
            score.decision,
            score.reasons,
        )

    def _inspect(
        self,
        source: _Source,
        now: int,
        package: str,
        previous: Snapshot | None,
        item: Release | None = None,
    ) -> tuple[str, Snapshot | None, str | None]:
        if item is None:
            assert previous
            self._check_active()
            try:
                item = source.get(package)
            except ExchangeError as exc:
                if exc.status != 410:
                    raise
                return package, None, "expired" if previous.expires_at <= now else "withdrawn"
        if (
            not isinstance(item, Release)
            or item.root != package
            or item.package.destination != self._destination
            or item.package.workload.family != self._profile.workload.family
            or item.state == "pending"
        ):
            raise ValueError("wrong release")
        if not item.submitted_at <= now < item.package.expires_at or any(
            report.submitted_at > now
            or (report.expires_at is not None and report.expires_at <= now)
            for report in item.replications
        ):
            # A source still serving an expired item or returning future
            # evidence disagrees with the local clock. Keep the last snapshot.
            raise _ClockError
        if item.state == "superseded":
            return package, None, "superseded"
        return package, self._snapshot(source, item, now), None

    def poll(self, source: _Source, *, limit: int = 12) -> Poll:
        """Advance one bounded page or recheck up to limit previously visible parents."""
        integer(limit, 1, 12)
        with self._db() as (db, state):
            if state["phase"] == "cancelled":
                return Poll("cancelled")
            scan = state["phase"] == "scan"
            unseen = (
                []
                if scan
                else [
                    _stored(state, row)
                    for row in db.execute(
                        "SELECT * FROM active WHERE seen<? ORDER BY seen,package LIMIT ?",
                        (state["generation"], limit),
                    )
                ]
            )
        cursor = state["cursor"]
        try:
            now = self._now()
            if now < state["checked"]:
                return Poll("unavailable", "clock")
            who = source.identity()
            if (
                not isinstance(who, Identity)
                or who.registry.sample
                or who.registry.destination != self._destination
            ):
                return Poll("unavailable", "registry")
            if scan:
                self._check_active()
                page = source.evidence(self._profile.workload.family, before=cursor, limit=limit)
                if (
                    not isinstance(page, Batch)
                    or len(page.items) > limit
                    or (cursor is not None and page.before is not None and page.before >= cursor)
                ):
                    return Poll("unavailable", "page")
                updates = [self._inspect(source, now, item.root, None, item) for item in page.items]
                cursor = page.before
            else:
                updates = [self._inspect(source, now, old.package, old) for old in unseen]
            self._check_active()
            if source.identity() != who:
                return Poll("unavailable", "registry")
            finished = self._now()
            if finished < now or any(
                current and current.expires_at <= finished for _, current, _ in updates
            ):
                return Poll("unavailable", "clock")
        except _Cancelled:
            return Poll("cancelled")
        except _ClockError:
            return Poll("unavailable", "clock")
        except WatchIntegrityError:
            raise
        except ExchangeError as exc:
            return Poll("unavailable", "membership" if exc.status in (401, 403) else "source")
        except (OSError, TypeError, ValueError, AttributeError):
            return Poll("unavailable", "source")

        # Network calls never hold a write lock. A cancelled or superseded poll
        # cannot enqueue anything, even when its remote response arrives late.
        with self._db(write=True) as (db, meta):
            if meta["phase"] == "cancelled":
                return Poll("cancelled")
            if meta["revision"] != state["revision"] or meta["checked"] != state["checked"]:
                return Poll("incomplete", "concurrent")
            if scan and any(
                db.execute(
                    "SELECT 1 FROM active WHERE package=? AND seen=?", (package, meta["generation"])
                ).fetchone()
                for package, _, _ in updates
            ):
                return Poll("unavailable", "page")
            count = sum(_save(db, meta, now, *update) for update in updates)
            verify = cursor is None and bool(
                db.execute(
                    "SELECT 1 FROM active WHERE seen<? LIMIT 1", (meta["generation"],)
                ).fetchone()
            )
            complete = not verify and cursor is None
            db.execute(
                """UPDATE watch_v1 SET revision=revision+1, generation=generation+?,
                cursor=?,phase=?,checked=?""",
                (int(complete), cursor, "verify" if verify else "scan", finished),
            )
            if complete:
                return Poll("complete", None, len(updates), count)
            return Poll("incomplete", "verify" if verify else "page", len(updates), count)

    def rescan(self) -> bool:
        """Restart at the newest page without forgetting observations or delivery state."""
        with self._db(write=True) as (db, _):
            return bool(
                db.execute(
                    """UPDATE watch_v1 SET phase='scan',cursor=NULL,generation=generation+1,
                revision=revision+1 WHERE phase!='cancelled'"""
                ).rowcount
            )

    def pending(self, *, limit: int = 50) -> tuple[Change, ...]:
        """Return the oldest changes first. Reading does not acknowledge delivery."""
        integer(limit, 1, 500)
        with self._db() as (db, meta):
            return tuple(
                _change(meta, row)
                for row in db.execute(
                    "SELECT * FROM changes WHERE acknowledged IS NULL ORDER BY seq LIMIT ?",
                    (limit,),
                )
            )

    def acknowledge(self, event_id: str) -> bool:
        """Return true only for the first acknowledgement of this exact event."""
        with self._db(write=True) as (db, meta):
            row = db.execute(
                "SELECT * FROM changes WHERE id=?", (fingerprint(event_id),)
            ).fetchone()
            if row is None:
                return False
            _change(meta, row)
            if row["acknowledged"] is not None:
                return False
            try:
                now = self._now()
            except _ClockError as exc:
                raise ValueError("invalid watch clock") from exc
            if now < meta["checked"]:
                raise ValueError("watch clock moved backwards")
            seal = _stamp(meta, "changes", row["seq"], row["id"], row["document"], now)
            db.execute(
                "UPDATE changes SET acknowledged=?, seal=? WHERE seq=?", (now, seal, row["seq"])
            )
            db.execute("UPDATE watch_v1 SET checked=?", (now,))
            return True

    def prune(self, *, before: int, limit: int = 500) -> int:
        """Discard only acknowledged events strictly older than the cutoff."""
        timestamp(before)
        integer(limit, 1, 500)
        with self._db(write=True) as (db, meta):
            rows = db.execute(
                "SELECT * FROM changes WHERE acknowledged<? ORDER BY acknowledged,seq LIMIT ?",
                (before, limit),
            ).fetchall()
            for row in rows:
                _change(meta, row)
            db.executemany("DELETE FROM changes WHERE seq=?", ((row["seq"],) for row in rows))
            return len(rows)

    def cancel(self, *, purge: bool = False) -> None:
        """Permanently stop this watch. Retain delivery history unless explicitly purged."""
        if type(purge) is not bool:
            raise ValueError("specify purge explicitly")
        with self._db(write=True) as (db, _):
            db.execute("UPDATE watch_v1 SET phase='cancelled',cursor=NULL,revision=revision+1")
            db.execute("DELETE FROM active")
            if purge:
                db.execute("DELETE FROM changes")
