"""A repeated start must recheck authority and the current bill without dispatching."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery.contracts import DiscoverySpec
from librsi.sessions import Request, Sessions, _session_db, store
from tests.test_session_routes import _host


@pytest.mark.parametrize("discovery", [False, True])
def test_stopped_retry_detaches_one_report_and_keeps_the_original_bill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, discovery: bool
) -> None:
    template = _host((0.80, 0.90))
    calls = []

    def evaluate(config, cohort):
        calls.append((config["variant"], cohort.name))
        return template.evaluate(config, cohort)

    host = replace(
        template,
        evaluate=evaluate,
        discovery=DiscoverySpec("local", "owner") if discovery else None,
    )
    request = Request()
    with Sessions(tmp_path, host) as runs:
        original = runs.start("one", request)
    assert original["status"] == "completed" and original["spent"] == {"dollars": 11}
    assert sum(row["actual"]["dollars"] for row in original["receipts"]) == 11
    assert len(calls) == 8
    projected = []
    snapshot = store.snapshot

    def count(account):
        projected.append(account["status"])
        return snapshot(account)

    with Sessions(tmp_path, host) as runs:
        with monkeypatch.context() as patch:
            patch.setattr(store, "snapshot", count)
            retry = runs.start("one", request)
        assert retry == original
        assert projected == ["completed"]
        retry["rounds"].clear()
        retry["receipts"].clear()
        assert runs.start("one", request) == original
        with pytest.raises(ValueError, match="session binding changed"):
            runs.start("one", Request(caps={"dollars": 99}))
        paused = runs.pause("one")
        latest = runs.start("one", request)
        assert latest["status"] == "paused" and latest["checkpoint"] == paused["checkpoint"]
        assert latest["spent"] == original["spent"] and latest["receipts"] == original["receipts"]
        cancelled = runs.cancel("one")
        assert cancelled["status"] == "cancelled"
        assert runs.start("one", request) == cancelled
    assert len(calls) == 8


def test_retry_recovers_an_interruption_before_the_first_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = _host((0.80, 0.90))
    request = Request()

    def interrupt(token):
        assert token["status"] == "running"
        raise InterruptedError

    with Sessions(tmp_path, host) as runs:
        with monkeypatch.context() as patch:
            patch.setattr(runs, "_current", interrupt)
            with pytest.raises(InterruptedError):
                runs.start("recover", request)
        assert not runs.report("recover")["receipts"]
    with Sessions(tmp_path, host) as reopened:
        result = reopened.start("recover", request)
        assert result["status"] == "completed" and result["spent"] == {"dollars": 11}
        assert reopened.start("recover", request) == result


@pytest.mark.parametrize("damage", ["checkpoint", "receipt"])
def test_stopped_retry_still_checks_the_checkpoint_and_receipt_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    # Exercise split storage with a single small investigation.
    monkeypatch.setattr(_session_db, "_CHECKPOINT_BYTES", 1)
    with Sessions(tmp_path, _host((0.80, 0.90))) as runs:
        assert runs.start("retry", Request())["status"] == "completed"
        with closing(sqlite3.connect(tmp_path / "sessions.sqlite")) as db, db:
            if damage == "checkpoint":
                db.execute("UPDATE session_checkpoints SET body=? WHERE session='retry'", (b"{}",))
            else:
                db.execute("DELETE FROM session_receipts WHERE session='retry'")
        with pytest.raises(ValueError, match="checkpoint integrity|missing session receipt"):
            runs.start("retry", Request())


def test_second_handle_can_cancel_between_validation_and_the_fresh_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host = _host((0.80, 0.90))
    request = Request()
    with Sessions(tmp_path, host) as client, Sessions(tmp_path, host) as other:
        first = client.start("active", request)
        assert first["status"] == "completed"
        assert client.pause("active")["status"] == "paused"
        # Interleave at the actual commit boundary without depending on a thread race.
        checked = client.store._load_running
        cancelled = []

        def interleave(key, *, binding):
            token = checked(key, binding=binding)
            assert token is None
            cancelled.append(other.cancel(key))
            return token

        monkeypatch.setattr(client.store, "_load_running", interleave)
        latest = client.start("active", request)
        assert latest["status"] == "cancelled" and cancelled == [latest]
        assert latest["receipts"] == first["receipts"] and latest["spent"] == first["spent"]
