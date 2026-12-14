"""One private SQLite file per trust boundary. No ambient access credentials."""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from ..identity import canonical_json, digest
from .contracts import (
    Record,
    RegistryInfo,
    Row,
    decode,
    identifier,
    integer,
    one_of,
    timestamp,
)

_SCHEMA = """
PRAGMA user_version=1;
CREATE TABLE registry(
    id INTEGER PRIMARY KEY CHECK (id=1), document TEXT NOT NULL
);
CREATE TABLE actors(
    name TEXT PRIMARY KEY, organization TEXT NOT NULL
);
CREATE TABLE grants(
    fingerprint TEXT PRIMARY KEY, actor TEXT NOT NULL REFERENCES actors,
    role TEXT NOT NULL CHECK(role IN ('reader','contributor','curator')),
    expires INTEGER NOT NULL, revoked INTEGER
);
CREATE TABLE packages(
    seq INTEGER PRIMARY KEY, root TEXT NOT NULL UNIQUE, publisher TEXT NOT NULL REFERENCES actors,
    comparison TEXT NOT NULL, cohort TEXT NOT NULL, terms TEXT NOT NULL,
    name TEXT NOT NULL, version INTEGER NOT NULL, family TEXT NOT NULL, search TEXT NOT NULL,
    submitted INTEGER NOT NULL, expires INTEGER NOT NULL, document TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','published','rejected','withdrawn','superseded','expired')),
    UNIQUE(publisher, name, version)
);
CREATE UNIQUE INDEX sole_current ON packages(publisher,name) WHERE state='published';
CREATE UNIQUE INDEX sole_review ON packages(publisher,name) WHERE state='pending';
CREATE INDEX originals ON packages(comparison,cohort);
CREATE INDEX browse ON packages(state,seq DESC);
CREATE INDEX families ON packages(state,family,seq DESC);
CREATE INDEX owner ON packages(publisher,state,seq DESC);
CREATE TABLE replications(
    seq INTEGER PRIMARY KEY, root TEXT NOT NULL REFERENCES packages(root),
    comparison TEXT NOT NULL, author TEXT NOT NULL REFERENCES actors, organization TEXT NOT NULL,
    cohort TEXT NOT NULL, document TEXT NOT NULL, submitted INTEGER NOT NULL,
    adverse INTEGER NOT NULL, withdrawn INTEGER,
    internal INTEGER NOT NULL CHECK(internal IN (0,1)),
    UNIQUE(comparison,author), UNIQUE(comparison,cohort)
);
CREATE UNIQUE INDEX one_external ON replications(comparison,organization) WHERE internal=0;
CREATE VIEW reports AS
    SELECT r.*, p.terms, p.expires,
      CASE WHEN r.withdrawn IS NULL AND p.state IN ('published','superseded')
        THEN p.expires ELSE 0 END AS visible_until
    FROM replications r JOIN packages p ON p.root=r.root AND p.comparison=r.comparison;
CREATE TABLE events(
    seq INTEGER PRIMARY KEY, happened INTEGER NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, subject TEXT NOT NULL, detail TEXT NOT NULL, root TEXT NOT NULL
);
CREATE INDEX activity ON events(subject,seq);
"""

ROLES = ("reader", "contributor", "curator")


class ExchangeError(Exception):
    """A refused exchange operation safe to show to the calling user."""

    def __init__(self, status: int, message: str) -> None:
        self.status = status
        super().__init__(message)


class Unavailable(ExchangeError):
    def __init__(self) -> None:
        super().__init__(503, "The exchange is unavailable. Retry later.")


@dataclass(frozen=True, slots=True)
class Member(Record):
    actor: str
    organization: str
    role: str

    def __post_init__(self) -> None:
        identifier(self.actor)
        identifier(self.organization)
        one_of(self.role, ROLES)


def _key(token: str) -> str:
    if (
        not isinstance(token, str)
        or not token.isascii()
        or not token.startswith("lx1_")
        or len(token) != 47
    ):
        raise ExchangeError(401, "Provide a current access key.")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def member(
    db: sqlite3.Connection,
    token: str | None,
    info: RegistryInfo,
    now: int,
    *,
    role: str | None = None,
) -> Member | None:
    if token is None and info.visibility == "public" and role is None:
        return None
    if token is not None:
        row = db.execute(
            """SELECT g.actor, a.organization, g.role FROM grants g
            JOIN actors a ON a.name = g.actor
            WHERE g.fingerprint=? AND g.expires>? AND g.revoked IS NULL""",
            (_key(token), now),
        ).fetchone()
        if row:
            if role and row["role"] != role:
                raise ExchangeError(403, f"Requires the {role} role.")
            return Member(*row)
    raise ExchangeError(401, "Provide a current access key.")


def _event_root(
    previous: str, happened: int, actor: str, action: str, subject: str, detail: str
) -> str:
    return digest(
        ["librsi.exchange.activity.v1", previous, happened, actor, action, subject, detail]
    )


def record(
    db: sqlite3.Connection,
    now: int,
    actor: str,
    action: str,
    subject: str,
    detail: str = "",
) -> None:
    row = db.execute("SELECT root FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    root = _event_root(row[0] if row else "", now, actor, action, subject, detail)
    db.execute(
        "INSERT INTO events(happened,actor,action,subject,detail,root) VALUES(?,?,?,?,?,?)",
        (now, actor, action, subject, detail, root),
    )


@contextmanager
def _new_file(path: Path) -> Iterator[sqlite3.Connection]:
    if str(path) == ":memory:":
        raise ValueError("choose a durable database file")
    path = path.absolute()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    try:
        db = sqlite3.connect(path)
        try:
            yield db
            db.commit()
        finally:
            db.close()
    except BaseException:
        path.unlink(missing_ok=True)
        raise


class Database:
    """Local operator interface. Administrative capabilities never travel over HTTP."""

    def __init__(self, path: str | Path, *, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path).resolve(strict=True)
        self.clock = clock
        with self._transaction() as (db, _):
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("unsupported exchange schema")
            document = db.execute("SELECT document FROM registry WHERE id=1").fetchone()
            if not document:
                raise ValueError("missing registry identity")
            self.info = RegistryInfo.from_dict(decode(document[0].encode()))

    @classmethod
    def create(
        cls,
        path: str | Path,
        *,
        name: str,
        public_read: bool = False,
        sample: bool = False,
        clock: Callable[[], float] = time.time,
    ) -> Self:
        if type(public_read) is not bool:
            raise ValueError("specify public_read explicitly")
        info = RegistryInfo(
            id=secrets.token_hex(32),
            name=name,
            visibility="public" if public_read else "private",
            sample=sample,
        )
        with _new_file(Path(path)) as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise ValueError("WAL requires a local filesystem")
            db.executescript(_SCHEMA)
            db.execute("INSERT INTO registry VALUES(1,?)", (canonical_json(info.to_dict()),))
            record(
                db, timestamp(int(clock())), "operator", "create", info.id, digest(info.to_dict())
            )
        return cls(path, clock=clock)

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[tuple[sqlite3.Connection, int]]:
        try:
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=5)
            try:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                if hasattr(self, "info"):
                    row = db.execute("SELECT document FROM registry WHERE id=1").fetchone()
                    if not row or row[0] != canonical_json(self.info.to_dict()):
                        raise Unavailable()
                yield db, timestamp(int(self.clock()))
                db.commit()
            finally:
                db.close()
        except sqlite3.Error as exc:
            raise Unavailable() from exc

    def grant(
        self,
        actor: str,
        *,
        organization: str,
        role: str,
        days: int = 30,
    ) -> str:
        """Return a random, expiring bearer key once. Store only its digest."""
        Member(actor, organization, role)
        if actor in ("operator", "local"):
            raise ValueError("reserved actor name")
        token = "lx1_" + secrets.token_urlsafe(32)
        with self._transaction(write=True) as (db, now):
            expires = timestamp(now + 86400 * integer(days, 1, 365))
            db.execute("INSERT OR IGNORE INTO actors VALUES(?,?)", (actor, organization))
            if (
                db.execute("SELECT organization FROM actors WHERE name=?", (actor,)).fetchone()[0]
                != organization
            ):
                raise ValueError("an actor cannot change organizations")
            db.execute(
                "INSERT INTO grants VALUES(?,?,?,?,NULL)", (_key(token), actor, role, expires)
            )
            record(
                db,
                now,
                "operator",
                "grant",
                _key(token),
                canonical_json([actor, organization, role, expires]),
            )
        return token

    def revoke(self, actor: str, *, key_id: str | None = None) -> int:
        """Invalidate all keys of an actor or one full grant fingerprint."""
        with self._transaction(write=True) as (db, now):
            count = db.execute(
                """UPDATE grants SET revoked=? WHERE actor=? AND revoked IS NULL
                AND (? IS NULL OR fingerprint=?)""",
                (now, identifier(actor), key_id, key_id),
            ).rowcount
            if count:
                record(db, now, "operator", "revoke", actor, key_id or "all")
            return count

    def grants(self) -> list[Row]:
        with self._transaction() as (db, _):
            return [
                dict(row)
                for row in db.execute(
                    """SELECT fingerprint AS key_id, actor, organization, role, expires, revoked
                FROM grants JOIN actors ON name=actor ORDER BY actor,expires"""
                )
            ]

    def backup(self, destination: str | Path) -> None:
        """A consistent online snapshot, including live grants. Protect as sensitive."""
        with self._transaction() as (source, _), _new_file(Path(destination)) as target:
            source.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("backup verification failed")

    def events(self, *, after: int = 0, limit: int = 100) -> list[Row]:
        with self._transaction() as (db, _):
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM events WHERE seq>? ORDER BY seq LIMIT ?",
                    (integer(after), integer(limit, 1, 1000)),
                )
            ]

    def verify_log(self, *, expected: str | None = None) -> str:
        """Verify continuity against an optional previously exported log head."""
        previous = ""
        found = expected is None
        with self._transaction() as (db, _):
            for seq, row in enumerate(db.execute("SELECT * FROM events ORDER BY seq"), 1):
                i, happened, actor, action, subject, detail, root = row
                if (
                    seq != i
                    or root != _event_root(previous, happened, actor, action, subject, detail)
                    or seq == 1
                    and (subject != self.info.id or detail != digest(self.info.to_dict()))
                ):
                    raise ValueError("inconsistent event log")
                found |= root == expected
                previous = root
        if not previous or not found:
            raise ValueError("missing event log checkpoint")
        return previous
