"""Bounded knowledge reads keep the same ordering, validation and SQLite snapshot."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from librsi import Goal, KnowledgeQuery, KnowledgeWrite, SQLiteKnowledgeStore


def _latest_steps(store):
    ticks = []

    def count():
        ticks.append(1)
        return 0

    store._connection.set_progress_handler(count, 10)
    try:
        (latest,) = store.query(KnowledgeQuery(limit=1))
    finally:
        store._connection.set_progress_handler(None, 0)
    return latest, 10 * len(ticks)


def test_latest_read_does_not_scan_all_prior_occurrences():
    with SQLiteKnowledgeStore() as store:
        store.put(Goal(statement="oldest"))
        first, small = _latest_steps(store)
        store.put_many(tuple(KnowledgeWrite(Goal(statement=f"new-{i}")) for i in range(256)))
        last, large = _latest_steps(store)
        assert first.record == Goal(statement="oldest")
        assert last.record == Goal(statement="new-255")
        # Allow query planner variation and progress-handler rounding. A scan
        # over 256 ids alone needs far more instructions than this margin.
        assert large <= small + 100


def test_limit_follows_validation_and_filters_in_reverse_occurrence_order():
    with SQLiteKnowledgeStore() as store:
        a, b, c = [Goal(statement=item) for item in ("old", "new", "unrelated")]
        store.put(a, source_run_id="keep")
        store.put(b, source_run_id="keep")
        store.put(c, source_run_id="other", valid=False)
        store.put(a, source_run_id="keep")
        query = KnowledgeQuery(source_run_id="keep", valid=True, limit=2)
        assert [item.record for item in store.query(query)] == [a, b]
        store._connection.execute(
            "UPDATE knowledge_records SET schema_version=999 WHERE root=?", (c.root,)
        )
        assert store.query(KnowledgeQuery(limit=1))[0].record == a
        with pytest.raises(ValueError, match="schema version"):
            store.query(query)
        # Neither success nor failure takes ownership of an existing transaction.
        assert store._connection.in_transaction
        store._connection.rollback()
        assert [item.record for item in store.query(query)] == [a, b]


def test_last_row_and_projections_share_the_same_read_snapshot(tmp_path, monkeypatch):
    path = tmp_path / "knowledge.sqlite"
    with SQLiteKnowledgeStore(path) as store:
        store._connection.execute("PRAGMA journal_mode=WAL")
        item = store.put(Goal(statement="read once"))
        validate = store._validate_projection

        def concurrent_write(record):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO knowledge_targets VALUES (?, 'unexpected')", (record.root,))
            validate(record)

        with monkeypatch.context() as patch:
            patch.setattr(store, "_validate_projection", concurrent_write)
            assert store.query(KnowledgeQuery(limit=1)) == (item,)
        assert not store._connection.in_transaction
        with pytest.raises(ValueError, match="projection"):
            store.query(KnowledgeQuery(limit=1))
        assert not store._connection.in_transaction
