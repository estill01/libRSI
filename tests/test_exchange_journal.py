"""Autonomous checkpoint compatibility and physical invoice recovery."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from librsi import identity
from librsi.autonomous import RSI, journal
from librsi.identity import canonical_json, digest
from tests.test_autonomous import parameters


def test_each_checkpoint_encodes_once_and_retains_legacy_body_and_root(tmp_path: Path) -> None:
    save = journal.Journal.save
    committed: set[int] = set()

    def verify(run: journal.Journal) -> None:
        encoded = []

        def trace(data: Any) -> str:
            text = canonical_json(data)
            if data is run.state:
                encoded.append(text)
            return text

        # Count both direct encoding and any second pass inside identity.digest.
        with (
            patch.object(journal, "canonical_json", trace),
            patch.object(identity, "canonical_json", trace),
        ):
            save(run)
        # A separate connection sees only completed transactions.
        with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as reader:
            body, root = reader.execute("SELECT body,root FROM runs").fetchone()
            committed.add(reader.execute("SELECT COUNT(*) FROM measurements").fetchone()[0])
        assert encoded == [body]
        assert (body, root) == (canonical_json(run.state), digest(run.state))

    with patch.object(journal.Journal, "save", verify):
        result = RSI.open(tmp_path).improve(run_id='résumé-"λ"', **parameters())
    assert committed == set(range(int(result.resource_usage["compute_units"]) + 1))


def _previous_writer(run: journal.Journal) -> None:
    """Write an actual interruption checkpoint with the original digest calculation."""
    run.state["ledger"] = run.ledger.checkpoint()
    run.state["evidence"] = run.evidence.to_dict()
    run.db.execute(
        "INSERT INTO runs VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,root=excluded.root",
        (run.run_id, run.name, canonical_json(run.state), digest(run.state)),
    )
    run.db.commit()


@pytest.mark.parametrize("writer", [_previous_writer, journal.Journal.save])
def test_qualification_restart_preserves_attempts_and_invoices(tmp_path: Path, writer) -> None:
    calls = []

    def measure(config, case, *, ledger):
        point = (config["delta"], case)
        calls.append(point)
        ledger.charge(model_calls=1, cost_usd=0.125)
        if point == (0, 12) and calls.count(point) == 1:
            raise KeyboardInterrupt
        return {"loss": abs(config["delta"] - 2) + case, "memory": 1}

    args = {**parameters(), "evaluator": measure}
    with patch.object(journal.Journal, "save", writer), pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    assert not RSI.open(tmp_path).history()
    result = RSI.open(tmp_path).improve(**args)
    assert RSI.open(tmp_path).improve(**args) == result
    assert result.disposition == "qualified" and result.resource_usage["evaluations"] == 6
    assert len(set(calls)) == 12 and calls.count((0, 12)) == 2
    assert (
        result.resource_usage["compute_units"]
        == result.resource_usage["model_calls"]
        == len(calls)
        == 13
    )
    assert result.resource_usage["cost_usd"] == 13 * 0.125
