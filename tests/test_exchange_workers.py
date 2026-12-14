"""A logical trial should not repeat a known, completed measurement after a restart."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest

from librsi.identity import canonical_json, digest
from librsi.resources import Budget, Ledger
from librsi.search import Integer, SearchSession, search


def request(path: Path, **overrides: Any) -> dict[str, Any]:
    return {
        "space": {"x": Integer(0, 7)},
        "strategy": "exhaustive",
        "max_trials": 6,
        "problem_id": "recovery-λ-v1",
        "checkpoint": path,
        "workers": 3,
        **overrides,
    }


def complete(point):
    return (point["x"],)


@pytest.mark.parametrize(("failures", "width"), [({0}, 1), ({1}, 3), ({0, 2}, 2)])
def test_recover_only_missing_work_and_keep_the_issued_history(
    tmp_path: Path, failures: set[int], width: int
) -> None:
    path = tmp_path / "search"
    meeting = Barrier(3, timeout=5)
    ledger = Ledger(Budget(evaluations=6))
    calls = []

    def measure(config):
        x = config["x"]
        calls.append(x)
        if len(calls) <= 3:
            meeting.wait()
            if x in failures:
                raise TimeoutError(f"failure {x}")
        return complete(config)

    with pytest.raises(TimeoutError, match=f"failure {min(failures)}"):
        search(**request(path), evaluate=measure, ledger=ledger)
    assert sorted(calls) == [0, 1, 2] and ledger.usage["evaluations"] == 3
    data = json.loads(path.read_text())["data"]
    assert len(data["trials"]) == min(failures)
    recovered = Ledger.resume(ledger.checkpoint())
    result = search(**request(path, workers=width), evaluate=measure, ledger=recovered)
    assert Counter(calls) == Counter([*range(6), *failures])
    assert recovered.usage["evaluations"] == 6
    assert [t.config["x"] for t in result.trials] == list(range(6))
    assert [t.reward for t in result.trials] == pytest.approx([0, 1, 1 / 2, 1 / 3, 1 / 4, 1 / 5])
    # The first batch was proposed without seeing any of its results. Worker
    # width may change decisions in later batches.
    assert [t.forecast["observations"] for t in result.trials[:3]] == [0] * 3
    if width == 3:
        ordinary = search(
            **request(tmp_path / "control"), evaluate=complete, ledger=Ledger(Budget(evaluations=6))
        )
        assert result.root == ordinary.root
    saved = json.loads(path.read_text())
    assert saved["data"]["outstanding"] == []
    assert path.read_text() == canonical_json(
        {"data": saved["data"], "root": digest(saved["data"])}
    )


@pytest.mark.parametrize("bad", [(float("inf"),), (1, 2), (), None])
def test_bad_scores_leave_other_workers_recoverable(tmp_path: Path, bad: Any) -> None:
    path = tmp_path / "bad"
    ledger = Ledger(Budget(evaluations=3))
    options = request(path, max_trials=3)
    with pytest.raises((ValueError, TypeError)):
        search(**options, evaluate=lambda p: bad if p["x"] == 1 else complete(p), ledger=ledger)

    visits = []

    def corrected(config):
        visits.append(config["x"])
        return complete(config)

    result = search(**options, evaluate=corrected, ledger=Ledger.resume(ledger.checkpoint()))
    assert visits == [1] and len(result.trials) == 3
    assert result.best is not None and result.best.scores == (2.0,)


def test_manual_resume_and_receipt_binding(tmp_path: Path) -> None:
    path = tmp_path / "manual"
    ledger = Ledger(Budget(evaluations=3))
    options = request(path, max_trials=3)

    def once(config):
        if config["x"] == 0:
            raise KeyboardInterrupt
        return complete(config)

    with pytest.raises(KeyboardInterrupt):
        search(**options, evaluate=once, ledger=ledger)
    original = path.read_text()
    data = json.loads(original)["data"]
    first, second, third = data["outstanding"]
    assert "answer" not in first
    options.pop("workers")
    second["answer"], third["answer"] = third["answer"], second["answer"]
    path.write_text(canonical_json({"data": data, "root": digest(data)}))
    with pytest.raises(ValueError, match="buffered"):
        SearchSession(**options, ledger=ledger)
    path.write_text(original)
    session = SearchSession(**options, ledger=Ledger.resume(ledger.checkpoint()))
    ticket = session.ask()
    assert ticket and ticket.config["x"] == 0
    assert session.ask() is None
    session.tell(ticket, (0,))
    assert session.ask() is None
    assert [t.scores for t in session.result().trials] == [(0,), (1,), (2,)]
    assert session.ledger.usage["evaluations"] == 3


def test_resume_discards_only_an_inconsistent_pending_shape(tmp_path: Path) -> None:
    path = tmp_path / "dimensions"
    options = request(path, max_trials=3)
    ledger = Ledger(Budget(evaluations=3))

    def partial(point):
        if point["x"] == 0:
            raise TimeoutError
        return (1, 2) if point["x"] == 1 else complete(point)

    with pytest.raises(TimeoutError):
        search(**options, evaluate=partial, ledger=ledger)
    visits = []

    def corrected(point):
        visits.append(point["x"])
        return complete(point)

    with pytest.raises(ValueError, match="dimension"):
        search(**options, evaluate=corrected, ledger=ledger)
    assert visits == [0]
    result = search(**options, evaluate=corrected, ledger=ledger)
    assert visits == [0, 1] and ledger.usage["evaluations"] == 3
    assert [t.scores for t in result.trials] == [(0,), (1,), (2,)]
