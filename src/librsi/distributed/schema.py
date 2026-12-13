"""A coordinator owns one SQLite database file. Workers use the coordinator."""

from __future__ import annotations

import sqlite3

from ..sqlite_support import validate_schema_objects

_TABLES = {
    "dist_schema": "CREATE TABLE dist_schema(version INTEGER PRIMARY KEY)",
    "dist_runs": """CREATE TABLE dist_runs(
        id TEXT PRIMARY KEY, budget TEXT NOT NULL, ledger TEXT NOT NULL,
        started REAL NOT NULL, deadline REAL, stopped TEXT)""",
    "dist_workers": """CREATE TABLE dist_workers(
        id TEXT PRIMARY KEY, document TEXT NOT NULL, seen REAL NOT NULL)""",
    "dist_jobs": """CREATE TABLE dist_jobs(
        root TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES dist_runs(id),
        task TEXT NOT NULL, environment TEXT NOT NULL, capability TEXT NOT NULL,
        document TEXT NOT NULL, priority INTEGER NOT NULL, status TEXT NOT NULL,
        attempt INTEGER NOT NULL DEFAULT 0, UNIQUE(run, task))""",
    "dist_attempts": """CREATE TABLE dist_attempts(
        token TEXT PRIMARY KEY, job TEXT NOT NULL REFERENCES dist_jobs(root),
        worker TEXT NOT NULL REFERENCES dist_workers(id), attempt INTEGER NOT NULL,
        started REAL NOT NULL, expires REAL NOT NULL, finished REAL,
        outcome TEXT, receipt TEXT, UNIQUE(job, attempt))""",
    "dist_targets": """CREATE TABLE dist_targets(
        target TEXT PRIMARY KEY, snapshot TEXT NOT NULL, pending TEXT)""",
    "dist_applications": """CREATE TABLE dist_applications(
        request TEXT PRIMARY KEY, result TEXT NOT NULL)""",
}
_INDEXES = {
    "dist_ready": "CREATE INDEX dist_ready ON dist_jobs(status,environment,capability,priority DESC)",
    "dist_active": "CREATE INDEX dist_active ON dist_attempts(expires) WHERE finished IS NULL",
}


def initialize(connection: sqlite3.Connection) -> None:
    names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    if names.isdisjoint(_TABLES):
        for sql in (*_TABLES.values(), *_INDEXES.values()):
            connection.execute(sql)
        connection.execute("INSERT INTO dist_schema VALUES (1)")
    validate_schema_objects(connection, tables=_TABLES, indexes=_INDEXES, label="distributed")
    if [row[0] for row in connection.execute("SELECT version FROM dist_schema")] != [1]:
        raise ValueError("unsupported experiment queue schema")
