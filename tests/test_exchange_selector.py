"""Profile selector comparisons must exercise the portfolio used on the target."""

from collections import Counter
from dataclasses import replace
from unittest.mock import patch

import pytest

from examples.strategy_reuse import investigation, populate
from librsi import recursion
from librsi.autonomous import RSI, Budget, Objective, Target
from librsi.autonomous.journal import Journal
from librsi.identity import digest
from librsi.recursion import RecursionPolicy
from librsi.resources import BudgetExceeded, Ledger
from librsi.search import characterize, search


def _request(**changes):
    return {
        "target": Target("predict", {"x": 0}, {"x": list(range(10))}, family="lab"),
        "evaluator": lambda p, case: {"quality": float(p["x"] in (1, 2))},
        "objective": Objective(maximize="quality"),
        "development_cases": [0, 1, 2],
        "qualification_cases": [5, 6],
        "budget": Budget(evaluations=32),
        "recursion_policy": RecursionPolicy(fraction=1, downstream_trials=2),
        "recursive": True,
        **changes,
    }


def test_matching_history_transfer_and_proposals_at_every_target_depth(tmp_path):
    class Rank:
        def propose(self, context):
            assert tuple(context.space) == ("x",)
            return next((p for p in context.space.grid() if p not in context.seen), None)

    args = _request(strategies={"rank-v1": Rank()})
    first = RSI.open(tmp_path).improve(
        **{
            **args,
            "recursive": False,
            "development_cases": [-1, -2],
            "qualification_cases": [-3, -4],
            "budget": Budget(evaluations=6),
        }
    )
    assert first.best_candidate == {"x": 1}
    args.update(development_cases=list(range(5)), budget=Budget(evaluations=81), run_id="nested")
    leaves, lifted = [], []

    def observe(space, evaluate, **options):
        result = search(space, evaluate, **options)
        if "x" in space:
            assert options["exclude"] == ({"x": 0}, {"x": 1})
            assert options["family"] == "lab" and tuple(options["strategies"]) == ("rank-v1",)
            leaves.append(result.trials)
        else:
            assert not options.get("strategies") and not options.get("family")
            assert not options["selector"].get("history")
            assert all("x" not in p for p in options.get("exclude", ()))
            lifted.append(result.trials)
        return result

    with patch.object(recursion, "search", observe):
        result = RSI.open(tmp_path).improve(**args)
    assert len(result.recursion["levels"]) == 2 and leaves and lifted
    assert result.recursion["method_source"] == first.run_id
    transfer, actual = result.experiments[:2]
    assert transfer["strategy"] == "transfer" and transfer["config"] == first.best_candidate
    assert actual["strategy"] == "rank-v1" and actual["config"] == {"x": 2}
    context = digest([characterize(args["target"].domain), "lab"])
    for trials in leaves:
        assert trials[0].config == actual["config"] and trials[0].strategy == actual["strategy"]
        assert trials[0].forecast["context"] == context and trials[0].forecast["prior_weight"] > 0
        assert len(trials) == 2 and all(t.config["x"] not in (0, 1) for t in trials)
    assert result.recursion["target_search"]["strategy_ids"] == ("rank-v1",)
    with pytest.raises(ValueError, match="run id"):
        RSI.open(tmp_path).improve(**{**args, "strategies": {"rank-v2": Rank()}})


@pytest.mark.parametrize("legacy", [False, True])
def test_admission_pins_trial_rule_across_restart(tmp_path, legacy):
    save = Journal.save
    calls: Counter[tuple[int, int]] = Counter()

    def interrupt(run):
        if legacy:
            del run.state["selector_search_v1"]
        save(run)
        raise KeyboardInterrupt

    def measure(point, case):
        calls[point["x"], case] += 1
        return {"quality": point["x"]}

    # The first unconstrained proposal for seed zero is x=8.
    args = _request(evaluator=measure)
    args["target"] = replace(args["target"], initial={"x": 8})
    with patch.object(Journal, "save", interrupt), pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    assert not calls
    result = RSI.open(tmp_path).improve(**args)
    assert ("target_search" not in result.recursion) == legacy
    assert (calls[8, 0] > 1) == legacy
    assert RSI.open(tmp_path).improve(**args) == result
    assert sum(calls.values()) == result.resource_usage["compute_units"]


@pytest.mark.parametrize("mode", ["unsupported", "nested", "exhausted"])
def test_unmatched_proposer_never_wins_an_incomplete_comparison(tmp_path, mode):
    class Method:
        def propose(self, context):
            if context.remaining <= 2:
                context.ledger.charge(model_calls=1)
                if mode == "unsupported":
                    raise NotImplementedError
                context.ledger.charge(evaluations=1 if mode == "nested" else 20)
            return None

    args = _request(strategies={"costly-v1": Method()})
    if mode == "exhausted":
        with pytest.raises(BudgetExceeded):
            RSI.open(tmp_path).improve(**args)
        return
    result = RSI.open(tmp_path).improve(**args)
    assert result.recursion["stop_reason"] == "unsupported-strategy"
    assert not result.recursion["levels"] and result.resource_usage["model_calls"] == 1
    cost = result.recursion["cost"]
    assert cost == (2 if mode == "nested" else 1)
    assert result.resource_usage["evaluations"] == cost + len(result.experiments) + 3


def test_real_evaluator_failure_propagates_and_partial_selector_keeps_bill(tmp_path):
    def interrupt(point, case):
        if point["x"]:
            raise NotImplementedError("evaluator failed")
        return {"quality": 0.0}

    with pytest.raises(NotImplementedError, match="evaluator failed"):
        RSI.open(tmp_path).improve(**_request(evaluator=interrupt))
    result = RSI.open(tmp_path).improve(**_request())
    assert result.recursion["stop_reason"] == "interrupted-comparison"
    assert result.recursion["cost"] == 1 and not result.recursion["levels"]
    assert result.resource_usage["evaluations"] == len(result.experiments) + 4


def test_contextual_arms_exclude_incumbent_and_restart_at_frozen_revision(tmp_path):
    profile = RSI.open(tmp_path)
    populate(profile)
    args = investigation("recipient")
    # Choose a baseline that an unfiltered control would sample a second time.
    first = search(args["target"].domain, lambda _: (0,), ledger=Ledger(Budget(evaluations=1))).best
    assert first is not None
    args["target"] = replace(args["target"], initial=first.config)
    evaluate, save = args["evaluator"], Journal.save
    baseline: Counter[str] = Counter()
    frozen = []

    def measure(point, case):
        if point == first.config:
            baseline[case["order"]] += 1
        return evaluate(point, case)

    def interrupt(run):
        save(run)
        if "recursion" in run.state:
            frozen.append(run.state["recursion"]["study_root"])
            raise KeyboardInterrupt

    args["evaluator"] = measure
    with patch.object(Journal, "save", interrupt), pytest.raises(KeyboardInterrupt):
        profile.improve(**args)
    result = RSI.open(tmp_path).improve(**args)
    study = result.recursion
    assert study["qualified"] and set(frozen) == {study["study_root"]}
    assert study["target_search"]["excluded"] == (digest(first.config),)
    for stage in ("development", "qualification", "confirmation"):
        for arm in study[stage]["observations"].values():
            assert all(item["maximum"] == item["cost"] == 3 for item in arm)
    assert baseline == Counter(
        c["order"] for c in args["development_cases"] + args["qualification_cases"]
    )
    assert result.resource_usage["evaluations"] == study["cost"] + len(result.experiments) + 3
