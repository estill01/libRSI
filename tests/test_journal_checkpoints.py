"""Compatibility, integrity and durability of cached native checkpoints."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from librsi.autonomous import RSI, Budget, Target, journal
from librsi.errors import MeasurementStorageError
from librsi.experimental import EvidenceLedger
from librsi.identity import canonical_json, digest
from librsi.resources import Ledger


def _request(calls: list[tuple[int, int]], *, interrupt: bool = False) -> dict[str, Any]:
    def evaluate(config, case):
        pair = (config["offset"], case["value"])
        calls.append(pair)
        if interrupt and pair == (0, 33) and calls.count(pair) == 1:
            raise KeyboardInterrupt
        return {"loss": 1 - pair[0]}

    def cases(start: int) -> list[dict[str, int]]:
        return [{"id": i, "group": i, "value": i} for i in range(start, start + 32)]

    return dict(
        target=Target("sensor", {"offset": 0}, {"offset": [0, 1]}),
        evaluator=evaluate,
        objective="minimize loss",
        development_cases=cases(0),
        qualification_cases=cases(32),
        group_key="group",
        search="grid",
        transfer=False,
        budget=Budget(evaluations=4, compute_units=129),
        run_id='trial-"λ"',
    )


def _previous_body(run: journal.Journal) -> str:
    run.state["evidence"] = run.evidence.to_dict()
    return canonical_json(run.state)


def test_large_checkpoints_preserve_every_legacy_byte_and_refresh_evidence(tmp_path: Path) -> None:
    save = journal.Journal.save
    export = EvidenceLedger.to_dict
    exports = 0
    roots: set[str] = set()
    counts: set[int] = set()

    def counted(ledger):
        nonlocal exports
        exports += 1
        return export(ledger)

    def verify(run: journal.Journal) -> None:
        with patch.object(EvidenceLedger, "to_dict", counted):
            save(run)
        with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as reader:
            body, root = reader.execute("SELECT body,root FROM runs").fetchone()
            count = reader.execute("SELECT count(*) FROM measurements").fetchone()[0]
        expected = {**run.state, "evidence": export(run.evidence)}
        assert (body, root) == (canonical_json(expected), digest(expected))
        state = json.loads(body)
        assert state["evidence"]["version"] == 1
        document = state["ledger"]
        pending = int("issued_measurement_v1" in document)
        account = Ledger.resume(document.get("checkpoint", document))
        assert count + pending == account.usage["compute_units"]
        counts.add(count)
        roots.add(state["evidence"]["root"])

    with patch.object(journal.Journal, "save", verify):
        result = RSI.open(tmp_path).improve(**_request([]))
    assert result.disposition == "qualified"
    assert counts == set(range(129))
    assert exports == len(roots) == 3  # admission, development, sealed qualification


@pytest.mark.parametrize("previous_first", [True, False])
def test_large_interruption_resumes_across_writers(tmp_path: Path, previous_first: bool) -> None:
    calls: list[tuple[int, int]] = []
    args = _request(calls, interrupt=True)
    current = journal.Journal._body
    first, second = (_previous_body, current) if previous_first else (current, _previous_body)
    with patch.object(journal.Journal, "_body", first), pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    assert not RSI.open(tmp_path).history()
    with patch.object(journal.Journal, "_body", second):
        result = RSI.open(tmp_path).improve(**args)
    assert RSI.open(tmp_path).improve(**args) == result
    assert len(set(calls)) == 128 and calls.count((0, 33)) == 2
    assert result.resource_usage["compute_units"] == len(calls) == 129


def test_large_interrupted_evidence_is_verified_before_reuse(tmp_path: Path) -> None:
    calls: list[tuple[int, int]] = []
    args = _request(calls, interrupt=True)
    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    attempted = len(calls)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        state = json.loads(db.execute("SELECT body FROM runs").fetchone()[0])
        state["evidence"]["exposures"].pop()
        db.execute("UPDATE runs SET body=?,root=?", (canonical_json(state), digest(state)))
    with pytest.raises(ValueError, match="evidence ledger"):
        RSI.open(tmp_path).improve(**args)
    assert len(calls) == attempted


def test_large_checkpoint_failure_rolls_back_sample_and_retains_attempt(tmp_path: Path) -> None:
    calls: list[tuple[int, int]] = []
    args = _request(calls)
    path = tmp_path / "investigations.sqlite"
    with journal.owner(tmp_path, "sensor") as db:
        db.execute("""
            CREATE TRIGGER interrupt BEFORE UPDATE ON runs
            WHEN (SELECT count(*) FROM measurements)=3
            BEGIN SELECT RAISE(ABORT, 'injected write failure'); END
        """)
    with pytest.raises(MeasurementStorageError, match="persist measurement"):
        RSI.open(tmp_path).improve(**args)
    with closing(sqlite3.connect(path)) as reader, reader:
        assert reader.execute("SELECT count(*) FROM measurements").fetchone()[0] == 2
        state = json.loads(reader.execute("SELECT body FROM runs").fetchone()[0])
        assert Ledger.resume(state["ledger"]).usage["compute_units"] == len(calls) == 3
        reader.execute("DROP TRIGGER interrupt")
    result = RSI.open(tmp_path).improve(**args)
    assert result.resource_usage["compute_units"] == len(calls) == 129
    assert calls.count((0, 2)) == 2 and len(set(calls)) == 128
