"""Exercise the native subscriber against independent, authoritative SQLite writers."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest

from librsi import (
    Action,
    ActionResult,
    Goal,
    Outcome,
    Run,
    RunBudget,
    RuntimeEngine,
    SQLiteRuntimeStore,
)
from librsi.autonomous import RSI, Budget, Objective, Target
from librsi.observatory.native import Native
from librsi.sessions.store import SessionStore

_PRIVATE = "sensitive-customer-detail"


def _files(root: Path) -> dict[str, tuple[int, str]]:
    return {
        str(item.relative_to(root)): (
            item.stat().st_mtime_ns,
            hashlib.sha256(item.read_bytes()).hexdigest(),
        )
        for item in root.rglob("*")
        if item.is_file() and not item.is_symlink()
    }


def _one(native: Native) -> dict:
    catalog = native.view()
    assert not catalog["issues"] and not catalog["limited"]
    assert _PRIVATE not in json.dumps(catalog)
    (item,) = catalog["journals"]
    assert item["id"].startswith("native-")
    return item


def _read(native: Native, key: str) -> dict:
    result = native.read(key)
    assert _PRIVATE not in json.dumps(result, allow_nan=False)
    assert result["id"] == key
    assert [e["seq"] for e in result["events"]] == list(range(1, result["steps"] + 1))
    assert all(e["at"] is None for e in result["events"])
    return result


def _start(writer: SQLiteRuntimeStore, key: str = _PRIVATE):
    run = Run(
        run_id=key,
        intent=Goal(statement=_PRIVATE).ref,
        budget=RunBudget(resource_limits={"tokens": 15, _PRIVATE: 1}),
    )
    start = RuntimeEngine.start(run)
    assert start.transition
    writer.append(start.transition)
    return start.state


@pytest.mark.parametrize("filename", ["runtime.sqlite", "runtime.sqlite3"])
def test_live_runtime_replays_current_prefix_only_and_rejects_tampering(tmp_path, filename):
    root = tmp_path / ".librsi"
    root.mkdir()
    path = root / filename
    native = Native(tmp_path)
    assert not native.view()["journals"]
    with SQLiteRuntimeStore(path, compress=True) as writer:
        state = _start(writer)
        item = _one(native)
        key = item["id"]
        assert _read(native, key)["state"] == "active"
        call = Action(
            run=state.run.ref, action_id=_PRIVATE, kind=_PRIVATE, budget_reservation={"tokens": 5}
        )
        sent = RuntimeEngine.request(state, call)
        assert sent.transition
        writer.append(sent.transition)
        pending = _read(native, key)
        assert pending["revision"] != item["revision"] and pending["steps"] == 2
        assert pending["events"][-1]["evidence"]["pending"] == 1
        returned = RuntimeEngine.submit(
            sent.state,
            ActionResult(
                action=call,
                disposition="succeeded",
                payload={"secret": _PRIVATE * 600},
                resource_usage={"tokens": 4},
            ),
        )
        assert returned.transition
        writer.append(returned.transition)
        finished = RuntimeEngine.complete(
            returned.state, Outcome(intent=state.run.intent, status="validated")
        )
        assert finished.transition
        writer.append(finished.transition)
        before = _files(root)
        final = _read(Native(tmp_path), key)
        replay = native.read(key, through=2)
        assert replay["state"] == pending["state"]
        assert replay["events"] == final["events"][:2]
        assert replay["seq"] == 2 and replay["steps"] == 4
        assert replay["usage"] == pending["usage"]
        for invalid in (0, -1, True, 5):
            with pytest.raises(ValueError):
                native.read(key, through=invalid)
        assert _files(root) == before
        assert final["state"] == "completed" and final["steps"] == 4
        assert final["usage"] == {"tokens": 4} and final["limits"] == {"tokens": 15}
        assert final["events"][2]["evidence"]["charges"] == {"tokens": 4}
        assert not any(final[field] for field in ("observed", "verified", "approved", "active"))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE runtime_events SET serialized='{}' WHERE sequence=1")
    before = _files(root)
    with pytest.raises(ValueError, match="journal") as failure:
        native.read(key)
    assert _PRIVATE not in str(failure.value) and _files(root) == before


def test_session_cancellation_preserves_charges_and_dispatched_work(tmp_path):
    path = tmp_path / ".librsi" / "sessions" / ("a" * 64) / "sessions.sqlite"
    native = Native(tmp_path)
    with SessionStore(path, clock=lambda: 100.0) as writer:
        writer.create(
            _PRIVATE,
            target=_PRIVATE,
            binding=_PRIVATE,
            state={"data": _PRIVATE * 1700},
            caps={"tokens": 15, _PRIVATE: 3},
            expires_at=101,
        )
        writer.reserve(_PRIVATE, "first", {"tokens": 4}, stage=_PRIVATE)
        writer.reserve(_PRIVATE, "second", {"tokens": 3}, stage=_PRIVATE)
        assert writer.dispatch(_PRIVATE, "first")
        item = _one(native)
        before = _files(tmp_path)
        working = _read(native, item["id"])
        assert _files(tmp_path) == before
        assert [e["state"] for e in working["events"]] == ["dispatched", "reserved", "running"]
        assert working["events"][-1]["evidence"]["reserved"] == {"tokens": 7}
        assert working["events"][-1]["evidence"]["expired_at_checkpoint"] is False
        writer.cancel(_PRIVATE)
        stopped = _read(native, item["id"])
        assert [e["state"] for e in stopped["events"]] == ["dispatched", "released", "cancelled"]
        assert stopped["events"][-1]["evidence"]["open_actions"] == 1
        assert stopped["events"][-1]["evidence"]["reserved"] == {"tokens": 4}
        assert stopped["usage"] == {"tokens": 0}
        writer.settle(_PRIVATE, "first", {"tokens": 2}, result={"payload": _PRIVATE})
        final = _read(Native(tmp_path), item["id"])
        assert final["state"] == "cancelled" and final["events"][0]["state"] == "settled"
        assert final["usage"] == {"tokens": 2} and final["limits"] == {"tokens": 15}
        assert final["events"][-1]["evidence"]["open_actions"] == 0
        first = native.read(item["id"], through=1)
        assert first["state"] == "settled" and not first["limits"] and not first["usage"]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM session_receipts WHERE action='first'")
    with pytest.raises(ValueError):
        native.read(item["id"])


def test_observe_real_investigation_during_measurement_then_restart_without_calls(tmp_path):
    profile = tmp_path / ".librsi"
    native = Native(tmp_path)
    called, proceed = Event(), Event()
    visits = []

    def evaluate(cfg, case):
        visits.append(case)
        called.set()
        assert proceed.wait(20)
        return {_PRIVATE: abs(cfg[_PRIVATE] - 2) + case}

    def producer():
        return RSI.open(profile).improve(
            target=Target(_PRIVATE, {_PRIVATE: 0}, {_PRIVATE: [0, 1, 2, 3]}),
            objective=Objective(minimize=_PRIVATE, description=_PRIVATE),
            evaluator=evaluate,
            development_cases=(1, 2),
            qualification_cases=(11, 12),
            search="grid",
            budget=Budget(evaluations=16),
            run_id=_PRIVATE,
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(producer)
        try:
            assert called.wait(10)
            item = _one(native)
            initial = _files(tmp_path)
            pending = _read(native, item["id"])
            assert _files(tmp_path) == initial
            assert pending["state"] == "incomplete"
            assert pending["events"][-1]["evidence"]["pending_invoice"]
            assert pending["usage"]["compute_units"] == 1 and pending["limits"]["evaluations"] == 16
            assert len(visits) == 1
        finally:
            proceed.set()
        result = future.result(timeout=20)
    assert result.disposition == "qualified" and len(visits) > 1
    calls, before = len(visits), _files(tmp_path)
    final = _read(native, item["id"])
    assert final["revision"] != pending["revision"]
    assert final == _read(Native(tmp_path), item["id"])
    assert len(visits) == calls and _files(tmp_path) == before
    assert final["usage"] == result.resource_usage
    assert final["state"] == "completed" and final["events"][-1]["disposition"] == "qualified"
    assert (
        final["active"] == "Baseline at completion"
        and not final["approved"]
        and not final["verified"]
    )
    assert final["baseline"].endswith("13.5") and final["observed"].endswith("11.5")
    chart = [e["sample"] for e in final["events"] if e["sample"]]
    assert [v["value"] for v in chart[-2:]] == [13.5, 11.5]
    assert chart[-1]["direction"] == "min"
    assert final["events"][-2]["evidence"]["wins"] == 2
    first = native.read(item["id"], through=1)
    assert first["state"] == "admitted" and not first["usage"]
    assert not any(first[k] for k in ("active", "observed", "verified", "approved", "next_step"))
    assert first["events"][0]["disposition"] == ""
    with closing(sqlite3.connect(profile / "investigations.sqlite")) as db, db:
        db.execute("UPDATE measurements SET body='{}'")
    with pytest.raises(ValueError):
        native.read(item["id"])
    assert len(visits) == calls


def test_discovery_is_explicit_bounded_and_never_creates_or_imports(tmp_path):
    workspace, outside = tmp_path / "workspace", tmp_path / _PRIVATE
    assert not Native(workspace).view()["journals"] and not workspace.exists()
    outside.mkdir()
    with SQLiteRuntimeStore(outside / "runtime.sqlite") as writer:
        _start(writer)
    workspace.mkdir()
    (workspace / "plugin.py").write_text("raise AssertionError('unexpected import')")
    (workspace / ".librsi").symlink_to(outside, target_is_directory=True)
    (workspace / "runtime.sqlite").symlink_to(outside / "runtime.sqlite")
    (workspace / "sessions.sqlite").write_bytes(b"not a database")
    (workspace / "investigations.sqlite").touch()
    before = _files(tmp_path)
    native = Native(workspace)
    catalog = native.view()
    assert not catalog["journals"] and catalog["issues"]
    assert _PRIVATE not in json.dumps(catalog)
    with pytest.raises(ValueError):
        native.read(_one(Native(outside))["id"])
    with pytest.raises(ValueError):
        native.read(str(outside / "runtime.sqlite"))
    assert _files(tmp_path) == before


def test_wal_sidecars_never_read_a_stale_commit_or_create_new_files(tmp_path):
    path = tmp_path / "runtime.sqlite"
    with SQLiteRuntimeStore(path) as writer:
        _start(writer)
    native = Native(tmp_path)
    key = _one(native)["id"]
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.execute("UPDATE runtime_current SET sequence=sequence")
        db.commit()
        before = _files(tmp_path)
        assert not native.view()["journals"] and native.view()["issues"]
        with pytest.raises(ValueError):
            native.read(key)
        assert _files(tmp_path) == before
    clean = _files(tmp_path)
    assert _read(native, key)["state"] == "active" and _files(tmp_path) == clean


def test_does_not_invoke_host_record_decoders_or_use_aliased_paths(tmp_path, monkeypatch):
    from librsi.records import _RECORD_TYPES

    profile = tmp_path / "runs" / ("a" * 64) / "native"
    profile.mkdir(parents=True)
    path = profile / "runtime.sqlite"
    with SQLiteRuntimeStore(path) as writer:
        _start(writer)
    native = Native(tmp_path)
    item = _one(native)
    assert _read(native, item["id"])["state"] == "active"

    calls = []

    class Host:
        SCHEMA_VERSION = 1

        def __init__(self, **kwargs):
            calls.append(kwargs)
            raise AssertionError("unexpected host invocation")

    with monkeypatch.context() as scope:
        scope.setitem(_RECORD_TYPES, "run", Host)
        with pytest.raises(ValueError):
            native.read(item["id"])
        assert not calls

    # A second path could refer outside the authorized tree.
    (tmp_path / "hard-link").hardlink_to(path)
    assert not native.view()["journals"]
    with pytest.raises(ValueError):
        native.read(item["id"])


def test_oversize_scope_reports_limits_without_unbounded_replay(tmp_path, monkeypatch):
    from librsi.observatory import native as adapter

    with SQLiteRuntimeStore(tmp_path / "runtime.sqlite") as writer:
        _start(writer, "first")
        _start(writer, "second")
    monkeypatch.setattr(adapter, "_MAX_JOURNALS", 1)
    native = Native(tmp_path)
    catalog = native.view()
    assert catalog["limited"] and catalog["issues"] and len(catalog["journals"]) == 1
    assert _read(native, catalog["journals"][0]["id"])["state"] == "active"


def test_never_publishes_when_the_writer_advances_during_projection(tmp_path, monkeypatch):
    from librsi.observatory import native as adapter

    native = Native(tmp_path)
    with SQLiteRuntimeStore(tmp_path / "runtime.sqlite") as writer:
        state = _start(writer)
        key = _one(native)["id"]
        original = adapter.project

        def interrupted(db, kind, identifier):
            result = original(db, kind, identifier)
            done = RuntimeEngine.complete(
                state, Outcome(intent=state.run.intent, status="validated")
            )
            assert done.transition
            writer.append(done.transition)
            return result

        with monkeypatch.context() as scope:
            scope.setattr(adapter, "project", interrupted)
            with pytest.raises(ValueError):
                native.read(key)
        assert _read(native, key)["state"] == "completed"


@pytest.mark.slow
def test_verified_policy_activation_and_nested_runtime_have_distinct_evidence(tmp_path):
    def evaluate(cfg, case):
        return {_PRIVATE: abs(cfg[_PRIVATE] - 2) + case, "memory": 1}

    result = RSI.open(tmp_path).improve(
        target=Target(_PRIVATE, {_PRIVATE: 0}, {_PRIVATE: [0, 1, 2, 3]}),
        objective=Objective(minimize=_PRIVATE, constraints=["memory <= 2"]),
        evaluator=evaluate,
        development_cases=(1, 2),
        qualification_cases=(11, 12),
        verification_cases=(30, 31),
        adoption="automatic_if_qualified",
        search="grid",
        budget=Budget(evaluations=16),
        run_id=_PRIVATE,
    )
    assert result.adopted and result.verification["repeated_cases"] == 0
    before = _files(tmp_path)
    native = Native(tmp_path)
    catalog = native.view()
    assert not catalog["issues"]
    (item,) = (j for j in catalog["journals"] if j["kind"] == "investigation")
    runtime = next(j for j in catalog["journals"] if j["kind"] == "runtime")
    final = _read(native, item["id"])
    assert final["verified"] == "Host verification passed"
    assert final["approved"] == "Approved by the automatic adoption policy"
    assert final["active"] == "Candidate at completion"
    prior = native.read(item["id"], through=final["steps"] - 1)
    assert not prior["verified"] and not prior["approved"] and not prior["active"]
    actions = _read(native, runtime["id"])
    assert actions["steps"] >= 2 and not actions["verified"] and not actions["approved"]
    assert _files(tmp_path) == before
