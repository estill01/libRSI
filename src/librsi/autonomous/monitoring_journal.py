"""Checkpoint a monitoring tick under the same lease as protected split admission."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from ..errors import MeasurementStorageError
from ..experimental import EvidenceLedger
from ..identity import FrozenMap, canonical_json, digest
from ..resources import Ledger
from .journal import reserve


class MonitoringJournal:
    """The tick identity includes the versioned request, independent of the current head."""

    def __init__(self, db: sqlite3.Connection, key: str) -> None:
        self.db = db
        self.key = key
        db.executescript("""
            CREATE TABLE IF NOT EXISTS monitoring (
                id TEXT PRIMARY KEY, body TEXT NOT NULL, root TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS monitoring_measurements (
                id TEXT NOT NULL, sample TEXT NOT NULL, body TEXT NOT NULL, root TEXT NOT NULL,
                PRIMARY KEY (id, sample));
        """)
        row = db.execute("SELECT body,root FROM monitoring WHERE id=?", (key,)).fetchone()
        self.state: dict[str, Any] = {}
        if row is not None:
            self.state = json.loads(row[0])
            if digest([key, self.state]) != row[1]:
                raise ValueError("monitoring journal integrity check failed")

    def begin(
        self,
        head: FrozenMap,
        evidence: EvidenceLedger,
        replacement: EvidenceLedger | None,
        ledger: Ledger,
    ) -> None:
        """Commit a recoverable identity and the monitoring reservation together."""
        self.db.execute("BEGIN IMMEDIATE")
        reserve(self.db, head["name"], evidence)
        if replacement is not None:
            # Reject previous exposure before spending on this tick. The nested
            # run owns its own reservation and must recheck at handoff.
            self.db.execute("SAVEPOINT planned")
            reserve(self.db, head["name"], replacement)
            self.db.execute("ROLLBACK TO planned")
            self.db.execute("RELEASE planned")
        self.state.update(prior=head["root"], sequence=head["sequence"])
        self.save(ledger)

    def save(self, ledger: Ledger | None = None) -> None:
        if ledger is not None:
            self.state["ledger"] = ledger.checkpoint()
        self.db.execute(
            """INSERT INTO monitoring VALUES (?,?,?)
               ON CONFLICT(id) DO UPDATE SET body=excluded.body,root=excluded.root""",
            (self.key, canonical_json(self.state), digest([self.key, self.state])),
        )
        self.db.commit()

    def measurement(
        self, sample: str, ledger: Ledger, evaluate: Callable[[], FrozenMap]
    ) -> FrozenMap:
        """Persist attempted work and pair each accepted sample with its final invoice."""
        row = self.db.execute(
            "SELECT body,root FROM monitoring_measurements WHERE id=? AND sample=?",
            (self.key, sample),
        ).fetchone()
        if row is not None:
            value = FrozenMap(json.loads(row[0]))
            if digest([self.key, sample, value]) != row[1]:
                raise MeasurementStorageError("monitoring measurement identity mismatch")
            return value

        ledger.charge(compute_units=1)
        self.save(ledger)
        try:
            value = evaluate()
        except BaseException:
            # A host may have charged providers before signalling interruption.
            self.save(ledger)
            raise
        self.db.execute(
            "INSERT INTO monitoring_measurements VALUES (?,?,?,?)",
            (self.key, sample, canonical_json(value), digest([self.key, sample, value])),
        )
        self.save(ledger)
        return value

    def finish(self, result: dict[str, Any]) -> dict[str, Any]:
        self.state["result"] = FrozenMap(result).to_dict()
        self.save()
        return self.state["result"]
