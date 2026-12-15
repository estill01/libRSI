"""Opt-in local WAL keeps the investigation journal's commit and ownership rules."""

import json
import shutil
import sqlite3
from contextlib import closing
from multiprocessing import get_context
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from librsi.autonomous import RSI, UnresolvedMeasurement, journal
from librsi.identity import digest
from librsi.resources import Ledger
from tests.test_measurement_issuance import _BILL, _calls, _child, _interrupt, _request


def _mode(path: Path) -> str:
    with closing(sqlite3.connect(path / "investigations.sqlite")) as db:
        return db.execute("PRAGMA journal_mode").fetchone()[0]


def test_mode_is_explicit_persistent_and_limited_to_the_investigation_db(tmp_path: Path) -> None:
    fresh = tmp_path / "profile"
    client = RSI.open(fresh)
    invalid: list[Any] = [None, True, "memory", "off", "WAL", "delete "]
    for mode in invalid:
        with pytest.raises(ValueError, match="journal mode"):
            client.configure_journal(mode)
    assert not client.history() and not fresh.exists()
    with journal.owner(tmp_path, "control") as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        schema = db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name").fetchall()
    assert client.configure_journal("wal") == "wal"
    assert _mode(fresh) == "wal" and not client.history()
    assert {p.name for p in fresh.glob("*.sqlite")} == {"investigations.sqlite"}
    with journal.owner(fresh, "test") as db:
        assert (
            db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name").fetchall() == schema
        )
    args = _request(fresh)
    result = RSI.open(fresh).improve(**args)
    assert _mode(fresh) == "wal"
    for path in fresh.glob("*.sqlite"):
        if path.name != "investigations.sqlite":
            with closing(sqlite3.connect(path)) as db:
                assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert client.configure_journal("wal") == "wal"
    assert client.configure_journal("delete") == _mode(fresh) == "delete"
    assert RSI.open(fresh).improve(**args) == result and _calls(fresh) == 8


@pytest.mark.parametrize(("initial", "requested"), [("wal", "delete"), ("delete", "wal")])
def test_mode_changes_reject_active_owners_and_sqlite_transactions(
    tmp_path: Path, initial: str, requested: str
) -> None:
    client = RSI.open(tmp_path)
    client.configure_journal(initial)
    with journal._access(tmp_path, exclusive=True), pytest.raises(RuntimeError, match="quiescent"):
        client.improve(**_request(tmp_path))
    assert not _calls(tmp_path)
    with journal.owner(tmp_path, "one") as first, journal.owner(tmp_path, "two"):
        assert not first.in_transaction
        with pytest.raises(RuntimeError, match="owns"), journal.owner(tmp_path, "one"):
            pytest.fail("target lease was bypassed")
        with pytest.raises(RuntimeError, match="quiescent"):
            client.configure_journal(requested)
    for begin in ("BEGIN", "BEGIN IMMEDIATE"):
        with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as other:
            other.execute(begin)
            assert other.execute("SELECT count(*) FROM runs").fetchone() == (0,)
            with pytest.raises(RuntimeError, match="quiescent"):
                client.configure_journal(requested)
            assert other.execute("PRAGMA journal_mode").fetchone() == (initial,)
    assert client.configure_journal(requested) == _mode(tmp_path) == requested


def test_wal_snapshot_stays_consistent_during_an_independent_commit(tmp_path: Path) -> None:
    client = RSI.open(tmp_path)
    client.configure_journal("wal")
    path = tmp_path / "investigations.sqlite"
    with closing(sqlite3.connect(path)) as previous:
        previous.execute("BEGIN")
        assert previous.execute("SELECT count(*) FROM runs").fetchone() == (0,)
        result = client.improve(**_request(tmp_path))
        assert previous.execute("SELECT count(*) FROM measurements").fetchone() == (0,)
        assert previous.execute("SELECT count(*) FROM runs").fetchone() == (0,)
        assert Path(str(path) + "-wal").stat().st_size > 0
        assert client.history() == (result.to_dict(),)
        with (
            closing(sqlite3.connect(path)) as source,
            closing(sqlite3.connect(":memory:")) as backup,
        ):
            source.backup(backup)
            assert backup.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            body, root = backup.execute("SELECT body,root FROM runs").fetchone()
            state = json.loads(body)
            assert digest(state) == root and state["result"] == result.to_dict()
            count = backup.execute("SELECT count(*) FROM measurements").fetchone()[0]
            assert count == Ledger.resume(state["ledger"]).usage["compute_units"] == 8
        previous.rollback()
        assert previous.execute("SELECT count(*) FROM measurements").fetchone() == (8,)

    checked = journal._checked

    def during_last_row(body, root):
        with pytest.raises(RuntimeError, match="quiescent"):
            client.configure_journal("delete")
        return checked(body, root)

    with patch.object(journal, "_checked", during_last_row):
        assert client.history() == (result.to_dict(),)
    assert client.configure_journal("delete") == "delete"


def test_offline_profile_copy_recovers_outstanding_wal_receipt(tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    client = RSI.open(profile)
    client.configure_journal("wal")
    child = get_context("spawn").Process(target=_child, args=(profile, 9, False, True))
    child.start()
    try:
        child.join(timeout=30)
        assert child.exitcode == 73
    finally:
        if child.is_alive():
            child.kill()
            child.join()
        child.close()

    # No live connection. Preserve the sidecars before any reader can
    # recover the log, then restore the profile at its original location.
    assert (profile / "investigations.sqlite-wal").stat().st_size > 0
    copy = shutil.copytree(profile, tmp_path / "backup")
    profile.rename(tmp_path / "prior")
    shutil.copytree(copy, profile)
    client.configure_journal("delete")
    args = _request(profile)
    with pytest.raises(UnresolvedMeasurement) as pending:
        client.improve(**args)
    assert _calls(profile) == 3
    client.reconcile_measurement(
        args["target"], "trial", operation_id=pending.value.operation_id, additional_usage=_BILL
    )
    result = client.improve(**args)
    assert _calls(profile) == result.resource_usage["compute_units"] == 9
    assert result.resource_usage["model_calls"] == 9


def test_sqlite_refusing_requested_mode_or_sync_fails_before_work(tmp_path: Path) -> None:
    connect = sqlite3.connect
    client = RSI.open(tmp_path)
    blocked = "journal_mode"

    def guard(path, **kwargs):
        db = connect(path, **kwargs)
        if Path(path).name == "investigations.sqlite":
            db.execute("PRAGMA synchronous=NORMAL")

            def authorize(action, name, value, *_):
                if action == sqlite3.SQLITE_PRAGMA and name == blocked and value:
                    return sqlite3.SQLITE_IGNORE
                return sqlite3.SQLITE_OK

            db.set_authorizer(authorize)
        return db

    with patch.object(sqlite3, "connect", guard), pytest.raises(RuntimeError, match="journal mode"):
        client.configure_journal("wal")
    assert _mode(tmp_path) == "delete"
    client.configure_journal("wal")
    blocked = "synchronous"
    with patch.object(sqlite3, "connect", guard), pytest.raises(RuntimeError, match="FULL"):
        client.improve(**_request(tmp_path))
    assert not _calls(tmp_path) and not client.history()


@pytest.mark.parametrize("committed", [False, True])
def test_process_exit_preserves_issued_and_committed_work_under_wal(
    tmp_path: Path, committed: bool
) -> None:
    client = RSI.open(tmp_path)
    client.configure_journal("wal")
    args = _interrupt(tmp_path, cap=9, compact=True, committed=committed)
    assert _mode(tmp_path) == "wal"
    connect = sqlite3.connect
    writers: list[int] = []

    class ReducedSync(sqlite3.Connection):
        def executescript(self, sql, /):
            if "CREATE TABLE IF NOT EXISTS runs" in sql:
                writers.append(self.execute("PRAGMA synchronous").fetchone()[0])
            return super().executescript(sql)

    def lower_default(path, **kwargs):
        if Path(path).name != "investigations.sqlite":
            return connect(path, **kwargs)
        db = connect(path, factory=ReducedSync, **kwargs)
        db.execute("PRAGMA synchronous=NORMAL")
        return db

    with patch.object(sqlite3, "connect", lower_default):
        if not committed:
            with pytest.raises(UnresolvedMeasurement) as interrupted:
                client.improve(**args)
            assert _calls(tmp_path) == 3
            client.reconcile_measurement(
                args["target"],
                "trial",
                operation_id=interrupted.value.operation_id,
                additional_usage=_BILL,
            )
        result = RSI.open(tmp_path).improve(**args)
    assert len(writers) == (1 if committed else 3)
    assert min(writers) >= 2
    paid = 8 if committed else 9
    assert result.resource_usage["compute_units"] == result.resource_usage["model_calls"] == paid
    assert result.resource_usage["cost_usd"] == paid * 0.125
    assert client.configure_journal("delete") == "delete"
    assert client.improve(**args) == result and _calls(tmp_path) == paid
