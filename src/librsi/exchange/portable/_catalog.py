"""Optional schema-1 registry extension. Call only inside an authorized transaction."""

from __future__ import annotations

import sqlite3

from ...identity import canonical_json
from .._database import ExchangeError, Unavailable, record
from ..contracts import RegistryInfo, Release, fingerprint, timestamp
from ._records import MAX_BYTES, Knowledge, Publication


def _install(db: sqlite3.Connection) -> None:
    # Existing registries stay untouched until the first eligible submission.
    # Never use executescript here, as it would commit the active transaction.
    db.execute(
        """CREATE TABLE IF NOT EXISTS knowledge_v1(
            root TEXT PRIMARY KEY, package TEXT NOT NULL REFERENCES packages(root),
            version INTEGER NOT NULL, submitted INTEGER NOT NULL, document TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','published','rejected','withdrawn','superseded')),
            UNIQUE(package,version)
        )"""
    )
    db.execute(
        """CREATE UNIQUE INDEX IF NOT EXISTS knowledge_active
        ON knowledge_v1(package,state) WHERE state IN ('pending','published')"""
    )


def _entry(
    db: sqlite3.Connection, package: str, *, root: str | None = None, state: str | None = None
) -> sqlite3.Row:
    if root is not None:
        fingerprint(root)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_v1'"
    ).fetchone():
        if root is None:
            row = db.execute(
                "SELECT * FROM knowledge_v1 WHERE package=? AND state=?",
                (package, state),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT * FROM knowledge_v1 WHERE package=? AND root=?",
                (package, root),
            ).fetchone()
        if row:
            return row
    raise ExchangeError(404, "Unknown portable graph.")


def _document(row: sqlite3.Row, now: int) -> Knowledge:
    try:
        item = Knowledge.from_bytes(row["document"].encode())
        timestamp(row["submitted"])
    except (ValueError, AttributeError) as exc:
        raise Unavailable() from exc
    if (
        item.root != row["root"]
        or item.package != row["package"]
        or item.version != row["version"]
        or row["submitted"] > now
    ):
        raise Unavailable()
    return item


def read(
    db: sqlite3.Connection,
    now: int,
    info: RegistryInfo,
    release: Release,
    *,
    pending: bool,
    expected_root: str | None,
) -> Publication:
    row = _entry(db, release.root, state="pending" if pending else "published")
    knowledge = _document(row, now)
    if expected_root is not None and knowledge.root != fingerprint(expected_root):
        raise ExchangeError(409, "The portable graph changed.")
    try:
        return Publication(
            registry=info,
            release=release,
            knowledge=knowledge,
            state=row["state"],
            submitted_at=row["submitted"],
        )
    except ValueError as exc:
        raise Unavailable() from exc


def submit(db: sqlite3.Connection, now: int, actor: str, item: Knowledge) -> str:
    if len(canonical_json({"knowledge": item.to_dict(), "disclose": True}).encode()) > MAX_BYTES:
        raise ExchangeError(413, "Submission exceeds the size limit.")
    _install(db)
    previous = db.execute("SELECT * FROM knowledge_v1 WHERE root=?", (item.root,)).fetchone()
    if previous:
        _document(previous, now)
        return str(previous["state"])
    latest = db.execute(
        "SELECT version,state FROM knowledge_v1 WHERE package=? ORDER BY version DESC LIMIT 1",
        (item.package,),
    ).fetchone()
    if latest and latest["state"] == "pending":
        raise ExchangeError(409, "A portable graph is still awaiting review.")
    expected = latest["version"] + 1 if latest else 1
    if item.version != expected:
        raise ExchangeError(409, f"Next portable version must be {expected}.")
    db.execute(
        """INSERT INTO knowledge_v1(root,package,version,submitted,document,state)
        VALUES(?,?,?,?,?,'pending')""",
        (item.root, item.package, item.version, now, item.to_bytes().decode()),
    )
    assert item.package is not None
    record(db, now, actor, "knowledge-submit", item.root, item.package)
    return "pending"


def review(
    db: sqlite3.Connection,
    now: int,
    actor: str,
    package: str,
    root: str,
    *,
    approve: bool,
    reason: str,
) -> str:
    row = _entry(db, package, root=root)
    _document(row, now)
    state = "published" if approve else "rejected"
    if row["state"] == state:
        return state
    if row["state"] != "pending":
        raise ExchangeError(409, "This portable graph is no longer awaiting review.")
    if approve:
        previous = db.execute(
            "SELECT root FROM knowledge_v1 WHERE package=? AND state='published'", (package,)
        ).fetchone()
        if previous:
            db.execute(
                "UPDATE knowledge_v1 SET state='superseded' WHERE root=?", (previous["root"],)
            )
            record(db, now, actor, "knowledge-supersede", previous["root"], root)
    db.execute("UPDATE knowledge_v1 SET state=? WHERE root=?", (state, root))
    record(db, now, actor, f"knowledge-{state}", root, reason)
    return state


def withdraw(
    db: sqlite3.Connection, now: int, actor: str, package: str, root: str, *, reason: str
) -> str:
    row = _entry(db, package, root=root)
    if row["state"] == "rejected":
        raise ExchangeError(409, "This portable graph was rejected.")
    if row["state"] != "withdrawn":
        db.execute("UPDATE knowledge_v1 SET state='withdrawn' WHERE root=?", (root,))
        record(db, now, actor, "knowledge-withdraw", root, reason)
    return "withdrawn"
