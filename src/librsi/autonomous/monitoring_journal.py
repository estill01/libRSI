"""Checkpoint a monitoring tick under the same lease as protected split admission."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Mapping
from typing import Any

from ..errors import MeasurementStorageError
from ..experimental import EvidenceLedger
from ..identity import FrozenMap, canonical_json, digest
from ..resources import Ledger
from .journal import _account, _settle, reserve


class MonitoringJournal:
    """The tick identity includes the versioned request, independent of the current head."""

    def __init__(
        self, db: sqlite3.Connection, key: str, target: str, *, for_update: bool = False
    ) -> None:
        self.db = db
        self.key = key
        self.target = target
        db.executescript("""
            CREATE TABLE IF NOT EXISTS monitoring (
                id TEXT PRIMARY KEY, body TEXT NOT NULL, root TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS monitoring_measurements (
                id TEXT NOT NULL, sample TEXT NOT NULL, body TEXT NOT NULL, root TEXT NOT NULL,
                PRIMARY KEY (id, sample));
        """)
        if for_update:
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT body,root FROM monitoring WHERE id=?", (key,)).fetchone()
        self.state: dict[str, Any] = {}
        if row is not None:
            self.state = json.loads(row[0])
            if digest([key, self.state]) != row[1]:
                raise ValueError("monitoring journal integrity check failed")
            # Older ticks predate explicit target bindings. Only a request
            # that reproduced the full tick key can upgrade one on resume.
            if self.state.get("target", None if for_update else target) != target:
                raise ValueError("monitoring measurement belongs to another target")
        elif for_update:
            raise KeyError(key)

    def account(self) -> Ledger:
        account, pending = _account(self.state, tick_id=self.key)
        if pending is not None:
            raise pending
        return account

    def reconcile(self, operation_id: str, additional_usage: Mapping[str, int | float]) -> None:
        _settle(self.state, operation_id, additional_usage, write=self.save, tick_id=self.key)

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

    def save(self, ledger: Ledger | None = None, *, issued: str | None = None) -> None:
        self.state["target"] = self.target
        if ledger is not None:
            self.state["ledger"] = ledger.checkpoint()
            if issued is not None:
                self.state["ledger"] = {
                    "issued_measurement_v1": {"stage": "monitoring", "key": issued},
                    "checkpoint": self.state["ledger"],
                }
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
        self.save(ledger, issued=sample)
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
