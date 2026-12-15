"""Optional compact native checkpoints preserve the full evidence commitment."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from benchmarks.journal import compare
from librsi.autonomous import RSI, Budget, Target, UnresolvedMeasurement, journal
from librsi.experimental import EvidenceLedger
from librsi.identity import canonical_json, digest
from librsi.resources import Ledger
from tests.test_measurement_issuance import _BILL, _calls, _interrupt, _state


def _cases(calls: list[int]) -> dict[str, Any]:
    def evaluate(config, case):
        calls.append(case)
        if len(calls) in (2, 7):
            raise KeyboardInterrupt
        return {"loss": 1 - config["x"]}

    return dict(
        target=Target("sensor", {"x": 0}, {"x": [0, 1]}),
        evaluator=evaluate,
        development_cases=[0, 1],
        qualification_cases=[2, 3],
        budget=Budget(evaluations=4, compute_units=10),
        objective="minimize loss",
        search="grid",
        transfer=False,
        run_id="reprise-λ",
    )


def _replace(path: Path, state: dict[str, Any]) -> None:
    with closing(sqlite3.connect(path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE runs SET body=?,root=?", (canonical_json(state), digest(state)))


@pytest.mark.parametrize("first", [True, False])
def test_mixed_checkpoint_writers_verify_each_root_and_publish_full_evidence(
    tmp_path: Path, first: bool
) -> None:
    calls: list[int] = []
    args = _cases(calls)
    save = journal.Journal.save

    def verify(run: journal.Journal) -> None:
        save(run)
        with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as reader:
            raw, root = reader.execute("SELECT body,root FROM runs").fetchone()
        assert raw == canonical_json(run.state) and root == digest(run.state)
        state = json.loads(raw)
        evidence = state["evidence"]
        full = run.evidence.to_dict()
        assert evidence["root"] == full["root"]
        if compact and "result" not in state:
            assert evidence["version"] == 2 and "splits" not in evidence
            # A legacy reader sees an unsupported version, even after a
            # Python-level interruption with fully known resource charges.
            with pytest.raises(ValueError, match="version or digest"):
                EvidenceLedger.from_dict(evidence)
            evidence = {**evidence, "version": 1, "splits": full["splits"]}
        assert EvidenceLedger.from_dict(evidence) == run.evidence

    with patch.object(journal.Journal, "save", verify):
        for compact in (first, not first):
            with pytest.raises(KeyboardInterrupt):
                RSI.open(tmp_path, compact_checkpoints=compact).improve(**args)
            assert not RSI.open(tmp_path).history()
        compact = first
        result = RSI.open(tmp_path, compact_checkpoints=compact).improve(**args)
    assert _state(tmp_path, 8)["evidence"]["version"] == 1
    assert RSI.open(tmp_path).improve(**args) == result
    assert RSI.open(tmp_path, compact_checkpoints=True).improve(**args) == result
    assert result.disposition == "qualified"
    assert result.resource_usage["compute_units"] == len(calls) == 10


@pytest.mark.parametrize("damage", ["root", "exposure", "field", "version", "request", "result"])
def test_compact_checkpoint_rejects_inconsistent_evidence_before_more_work(
    tmp_path: Path, damage: str
) -> None:
    calls: list[int] = []
    args = _cases(calls)
    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path, compact_checkpoints=True).improve(**args)
    state = _state(tmp_path, 1)
    evidence = state["evidence"]
    if damage == "root":
        evidence["root"] = "0" * 64
    elif damage == "exposure":
        evidence["exposures"].clear()
    elif damage == "field":
        evidence["splits"] = {}
    elif damage == "version":
        evidence["version"] = 2.0
    elif damage == "result":
        state["result"] = {"disposition": "qualified"}
    else:
        state["request"]["seed"] += 1
    _replace(tmp_path, state)
    if damage == "result":
        with pytest.raises(ValueError, match="evidence"):
            RSI.open(tmp_path).history()
    with pytest.raises(ValueError, match="evidence"):
        RSI.open(tmp_path).improve(**args)
    assert len(calls) == 2


def test_compact_preserves_older_split_descriptors_absent_from_request(tmp_path: Path) -> None:
    calls: list[int] = []
    args = _cases(calls)
    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    state = _state(tmp_path, 1)
    earlier = EvidenceLedger.from_dict(state["evidence"])
    earlier.reserve("other", [10, 11])
    state["evidence"] = earlier.to_dict()
    _replace(tmp_path, state)
    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path, compact_checkpoints=True).improve(**args)
    saved = _state(tmp_path, 5)["evidence"]
    assert saved["version"] == 1 and "other" in saved["splits"]
    assert RSI.open(tmp_path).improve(**args).disposition == "qualified"


def test_compact_crash_validates_nested_bill_and_settles_with_default_reader(
    tmp_path: Path,
) -> None:
    args = _interrupt(tmp_path, compact=True)
    state = _state(tmp_path, 2)
    client = RSI.open(tmp_path)
    with pytest.raises(UnresolvedMeasurement) as interrupted:
        client.improve(**args)
    assert state["evidence"]["version"] == 2
    pending = interrupted.value

    def settle():
        client.reconcile_measurement(
            args["target"],
            pending.run_id,
            operation_id=pending.operation_id,
            additional_usage=_BILL,
        )

    broken = _state(tmp_path, 2)
    broken["ledger"]["checkpoint"]["digest"] = "0" * 64
    _replace(tmp_path, broken)
    with pytest.raises(ValueError, match="resource checkpoint"):
        settle()
    assert _calls(tmp_path) == 3
    _replace(tmp_path, state)
    settle()
    settle()
    paid = _state(tmp_path, 2)
    assert paid["evidence"] == state["evidence"]
    assert Ledger.resume(paid["ledger"]).usage["model_calls"] == 3
    result = client.improve(**args)
    assert result.resource_usage["compute_units"] == result.resource_usage["model_calls"] == 9
    assert RSI.open(tmp_path, compact_checkpoints=True).improve(**args) == result
    assert _calls(tmp_path) == 9


def test_compact_is_explicit_and_reduces_logical_bytes(tmp_path: Path) -> None:
    invalid: Any = "false"
    with pytest.raises(TypeError, match="boolean"):
        RSI.open(tmp_path, compact_checkpoints=invalid)
    full, compact = compare(4, 1, compact=True)
    assert full["writer"] == "current" and compact["writer"] == "compact"
    assert full["callbacks"] == compact["callbacks"] == 16
    assert full["checkpoints"] == compact["checkpoints"]
    assert full["evidence_root"] == compact["evidence_root"]
    assert compact["logical_run_bytes"] < full["logical_run_bytes"]
