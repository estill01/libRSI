"""A late overlap rejects one whole registration without spending the caller's transaction."""

from __future__ import annotations

import sqlite3
from collections import Counter
from pathlib import Path

import pytest

from librsi.autonomous import journal
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.tuning._follow_journal import _reserved


def examples(
    n: int = 24, *, prefix: str = "train", stage: str = "development", protected: bool | None = None
) -> EvidenceLedger:
    evidence = EvidenceLedger()
    evidence.reserve(
        stage,
        [{"case_id": f"{prefix}-case-{i}", "payload": f"{prefix}-body-{i}"} for i in range(n)],
        families=tuple(f"{prefix}-group-{i}" for i in range(n)),
        protected=protected,
    )
    return evidence


def counts(db: sqlite3.Connection, query: list[str]) -> Counter[str]:
    seen: Counter[str] = Counter()

    def observe(sql: str) -> None:
        command = sql.split()[0].upper()
        if command in {"INSERT", "SELECT", "WITH"} and "splits" in sql:
            seen["read" if command == "SELECT" else "write"] += 1
            if command == "SELECT" and not query:
                query.append(sql)

    db.set_trace_callback(observe)
    return seen


@pytest.mark.parametrize(("n", "pages"), [(32, 6), (1024, 15)])
def test_many_inputs_use_bounded_indexed_queries_and_one_receipt(
    tmp_path: Path, n: int, pages: int
) -> None:
    ledger = examples(n)
    ledger.reserve(
        "qualification",
        [{"id": i, "payload": [i]} for i in range(128)],
        families=[f"hold-{i}" for i in range(128)],
    )
    stored = ledger.to_dict()
    with journal.owner(tmp_path, "orders") as db:
        query: list[str] = []
        statements = counts(db, query)
        journal.reserve(db, "orders", ledger)
        assert db.in_transaction
        db.commit()
        before = statements.copy()
        _reserved(db, "orders", stored)
        after = statements - before
        db.set_trace_callback(None)
        grouped = db.execute(
            "SELECT protected,count(*) FROM splits GROUP BY protected ORDER BY protected"
        ).fetchall()
        assert grouped == [(0, 3 * n), (1, 384)]
        assert before == {"read": pages, "write": pages} and after == {"read": pages}, (
            before,
            after,
        )
        plan = db.execute("EXPLAIN QUERY PLAN " + query[0]).fetchall()
        assert any("SEARCH splits USING" in row[-1] and "key=?" in row[-1] for row in plan), plan


@pytest.mark.parametrize("limit", [4, 9, 37, 256])
def test_low_parameter_limit_new_and_reused_fingerprints(tmp_path: Path, limit: int) -> None:
    rows = examples(21)
    with journal.owner(tmp_path, "orders") as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, limit)
        with db:
            journal.reserve(db, "orders", rows, gepa_payloads=frozenset({digest("private")}))
        with db:
            journal.reserve(db, "orders", examples(27))
            _reserved(db, "orders", rows.to_dict())
        assert db.execute("SELECT count(*) FROM splits").fetchone() == (82,)
        with pytest.raises(ValueError, match="already used"), db:
            journal.reserve(db, "orders", rows, protect=True)
        hold = EvidenceLedger()
        hold.reserve("qualification", [dict(case_id="later", payload="private")])
        with pytest.raises(ValueError, match="already used"), db:
            journal.reserve(db, "orders", hold)


def test_late_overlap_restores_all_pages_and_keeps_independent_parent_work(tmp_path: Path) -> None:
    ledger = examples(520, stage="verification")
    last = sorted(ledger.to_dict()["splits"]["verification"]["families"])[-1]
    with journal.owner(tmp_path, "orders") as db, db:
        db.execute("INSERT INTO splits VALUES('orders','families',?,1)", (last,))
        db.execute("SAVEPOINT parent_work")
        # A caller can catch the refusal and choose another investigation
        # while still owning a larger transaction.
        with pytest.raises(ValueError, match="already used"):
            journal.reserve(db, "orders", ledger)
        assert db.in_transaction
        assert db.execute("SELECT * FROM splits").fetchall() == [("orders", "families", last, 1)]
        journal.reserve(db, "different", examples(3))
        assert db.execute("SELECT count(*) FROM splits").fetchone() == (10,)
        db.execute("ROLLBACK TO parent_work")
        assert db.execute("SELECT count(*) FROM splits").fetchone() == (1,)
        db.execute("RELEASE parent_work")


def test_explicit_development_protection_and_missing_last_group_are_observed(
    tmp_path: Path,
) -> None:
    sealed = examples(61, protected=True)
    stored = sealed.to_dict()
    with journal.owner(tmp_path, "orders") as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 17)
        with db:
            journal.reserve(db, "orders", sealed)
        _reserved(db, "orders", stored)
        with pytest.raises(ValueError, match="already used"), db:
            journal.reserve(db, "orders", examples(61))
        key = sorted(stored["splits"]["development"]["families"])[-1]
        db.execute("DELETE FROM splits WHERE key=?", (key,))
        with pytest.raises(ValueError, match="reservation"):
            _reserved(db, "orders", stored)


def test_storage_failure_inside_batch_does_not_leave_partial_reservations(tmp_path: Path) -> None:
    with journal.owner(tmp_path, "orders") as db:
        db.execute("""CREATE TRIGGER fail_late BEFORE INSERT ON splits WHEN NEW.kind='families'
                      BEGIN SELECT RAISE(ABORT, 'stop here'); END""")
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.IntegrityError, match="stop here"):
            journal.reserve(db, "orders", examples(17))
        assert db.in_transaction
        assert db.execute("SELECT count(*) FROM splits").fetchone() == (0,)
        db.rollback()


@pytest.mark.parametrize("flag", [2, -1, "broken"])
def test_invalid_protection_is_not_a_valid_receipt(tmp_path: Path, flag: int | str) -> None:
    ledger = examples(2, stage="verification")
    with journal.owner(tmp_path, "orders") as db:
        with db:
            journal.reserve(db, "orders", ledger)
        db.execute("UPDATE splits SET protected=? WHERE kind='ids'", (flag,))
        with pytest.raises(ValueError, match="reservation"):
            _reserved(db, "orders", ledger.to_dict())
        with pytest.raises(ValueError, match="reservation"):
            journal.reserve(db, "orders", examples(2))
