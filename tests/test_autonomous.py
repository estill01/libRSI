"""End-to-end admission, persistence, recursive decisions, authority and drift."""

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target
from librsi.autonomous.journal import owner
from librsi.identity import FrozenMap
from librsi.lifecycle import Lifecycle
from librsi.recursion import RecursionPolicy, SelectorProblem, evaluate_selector, optimize_selector
from librsi.representations import Procedure
from librsi.resources import BudgetExceeded, Ledger
from librsi.search import Space, selector_defaults


def parameters():
    return dict(
        target=Target("estimator", {"delta": 0}, {"delta": [0, 1, 2, 3]}),
        objective=Objective(minimize="loss", constraints=["memory <= 2"]),
        evaluator=lambda cfg, c: {"loss": abs(cfg["delta"] - 2) + c, "memory": 1},
        development_cases=(1, 2),
        qualification_cases=(11, 12),
        search="grid",
        budget=Budget(evaluations=16),
    )


def test_recommendation_budget_freeze_and_exact_replay(tmp_path):
    profile = tmp_path / "operator"
    client = RSI.open(profile)
    args = parameters()
    assert client.history() == ()
    plan = client.plan(**args)
    assert not profile.exists()
    assert plan["reserved_evaluations"] == 3 and plan["cost_usd"] is None
    result = client.improve(**args)
    assert result.disposition == "qualified" and not result.adopted
    assert result.improvements["qualification"]["metrics"]["loss"]["wins"] == 2
    assert result.best_candidate == {"delta": 2} and client.active(args["target"]) == {"delta": 0}
    assert result.resource_usage["evaluations"] == 6
    assert len(result.rejected_candidates) == 2 and result.frontier == (result.best_candidate,)
    args["evaluator"] = lambda *_: pytest.fail("replayed measurement")
    reopened = RSI.open(profile)
    assert reopened.improve(**args) == result
    assert reopened.history(args["target"]) == (result.to_dict(),)
    with pytest.raises(ValueError, match="already used"):
        reopened.improve(**args, run_id="repeat")
    with pytest.raises(ValueError, match="criteria"):
        reopened.improve(**{**args, "scorer_id": "changed"})
    with pytest.raises(ValueError, match="revision"):
        reopened.active(replace(args["target"], version="2"))
    with closing(sqlite3.connect(profile / "investigations.sqlite")) as db, db:
        db.execute("UPDATE runs SET body='{}'")
    with pytest.raises(ValueError, match="integrity"):
        reopened.history()


def test_held_out_never_reaches_optimization_or_changes_success(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    visits = []

    def score(config, case, *, ledger):
        ledger.charge(model_calls=1)
        visits.append(case)
        return {"loss": abs(config["delta"] - 2), "memory": 3 if case in (6, 7) else 1}

    args.update(evaluator=score, validation_cases=[6, 7])
    result = client.improve(run_id="a", **args)
    assert result.disposition == "validation-rejected"
    assert result.improvements["validation"]["violations"] == ("memory",)
    assert not set(visits) & set(args["qualification_cases"])
    assert result.resource_usage["model_calls"] == len(visits)
    with pytest.raises(ValueError, match="different"):
        client.improve(run_id="a", **{**args, "seed": 1})
    with pytest.raises(ValueError, match="already used"):
        client.improve(
            **{
                **args,
                "validation_cases": [8, 9],
                "development_cases": [6, 7],
                "qualification_cases": [15, 16],
            }
        )
    with pytest.raises(ValueError, match="overlap"):
        client.plan(**{**args, "verification_cases": [6, 11]})
    with pytest.raises(BudgetExceeded):
        client.improve(**{**args, "budget": Budget(evaluations=1)})
    with owner(tmp_path, "estimator"), pytest.raises(RuntimeError, match="owns"):
        client.improve(**args)


def test_correlated_cases_count_as_groups_before_qualification(tmp_path):
    def cohort(start):
        return [{"id": x, "batch": x // 2, "value": x} for x in range(start, start + 4)]

    client = RSI.open(tmp_path)
    args = parameters()
    args.update(
        development_cases=cohort(0),
        qualification_cases=cohort(4),
        group_key="batch",
        evaluator=lambda cfg, c: {"loss": c["value"] - cfg["delta"], "memory": 1},
    )
    result = client.improve(**args)
    assert result.improvements["qualification"]["metrics"]["loss"]["n"] == 2
    with pytest.raises(ValueError, match="independent"):
        client.plan(**{**args, "development_cases": cohort(0)[:2]})
    with pytest.raises(ValueError, match="group"):
        client.plan(**{**args, "group_key": "missing"})


def test_transfer_requires_independent_evidence_and_does_not_install(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    first = client.improve(**args)
    args.update(
        target=replace(args["target"], name="elsewhere", family="other"),
        development_cases=[22, 23],
        qualification_cases=[26, 27],
    )
    later = client.improve(**args)
    assert later.experiments[0]["strategy"] == "transfer"
    assert first.discoveries[0] in later.discoveries
    assert later.active == {"delta": 0}
    args.update(development_cases=[30, 31], qualification_cases=[33, 34], transfer=False)
    assert "transfer" not in client.improve(**args).search_strategies


def test_function_and_expression_are_measured_via_the_same_interface(tmp_path):
    client = RSI.open(tmp_path)

    def translate(x, delta):
        return x["value"] + delta

    domain = Space({"delta": [0, 1, 2]})
    fn = Target.function(translate, initial={"delta": 0}, space=domain, version="1")
    expression = Procedure(
        "formula",
        "numeric",
        "expression",
        {"value": "integer"},
        {"y": "integer"},
        config={"delta": 0, "expressions": {"y": "value+delta"}},
        parameters=domain.to_dict(),
    )
    for target in (fn, expression):

        def score(y, c):
            return abs((y["y"] if isinstance(y, FrozenMap) else y) - c["expected"])

        rows = [{"value": x, "expected": x + 1} for x in range(4)]
        result = client.improve(
            target=target,
            objective="reduce loss",
            evaluator=score,
            development_cases=rows[:2],
            qualification_cases=rows[2:],
            search="exhaustive",
            transfer=False,
        )
        assert result.best_candidate == {"delta": 1} and result.disposition == "qualified"
        assert client.execute(target, rows[0]) in (0, {"y": 0})
    with pytest.raises(ValueError, match="tunable"):
        Target.procedure(replace(expression, parameters={}))
    with pytest.raises(ValueError, match="tunable"):
        client.component("authorization", {}, {})


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"maximize": "x", "minimize": "x"},
        {"minimize": ["?"]},
        {"maximize": "x", "alpha": 1},
        {"maximize": "x", "minimum_effect": 0},
        {"maximize": "x", "constraints": ["inject()"]},
        {"maximize": "x", "priorities": ["y"]},
    ],
)
def test_invalid_objectives(settings):
    with pytest.raises(ValueError):
        Objective(**settings)


def test_objectives_keep_primary_directions_absolute_constraints_and_valid_values():
    goal = Objective(
        maximize="precision", minimize="cost", constraints=["cost < 2", "precision >= .9"]
    )
    a = goal.measure({"precision": 0.9, "cost": 1})
    b = goal.measure({"precision": 1, "cost": 1.5})
    assert not goal.compare([a, a], [b, b])["accepted"]
    assert not goal.violations(b)
    assert Objective.interpret("Improve downstream utility").priorities == ("utility",)
    with pytest.raises(ValueError, match="missing"):
        goal.measure(0.8)
    with pytest.raises(ValueError, match="finite"):
        goal.measure({"precision": True, "cost": 1})
    with pytest.raises(ValueError, match="incomplete"):
        goal.compare([a], [b, b])
    with pytest.raises(ValueError):
        Objective.interpret("")


def test_abstention_and_infeasibility(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    args["target"] = Target("binary", {"x": 0}, {"x": [0, 1]})
    args["evaluator"] = lambda cfg, c: {"loss": -cfg["x"], "memory": 1}
    result = client.improve(**args, adoption="automatic_if_qualified")
    assert result.disposition == "insufficient-competing-hypotheses"
    args.update(qualification_cases=[20, 21], evaluator=lambda cfg, c: {"loss": 0, "memory": 5})
    result = client.improve(**args)
    assert result.best_candidate is None and result.disposition == "no-eligible-proposal"


def test_recursive_arms_and_stopping_policy_are_charged_under_one_cap(tmp_path):
    problem = SelectorProblem(
        "a", Space({"x": [0, 1, 2]}), lambda cfg: (cfg["x"],), (0.0,), 2, cost_weight=0.1
    )
    tasks = [replace(problem, name=str(i)) for i in range(5)]
    nested = problem.lift(2)
    with pytest.raises(BudgetExceeded):
        evaluate_selector({}, nested, ledger=Ledger(Budget(evaluations=5)))
    value = evaluate_selector({}, nested, ledger=Ledger(Budget(evaluations=6)))
    assert value["cost"] == 6 and value["gain"] - value["utility"] == pytest.approx(0.6)
    with pytest.raises(ValueError, match="unique"):
        optimize_selector(tasks, tasks[-2:], ledger=Ledger(Budget()))
    study = optimize_selector(tasks[:-2], tasks[-2:], ledger=Ledger(Budget(evaluations=3)))
    assert study.stop_reason == "insufficient-budget" and study.cumulative_gain == 0
    limited = optimize_selector(
        tasks[:-2],
        tasks[-2:],
        ledger=Ledger(Budget(evaluations=100)),
        policy=RecursionPolicy(max_depth=1),
    )
    assert len(limited.levels) == 1 and limited.levels[-1]["nested_stop"] == "depth-limit"
    full = optimize_selector(tasks[:-2], tasks[-2:], ledger=Ledger(Budget(evaluations=100)))
    assert [row["depth"] for row in full.levels] == [2, 1]
    assert full.selector == selector_defaults() or full.stop_reason == "qualified"
    args = parameters()
    args.update(
        budget=Budget(evaluations=80),
        search="adaptive",
        development_cases=[1, 2, 3],
        recursive=True,
    )
    client = RSI.open(tmp_path)
    integrated = client.improve(**args)
    assert integrated.recursion["levels"][-1]["depth"] == 1
    assert integrated.resource_usage["evaluations"] <= 80
    assert client.improve(**args) == integrated


@pytest.mark.slow
def test_native_publication_recovery_monitoring_and_requalification(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    target = args["target"]
    args.update(verification_cases=[30, 31], adoption="automatic_if_qualified", run_id="g1")
    result = client.improve(**args)
    assert result.adopted and result.native_root and result.active == {"delta": 2}
    assert result.verification["verification"] == "verified"
    assert result.verification["repeated_cases"] == 0
    with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
        assert registry.adoption_result(target.name, pass_id="g1").native.root == result.native_root
    client = RSI.open(tmp_path)
    assert client.improve(**args) == result and client.execute(target, 17) == result.active
    decision = client.maintain(
        target=target,
        objective=args["objective"],
        evaluator=lambda cfg, c: {"loss": 0, "memory": 5 if cfg["delta"] else 1},
        policy=MaintenancePolicy([50, 51], now=1, authorized=True),
    )
    assert decision["decision"]["reason"] == "protected_failure"
    assert client.active(target) == target.initial
    recovered = client.maintain(
        target=target,
        objective=args["objective"],
        evaluator=args["evaluator"],
        policy=MaintenancePolicy([60, 61], now=2, authorized=True),
    )
    assert (
        recovered["decision"]["action"] == "reactivate" and client.active(target) == result.active
    )
    # Historical review remains historical even after a later safety action.
    assert client.history(target) == (result.to_dict(),)


def test_bound_planning_and_unknown_strategies_leave_no_profile(tmp_path):
    client = RSI.open(tmp_path / "dry-run")
    args = parameters()
    args.update(recursive=True, development_cases=[1, 2, 3])
    plan = client.plan(**args, model_calls_per_sample=2, cost_per_sample_usd=0.125)
    assert plan["recursive_evaluations"] == 0  # fixed grid
    assert plan["model_calls"] == 2 * plan["planned_samples"]
    assert plan["cost_usd"] == 0.125 * plan["planned_samples"]
    with pytest.raises(ValueError):
        client.plan(**args, cost_per_sample_usd=-1)
    with pytest.raises(ValueError):
        client.improve(**{**args, "search": "unknown"})
    assert not client.directory.exists()


def test_interruption_during_qualification_resumes_only_uncertain_work(tmp_path):
    args = parameters()
    seen = []
    interrupted = False

    def measure(cfg, case):
        nonlocal interrupted
        point = (cfg["delta"], case)
        seen.append(point)
        if case == 12 and not interrupted:
            interrupted = True
            raise KeyboardInterrupt
        return {"loss": abs(point[0] - 2), "memory": 1}

    args["evaluator"] = measure
    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**args)
    assert RSI.open(tmp_path).history() == ()
    result = RSI.open(tmp_path).improve(**args)
    assert result.disposition == "qualified"
    assert seen.count((0, 11)) == 1 and seen.count((0, 12)) == 2
    assert result.resource_usage["compute_units"] == len(seen)
    assert result.resource_usage["evaluations"] == 6
    assert all(seen.count(point) == 1 for point in set(seen) - {(0, 12)})


def test_damaged_samples_are_not_reinterpreted_as_new_observations(tmp_path):
    from librsi.errors import MeasurementStorageError

    args = parameters()
    direct = args["evaluator"]

    def interrupt(cfg, case):
        if case == 12:
            raise KeyboardInterrupt
        return direct(cfg, case)

    with pytest.raises(KeyboardInterrupt):
        RSI.open(tmp_path).improve(**{**args, "evaluator": interrupt})
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE measurements SET body='{}'")
    with pytest.raises(MeasurementStorageError):
        RSI.open(tmp_path).improve(**args)


def test_negative_transfer_is_not_recommended_again_in_the_recipient_family(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    client.improve(**args)
    args.update(
        target=replace(args["target"], name="recipient", family="other"),
        evaluator=lambda cfg, c: {"loss": [1, 0, 4, 3][cfg["delta"]], "memory": 1},
        development_cases=[20, 21],
        qualification_cases=[24, 25],
    )
    later = client.improve(**args)
    assert later.experiments[0]["strategy"] == "transfer"
    assert later.experiments[0]["reward"] < 0 and len(later.discoveries) == 3
    args.update(development_cases=[30, 31], qualification_cases=[34, 35])
    latest = client.improve(**args)
    assert latest.experiments[0]["strategy"] == "transfer"
    assert latest.experiments[0]["config"] == {"delta": 1}


def test_transfer_excludes_its_source_evidence_even_on_another_target(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    client.improve(**args)
    recipient = replace(args["target"], name="recipient")
    # A distinct target may use an overlapping dataset for an independent
    # investigation, but it must not receive any proposal based on these data.
    isolated = client.improve(
        **{
            **args,
            "target": recipient,
            "development_cases": [21, 22],
            "qualification_cases": [1, 2],
        }
    )
    assert "transfer" not in isolated.search_strategies


def test_cross_target_transfer_fences_original_cases_in_later_investigations(tmp_path):
    client = RSI.open(tmp_path)
    args = parameters()
    first = client.improve(**args)
    args.update(
        target=replace(args["target"], name="recipient"),
        development_cases=[20, 21],
        qualification_cases=[22, 23],
    )
    later = client.improve(**args)
    assert later.experiments[0]["forecast"]["source"] == first.discoveries[0]
    with pytest.raises(ValueError, match="already used"):
        client.improve(**{**args, "qualification_cases": [1, 2], "transfer": False})
    with pytest.raises(ValueError, match="already used"):
        client.improve(**{**args, "development_cases": [11, 12], "qualification_cases": [25, 26]})


def test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate(tmp_path):
    args = parameters()
    args.update(search="adaptive")
    first = RSI.open(tmp_path).improve(**args)
    profile = RSI.open(tmp_path)
    assert first.recursion["method_source"] is None
    args["qualification_cases"] = [25, 26]
    second = profile.improve(**args)
    assert second.recursion["method_source"] == first.run_id
    assert second.recursion["selector"]["history"]
    assert any(t["forecast"].get("prior_weight", 0) > 0 for t in second.experiments)
    assert profile.active(profile.search_selector) == profile.search_selector.initial
    args.update(qualification_cases=[30, 31], transfer=False)
    third = profile.improve(**args)
    assert third.recursion["method_source"] is None
    assert not any(t["forecast"].get("prior_weight", 0) > 0 for t in third.experiments)


@pytest.mark.slow
def test_verified_internal_selector_is_reused_by_new_search(tmp_path):
    from examples.verified_selector import run

    report = run(tmp_path)
    assert report["decision"] == "verified"
    assert report["initial"] != report["active"] == report["used_by_next_task"]
    assert report["native_receipt"] and report["downstream_gain_per_probe"] > 0.15
    assert report["probe_strategies"] == ["scipy", "local"]
    assert report["usage"]["compute_units"] == 180
    assert report["usage"]["evaluations"] == 12
    assert run(tmp_path) == report


def test_pending_measurements_cannot_publish_after_monitoring_changes_context(tmp_path):
    args = parameters()
    profile = RSI.open(tmp_path)

    def interrupt(*_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        profile.improve(**{**args, "evaluator": interrupt})
    profile.maintain(
        target=args["target"],
        objective=args["objective"],
        evaluator=args["evaluator"],
        policy=MaintenancePolicy([30, 31], now=1, context="changed"),
    )
    with pytest.raises(ValueError, match="stale"):
        profile.improve(**args)
    assert profile.active(args["target"]) == args["target"].initial
    assert not profile.history()


def test_eligible_method_library_is_bounded_without_pruning_recorded_trials():
    from librsi.autonomous.engine import _retained

    stats = {str(i): [i / 24] for i in range(24)}
    retained = _retained(
        {"programs": {key: {} for key in stats}, "history": {"a": {**stats, "grid": [0.0]}}}
    )
    assert set(retained["programs"]) == {str(i) for i in range(8, 24)}
    assert set(retained["history"]["a"]) == {*retained["programs"], "grid"}
    assert len(stats) == 24
