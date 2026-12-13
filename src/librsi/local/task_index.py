"""Optional task bindings for long-lived learning profiles.

The profile remains authoritative for active strategy and pass state. A task
write never mutates either. SQLite commits just its append-only task binding
after the artifact is durable, under the same profile owner lock.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

from ..identity import canonical_json, digest
from ..sqlite_support import validate_schema_objects

Binding = tuple[str, str, str, dict[str, Any]]

_TABLES = {
    "task_scope": """
        CREATE TABLE task_scope (
            scope TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL,
            schema_version INTEGER NOT NULL,
            total INTEGER NOT NULL CHECK(total >= 0)
        )
    """,
    "task_bindings": """
        CREATE TABLE task_bindings (
            sequence INTEGER PRIMARY KEY,
            kind TEXT NOT NULL CHECK(kind IN ('admission', 'feedback')),
            task_id TEXT NOT NULL,
            root TEXT NOT NULL UNIQUE,
            artifact TEXT NOT NULL,
            checksum TEXT NOT NULL,
            UNIQUE(kind, task_id)
        )
    """,
}


class TaskIndex:
    def __init__(
        self,
        directory: Path,
        scope: str,
        profile_id: str,
        schema: int,
        *,
        seed: Sequence[Binding] | None = None,
    ) -> None:
        self.scope = scope
        self.path = directory / f"tasks-{scope}.sqlite"
        if self.path.is_symlink() or (seed is None and not self.path.is_file()):
            raise ValueError("bound task index is missing or aliased")
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        try:
            self.db.execute("PRAGMA synchronous=EXTRA")
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if (
                    seed is not None
                    and not self.db.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                ):
                    for definition in _TABLES.values():
                        self.db.execute(definition)
                    self.db.execute(
                        "INSERT INTO task_scope VALUES (?, ?, ?, 0)", (scope, profile_id, schema)
                    )
                    for binding in seed:
                        self._insert(binding)
                validate_schema_objects(self.db, tables=_TABLES, indexes={}, label="task index")
                scope_rows = self.db.execute(
                    "SELECT scope,profile_id,schema_version FROM task_scope"
                ).fetchall()
                if scope_rows != [(scope, profile_id, schema)]:
                    raise ValueError("task index belongs to another profile")
                rows = self._read("1", ())
                if len(rows) != self._total():
                    raise ValueError("task index is incomplete")
                # A committed sidecar from an interrupted migration is reusable
                # only if identical to the complete, validated source.
                if seed is not None and tuple(seed) != rows:
                    raise ValueError("task index differs from migration input")
                self._version = self._data_version()
        except BaseException:
            self.db.close()
            raise

    def _data_version(self) -> int:
        return int(self.db.execute("PRAGMA data_version").fetchone()[0])

    def _require_owner(self) -> None:
        # No other connection has write authority. Unexpected commits could
        # hide a task from a point lookup. Reopen to revalidate the whole log.
        if self._version != self._data_version() or not self.path.is_file():
            raise ValueError("task index changed outside its owner")

    def _total(self) -> int:
        row = self.db.execute(
            "SELECT total FROM task_scope WHERE scope=?", (self.scope,)
        ).fetchone()
        return int(row[0])

    def _insert(self, binding: Binding) -> None:
        kind, task_id, root, reference = binding
        sequence = self._total() + 1
        artifact = canonical_json(reference)
        checksum = digest((self.scope, sequence, kind, task_id, root, artifact))
        self.db.execute(
            "INSERT INTO task_bindings VALUES (?,?,?,?,?,?)",
            (sequence, kind, task_id, root, artifact, checksum),
        )
        self.db.execute("UPDATE task_scope SET total=? WHERE scope=?", (sequence, self.scope))

    def append(self, binding: Binding) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._require_owner()
            self._insert(binding)

    def _read(self, clause: str, params: tuple[str, ...]) -> tuple[Binding, ...]:
        rows = self.db.execute(
            "SELECT sequence,kind,task_id,root,artifact,checksum FROM task_bindings "
            f"WHERE {clause} ORDER BY sequence",
            params,
        )
        result = []
        for sequence, kind, task_id, root, artifact, checksum in rows:
            if digest((self.scope, sequence, kind, task_id, root, artifact)) != checksum:
                raise ValueError("task index binding has changed")
            result.append((kind, task_id, root, json.loads(artifact)))
        return tuple(result)

    def entries(
        self,
        kind: str,
        task_id: str | None,
        *,
        consumed: Collection[str] = (),
    ) -> tuple[Binding, ...]:
        self._require_owner()
        if task_id is not None:
            return self._read("kind=? AND task_id=?", (kind, task_id))
        if not consumed:
            return self._read("kind=?", (kind,))
        # Keep parameter counts bounded even when many passes have completed.
        with self.db:
            self.db.execute("CREATE TEMP TABLE IF NOT EXISTS consumed (root TEXT PRIMARY KEY)")
            self.db.execute("DELETE FROM consumed")
            self.db.executemany(
                "INSERT OR IGNORE INTO consumed VALUES (?)", ((root,) for root in consumed)
            )
            return self._read("kind=? AND root NOT IN (SELECT root FROM consumed)", (kind,))

    def close(self) -> None:
        self.db.close()
