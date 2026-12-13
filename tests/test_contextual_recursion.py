"""Downstream evidence, retained failures and conservative recursive admission."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.contextual import ReuseEconomics, optimize_contextual
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.recursion import SelectorProblem, evaluate_selector
from librsi.resources import Budget, Cancelled, Ledger
from librsi.search import Space, search, selector_defaults
from librsi.strategy_memory import SelectorRevision, StrategyMemory

_SPACE = Space({"x": list(range(64))})
_COSTS = ReuseEconomics(uses_per_period=200, periods=2, value_per_unit=1, cost_per_evaluation=1)
_SPLITS = (range(2), range(2, 5), range(5, 8))


def _ledger(count: int = 100) -> Ledger:
    return Ledger(Budget(evaluations=count))


def _problem(
    index: int, *, prefix: str = "test", mode: str = "corner", calls: list[int] | None = None
) -> SelectorProblem:
    def evaluate(point):
        if calls is not None:
            calls.append(index)
        if mode == "failure":
            raise RuntimeError("private target details")
        return (float(mode == "corner" and point["x"] == 0),)

    return SelectorProblem(f"{prefix}-{index}", _SPACE, evaluate, (0.0,), 3, seed=index)


def _tasks(calls: list[int] | None = None, moods: dict[int, str] | None = None):
    return tuple(
        tuple(_problem(i, calls=calls, mode=(moods or {}).get(i, "corner")) for i in group)
        for group in _SPLITS
    )


def _learn(
    ledger: Ledger | None = None,
    *,
    count: int = 4,
    native_family: str = "",
    target: int = 0,
    limit: int = 1,
) -> tuple[SelectorRevision, ...]:
    """Grid finds a narrow corner. Each failed random attempt is also charged."""
    memory = StrategyMemory()
    owner = ledger if ledger is not None else _ledger()
    for strategy in ("grid", "random"):
        for i in range(count):
            task = _problem(i, prefix=strategy)
            result = search(
                task.space,
                task.evaluate,
                ledger=owner,
                seed=task.seed,
                max_trials=task.trials,
                baseline=task.baseline,
                strategy=strategy,
            )
            assert result.best and result.best.scores == (float(strategy == "grid"),)
            memory.observe(task, result.trials, selector=result.selector)
    proposals = memory.propose(_problem(target), limit=limit, native_family=native_family)
    assert len(proposals) == limit
    return proposals


def test_contextual_qualification() -> None:
    calls: list[int] = []
    owner = _ledger(24 + 48 + 5)
    proposals = _learn(owner, native_family="customer")
    assert owner.usage["evaluations"] == 24
    (revision,) = proposals
    registry = EvidenceLedger()
    result = optimize_contextual(
        *_tasks(calls),
        proposals=proposals,
        ledger=owner,
        economics=_COSTS,
        reserve_evaluations=5,
        native_family="customer",
        evidence=registry,
    )
    assert result.qualified and result.stop_reason == "qualified"
    assert result.revision == revision and result.selector == revision.selector
    assert result.cost == result.effort_cost == result.forecast["required_evaluations"] == 48
    assert owner.usage["evaluations"] == 72 and owner.remaining_evaluations == 5
    assert result.forecast["source"] == "history" and result.forecast["expected_net"] > 0
    assert result.forecast["estimates"][0]["support"] == 4
    assert set(result.plan["training_ids"]) == {
        f"{s}-{i}" for s in ("grid", "random") for i in range(4)
    }
    assert calls == [i for group in _SPLITS for _ in range(2) for i in group for _ in range(3)]
    for gate in (result.qualification, result.confirmation):
        assert gate and gate["accepted"]
        assert gate["effect"]["n"] == gate["effect"]["wins"] == 3
        assert gate["effect"]["lower"] == gate["effect"]["upper"] == 1
        assert gate["effect"]["alpha"] == 0.025
        baseline = gate["observations"][digest(selector_defaults())]
        revised = gate["observations"][revision.root]
        for before, after in zip(baseline, revised, strict=True):
            assert before["seed"] == after["seed"]
            assert before["cost"] == after["cost"] == before["maximum"] == 3
            assert before["utility"] == 0 and after["utility"] == 1
    assert result.cumulative_gain == 1
    assert digest(json.loads(json.dumps(result.to_dict()))) == result.root
    assert len(registry.exposures) == 3
    assert EvidenceLedger.from_dict(result.evidence).exposures == registry.exposures
    assert len(set(x.stage for x in registry.exposures)) == 3
    # A fresh caller may spend the reserved funds on its own target.
    owner.charge(evaluations=5)
    assert not owner.remaining_evaluations


def test_contextual_economics() -> None:
    calls: list[int] = []
    tasks = _tasks(calls)
    proposals = _learn()
    owner = _ledger()
    costs = replace(
        _COSTS, uses_per_period=100, prior_gain=1, discount_rate=0.1, risk=0.25, fixed_cost=2
    )
    result = optimize_contextual(*tasks, proposals=proposals, ledger=owner, economics=costs)
    expected = 100 / 1.1 + 100 / 1.1**2
    assert result.qualified and result.forecast["source"] == "explicit-prior"
    assert result.forecast["discounted_uses"] == pytest.approx(expected)
    assert result.forecast["benefit"] == pytest.approx(0.75 * expected)
    assert result.forecast["expected_net"] == pytest.approx(0.75 * expected - 50)
    assert result.effort_cost == 50 and result.cost == 48
    assert costs.benefit(-1) == pytest.approx(-expected)
    calls.clear()
    scarce = _learn(count=2)
    for economics, items, reason in [
        (None, proposals, "missing-economics"),
        (_COSTS, (), "no-proposals"),
        (replace(costs, risk=1), proposals, "not-worthwhile"),
        (replace(costs, uses_per_period=0), proposals, "not-worthwhile"),
        (replace(costs, prior_gain=-1), proposals, "not-worthwhile"),
        (replace(_COSTS, uses_per_period=48, periods=1, prior_gain=1), proposals, "not-worthwhile"),
        (_COSTS, scarce, "insufficient-support"),
    ]:
        rejected = optimize_contextual(*tasks, proposals=items, ledger=owner, economics=economics)
        assert rejected.stop_reason == reason
        assert not rejected.qualified and rejected.cumulative_gain == 0
        assert rejected.selector == selector_defaults()
        assert rejected.development is rejected.confirmation is None
        assert rejected.cost == rejected.effort_cost == 0 and not rejected.evidence["exposures"]
    assert not calls and owner.usage["evaluations"] == 48
    tied = optimize_contextual(
        *tasks,
        proposals=proposals,
        ledger=owner,
        economics=ReuseEconomics(3, 1, 0.1, 0.0025, fixed_cost=0.18, prior_gain=1),
    )
    assert tied.forecast["expected_net"] == 0 and not tied.cost and not calls
    prior = optimize_contextual(*tasks, proposals=scarce, ledger=owner, economics=costs)
    assert prior.forecast["source"] == "explicit-prior" and prior.cost > 0


def test_freeze_one_finalist_before_opening_two_independent_panels() -> None:
    revisions = _learn(limit=3)
    on_record = _ledger()
    calls: list[int] = []

    def score(point):
        # A journaled host may checkpoint completed work before every evaluation.
        calls.append(int(Ledger.resume(on_record.checkpoint()).usage["evaluations"]))
        return (float(point["x"] == 0),)

    train, qualification, confirmation = _tasks()
    result = optimize_contextual(
        (replace(train[0], evaluate=score), train[1]),
        qualification,
        confirmation,
        proposals=revisions,
        ledger=on_record,
        economics=_COSTS,
    )
    assert result.qualified and len(calls) == 12
    assert result.cost == 24 + 18 + 18
    assert result.development and len(result.development["observations"]) == 4
    assert result.revision is not None and result.revision in revisions
    for gate in (result.qualification, result.confirmation):
        assert gate and set(gate["observations"]) == {
            result.revision.root,
            digest(selector_defaults()),
        }
    reduced = optimize_contextual(
        train,
        qualification,
        confirmation,
        proposals=revisions,
        ledger=_ledger(),
        economics=replace(_COSTS, uses_per_period=54, periods=1),
    )
    assert len(reduced.forecast["eligible"]) == 1 and reduced.cost == 48
    uncertain = replace(revisions[0], variance=1)
    weak = optimize_contextual(
        train,
        qualification,
        confirmation,
        proposals=(uncertain,),
        ledger=_ledger(),
        economics=_COSTS,
    )
    assert weak.forecast["estimates"][0]["lower"] < 0
    assert weak.stop_reason == "not-worthwhile" and not weak.cost


def test_contextual_isolation() -> None:
    calls: list[int] = []
    train, qualify, confirm = _tasks(calls)
    proposals = _learn()
    ledger = _ledger()
    options: dict[str, Any] = {"proposals": proposals, "ledger": ledger, "economics": _COSTS}
    with pytest.raises(ValueError, match="disjoint"):
        optimize_contextual(train, qualify, confirm + train, **options)
    with pytest.raises(ValueError, match="disjoint"):
        optimize_contextual(train, qualify, confirm + (train[0].lift(2),), **options)
    with pytest.raises(ValueError, match="training identities"):
        optimize_contextual(train, qualify, confirm + (_problem(0, prefix="random"),), **options)
    with pytest.raises(ValueError, match="generation"):
        optimize_contextual(train, qualify, confirm, **{**options, "proposals": _learn(target=6)})
    assert not calls and ledger.usage["evaluations"] == 0
    changes: list[tuple[dict[str, Any], str]] = [
        ({"initial": {"exploration": 2}}, "stale-revision"),
        ({"native_family": "different"}, "incompatible-context"),
        ({"version": "other"}, "incompatible-context"),
        ({"family": "unrelated"}, "incompatible-context"),
        ({"reserve_evaluations": 53}, "insufficient-budget"),
    ]
    for kwargs, expected in changes:
        skipped = optimize_contextual(train, qualify, confirm, **options, **kwargs)
        assert skipped.stop_reason == expected and not skipped.cost
    assert (
        optimize_contextual(train[:1], qualify, confirm, **options).stop_reason
        == "insufficient-tasks"
    )
    assert not calls
    incumbent = replace(proposals[0], selector=proposals[0].initial)
    assert (
        optimize_contextual(
            train, qualify, confirm, **{**options, "proposals": (incumbent,)}
        ).stop_reason
        == "no-proposals"
    )
    result = optimize_contextual(train, qualify, confirm, **options)
    count = len(calls)
    previous = EvidenceLedger.from_dict(json.loads(json.dumps(result.evidence.to_dict())))
    with pytest.raises(ValueError, match="previously reserved"):
        optimize_contextual(train, qualify, confirm, evidence=previous, **options)
    assert len(calls) == count and ledger.usage["evaluations"] == 48
    fresh = tuple(
        tuple(replace(task, name="next-" + task.name) for task in group)
        for group in (train, qualify, confirm)
    )
    assert optimize_contextual(*fresh, evidence=previous, **options).qualified
    prior_labels = EvidenceLedger()
    prior_labels.reserve("other-qualification", ["grid-0"], protected=True)
    with pytest.raises(ValueError, match="previously reserved"):
        optimize_contextual(*fresh, evidence=prior_labels, **options)


@pytest.mark.parametrize(
    ("moods", "reason", "expected_cost", "opened"),
    [
        ({0: "flat", 1: "flat"}, "no-development-gain", 12, 1),
        ({2: "flat", 3: "flat", 4: "flat"}, "qualification-failed", 30, 2),
        ({2: "flat"}, "qualification-failed", 30, 2),
        ({5: "flat", 6: "flat", 7: "flat"}, "confirmation-failed", 48, 3),
    ],
)
def test_rejection_never_uses_a_holdout_to_select_an_alternative(
    moods: dict[int, str],
    reason: str,
    expected_cost: int,
    opened: int,
) -> None:
    calls: list[int] = []
    proposals = _learn()
    result = optimize_contextual(
        *_tasks(calls, moods), proposals=proposals * 2, ledger=_ledger(), economics=_COSTS
    )
    assert result.stop_reason == reason and result.selector == selector_defaults()
    assert not result.qualified and not result.cumulative_gain
    assert (
        len(calls) == result.cost == expected_cost and len(result.evidence["exposures"]) == opened
    )
    if opened < 3:
        assert result.confirmation is None and max(calls) < 5
    if opened == 1:
        assert result.qualification is None and max(calls) < 2
    if moods == {2: "flat"}:
        assert result.qualification and result.qualification["effect"]["mean"] > 0
        assert result.qualification["effect"]["lower"] < 0


@pytest.mark.parametrize(("task", "expected"), [(0, 1), (2, 13), (5, 31)])
def test_failed_attempts_consume_their_share_and_close_the_study(task: int, expected: int) -> None:
    calls: list[int] = []
    ledger = _ledger(53)
    result = optimize_contextual(
        *_tasks(calls, {task: "failure"}),
        proposals=_learn(),
        ledger=ledger,
        economics=replace(_COSTS, fixed_cost=4),
        reserve_evaluations=5,
    )
    assert not result.qualified and result.stop_reason == "evaluation-failed"
    assert result.failure and result.failure["error"] == "RuntimeError"
    assert result.failure["cost"] == 1 and result.failure["task"] == f"test-{task}"
    assert result.cost == expected == len(calls) == ledger.usage["evaluations"]
    assert result.effort_cost == 4 + expected
    assert ledger.remaining_evaluations == 53 - expected
    assert "private target" not in json.dumps(result.to_dict())


def test_cancellation_and_invalid_studies() -> None:
    proposals = _learn()
    owner = _ledger(80)
    tasks = _tasks()
    invalid: list[dict[str, Any]] = [
        {"alpha": 1},
        {"minimum_gain": -1},
        {"reserve_evaluations": True},
        {"economics": {}},
        {"native_family": " invalid"},
        {"proposals": [{}]},
    ]
    for override in invalid:
        kwargs: dict[str, Any] = {"proposals": proposals, "economics": _COSTS, **override}
        with pytest.raises(ValueError):
            optimize_contextual(*tasks, ledger=owner, **kwargs)
    with pytest.raises(ValueError, match="registered"):
        optimize_contextual([None], tasks[1], tasks[2], proposals=proposals, ledger=owner)  # type: ignore[list-item]
    assert owner.usage["evaluations"] == 0

    def cancel(point):
        owner.cancel()
        return (1.0,)

    with pytest.raises(Cancelled):
        optimize_contextual(
            (replace(tasks[0][0], evaluate=cancel), tasks[0][1]),
            tasks[1],
            tasks[2],
            ledger=owner,
            economics=_COSTS,
            reserve_evaluations=20,
            proposals=proposals,
        )
    assert owner.usage["evaluations"] == 1


def test_native_family_and_lifted_comparison_cost() -> None:
    (revision,) = _learn(native_family="task-v2")
    task = _problem(0)
    assert evaluate_selector(revision.selector, task, ledger=_ledger())["gain"] == 0
    assert (
        evaluate_selector(revision.selector, task, ledger=_ledger(), family="task-v2")["gain"] == 1
    )
    lifted = task.lift(2)
    observed = evaluate_selector(revision.selector, lifted, ledger=_ledger(), family="task-v2")
    assert observed["cost"] == lifted.maximum


@pytest.mark.parametrize(
    "changes",
    [
        {"uses_per_period": True},
        {"periods": 0},
        {"value_per_unit": -1},
        {"cost_per_evaluation": 0},
        {"discount_rate": -1},
        {"risk": 1.1},
        {"fixed_cost": -1},
        {"prior_gain": float("inf")},
    ],
)
def test_invalid_economic_assumptions(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        replace(_COSTS, **changes)
