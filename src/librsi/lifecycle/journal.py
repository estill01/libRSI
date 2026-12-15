"""Atomic, hash-linked, per-component decisions and native activation receipts."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .._storage import decode_text, encode_text
from ..identity import canonical_json, digest


class Journal:
    """SQLite serializes writers across owners. Application callbacks run outside locks."""

    def __init__(self, path: str | Path, *, compress: bool) -> None:
        if type(compress) is not bool:
            raise TypeError("compress must be boolean")
        self.compress = compress
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS lifecycle_events (
                    name TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    root TEXT NOT NULL UNIQUE,
                    document TEXT NOT NULL,
                    PRIMARY KEY(name, sequence)
                );
                CREATE TABLE IF NOT EXISTS lifecycle_heads (
                    name TEXT PRIMARY KEY,
                    root TEXT NOT NULL REFERENCES lifecycle_events(root)
                );
                CREATE TABLE IF NOT EXISTS lifecycle_proofs (
                    event TEXT PRIMARY KEY REFERENCES lifecycle_events(root),
                    document TEXT NOT NULL
                );
            """)
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[None]:
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield

    def names(self) -> tuple[str, ...]:
        return tuple(
            r[0] for r in self.db.execute("SELECT name FROM lifecycle_heads ORDER BY name")
        )

    def check_head(self, name: str, expected: str) -> None:
        """Cheap dispatch guard between full admission and publication checks."""
        with self.lock:
            row = self.db.execute(
                "SELECT root FROM lifecycle_heads WHERE name=?", (name,)
            ).fetchone()
        if row != (expected,):
            raise ValueError("monitoring evidence was superseded before publication")

    def read(self, name: str) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT sequence,root,document FROM lifecycle_events WHERE name=? ORDER BY sequence",
            (name,),
        )
        history = []
        previous = None
        for index, (sequence, root, raw) in enumerate(rows):
            document = json.loads(raw)
            if (
                sequence != index
                or document["sequence"] != index
                or document["name"] != name
                or document["previous"] != previous
                or document["schema"] != 1
                or digest(document) != root
                or canonical_json(document) != raw
            ):
                raise ValueError("lifecycle history has a gap or invalid event")
            history.append({**document, "root": root})
            previous = root
        head = self.db.execute("SELECT root FROM lifecycle_heads WHERE name=?", (name,)).fetchone()
        if (None if head is None else head[0]) != previous:
            raise ValueError("lifecycle head does not match its history")
        return history

    def append(
        self,
        name: str,
        prior: dict[str, Any] | None,
        *,
        now: int,
        state: dict[str, Any],
        kind: str,
        proof: str | None = None,
        **details: Any,
    ) -> None:
        if type(now) is not int or now < (0 if prior is None else prior["now"]):
            raise ValueError("lifecycle time must be monotonic")
        sequence = 0 if prior is None else prior["sequence"] + 1
        document = {
            "name": name,
            "schema": 1,
            "sequence": sequence,
            "previous": None if prior is None else prior["root"],
            "now": now,
            "state": state,
            "kind": kind,
            **details,
        }
        if proof is not None:
            document["proof_digest"] = hashlib.sha256(proof.encode()).hexdigest()
        root = digest(document)
        self.db.execute(
            "INSERT INTO lifecycle_events VALUES (?, ?, ?, ?)",
            (name, sequence, root, canonical_json(document)),
        )
        self.db.execute(
            """INSERT INTO lifecycle_heads VALUES (?, ?)
                        ON CONFLICT(name) DO UPDATE SET root=excluded.root""",
            (name, root),
        )
        if proof is not None:
            self.db.execute(
                "INSERT INTO lifecycle_proofs VALUES (?, ?)",
                (root, encode_text(proof) if self.compress else proof),
            )

    def proof(self, event: dict[str, Any]) -> str:
        row = self.db.execute(
            "SELECT document FROM lifecycle_proofs WHERE event=?", (event["root"],)
        ).fetchone()
        if row is None:
            raise ValueError("lifecycle proof is missing")
        payload = decode_text(row[0])
        if hashlib.sha256(payload.encode()).hexdigest() != event["proof_digest"]:
            raise ValueError("lifecycle proof bytes changed")
        return payload

    def close(self) -> None:
        with self.lock:
            self.db.close()
