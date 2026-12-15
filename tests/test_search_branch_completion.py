"""Only a timely, authorized score may enter the search history or its recovery queue."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from librsi.identity import FrozenMap
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import SearchContext, SearchSession, search


@pytest.mark.parametrize(
    ("workers", "persist", "cancel"),
    [(1, False, False), (1, True, True), (2, False, True), (2, True, False)],
)
def test_final_score_from_a_stopped_strategy_is_neither_applied_nor_saved(
    tmp_path: Path,
    workers: int,
    persist: bool,
    cancel: bool,
) -> None:
    now = [0.0]
    ledger = Ledger(Budget(evaluations=2), clock=lambda: now[0])
    branch = ledger.child("grid", Budget(seconds=1))
    path = tmp_path / "checkpoint.json"
    settings: dict[str, Any] = dict(
        space={"x": [0, 1]},
        strategy="grid",
        max_trials=1,
        workers=workers,
        checkpoint=path if persist else None,
        problem_id="late-score-v1",
    )
    calls: list[int] = []

    def evaluate(config: FrozenMap) -> tuple[float]:
        calls.append(config["x"])
        if cancel:
            branch.cancel()
        else:
            now[0] = 1.0
        return (7.0,)

    failure = Cancelled if cancel else BudgetExceeded
    with pytest.raises(failure) as error:
        search(**settings, ledger=ledger, evaluate=evaluate)
    assert type(error.value) is failure
    assert ledger.usage["evaluations"] == 1
    if persist:
        state = json.loads(path.read_bytes())["data"]
        assert state["trials"] == []
        (pending,) = state["outstanding"]
        assert pending["operation_id"] and "answer" not in pending
        restored = Ledger.resume(ledger.checkpoint(), clock=lambda: 0.0)
        with pytest.raises(failure):
            search(**settings, ledger=restored, evaluate=evaluate)
        assert restored.usage["evaluations"] == 1
    assert len(calls) == 1
    ledger.child("other").charge(evaluations=1)
    assert ledger.remaining_evaluations == 0


def test_manual_tell_after_parent_cancellation_does_not_update_portfolio() -> None:
    ledger = Ledger(Budget(evaluations=1))
    session = SearchSession({"x": [0, 1]}, ledger=ledger, strategy="grid")
    ticket = session.ask()
    assert ticket is not None
    before = session.result().root
    ledger.cancel()
    with pytest.raises(Cancelled):
        session.tell(ticket, (12.0,))
    assert not session.result().trials and session.result().root == before
    assert ledger.usage["evaluations"] == 1


def test_previously_saved_peer_answer_survives_later_branch_cancellation(tmp_path: Path) -> None:
    class Fixed:
        def __init__(self, value: int):
            self.value = value

        def propose(self, context: SearchContext) -> dict[str, int]:
            return {"x": self.value}

    path = tmp_path / "paired.json"
    settings: dict[str, Any] = dict(
        space={"x": [0, 1]},
        strategies={"left": Fixed(0), "right": Fixed(1)},
        strategy=("left", "right"),
        max_trials=2,
        workers=2,
        checkpoint=path,
        problem_id="recover-checked-score-v1",
    )
    ledger = Ledger(Budget(evaluations=2))

    def interrupted(point: FrozenMap) -> tuple[float]:
        if point["x"] == 0:
            raise TimeoutError
        return (1.0,)

    with pytest.raises(TimeoutError):
        search(**settings, ledger=ledger, evaluate=interrupted)
    first, second = json.loads(path.read_bytes())["data"]["outstanding"]
    assert first["strategy"] == "left" and "answer" not in first
    assert second["strategy"] == "right" and second["answer"]["scores"] == [1.0]
    ledger.child("right").cancel()
    resumed = Ledger.resume(ledger.checkpoint())
    calls = []

    def complete(point: FrozenMap) -> tuple[float]:
        calls.append(point["x"])
        return (0.0,)

    result = search(**settings, ledger=resumed, evaluate=complete)
    assert calls == [0] and [t.scores for t in result.trials] == [(0.0,), (1.0,)]
    assert resumed.usage["evaluations"] == 2
    with pytest.raises(Cancelled):
        resumed.child("right").check()
