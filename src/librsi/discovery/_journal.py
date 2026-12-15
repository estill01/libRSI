"""Append-only, profile-scoped development and assessment streams."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from ..identity import FrozenMap, canonical_json, digest
from .lineage import research_key, session_marks, source_fingerprints
from .records import label, number

if TYPE_CHECKING:
    from ..sessions.inputs import Cohorts

type Data = Mapping[str, Any]
type Row = dict[str, Any]
type Events = dict[str, Row]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_events (
 profile TEXT NOT NULL, stream TEXT NOT NULL, seq INTEGER NOT NULL, id TEXT NOT NULL,
 body TEXT NOT NULL, root TEXT NOT NULL, PRIMARY KEY (profile, stream, seq),
 UNIQUE (profile, stream, id));
CREATE TABLE IF NOT EXISTS discovery_heads (
 profile TEXT NOT NULL, stream TEXT NOT NULL, seq INTEGER NOT NULL, root TEXT NOT NULL,
 PRIMARY KEY (profile, stream));
"""


def pins(values: Mapping[str, str]) -> FrozenMap:
    return FrozenMap({label(k): label(v) for k, v in values.items()})


def context(values: Data) -> FrozenMap:
    """Only public scalar observations available before a decision belong here."""
    if not isinstance(values, Mapping):
        raise TypeError("supply a mapping of pre-decision features")
    protected = {
        "assessment",
        "protected",
        "private",
        "heldout",
        "holdout",
        "confirmation",
        "verification",
        "test_score",
        "future",
        "residual",
        "residuals",
        "answer",
        "answers",
        "label",
        "labels",
        "audit",
        "case",
        "payload",
        "prompt",
        "truth",
    }
    for k, v in values.items():
        name = label(k).casefold().replace("-", "_").replace(".", "_")
        if name in protected or any(name.startswith(f"{p}_") for p in protected):
            raise ValueError("private, future or assessment data is ineligible")
        if type(v) not in (str, bool, int, float):
            raise ValueError("public features must be scalar")
    return FrozenMap(values)


def _root(profile: str, stream: str, index: int, key: str, body: str, previous: str) -> str:
    return digest(["discovery.log.v1", profile, stream, index, key, body, previous])


class Journal:
    """A write serializes its eligibility checks and commit, never a host effect."""

    def __init__(
        self, path: str | Path = ":memory:", *, profile: str, clock: Callable[[], float] = time.time
    ) -> None:
        self.profile = label(profile)
        self.path = None if str(path) == ":memory:" else Path(path)
        self.clock = clock
        self._memory: sqlite3.Connection | None = None
        self._lock = threading.RLock()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            if self._memory is not None:
                self._memory.close()
                self._memory = None

    def _now(self) -> float:
        return number(self.clock(), positive=True)

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[sqlite3.Connection | None]:
        with self._lock:
            if self.path is None:
                if self._memory is None:
                    if not write:
                        yield None
                        return
                    self._memory = sqlite3.connect(":memory:", check_same_thread=False)
                db = self._memory
            else:
                if write:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                elif not self.path.exists():
                    yield None
                    return
                mode = "rwc" if write else "ro"
                db = sqlite3.connect(
                    self.path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=15
                )
            try:
                if write:
                    db.executescript(_SCHEMA)
                elif not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovery_events'"
                ).fetchone():
                    yield None
                    return
                with db:
                    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                    yield db
            finally:
                if self.path is not None:
                    db.close()

    def _head(self, db: sqlite3.Connection, stream: str) -> tuple[int, str]:
        return db.execute(
            "SELECT seq,root FROM discovery_heads WHERE profile=? AND stream=?",
            (self.profile, stream),
        ).fetchone() or (0, "")

    def _rows(self, db: sqlite3.Connection | None, stream: str) -> Events:
        return self._read_stream(db, stream, lambda _key, body, _root: json.loads(body))

    def _read_stream[T](
        self,
        db: sqlite3.Connection | None,
        stream: str,
        decode: Callable[[str, str, str], T],
    ) -> dict[str, T]:
        """Check each event before decoding and verify the head before returning."""
        if db is None:
            return {}
        result: dict[str, T] = {}
        prior = ""
        records = db.execute(
            "SELECT seq,id,body,root FROM discovery_events WHERE profile=? AND stream=? ORDER BY seq",
            (self.profile, stream),
        )
        for index, key, body, root in records:
            if index != 1 + len(result) or root != _root(
                self.profile, stream, index, key, body, prior
            ):
                raise ValueError("discovery event integrity check failed")
            result[key] = decode(key, body, root)
            prior = root
        if (len(result), prior) != self._head(db, stream):
            raise ValueError("discovery journal head mismatch")
        return result

    def _append(self, db: sqlite3.Connection | None, stream: str, key: str, row: Data) -> None:
        assert db is not None
        body = canonical_json(row)
        prior = db.execute(
            "SELECT body FROM discovery_events WHERE profile=? AND stream=? AND id=?",
            (self.profile, stream, label(key)),
        ).fetchone()
        if prior is not None:
            if prior[0] != body:
                raise ValueError("conflicting replay of discovery event")
            return
        count, previous = self._head(db, stream)
        index = count + 1
        root = _root(self.profile, stream, index, key, body, previous)
        db.execute(
            "INSERT INTO discovery_events VALUES(?,?,?,?,?,?)",
            (self.profile, stream, index, key, body, root),
        )
        db.execute(
            """INSERT INTO discovery_heads VALUES(?,?,?,?)
                      ON CONFLICT(profile,stream) DO UPDATE SET seq=excluded.seq,root=excluded.root""",
            (self.profile, stream, index, root),
        )

    def _claimed(self, db: sqlite3.Connection | None) -> set[str]:
        """Normalize historical and opaque IDs across all protected panels."""
        return {
            research_key(key)
            for stream in ("protected", "recipient_panels")
            for claim in self._rows(db, stream).values()
            for key in claim["ids"]
        }

    def _sources(self, db: sqlite3.Connection | None) -> set[str]:
        from ._policy import Episode
        from ._principles import Finding

        ids = {k for r in self._rows(db, "development").values() for k in Episode(**r).evidence_ids}
        ids.update(k for r in self._rows(db, "development_lineage").values() for k in r["ids"])
        ids.update(r["root"] for r in self._rows(db, "research_intents").values())
        ids.update(k for r in self._rows(db, "routing-development").values() for k in r["ids"])
        ids.update(k for r in self._rows(db, "catalog").values() for k in Finding.from_dict(r).ids)
        keys = {digest(k) for k in ids}
        keys.update(k for r in self._rows(db, "imports").values() for k in r["fingerprints"])
        return keys

    def _overlaps(self, db: sqlite3.Connection | None, ids: Iterable[str]) -> bool:
        """Compare proposed claims with both exposure and development inside one transaction."""
        keys = {research_key(k) for k in ids}
        return not self._claimed(db).isdisjoint(keys) or not self._sources(db).isdisjoint(
            fingerprint for key in keys for fingerprint in source_fingerprints(key)
        )

    def _overlaps_session(self, db: sqlite3.Connection | None, ids: Iterable[str]) -> bool:
        """Check exchange admission against registered sessions, including unused splits."""
        keys = {research_key(key) for key in ids}
        return any(
            not keys.isdisjoint(panel["ids"]) for panel in self._rows(db, "session_panels").values()
        )

    def _reserve_session(self, groups: Cohorts) -> None:
        """Fence new exchange trials and new sessions in one profile journal.

        A durable owner-installed catalog is the coordination point. This
        private stream limits exchange use only. Ordinary development training
        still follows measured cases and the research journal's own claims.
        Reusing a registered panel creates no additional entries.
        """
        if self.path is None:
            return
        current, inherited = session_marks(groups)
        ids = sorted(current | inherited)
        with self._db(write=True) as db:
            protected = None
            for stream, prefix in (
                ("exchange_trials", "exchange:"),
                ("exchange_monitors", "monitor:"),
            ):
                for key, trial in self._rows(db, stream).items():
                    if protected is None:
                        protected = self._rows(db, "protected")
                    claim = protected.get(prefix + key)
                    if not claim or claim["request"] != trial["request"]:
                        raise ValueError("missing or inconsistent exchange trial reservation")
                    if not current.isdisjoint(research_key(k) for k in claim["ids"]):
                        raise ValueError("session cases overlap a protected exchange trial")
            self._append(db, "session_panels", digest(ids), {"ids": ids})
