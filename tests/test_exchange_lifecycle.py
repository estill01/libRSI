"""Regression checks across planning, actual resource use and serving decisions."""

import shutil
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target
from librsi.autonomous.journal import Journal
from librsi.discovery import DiscoveryLibrary
from librsi.identity import digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation
from librsi.resources import BudgetExceeded, Ledger
from librsi.search import Integer, SearchSession

TARGET = Target("capacity", {"x": 0}, {"x": [0, 1, 2]})
GOAL = Objective(maximize="quality", constraints=["memory <= 1"])


def _safe(config, case):
    return {"quality": config["x"], "memory": 1}


def _unsafe(config, case):
    return {"quality": config["x"], "memory": 2}


def _tick(path, now, evaluator, *, authorized=True):
    return RSI.open(path).maintain(
        target=TARGET,
        objective=GOAL,
        evaluator=evaluator,
        policy=MaintenancePolicy(
            (100 + now * 2, 101 + now * 2),
            now=now,
            authorized=authorized,
            budget=Budget(evaluations=2, compute_units=4),
        ),
    )


@pytest.fixture(scope="module")
def verified_profile(tmp_path_factory):
    path = tmp_path_factory.mktemp("verified")
    prior = RSI.open(path).improve(
        target=TARGET,
        objective=GOAL,
        evaluator=_safe,
        development_cases=[0, 1],
        qualification_cases=[10, 11],
        verification_cases=[20, 21],
        budget=Budget(evaluations=12),
        search="grid",
        adoption="automatic_if_qualified",
    )
    assert prior.adopted and prior.active == {"x": 2}
    return path, prior


@pytest.mark.slow
def test_failing_fallback_is_withdrawn_before_serving_and_on_reopen(
    tmp_path, monkeypatch, verified_profile
):
    # Exercise both transitions from the same closed profile and native proof.
    path, prior = verified_profile
    first = shutil.copytree(path, tmp_path / "first")
    second = shutil.copytree(path, tmp_path / "second")
    proposed = _tick(first, 1, _unsafe, authorized=False)
    assert proposed["fallback_review"]["violations"] == ["memory"]
    assert not proposed["fallback_review"]["withdrawn"]
    assert RSI.open(first).active(TARGET) == prior.active

    monitor = Lifecycle.monitor

    def interrupted(self, *args, **kwargs):
        monitor(self, *args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "monitor", interrupted)
        with pytest.raises(TimeoutError):
            _tick(first, 2, _unsafe)
    with pytest.raises(RequalificationRequired):
        RSI.open(first).execute(TARGET, 200)
    report = _tick(first, 2, lambda *_: pytest.fail("repeated monitoring"))
    assert report["active"] is None
    assert report["fallback_review"] == {
        "configuration": digest(TARGET.initial),
        "violations": ["memory"],
        "withdrawn": True,
    }
    assert report["resource_usage"]["compute_units"] == 4
    with Lifecycle(first / "lifecycle.sqlite") as registry:
        last = registry.history(TARGET.name)[-1]
        assert last["state"]["fallback"] is None
        assert last["state"]["withdrawn_fallback"] == TARGET.initial
        assert last["fallback_review"].to_dict() == report["fallback_review"]

    # Losing the serving fallback must not remove the comparative review.
    tie = _tick(first, 3, lambda *_: {"quality": 0, "memory": 1})
    assert tie["active"] is None and not tie["comparison"]["accepted"]
    assert _tick(first, 4, _safe)["active"] == prior.active
    assert _tick(first, 5, _unsafe)["active"] is None

    def prior_only(config, case):
        return {"quality": config["x"], "memory": 1 + config["x"]}

    # A safe fallback can serve until its own measurements deteriorate.
    assert _tick(second, 1, prior_only)["active"] == TARGET.initial
    dependent = Target(
        "consumer", {"n": 0}, {"n": [0, 1]}, dependencies={TARGET.name: digest(TARGET.initial)}
    )
    assert RSI.open(second).active(dependent) == dependent.initial
    assert _tick(second, 2, _unsafe)["active"] is None
    for target in (TARGET, dependent):
        with pytest.raises(RequalificationRequired):
            RSI.open(second).active(target)


@pytest.mark.slow
def test_retiring_invalidated_dependent_never_restores_stale_fallback(verified_profile):
    path, prior = verified_profile
    with Lifecycle(path / "lifecycle.sqlite") as source:
        proof = source.adoption_result(TARGET.name, pass_id=prior.run_id)
    with Lifecycle() as registry:
        pins = {"dependency": digest(registry.initialize("dependency", {"revision": 1}))}
        registry.initialize(TARGET.name, TARGET.initial, dependencies=pins)
        registry.adopt(
            TARGET.name,
            expected=TARGET.initial,
            configuration=prior.active,
            result=proof,
            authorized=True,
            dependencies=pins,
        )
        for now, name in enumerate(("dependency", TARGET.name), start=1):
            row = Observation(str(now), registry.subject(name), "default", now, "rejected")
            decision = registry.monitor(
                name,
                observations=(row,),
                now=now,
                policy=EffectivenessPolicy(5, retire_after=1),
                authorized=True,
            )
            assert decision.action == "retire"
            with pytest.raises(RequalificationRequired):
                registry.active(name)
        last = registry.history(TARGET.name)[-1]["state"]
        assert last["active"] is None and last["rebind"]


@pytest.mark.slow
def test_suspension_blocks_transfer_at_source_and_recipient(tmp_path, verified_profile):
    path, _ = verified_profile
    source = shutil.copytree(path, tmp_path / "source")
    _tick(source, 1, _unsafe)
    recipient = Target("recipient", TARGET.initial, TARGET.space)

    def investigate(directory, target):
        return RSI.open(directory).improve(
            target=target,
            objective=GOAL,
            evaluator=_safe,
            development_cases=[1000, 1001],
            qualification_cases=[1010, 1011],
            budget=Budget(evaluations=5),
            search="grid",
        )

    # A fresh, independent requalification may restore eligibility.
    restored = shutil.copytree(source, tmp_path / "restored")
    _tick(restored, 2, _safe)
    assert investigate(restored, recipient).experiments[0]["strategy"] == "transfer"
    assert "transfer" not in investigate(source, recipient).search_strategies

    # A positive donor cannot override an adverse decision on this recipient.
    second = shutil.copytree(path, tmp_path / "second")
    _tick(second, 1, lambda c, i: _unsafe(c, i) if c["x"] else _safe(c, i))
    assert investigate(second, recipient).disposition == "qualified"
    result = RSI.open(second).improve(
        target=TARGET,
        objective=GOAL,
        evaluator=_safe,
        development_cases=[2000, 2001],
        qualification_cases=[2010, 2011],
        budget=Budget(evaluations=5),
        search="grid",
    )
    assert "transfer" not in result.search_strategies


def test_fallback_evidence_needs_a_bound_revision(tmp_path):
    with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
        registry.initialize(TARGET.name, TARGET.initial)
        with pytest.raises(ValueError, match="exact monitored head"):
            registry.monitor(
                TARGET.name,
                policy=EffectivenessPolicy(5),
                now=1,
                fallback_violations=("memory",),
                authorized=True,
            )
        with pytest.raises(TypeError, match="sequence"):
            registry.monitor(
                TARGET.name,
                policy=EffectivenessPolicy(5),
                now=1,
                fallback_violations="memory",
                authorized=True,
            )
        assert len(registry.history(TARGET.name)) == 1


def _options():
    return dict(
        target=TARGET,
        objective=GOAL,
        evaluator=_safe,
        development_cases=[0, 1],
        qualification_cases=[10, 11],
    )


def test_suspended_selector_allows_fixed_search_and_historical_replay(tmp_path):
    profile = RSI.open(tmp_path)
    options = {**_options(), "transfer": False, "budget": Budget(evaluations=5)}
    original = profile.improve(**options)
    pending = {**options, "qualification_cases": [12, 13]}

    def interrupted(config, case):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        profile.improve(**{**pending, "evaluator": interrupted})
    result = profile.maintain(
        target=profile.search_selector,
        objective=GOAL,
        evaluator=lambda *_: {"quality": 0, "memory": 2},
        policy=MaintenancePolicy([100, 101], now=1, authorized=True),
    )
    assert result["active"] is None
    assert RSI.open(tmp_path).improve(**options) == original
    with pytest.raises(RequalificationRequired):
        profile.improve(**pending)
    fresh = {**options, "qualification_cases": [14, 15]}
    for search in ("adaptive", ["grid", "random"]):
        with pytest.raises(RequalificationRequired):
            profile.improve(**fresh, search=search)
    # Failed admission did not consume the protected cases.
    fixed = profile.improve(**fresh, search="grid")
    assert fixed.disposition == "qualified"
    assert fixed.search_strategies == ("grid",) and fixed.recursion["selector"] == {}


def test_preflight_keeps_impossible_budgets_from_consuming_evidence(tmp_path):
    profile = RSI.open(tmp_path / "budget")
    options = _options()
    for budget, reason in (
        (Budget(compute_units=0), "insufficient-compute"),
        (Budget(compute_units=7), "insufficient-compute"),
        (Budget(seconds=0), "no-time"),
        (Budget(evaluations=3), "insufficient-evaluations"),
    ):
        plan = profile.plan(**options, budget=budget)
        assert not plan["ready"] and plan["blockers"] == [reason]
        assert plan["minimum_samples"] == 8 and not plan["verification_scheduled"]
        with pytest.raises(BudgetExceeded):
            profile.improve(**options, budget=budget)
    assert not profile.directory.exists()
    # Leave just enough effort for one challenger and the independent checks.
    budget = Budget(compute_units=8)
    plan = profile.plan(**options, budget=budget)
    assert plan["ready"] and plan["planned_samples"] == 8 and plan["search_evaluations"] == 1
    result = profile.improve(**options, budget=budget, search="grid")
    assert result.disposition == "qualified" and result.resource_usage["compute_units"] == 8


def test_preflight_distinguishes_automatic_and_estimated_limits(tmp_path):
    profile = RSI.open(tmp_path / "dry")
    options = _options()
    options["target"] = Target("binary", {"x": 0}, {"x": Integer(0, 1)})
    assert profile.plan(**options)["ready"]
    binary = profile.plan(**options, adoption="automatic_if_qualified")
    assert not binary["ready"] and binary["blockers"] == ["insufficient-competing-hypotheses"]
    estimates: dict[str, Any] = dict(cost_per_sample_usd=0.1, model_calls_per_sample=1)
    short = profile.plan(**options, **estimates, budget=Budget(max_cost_usd=0, model_calls=0))
    assert not short["ready"] and len(short["blockers"]) == 2
    exact = profile.plan(**options, **estimates, budget=Budget(max_cost_usd=0.8, model_calls=8))
    assert exact["ready"]
    assert not profile.directory.exists()


def test_recursive_plan_shows_when_only_direct_search_is_funded(tmp_path):
    profile = RSI.open(tmp_path / "preview")
    options = {**_options(), "recursive": True, "development_cases": [0, 1, 2]}
    plan = profile.plan(**options)
    assert plan["ready"] and not plan["recursion"]["ready"]
    assert plan["recursive_evaluations"] == 10
    assert plan["recursion"]["minimum_evaluations"] == 23
    enough = profile.plan(**options, budget=Budget(evaluations=63))
    assert enough["recursive_evaluations"] == 23 and enough["recursion"]["ready"]
    assert not profile.directory.exists()


def test_function_adapter_passes_shared_account_and_preserves_named_parameters():
    def measured(case, *, x, ledger):
        ledger.charge(model_calls=1)
        return case + x

    target = Target.function(measured, initial={"x": 0}, space={"x": [0, 1]}, version="1")
    account = Ledger(Budget(model_calls=1))
    assert target.execute({"x": 1}, 4, account) == 5
    assert account.usage["model_calls"] == 1
    with pytest.raises(BudgetExceeded):
        target.execute({"x": 1}, 4, account)

    named = Target.function(
        lambda case, ledger: case + ledger,
        initial={"ledger": 0},
        space={"ledger": [0, 1]},
        version="1",
    )
    assert named.execute({"ledger": 1}, 7, account) == 8
    positional = Target.function(
        lambda ledger, x: ledger + x, initial={"x": 0}, space={"x": [0, 1]}, version="1"
    )
    assert positional.execute({"x": 1}, 7, account) == 8


def _secondary(config, case):
    quality, retention = ((0, 1), (1, 0), (0.9, 1))[config["x"]]
    return {"quality": quality, "retention": retention}


def _vector():
    return {
        **_options(),
        "objective": Objective(maximize=("quality", "retention")),
        "evaluator": _secondary,
        "search": "grid",
        "budget": Budget(evaluations=5),
    }


def test_secondary_loss_preserves_raw_scores_and_restart_order(tmp_path, monkeypatch):
    tell = SearchSession.tell
    calls = []

    def measure(config, case):
        calls.append((config["x"], case))
        return _secondary(config, case)

    def interrupt(session, ticket, result):
        tell(session, ticket, result)
        raise TimeoutError

    args = {**_vector(), "evaluator": measure}
    with monkeypatch.context() as patch:
        patch.setattr(SearchSession, "tell", interrupt)
        with pytest.raises(TimeoutError):
            RSI.open(tmp_path).improve(**args)
    result = RSI.open(tmp_path).improve(**args)
    assert result.disposition == "qualified" and result.best_candidate == {"x": 2}
    assert result.frontier == ({"x": 2},)
    lost, kept = result.experiments
    assert lost["scores"] == (1, 0) and lost["reward"] == 0
    assert kept["scores"] == (0.9, 1) and kept["reward"] > 0
    assert len(calls) == len(set(calls)) == 10 and (1, 10) not in calls
    assert RSI.open(tmp_path).improve(**args) == result


def test_secondary_filter_preserves_earlier_journal_rules(tmp_path, monkeypatch):
    # Simulate an interrupted admission from before protected development credit.
    save = Journal.save

    def legacy(journal):
        del journal.state["secondary_losses_v1"]
        save(journal)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(Journal, "save", legacy)
        with pytest.raises(TimeoutError):
            RSI.open(tmp_path).improve(**_vector())
    result = RSI.open(tmp_path).improve(**_vector())
    assert result.disposition == "rejected" and result.best_candidate == {"x": 1}
    assert result.experiments[0]["reward"] > 0
    assert RSI.open(tmp_path).improve(**_vector()) == result


def test_secondary_loss_respects_direction_groups_and_fresh_decisions(tmp_path):
    def measure(config, case):
        x = config["x"]
        # The large group improves by one. The other group loses two.
        cost = (4 if case["group"] == "large" else 7) if x == 1 else 5
        if x == 2 and case["phase"] == "qualification":
            cost += 1
        return {"quality": (0, 1, 0.9)[x], "cost": cost, "memory": 1}

    goal = Objective(maximize="quality", minimize="cost", constraints=["memory <= 1"])
    cases = [
        {"phase": "dev", "group": group, "i": i}
        for i, group in enumerate(("large", "large", "large", "small"))
    ]
    args = {
        **_vector(),
        "objective": goal,
        "evaluator": measure,
        "group_key": "group",
        "development_cases": cases,
        "qualification_cases": [{"phase": "qualification", "group": i} for i in (3, 4)],
    }
    result = RSI.open(tmp_path).improve(**args)
    # Development and review both average the two group means, 4 and 7.
    assert result.experiments[0]["scores"] == (0, 1, -5.5)
    assert result.experiments[0]["reward"] == 0
    assert result.best_candidate == {"x": 2} and result.disposition == "rejected"
    assert result.improvements["qualification"]["metrics"]["cost"]["mean"] == -1
    auto = {**args, "budget": Budget(), "adoption": "automatic_if_qualified"}
    stopped = RSI.open(tmp_path / "auto").improve(**auto)
    assert stopped.disposition == "insufficient-competing-hypotheses"
    assert stopped.active == TARGET.initial


def test_secondary_loss_never_earns_recursive_or_transfer_credit(tmp_path):
    def loss(config, case):
        return {"quality": config["x"], "retention": int(config["x"] == 0)}

    args = {
        **_vector(),
        "evaluator": loss,
        "development_cases": [1, 2, 3],
        "budget": Budget(evaluations=63),
        "recursive": True,
        "search": "adaptive",
    }
    result = RSI.open(tmp_path / "recursive").improve(**args)
    assert result.disposition == "no-eligible-proposal"
    assert result.recursion["stop_reason"] == "no-development-gain"
    level = result.recursion["levels"][0]
    assert level["baseline_utility"] == 0
    assert all(t["scores"] == (0,) for t in level["candidates"])
    assert all(t["reward"] == 0 for t in result.experiments)

    recipient = Target("recipient", TARGET.initial, TARGET.space)
    profile = RSI.open(tmp_path / "transfer")
    profile.improve(**_vector())
    failed = profile.improve(
        **{
            **_vector(),
            "evaluator": loss,
            "target": recipient,
            "development_cases": [100, 101],
            "qualification_cases": [110, 111],
        }
    )
    assert failed.experiments[0]["strategy"] == "transfer"
    assert failed.experiments[0]["scores"] == (2, 0)
    assert failed.disposition == "no-eligible-proposal"
    with DiscoveryLibrary(profile.directory / "knowledge.sqlite", context="profile") as library:
        replica = library.get(failed.discoveries[-1])
        assert replica.failure == "protected failure" and not replica.promising


@pytest.mark.parametrize("history_safe", [False, True])
def test_contextual_secondary_loss_has_zero_utility(tmp_path, history_safe):
    from examples.strategy_reuse import investigation

    profile = RSI.open(tmp_path)

    def options(name, strategy, seed, safe):
        params = investigation(name, strategy=strategy, seed=seed)

        def measure(config, case):
            return {"punctual": int(config["wait"] == 0), "guard": int(safe or config["wait"] != 0)}

        return {
            **params,
            "objective": Objective(maximize=("punctual", "guard")),
            "evaluator": measure,
        }

    for method in ("grid", "random"):
        for seed in range(4):
            profile.improve(**options(f"{method}-{seed}", method, seed, history_safe))
    args = options("recipient", "adaptive", 0, False)
    result = profile.improve(**args)
    assert result.recursion["scope"] == profile.plan(**args)["contextual"]["scope"]
    assert result.recursion["sources"] == 8
    reason = "no-development-gain" if history_safe else "insufficient-support"
    assert result.recursion["stop_reason"] == reason
    assert result.recursion["cumulative_gain"] == 0
