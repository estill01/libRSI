"""Require a paid comparison with simple policies before reusing a selector."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from examples.strategy_reuse import investigation, populate
from librsi.autonomous import RSI, Budget, ContextualPolicy
from librsi.contextual import optimize_contextual
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.recursion import evaluate_direct
from librsi.resources import Cancelled
from librsi.search import OrderedProbe, Space, search, selector_defaults
from tests.test_contextual_recursion import _COSTS, _learn, _ledger, _problem, _tasks


def test_ordered_probe_follows_the_stronger_end_without_reading_hidden_options():
    for higher, expected in [(1, [1, 5, 2, 3]), (5, [1, 5, 4, 3]), (0, [1, 5, 2, 3])]:
        seen: list[int] = []

        def score(point, target=higher, observed=seen):
            observed.append(point["x"])
            return (float(point["x"] == target),)

        ledger = _ledger(4)
        result = search(
            {"x": list(range(7))},
            score,
            ledger=ledger,
            strategy="probe",
            strategies={"probe": OrderedProbe()},
            max_trials=4,
            exclude=({"x": 6},),
            feasible=lambda row: row["x"] > 0,
        )
        assert seen == expected
        assert len(result.trials) == ledger.usage["evaluations"] == 4


def test_direct_control_stops_after_development_without_reopening_the_panel():
    calls: list[int] = []
    tasks = _tasks(calls)
    learner = _learn()
    owner = _ledger(71)
    policy: dict[str, Any] = dict(proposals=learner, economics=_COSTS, direct_controls=("grid",))
    refused = optimize_contextual(*tasks, ledger=owner, **policy)
    assert refused.stop_reason == "insufficient-budget" and not calls and not refused.cost
    assert refused.forecast["required_evaluations"] == 72
    owner = _ledger(75)
    evidence = EvidenceLedger()
    no = optimize_contextual(
        *tasks, ledger=owner, evidence=evidence, reserve_evaluations=3, **policy
    )
    assert no.plan["schema"] == 2 and no.plan["direct_controls"] == ("grid",)
    assert no.cost == 18 == owner.usage["evaluations"] == len(calls)
    assert owner.remaining_evaluations == 57
    assert no.development is not None
    assert no.development["direct_means"] == {"grid": 0.0, "unchanged": 1.0}
    assert no.stop_reason == "direct-control" and not no.qualified and no.cumulative_gain == 0
    assert no.selector == selector_defaults() and no.revision
    assert no.qualification is no.confirmation is None and len(evidence.exposures) == 1
    with pytest.raises(ValueError, match="overlap"):
        optimize_contextual(
            *tasks, ledger=_ledger(), evidence=EvidenceLedger.from_dict(no.evidence), **policy
        )
    assert len(calls) == 18


def test_protected_control_can_veto_a_positive_incumbent_contrast():
    # With seed 0 and a 64-choice space the incumbent tries 15, 12, 10.
    # The fixed random policy tries 15, 34, 45. The revision tries 0, 1, 2.
    development, qualification, confirmation = _tasks()

    def measure(point):
        return (float(point["x"] in (0, 34)),)

    panel = tuple(replace(p, evaluate=measure, seed=0) for p in qualification)
    study = optimize_contextual(
        development,
        panel,
        confirmation,
        proposals=_learn(),
        ledger=_ledger(72),
        economics=_COSTS,
        direct_controls=("random",),
    )
    assert not study.qualified and study.stop_reason == "qualification-failed"
    assert not study.confirmation and study.cost == 45
    assert study.qualification
    contrasts = study.qualification["effects"]
    assert contrasts["incumbent"]["lower"] == 1
    assert contrasts["random"]["lower"] == 0 and contrasts["random"]["ties"] == 3
    assert all(effect["alpha"] == pytest.approx(0.05 / 6) for effect in contrasts.values())
    assert study.selector == selector_defaults()


def test_unrecovered_comparison_cost_cannot_be_hidden_by_optimistic_history():
    def task(value):
        return tuple(
            tuple(replace(p, evaluate=lambda x: (value if x["x"] == 0 else 0,)) for p in panel)
            for panel in _tasks()
        )

    settings: dict[str, Any] = dict(
        economics=_COSTS, proposals=_learn(), direct_controls=["random", "local"]
    )
    # 400 uses times 0.24 exactly equals the full 96-evaluation invoice.
    hold = optimize_contextual(*task(0.24), ledger=_ledger(), **settings)
    assert hold.stop_reason == "unrecovered-cost" and not hold.qualified
    assert hold.confirmation is not None
    assert hold.confirmation["accepted"] and hold.confirmation["repayment"]["net"] == 0
    assert hold.effort_cost == hold.cost == 96 and hold.forecast["expected_net"] > 0
    assert hold.selector == selector_defaults()
    yes = optimize_contextual(*task(0.5), ledger=_ledger(), **settings)
    assert yes.revision and yes.confirmation
    assert yes.qualified and yes.selector == yes.revision.selector
    assert yes.confirmation["repayment"] == dict(gain_lower=0.5, benefit=200, effort=96, net=104)
    assert digest(yes.to_dict()) == yes.root
    assert len(yes.confirmation["effects"]) == 4
    assert all(
        effect["alpha"] == pytest.approx(0.05 / 8)
        for effect in yes.confirmation["effects"].values()
    )


def test_direct_controls_require_a_supported_task_and_honor_cancellation():
    for spec in ["grid", ("ordered", "ordered"), ("adaptive",), ("grid", "external")]:
        with pytest.raises(ValueError, match="direct controls"):
            ContextualPolicy(economics=_COSTS, direct_controls=spec)
    owner = _ledger()
    with pytest.raises(ValueError, match="single Choice"):
        evaluate_direct(
            "ordered", replace(_problem(0), space=Space({"x": [0, 1], "y": [0, 1]})), ledger=owner
        )
    with pytest.raises(ValueError, match="point-level"):
        evaluate_direct("grid", _problem(0).lift(2), ledger=owner)
    assert not owner.usage["evaluations"]

    def stop(_):
        owner.cancel()
        return (1.0,)

    with pytest.raises(Cancelled):
        evaluate_direct("ordered", replace(_problem(0), evaluate=stop), ledger=owner)
    assert owner.usage["evaluations"] == 1


def test_direct_veto_and_committed_invoice_survive_profile_reopen(tmp_path: Path):
    client = RSI.open(tmp_path)
    assert populate(client) == 48
    options = investigation("compare")
    options["budget"] = Budget(evaluations=100)
    original = options["contextual"]
    registered = ["grid"]
    options["contextual"] = replace(original, direct_controls=registered)
    registered.append("ordered")
    plan = client.plan(**options)
    assert plan["contextual"]["direct_controls"] == ["grid"]
    assert plan["recursive_evaluations"] >= 78
    assert plan["recursion"] == {
        "independent_groups": 8,
        "minimum_groups": 8,
        "direct_evaluations": 24,
        "minimum_evaluations": 72,
        "maximum_quote": 78,
        "ready": True,
    }
    tight = client.plan(**{**options, "budget": Budget(evaluations=80)})
    assert tight["ready"] and not tight["recursion"]["ready"]
    result = client.improve(**options)
    record = result.recursion
    assert record["stop_reason"] == "direct-control" and record["cost"] == 24
    assert not record["qualified"] and record["development"]["direct_means"]["grid"] == 0.0
    assert record["forecast"]["required_evaluations"] == 78
    assert result.experiments[0]["strategy"] == "random"
    assert result.resource_usage["evaluations"] == len(result.experiments) + 3 + record["cost"]
    assert result.active == {"wait": 63}
    reopened = RSI.open(tmp_path)
    assert reopened.improve(**options).to_dict() == result.to_dict()
    with pytest.raises(ValueError, match="run id"):
        reopened.improve(
            **{**options, "contextual": replace(original, direct_controls=("ordered",))}
        )


def test_interrupted_direct_attempt_is_billed_without_opening_later_stages():
    count = 0

    def measure(point):
        nonlocal count
        count += 1
        # Two development tasks with three evaluations each on the
        # incumbent and one finalist. Interrupt the first direct trial.
        if count == 13:
            raise ArithmeticError("unavailable")
        return (float(point["x"] == 0),)

    owner = _ledger()
    panels = tuple(tuple(replace(p, evaluate=measure) for p in tasks) for tasks in _tasks())
    result = optimize_contextual(
        *panels, proposals=_learn(), ledger=owner, economics=_COSTS, direct_controls=("grid",)
    )
    assert result.stop_reason == "evaluation-failed" and not result.qualified
    assert count == owner.usage["evaluations"] == result.cost == 13
    assert result.failure and result.development
    assert result.failure["arm"] == result.development["direct"]["grid"]
    assert result.failure["cost"] == 1
    assert result.qualification is result.confirmation is None


def test_direct_method_respects_excluded_points_and_hard_constraints():
    from librsi.identity import FrozenMap
    from librsi.recursion import _TargetSearch

    points = []

    def evaluate(point):
        points.append(point["x"])
        return (-1.0, 999.0)

    exclude = tuple(FrozenMap({"x": i}) for i in (0, 1, 63))
    binding = _TargetSearch("target", FrozenMap(selector_defaults()), exclude, ())
    problem = replace(
        _problem(0),
        baseline=(0.0, 0.0),
        gain_index=1,
        cost_weight=0.125,
        evaluate=evaluate,
        _target=binding,
    )
    result = evaluate_direct("ordered", problem, ledger=_ledger(3))
    assert points == [2, 62, 3]
    assert result == {"gain": 0.0, "cost": 3.0, "utility": -0.375}
