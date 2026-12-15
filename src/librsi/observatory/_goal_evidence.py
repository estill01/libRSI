"""Protect independent case splits across registered-target launches in one profile."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from ..intake import IntakeComparison, IntakeNeedsInformation


def reserve(directory: Path, comparison: IntakeComparison, *, run: str | None = None) -> None:
    """Preview read-only. Serialize claims before work and keep interrupted claims.

    Development may repeat, but no prior case or family may become new
    qualification and no prior qualification may become development. Scope
    identities to the actual target, independent of its adapter or revision.
    """
    path = directory / "exposures.sqlite3"
    if run is None:
        if not path.exists():
            return
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(path)
    with closing(db), db:
        if run is not None:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS seen(
                target TEXT, dimension TEXT, fingerprint TEXT, protected INTEGER, first_run TEXT,
                PRIMARY KEY(target,dimension,fingerprint))""")
        target = comparison.context.snapshot.target.root
        splits = comparison.evidence["splits"]
        rows = [
            (target, dimension, key, int(split["protected"]))
            for split in splits.values()
            for dimension in ("ids", "families", "payloads")
            for key in split[dimension]
        ]
        for row in rows:
            if db.execute(
                """SELECT 1 FROM seen
                       WHERE target=? AND dimension=? AND fingerprint=? AND (protected OR ?)""",
                row,
            ).fetchone():
                raise IntakeNeedsInformation(
                    "Can the host register fresh held-out cases? This profile already reserved overlapping evidence."
                )
        if run is not None:
            db.executemany(
                "INSERT OR IGNORE INTO seen VALUES (?,?,?,?,?)", [(*row, run) for row in rows]
            )
