"""A declared direct option can disqualify a selector on any panel."""

import json
from dataclasses import replace
from typing import Any

import pytest

from examples.strategy_reuse import investigation, populate
from librsi.autonomous import RSI, ContextualPolicy, SelectorPreflight
from librsi.contextual import optimize_contextual
from librsi.experimental import EvidenceLedger
from librsi.identity import FrozenMap, digest
from librsi.recursion import FixedProbes, SelectorProblem, _TargetSearch, evaluate_direct
from librsi.resources import Budget, BudgetExceeded, Cancelled
from librsi.reuse import ReuseBounds
from librsi.search import Real, Space, search, selector_defaults
from librsi.strategy_memory import StrategyMemory
from tests.test_contextual_recursion import _COSTS, _SPACE, _learn, _ledger, _problem, _tasks


def _pair(*, name="expert", source="manual/v1", points=(11, 55), ids=()):
    return FixedProbes(
        name=name,
        source=source,
        space=_SPACE,
        configurations=[{"x": x} for x in points],
        training_ids=ids,
    )


def test_direct_order_is_immutable_exact_and_bound_to_the_source():
    mutable = [1]
    values = [False, 0, 0.0, {"nested": mutable}]
    points = [{"x": x} for x in values]
    space = Space({"x": values})
    history = ["second", "first"]
    fixed = FixedProbes(
        name="expert",
        source="table/v2",
        space=space,
        configurations=points,
        training_ids=history,
    )
    expected = list(map(digest, points))
    root = fixed.root
    history.clear()
    points.clear()
    mutable.append(2)
    saved = fixed.to_dict()
    saved["order"].clear()
    assert root == digest(fixed.to_dict())
    assert fixed.training_ids == ("first", "second")
    assert fixed.to_dict()["order"] == expected and len(set(expected)) == 4
    assert "nested" not in json.dumps(fixed.to_dict())
    assert fixed.configurations[-1]["x"]["nested"] == (1,)
    with pytest.raises(TypeError):
        fixed.configurations[-1]["x"]["nested"] = ()
    assert _pair(ids=("a", "b")).root == _pair(ids=("b", "a")).root
    roots = {
        _pair().root,
        _pair(source="manual/v2").root,
        _pair(points=(55, 11)).root,
        _pair(name="expert2").root,
        _pair(ids=("other",)).root,
    }
    assert len(roots) == 5


def test_unsafe_declarations_are_rejected_before_running():
    for name in ("", " alias", "adaptive", "incumbent", "grid", "unchanged", "ordered", "reinvest"):
        with pytest.raises(ValueError):
            _pair(name=name)
    for points in [(), (77,), (1, 1), (True,)]:
        with pytest.raises(ValueError):
            _pair(points=points)
    with pytest.raises(ValueError, match="distinct"):
        FixedProbes(
            name="expert",
            source="test",
            space=Space({"x": Real(0, 1)}),
            configurations=[{"x": 1}, {"x": 1.0}],
        )
    for ids in (["a", "a"], "raw", ["bad "]):
        with pytest.raises(ValueError):
            _pair(ids=ids)
    for other in (_pair(points=(4,)), _pair(name="alias")):
        with pytest.raises(ValueError, match="unique direct"):
            ContextualPolicy(_COSTS, direct_controls=(_pair(), other))


def test_capped_order_pays_only_its_points_and_preserves_constraints_and_counts():
    seen = []
    base = 10**18

    def measure(point):
        seen.append(point["x"])
        return (-1, base + 999) if point["x"] == 0.25 else (0, base + 1)

    space = Space({"x": Real(0, 1)})
    pair = FixedProbes(
        name="ends", source="policy/v1", space=space, configurations=[{"x": 0.25}, {"x": 1}]
    )
    task = SelectorProblem("probe", space, measure, (0, base), 5, cost_weight=0.125, gain_index=1)
    with pytest.raises(BudgetExceeded):
        evaluate_direct(pair, task, ledger=_ledger(1))
    assert not seen
    owner = _ledger(2)
    assert evaluate_direct(pair, task, ledger=owner) == {"cost": 2, "gain": 1, "utility": 0.75}
    assert seen == [0.25, 1] and not owner.remaining_evaluations
    invalid = replace(task, evaluate=lambda _: (-1, base + 999))
    assert evaluate_direct(pair, invalid, ledger=_ledger(2))["utility"] == -0.25
    blocked = _TargetSearch("domain", FrozenMap(), (FrozenMap({"x": 1}),), ())
    with pytest.raises(ValueError, match="exclusion"):
        evaluate_direct(pair, replace(task, _target=blocked), ledger=_ledger(2))
    assert seen == [0.25, 1]


def test_every_panel_must_fit_and_exclude_training_before_the_first_probe():
    calls: list[int] = []
    development, qualification, confirmation = _tasks(calls)
    last = confirmation[-1]
    proposals = _learn()
    account, registry = _ledger(), EvidenceLedger()
    for point, control, message in (
        (replace(last, trials=1), _pair(), "trial cap"),
        (replace(last, space=Space({"x": list(reversed(range(64)))})), _pair(), "exact"),
        (last, _pair(ids=(last.name,)), "overlap"),
        (last, _pair(ids=(digest(last.name),)), "overlap"),
        (last.lift(2), _pair(), "point-level"),
    ):
        with pytest.raises(ValueError, match=message):
            optimize_contextual(
                development,
                qualification,
                (*confirmation[:-1], point),
                proposals=proposals,
                ledger=account,
                evidence=registry,
                economics=_COSTS,
                direct_controls=(control,),
            )
    registry.reserve("old-check", ["sealed"], protected=True)
    with pytest.raises(ValueError, match="overlap"):
        evaluate_direct(_pair(ids=(last.name,)), last, ledger=account)
    for prior in ("sealed", digest("sealed")):
        with pytest.raises(ValueError, match="overlap"):
            optimize_contextual(
                development,
                qualification,
                confirmation,
                proposals=proposals,
                ledger=account,
                evidence=registry,
                economics=_COSTS,
                direct_controls=(_pair(ids=(prior,)),),
            )
    assert not calls and not registry.exposures and not account.usage["evaluations"]


def test_quotes_seals_repayment_and_reserve_include_the_exact_shorter_control():
    calls: list[int] = []
    pair = _pair(ids=("expert-development",))
    panels = _tasks(calls)
    options: dict[str, Any] = dict(
        proposals=_learn(),
        direct_controls=(pair, "random"),
        reserve_evaluations=3,
    )
    # 8 tasks, three full searches of three probes plus two fixed probes on each.
    hold = optimize_contextual(*panels, ledger=_ledger(90), economics=_COSTS, **options)
    assert hold.stop_reason == "insufficient-budget" and not calls
    tie = optimize_contextual(
        *panels, ledger=_ledger(91), economics=replace(_COSTS, uses_per_period=44), **options
    )
    assert tie.stop_reason == "not-worthwhile" and tie.forecast["expected_net"] == 0 and not calls
    owner = _ledger(91)
    study = optimize_contextual(*panels, ledger=owner, economics=_COSTS, **options)
    assert study.qualified and study.plan["schema"] == 3
    assert study.cost == study.forecast["required_evaluations"] == len(calls) == 88
    assert owner.remaining_evaluations == 3
    assert "expert-development" in study.plan["training_ids"]
    assert digest(study.plan["fixed_probes"]["expert"]) == pair.root
    assert study.plan["direct_controls"] == ("expert", "random")
    assert digest(json.loads(json.dumps(study.to_dict()))) == study.root
    for seal in study.evidence["seals"].values():
        assert pair.root in seal and digest(["direct-search/v1", "random"]) in seal
    for gate in (study.qualification, study.confirmation):
        assert gate and gate["accepted"] and gate["direct"]["expert"] == pair.root
        assert set(gate["effects"]) == {"incumbent", "expert", "random", "unchanged"}
        assert all(e["alpha"] == pytest.approx(0.05 / 8) for e in gate["effects"].values())
        for item in gate["observations"][pair.root]:
            assert item["cost"] == item["maximum"] == 2
    assert study.confirmation and study.confirmation["repayment"]["net"] == 312


def test_a_lower_gross_score_wins_by_returning_two_probes():
    def score(point):
        return ({0: 1, 55: 0.875}.get(point["x"], 0),)

    def paid(problem):
        return replace(problem, evaluate=score, cost_weight=0.125)

    owner = _ledger()
    memory = StrategyMemory()
    for method in ("grid", "random"):
        for seed in range(4):
            task = paid(_problem(seed, prefix=method))
            result = search(
                task.space,
                score,
                strategy=method,
                ledger=owner,
                baseline=task.baseline,
                seed=seed,
                max_trials=task.trials,
            )
            memory.observe(task, result.trials)
    panels = tuple(tuple(paid(p) for p in panel) for panel in _tasks())
    study = optimize_contextual(
        *panels,
        proposals=memory.propose(panels[0][0], limit=1),
        ledger=owner,
        economics=_COSTS,
        direct_controls=(_pair(points=(55,)),),
    )
    assert memory.total_cost == 24 and owner.usage["evaluations"] == 24 + 14
    assert study.development and study.stop_reason == "direct-control"
    # The finalist earns 1 - 3 × 0.125. The fixed control earns 0.875 - 0.125.
    assert study.development["direct_means"] == {"expert": -0.125, "unchanged": 0.625}
    assert study.qualification is study.confirmation is None


@pytest.mark.parametrize("stage,invoice", [("qualification", 35), ("confirmation", 56)])
def test_paid_direct_tie_blocks_each_held_out_gate(stage, invoice):
    def measure(point):
        return (float(point["x"] in (0, 55)),)

    development, qualification, confirmation = _tasks()
    panels = {"qualification": qualification, "confirmation": confirmation}
    panels[stage] = tuple(replace(p, evaluate=measure, seed=0) for p in panels[stage])
    study = optimize_contextual(
        development,
        **panels,
        proposals=_learn(),
        ledger=_ledger(56),
        economics=_COSTS,
        direct_controls=(_pair(points=(55,)),),
    )
    report = getattr(study, stage)
    assert study.stop_reason == stage + "-failed" and study.cost == invoice
    assert report["effects"]["incumbent"]["lower"] == 1
    assert report["effects"]["expert"]["ties"] == 3
    assert study.selector == selector_defaults() and not study.qualified
    if stage == "qualification":
        assert study.confirmation is None


def test_failed_or_cancelled_fixed_probes_remain_charged():
    owner = _ledger()

    def measure(_):
        if owner.usage["evaluations"] == 14:
            raise ArithmeticError("private")
        return (0.0,)

    panels = tuple(tuple(replace(p, evaluate=measure) for p in group) for group in _tasks())
    pair = _pair()
    study = optimize_contextual(
        *panels,
        proposals=_learn(),
        ledger=owner,
        economics=_COSTS,
        direct_controls=(pair,),
    )
    assert study.stop_reason == "evaluation-failed"
    assert study.failure and study.failure["arm"] == pair.root and study.failure["cost"] == 2
    assert study.cost == owner.usage["evaluations"] == 14 and study.qualification is None
    assert "private" not in json.dumps(study.to_dict())

    def cancel(_):
        owner.cancel()
        return (0,)

    with pytest.raises(Cancelled):
        evaluate_direct(pair, replace(_problem(0), evaluate=cancel), ledger=owner)
    assert owner.usage["evaluations"] == 15


def test_profile_preflight_prices_one_probe_and_holds_a_changed_or_excluded_list(tmp_path):
    client = RSI.open(tmp_path)
    params = investigation("paid")
    settings = params["contextual"]
    params["budget"] = Budget(evaluations=80, compute_units=100)
    gains = ReuseBounds(source="contract", setup_cost=0, net_per_job=(0, 1))
    guard = SelectorPreflight(
        source="scheduled jobs",
        funded_searches=400,
        trials_per_search=3,
        cases_per_search=1,
        maximum_gain=1,
        alternatives={"original": gains, "reinvest": gains, "expert": gains},
    )

    def fixed(wait, ids=()):
        return FixedProbes(
            name="expert",
            source="dispatch/v1",
            space=params["target"].domain,
            configurations=[{"wait": wait}],
            training_ids=ids,
        )

    with pytest.raises(ValueError, match="every direct"):
        replace(
            settings,
            preflight=replace(guard, alternatives={"original": gains, "reinvest": gains}),
            direct_controls=(fixed(0),),
        )
    params["contextual"] = replace(settings, direct_controls=(fixed(0, ("paid-audit-0",)),))
    with pytest.raises(ValueError, match="overlaps qualification"):
        client.plan(**params)
    pair = fixed(0)
    params["contextual"] = replace(settings, preflight=guard, direct_controls=(pair,))
    plan = client.plan(**params)
    assert plan["contextual"]["schema"] == 4
    assert plan["recursion"]["direct_evaluations"] == 8
    assert plan["recursion"]["minimum_evaluations"] == 56
    assert (
        plan["recursive_evaluations"] == plan["recursion"]["preflight"]["quote_evaluations"] == 62
    )
    assert populate(client) == 48
    result = client.improve(**params)
    assert result.recursion["stop_reason"] == "direct-control"
    assert result.recursion["cost"] == result.recursion["development"]["cost"] == 20
    assert result.recursion["development"]["direct"]["expert"] == pair.root
    assert result.resource_usage["evaluations"] == len(result.experiments) + 3 + 20
    assert RSI.open(tmp_path).improve(**params).to_dict() == result.to_dict()
    params["contextual"] = replace(settings, preflight=guard, direct_controls=(fixed(63),))
    with pytest.raises(ValueError, match="run id"):
        client.improve(**params)

    blocked = investigation("excluded")
    blocked.update(budget=params["budget"], contextual=params["contextual"])
    hold = client.improve(**blocked)
    assert hold.recursion["stop_reason"] == "fixed-probe-excluded"
    assert hold.recursion["blocked_controls"] == ("expert",)
    assert hold.recursion["cost"] == 0 and hold.experiments
    assert hold.resource_usage["evaluations"] == len(hold.experiments) + 3


def test_profile_distinguishes_pinned_development_from_protected_and_ambiguous_sources(tmp_path):
    client = RSI.open(tmp_path)
    assert populate(client) == 48

    def compare(name, labels, limit=32):
        params = investigation(name)
        control = FixedProbes(
            name="prior",
            source="source/v1",
            space=params["target"].domain,
            configurations=[{"wait": 0}],
            training_ids=labels,
        )
        params["budget"] = Budget(evaluations=80, compute_units=100)
        params["contextual"] = replace(
            params["contextual"],
            direct_controls=(control,),
            history_limit=limit,
        )
        return client.improve(**params)

    source = investigation("grid-0", strategy="grid")
    approved = compare("pinned", ("grid-0-development-0", digest(source["development_cases"][1])))
    assert approved.recursion["stop_reason"] == "direct-control"
    assert approved.recursion["cost"] == 20
    for label, evidence, limit in [
        ("protected", "grid-0-audit-0", 32),
        ("fingerprint", digest(source["qualification_cases"][0]), 32),
        ("out-of-window", "grid-0-development-0", 1),
        ("recursive", "pinned-development-0", 32),
    ]:
        result = compare(label, (evidence,), limit)
        row = result.recursion
        assert row["stop_reason"] == "fixed-probe-source-unverified"
        assert row["blocked_controls"] == ("prior",)
        assert row["cost"] == 0 and result.experiments
        assert result.resource_usage["evaluations"] == len(result.experiments) + 3
