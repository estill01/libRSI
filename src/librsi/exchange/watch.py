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
from .contracts import DESTINATION, Record, Release, decode, fingerprint, integer, nested, timestamp
from .portable import Publication
from .registry import Batch, Identity
from .scoring import Profile, assess


class _Cancelled(Exception):
    pass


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
        object.__setattr__(self, "causes", tuple(self.causes))
        if self.before is not None:
            object.__setattr__(self, "before", nested(Snapshot, self.before))
        if self.after is not None:
            object.__setattr__(self, "after", nested(Snapshot, self.after))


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


def _stored(row: sqlite3.Row) -> Snapshot:
    return Snapshot.from_dict(decode(row["document"].encode()))


def _save(
    db: sqlite3.Connection,
    meta: sqlite3.Row,
    now: int,
    package: str,
    current: Snapshot | None,
    retired: str | None,
) -> int:
    row = db.execute("SELECT * FROM active WHERE package=?", (package,)).fetchone()
    before = _stored(row) if row else None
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
                "SELECT document FROM active WHERE series=? AND announced=1 ORDER BY seen DESC LIMIT 1",
                (series,),
            ).fetchone()
            if prior:
                previous_version = _stored(prior)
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
        db.execute(
            """INSERT INTO active VALUES (?,?,?,?,?) ON CONFLICT(package) DO UPDATE SET
            seen=excluded.seen, announced=excluded.announced, document=excluded.document""",
            (
                package,
                series,
                meta["generation"],
                int(announced),
                canonical_json(current.to_dict()),
            ),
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
    db.execute(
        "INSERT INTO changes(id,document) VALUES (?,?)", (key, canonical_json(event.to_dict()))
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
            db.executescript(_SCHEMA)
            db.execute("INSERT INTO watch_v1(id,pin) VALUES(?,?)", (key, pin))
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
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            meta = db.execute("SELECT * FROM watch_v1").fetchone()
            if (
                not meta
                or (self._id is not None and meta["id"] != self._id)
                or meta["pin"] != _pin(meta["id"], self._destination, self._profile)
            ):
                raise ValueError("watch identity, destination or profile changed")
            yield db, meta
            db.commit()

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
                or publication.submitted_at > now
            ):
                raise ValueError("inconsistent graph snapshot")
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
            or item.submitted_at > now
        ):
            raise ValueError("wrong release")
        if item.package.expires_at <= now:
            return package, None, "expired"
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
                    _stored(row)
                    for row in db.execute(
                        "SELECT document FROM active WHERE seen<? ORDER BY seen,package LIMIT ?",
                        (state["generation"], limit),
                    )
                ]
            )
        now = timestamp(int(self._clock()))
        if now < state["checked"]:
            return Poll("unavailable", "clock")
        cursor = state["cursor"]
        try:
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
        except _Cancelled:
            return Poll("cancelled")
        except ExchangeError as exc:
            return Poll("unavailable", "membership" if exc.status in (401, 403) else "source")
        except (OSError, TypeError, ValueError, AttributeError):
            return Poll("unavailable", "source")

        # Network calls never hold a write lock. A cancelled or superseded poll
        # cannot enqueue anything, even when its remote response arrives late.
        with self._db(write=True) as (db, meta):
            if meta["phase"] == "cancelled":
                return Poll("cancelled")
            if meta["revision"] != state["revision"]:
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
                (int(complete), cursor, "verify" if verify else "scan", now),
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
        with self._db() as (db, _):
            return tuple(
                Change.from_dict(decode(row["document"].encode()))
                for row in db.execute(
                    "SELECT document FROM changes WHERE acknowledged IS NULL ORDER BY seq LIMIT ?",
                    (limit,),
                )
            )

    def acknowledge(self, event_id: str) -> bool:
        """Return true only for the first acknowledgement of this exact event."""
        with self._db(write=True) as (db, _):
            return bool(
                db.execute(
                    "UPDATE changes SET acknowledged=? WHERE id=? AND acknowledged IS NULL",
                    (timestamp(int(self._clock())), fingerprint(event_id)),
                ).rowcount
            )

    def prune(self, *, before: int, limit: int = 500) -> int:
        """Discard only acknowledged events strictly older than the cutoff."""
        timestamp(before)
        integer(limit, 1, 500)
        with self._db(write=True) as (db, _):
            return db.execute(
                """DELETE FROM changes WHERE seq IN (
                SELECT seq FROM changes WHERE acknowledged<? ORDER BY acknowledged,seq LIMIT ?)""",
                (before, limit),
            ).rowcount

    def cancel(self, *, purge: bool = False) -> None:
        """Permanently stop this watch. Retain delivery history unless explicitly purged."""
        if type(purge) is not bool:
            raise ValueError("specify purge explicitly")
        with self._db(write=True) as (db, _):
            db.execute("UPDATE watch_v1 SET phase='cancelled',cursor=NULL,revision=revision+1")
            db.execute("DELETE FROM active")
            if purge:
                db.execute("DELETE FROM changes")
