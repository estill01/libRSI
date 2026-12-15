"""A manifest is a snapshot. Only the local host can confirm the deployed revision."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, ImpactPolicy, journal
from librsi.resources import Cancelled
from librsi.resources import ledger as ledger_module
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    PilotStudy,
    Trial,
    TrialEstimate,
    prepare_operation,
    prepare_pilot,
    prioritize,
    workspace,
)

NAME = "node:.:script:bench:pack"


class Host:
    def __init__(self, version: str = "deploy-1") -> None:
        self.declared = version
        self.deployed: str | None = version
        self.reads = 0
        self.calls: list[dict[str, Any]] = []

    def current(self) -> str:
        self.reads += 1
        if self.deployed is None:
            raise LookupError("deployment unavailable")
        return self.deployed

    def invoke(self, raw: bytes) -> bytes:
        request = json.loads(raw)
        self.calls.append(request)
        assert set(request) == {"schema", "operation", "version", "config", "input"}
        assert request["version"] == self.declared
        return json.dumps(
            {
                "schema": "librsi.operation.result/v1",
                "request_sha256": hashlib.sha256(raw).hexdigest(),
                "output": [request["input"]] * request["config"]["width"],
            }
        ).encode()


def _score(output: list[int], case: Case) -> dict[str, int]:
    assert set(output) == {case.value}
    return {"work": len(output)}


def _rows(start: int, n: int = 2) -> list[Case]:
    return [Case(x, group=f"device-{x}") for x in range(start, start + n)]


def _trial(host: Host, **changes: Any) -> Trial:
    options: dict[str, Any] = dict(
        name=NAME,
        version=host.declared,
        current_version=host.current,
        invoke=host.invoke,
        measure=_score,
        objective="minimize work",
        initial={"width": 8},
        space={"width": [8, 1]},
        cases=_rows(0, 4),
        qualification=_rows(4),
        trials=1,
    )
    return prepare_operation(**{**options, **changes})


def _activity() -> Activity:
    activity = Activity()
    assert activity.record_total(NAME, calls=100, elapsed_ns=1000, work=800)
    return activity


def test_changed_deployment_blocks_queued_work_and_checked_advice(tmp_path: Path) -> None:
    manifest = tmp_path / "package.json"
    manifest.write_text('{"scripts":{"bench:pack":"node pack-v1.js"}}')
    report = workspace(tmp_path, python=False)
    activity = _activity()
    assert report.application is None and report.rank(activity)[0].component == NAME
    host = Host(report.root)

    def plan():
        trial = _trial(
            host,
            workspace=report,
            verification=_rows(6),
            impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1),
        )
        decision = prioritize(
            activity,
            [TrialEstimate(trial, next_cost=16)],
            application=report,
            unit="work",
            available=16,
            maximum_calls=16,
        )
        assert decision.report["selected"] == NAME
        return trial, decision

    trial, approved = plan()
    _, queued = plan()
    assert not host.calls and host.reads > 0
    assert trial.plan["version_check"] == "local-version/v1"
    recommendation = approved.run()
    assert recommendation.impact and recommendation.impact["accepted"]
    assert trial.choice_for(8) == {"width": 1} and recommendation.fallback == {"width": 8}
    assert recommendation.result.resource_usage["compute_units"] == len(host.calls) == 16
    manifest.write_text('{"scripts":{"bench:pack":"node pack-v2.js"}}')
    host.deployed = workspace(tmp_path, python=False).root
    assert host.deployed != host.declared
    for action in (
        queued.run,
        approved.run,
        trial.choice,
        lambda: trial.choice_for(8),
        lambda: trial.choices_for(_rows(8)),
        lambda: trial.prepare_followup(_rows(8)),
    ):
        with pytest.raises(ValueError, match="version changed"):
            action()
    assert len(host.calls) == 16 and not recommendation.result.adopted


def test_invalid_or_unavailable_local_version_never_invokes_operation() -> None:
    host = Host()

    async def async_read() -> str:
        return "deploy-1"

    for invalid in (async_read, lambda arg: "deploy-1"):
        with pytest.raises(TypeError):
            _trial(host, current_version=invalid)
    for value in (None, 1, "deploy-2"):
        with pytest.raises(ValueError, match="version changed or unavailable"):
            _trial(host, current_version=lambda value=value: value)
    trial = _trial(host)
    host.deployed = None
    with pytest.raises(LookupError, match="unavailable"):
        trial.run()
    assert not host.calls


def test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch() -> None:
    host = Host()

    def invoke(raw: bytes) -> bytes:
        reply = host.invoke(raw)
        host.deployed = "deploy-2"
        return reply

    trial = _trial(host, invoke=invoke, measure=lambda *_: pytest.fail("scored stale output"))
    with pytest.raises(ValueError, match="version changed"):
        trial.run()
    assert len(host.calls) == 1
    host.deployed = host.declared
    with pytest.raises(RuntimeError, match="interrupted"):
        trial.run()
    with pytest.raises(RuntimeError, match="complete"):
        trial.choice()


def test_cancellation_prevents_later_version_reads_and_dispatch() -> None:
    host = Host()
    cancel = False

    def read() -> str:
        if cancel:
            trial.cancel()
        return host.current()

    trial = _trial(host, current_version=read)
    cancel = True
    with pytest.raises(Cancelled):
        trial.run()
    reads = host.reads
    with pytest.raises(Cancelled):
        trial.choice()
    assert not host.calls and host.reads == reads


def test_durable_replay_cannot_weaken_or_replace_the_guard(tmp_path: Path) -> None:
    host = Host()
    options = dict(profile=RSI.open(tmp_path), run_id="bench", case_key=b"k" * 32)
    guarded = _trial(host, **options)
    original = guarded.run()
    replay = _trial(host, **options)
    assert replay.run().result == original.result
    for other in (None, lambda: host.declared):
        changed = _trial(host, current_version=other, **options)
        assert guarded.plan["revision"] != changed.plan["revision"]
        with pytest.raises(ValueError, match="revision"):
            changed.run()
    host.deployed = None
    with pytest.raises(LookupError, match="unavailable"):
        replay.run()
    assert len(host.calls) == 12


def test_local_reads_outside_pilot_gates_ledger_locks_and_data_transactions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Host()
    connections: list[sqlite3.Connection] = []
    connect = journal._connection
    lock_depth = 0
    observed_profile = False
    trial: Trial | None = None
    pilot: PilotStudy | None = None

    @contextmanager
    def track(*args: Any, **kw: Any) -> Iterator[sqlite3.Connection]:
        with connect(*args, **kw) as db:
            connections.append(db)
            try:
                yield db
            finally:
                connections.remove(db)

    class LedgerLock:
        def __init__(self) -> None:
            self.lock = threading.RLock()

        def __enter__(self):
            nonlocal lock_depth
            self.lock.acquire()
            lock_depth += 1

        def __exit__(self, *exc):
            nonlocal lock_depth
            lock_depth -= 1
            self.lock.release()

    def read() -> str:
        nonlocal observed_profile
        observed_profile |= bool(connections)
        assert not any(db.in_transaction for db in connections)
        assert lock_depth == 0
        assert trial is None or not trial._attempt.gate.locked()
        assert pilot is None or not pilot._state.gate.locked()
        return host.current()

    monkeypatch.setattr(journal, "_connection", track)
    monkeypatch.setattr(ledger_module, "RLock", LedgerLock)
    trial = _trial(
        host,
        current_version=read,
        profile=RSI.open(tmp_path),
        case_key=b"k" * 32,
        run_id="bench",
    )
    proposal = Pilot(
        TrialEstimate(trial, next_cost=2), cost=1, cases=_rows(10, 4), setting={"width": 1}
    )
    pilot = prepare_pilot(_activity(), [proposal], available=10, maximum_calls=20, unit="work")
    decision = pilot.run()
    assert observed_profile and len(host.calls) == 8
    assert decision.run().config == {"width": 1} and len(host.calls) == 20
