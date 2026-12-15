"""A registered integer solver must honour both native and host filters."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from librsi.identity import FrozenMap
from librsi.resources import Budget, Cancelled, Ledger
from librsi.search import ConstraintStrategy, Integer, SearchContext, SearchSession, Space, search


def test_registered_solver_continues_past_rejected_symbolic_models() -> None:
    calls: list[int] = []
    ledger = Ledger(Budget(evaluations=8))

    def score(config: FrozenMap) -> tuple[int]:
        calls.append(config["x"])
        return (config["x"],)

    outcome = search(
        {"x": Integer(1, 11)},
        score,
        strategy="balance",
        strategies={"balance": ConstraintStrategy(lambda v: v["x"] * 2 <= 14)},
        feasible=lambda config: config["x"] >= 3,
        exclude=[{"x": 4}],
        ledger=ledger,
    )
    assert sorted(calls) == [3, 5, 6, 7]
    assert outcome.best and outcome.best.scores == (7,)
    assert len(outcome.trials) == ledger.usage["evaluations"] == 4


def test_solver_honors_equivalence_across_pending_and_recovered_tickets(tmp_path: Path) -> None:
    ledger = Ledger(Budget(evaluations=5))

    def session() -> SearchSession:
        return SearchSession(
            {"x": Integer(0, 14)},
            ledger=ledger,
            strategy="solver",
            strategies={"solver": ConstraintStrategy(lambda v: v["x"] <= 13)},
            equivalent=lambda config: config["x"] % 4,
            exclude=[{"x": 0}],
            checkpoint=tmp_path / "trials.json",
            problem_id="mod4-v1",
        )

    def ask(run: SearchSession) -> list[Any]:
        tickets = []
        while ticket := run.ask():
            tickets.append(ticket)
        return tickets

    tickets = ask(session())
    assert {p.config["x"] % 4 for p in tickets} == {1, 2, 3}
    assert len(tickets) == ledger.usage["evaluations"] == 3
    reopened = session()
    for ticket in tickets:
        restored = reopened.ask()
        assert restored is not None and restored == ticket
        reopened.tell(restored, (restored.config["x"],))
    assert reopened.ask() is None
    assert len(reopened.result().trials) == ledger.usage["evaluations"] == 3


def test_solver_caps_filter_work_without_retrying_the_symbolic_predicate() -> None:
    checks: list[int] = []
    builds = 0

    def constraint(v: Mapping[str, Any]) -> Any:
        nonlocal builds
        builds += 1
        return v["x"] < 100

    def unsuitable(config: FrozenMap) -> bool:
        checks.append(config["x"])
        return False

    ledger = Ledger(Budget(evaluations=1))
    outcome = search(
        {"x": Integer(1, 100)},
        lambda _: pytest.fail("unexpected paid evaluation"),
        ledger=ledger,
        strategy="local-solver",
        strategies={"local-solver": ConstraintStrategy(constraint, max_models=37)},
        feasible=unsuitable,
    )
    assert outcome.stop_reason == "abstained" and not outcome.trials
    assert len(checks) == len(set(checks)) == 37 and builds == 1
    assert not ledger.usage["evaluations"]
    for invalid in (True, 0, -1, 1.5):
        with pytest.raises(ValueError, match="max_models"):
            ConstraintStrategy(max_models=invalid)  # type: ignore[arg-type]


def test_solver_stops_between_models_on_cancellation() -> None:
    checks: list[int] = []
    ledger = Ledger(Budget(evaluations=1))

    def cancel(config: FrozenMap) -> bool:
        checks.append(config["x"])
        ledger.cancel()
        return False

    with pytest.raises(Cancelled):
        search(
            {"x": Integer(1, 8)},
            lambda _: pytest.fail("unexpected paid evaluation"),
            ledger=ledger,
            strategy="bounded",
            strategies={"bounded": ConstraintStrategy()},
            feasible=cancel,
        )
    assert len(checks) == 1 and not ledger.usage["evaluations"]


def test_solver_provider_can_still_abstain_after_one_proposal() -> None:
    attempts = []

    class Paid(ConstraintStrategy):
        def propose(self, context: SearchContext) -> Mapping[str, Any]:
            attempts.append(context.attempt)
            context.ledger.charge(model_calls=1)
            return {"x": 1}

    ledger = Ledger(Budget(evaluations=3, model_calls=1))
    outcome = search(
        {"x": Integer(1, 8)},
        lambda c: (c["x"],),
        ledger=ledger,
        strategy="paid",
        strategies={"paid": Paid()},
        feasible=lambda c: c["x"] > 1,
    )
    assert not outcome.trials and attempts == [0] and ledger.usage["model_calls"] == 1
    direct = ConstraintStrategy()
    space = Space({"x": Integer(1, 2)})
    pair = [direct.propose(SearchContext(space, (), 42, ledger, 1, attempt=i)) for i in range(3)]
    assert {p["x"] for p in pair if p} == {1, 2} and pair[2] is None
