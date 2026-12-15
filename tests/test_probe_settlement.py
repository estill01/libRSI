"""Price a whole downstream search before comparing it with a shorter expert rule."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.contextual import ContextualStudy, ReuseEconomics, optimize_contextual
from librsi.identity import digest
from librsi.recursion import FixedProbes, SelectorProblem, evaluate_direct, evaluate_selector
from librsi.search import search, selector_defaults
from librsi.strategy_memory import StrategyMemory
from tests.test_contextual_recursion import _SPACE, _ledger, _problem, _tasks

BASE = 5_000_000_000_000_000
EXPERT = FixedProbes(name="expert", source="one-probe/v1", space=_SPACE, configurations=[{"x": 55}])


def _task(
    task: SelectorProblem, challenger: float, expert: float, price: float, baseline: float = 0
) -> SelectorProblem:
    def score(point):
        return ({0: challenger, 55: expert}.get(point["x"], 0),)

    return replace(task, evaluate=score, cost_weight=price, baseline=(baseline,))


def _history(price: float, *, extra_calls: bool = False) -> StrategyMemory:
    memory = StrategyMemory()
    account = _ledger(32 if extra_calls else 24)
    for method in ("grid", "random"):
        for index in range(4):
            task = _task(_problem(index, prefix=method), 10, 0, price)
            if extra_calls:
                # Grid improves twice and incurs two additional paid attempts.
                task = replace(task, evaluate=lambda p: ({0: 1, 1: BASE + 2}.get(p["x"], BASE),))
            result = search(
                task.space,
                task.evaluate,
                ledger=account,
                baseline=task.baseline,
                seed=task.seed,
                strategy=method,
                max_trials=task.trials,
            )
            extra = 2 if extra_calls and method == "grid" else 0
            if extra:
                account.charge(evaluations=extra)
            memory.observe(task, result.trials, cost=3 + extra)
    assert memory.total_cost == (32 if extra_calls else 24) and not account.remaining_evaluations
    return memory


def _proposal(price: float):
    return _history(price).propose(_task(_problem(0), 10, 0, price), limit=1)


def _study(
    stages: list[tuple[float, float]],
    *,
    price: float = 0.10,
    baseline: float = 0,
    uses: int = 60,
    minimum: float = 0,
    prior: float = 1,
) -> ContextualStudy:
    panels = [
        tuple(_task(p, challenger, expert, price, baseline) for p in panel)
        for (challenger, expert), panel in zip(stages, _tasks(), strict=True)
    ]
    terms = ReuseEconomics(uses, 1, 1, price, prior_gain=prior)
    account = _ledger(56)
    report = optimize_contextual(
        *panels,
        proposals=_proposal(price),
        ledger=account,
        economics=terms,
        direct_controls=(EXPERT,),
        minimum_gain=minimum,
    )
    assert account.usage["evaluations"] == report.cost
    assert digest(json.loads(json.dumps(report.to_dict()))) == report.root
    return report


@pytest.mark.parametrize(
    ("stage", "reason", "cost"),
    [(0, "direct-control", 14), (1, "qualification-failed", 35), (2, "confirmation-failed", 56)],
)
def test_equal_net_value_stops_at_the_first_tied_gate(stage: int, reason: str, cost: int) -> None:
    stages = [(1.0, 0.35)] * 3
    # 0.55 - three 0.10 payments = 0.35 - one 0.10 payment = 0.25.
    stages[stage] = (0.55, 0.35)
    report = _study(stages)
    assert report.stop_reason == reason and not report.qualified and report.cost == cost
    assert report.selector == selector_defaults()
    if stage == 0:
        assert report.development and report.development["direct_means"]["expert"] == 0
        assert report.qualification is None
    else:
        gate = report.qualification if stage == 1 else report.confirmation
        assert gate and gate["effects"]["expert"]["ties"] == 3
        assert gate["effects"]["expert"]["lower"] == 0 and "repayment" not in gate


@pytest.mark.parametrize(("uses", "net", "qualified"), [(60, -10.24, False), (80, 0.16, True)])
def test_below_integer_cutoff_still_preserves_recurring_costs(
    uses: int,
    net: float,
    qualified: bool,
) -> None:
    # The finalist buys two extra probes to gain two units. The independently
    # rounded displays of the arm utilities differ by one whole unit.
    report = _study([(BASE + 2, BASE)] * 3, price=0.74, uses=uses)
    assert report.cost == 56 and report.qualified is qualified
    assert report.stop_reason == ("qualified" if qualified else "unrecovered-cost")
    assert report.development and report.development["direct_means"]["expert"] == 0.52
    for gate in (report.qualification, report.confirmation):
        assert gate and gate["accepted"] and gate["effects"]["expert"]["lower"] == 0.52
        sample = gate["observations"][EXPERT.root][0]
        assert Fraction(*sample["ratios"]["utility"]) == BASE - Fraction(74, 100)
    assert report.confirmation
    bill = report.confirmation["repayment"]
    assert bill["gain_lower"] == 0.52 and bill["effort"] == 41.44 and bill["net"] == net
    assert bill["benefit"] == float(uses * Fraction(52, 100))


def test_exact_threshold_and_small_nonzero_reference_apply_to_both_rules() -> None:
    # The submitted values give 0.50 - 0.15 - 0.30 = 0.05 and
    # 0.30 - 0.15 - 0.10 = 0.05.
    row = _task(_problem(0), 0.5, 0.3, 0.1, 0.15)
    fixed = FixedProbes(
        name="three", source="v1", space=_SPACE, configurations=[{"x": i} for i in range(3)]
    )
    assert evaluate_direct(EXPERT, row, ledger=_ledger())["utility"] == 0.05
    assert evaluate_direct(fixed, row, ledger=_ledger())["utility"] == 0.05
    candidate = _proposal(0.1)[0].selector
    assert evaluate_selector(candidate, row, ledger=_ledger())["utility"] == 0.05
    tied = _study([(0.55, 0.3)] * 3, minimum=0.05)
    assert tied.stop_reason == "direct-control" and tied.cost == 14


def test_exact_forecast_can_decline_before_opening_development() -> None:
    # The two extra historical attempts leave 0.52 headroom per task.
    memory = _history(0.74, extra_calls=True)
    restored = StrategyMemory.from_dict(json.loads(json.dumps(memory.to_dict())))
    panels = [tuple(_task(task, BASE + 2, BASE, 0.74) for task in panel) for panel in _tasks()]
    proposal = restored.propose(panels[0][0], limit=1)
    assert proposal[0].expected_gain == 0.52 and proposal[0].variance == 0
    report = optimize_contextual(
        *panels,
        proposals=proposal,
        ledger=_ledger(),
        economics=ReuseEconomics(60, 1, 1, 0.74),
        direct_controls=(EXPERT,),
    )
    assert not report.cost and report.stop_reason == "not-worthwhile"
    assert report.forecast["expected_net"] == -10.24 and not report.development
