"""Paid learning in a profile, separate from ordinary search and serving authority."""

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from examples.strategy_reuse import investigation, populate
from librsi.autonomous import RSI, Budget, ContextualPolicy, UnresolvedEvaluation
from librsi.autonomous.journal import Journal
from librsi.contextual import ReuseEconomics
from librsi.identity import digest
from librsi.service.autonomous import ImprovementBinding, RegisteredImprovements


@pytest.fixture
def profile(tmp_path):
    instance = RSI.open(tmp_path)
    assert populate(instance) == 48
    return instance


def test_contextual_profile(profile, monkeypatch):
    """A qualified selector drives the real search, including across a process restart."""
    cold = investigation("small", uses=1)
    skipped = profile.improve(**cold)
    assert skipped.recursion["stop_reason"] == "not-worthwhile"
    assert skipped.recursion["cost"] == 0
    assert skipped.recursion["forecast"]["expected_net"] < 0
    assert skipped.experiments[0]["strategy"] == "random"

    params = investigation("batch")
    expected = profile.plan(**params)
    assert expected["contextual"]["minimum_groups"] == 8
    assert expected["contextual"]["record_only"] is False
    decisions = []
    original = Journal.save

    def checkpoint(journal):
        original(journal)
        if "recursion" in journal.state and "available" not in journal.state:
            decisions.append(digest(journal.state["recursion"]))
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(Journal, "save", checkpoint)
        with pytest.raises(KeyboardInterrupt):
            profile.improve(**params)
    assert decisions
    result = RSI.open(profile.directory).improve(**params)
    assert digest(result.recursion) == decisions[0]
    selector = result.recursion
    assert selector["qualified"] and selector["sources"] == 9
    assert selector["forecast"]["source"] == "history"
    assert selector["cost"] == selector["forecast"]["required_evaluations"]
    assert selector["qualification"]["effect"]["n"] == 3
    assert selector["confirmation"]["accepted"]
    assert result.experiments[0]["strategy"] == "grid"
    assert result.disposition == "qualified"
    assert result.best_candidate == {"wait": 0}
    assert result.active == {"wait": 63}
    assert result.resource_usage["evaluations"] == len(result.experiments) + 3 + selector["cost"]
    assert profile.improve(**params).to_dict() == result.to_dict()
    with pytest.raises(ValueError, match="run id"):
        profile.improve(**investigation("batch", uses=1))


def test_contextual_scope_and_drift(profile):
    params = investigation("new")
    params["development_cases"] = investigation("grid-2", strategy="grid")["development_cases"]
    with pytest.raises(ValueError, match="evidence already used"):
        profile.improve(**params)
    # Recovery after a rejected admission cannot inherit a partial reservation.
    params = investigation("new")
    params["contextual"] = replace(params["contextual"], pool=None)
    independent = profile.improve(**params)
    assert independent.recursion["stop_reason"] == "no-compatible-history"
    changed = investigation("new-scale")
    changed["contextual"] = replace(changed["contextual"], features={"dimensions": 2})
    assert profile.improve(**changed).recursion["stop_reason"] == "no-compatible-history"
    revision = investigation("new-source", uses=1)
    revision["scorer_id"] = "different"
    assert profile.improve(**revision).recursion["sources"] == 0
    few = investigation("sparse")
    few["development_cases"] = few["development_cases"][:2]
    assert profile.plan(**few)["recursive_evaluations"] == 0
    assert profile.improve(**few).recursion["stop_reason"] == "insufficient-independent-tasks"


def test_contextual_costs_and_registration(tmp_path):
    params = investigation("first")
    profile = RSI.open(tmp_path / "preview")
    assert profile.plan(**params)["ready"] and not profile.directory.exists()
    assert profile.plan(**investigation("grid", strategy="grid"))["contextual"]["record_only"]
    for invalid in ({"search": "grid"}, {"transfer": False}, {"contextual": True}):
        with pytest.raises((ValueError, TypeError), match="contextual"):
            profile.plan(**{**params, **invalid})
    for invalid in (
        {"pool": " "},
        {"history_limit": False},
        {"history_limit": 2**63},
        {"panel_size": 1},
        {"alpha": 1},
        {"features": {"size": float("nan")}},
        {"economics": None},
    ):
        with pytest.raises((ValueError, TypeError)):
            replace(params["contextual"], **invalid)
    settings = ContextualPolicy(ReuseEconomics(2, 3, 1, 1))
    assert settings.pool is None
    fields = dict(params)
    del fields["run_id"]
    with pytest.raises(ValueError, match="direct development"):
        replace(profile._request(**fields), calibration="proxy")
    binding = ImprovementBinding(name="learning", **fields)
    endpoint = RegisteredImprovements(tmp_path, [binding])
    assert (
        endpoint.request("plan", "learning")["data"]["contextual"]
        == profile.plan(**params)["contextual"]
    )
    planned = endpoint.request("improve", "learning", run_id="first")["data"]
    assert planned["recursion"]["sources"] == 0
    assert endpoint.request("improve", "learning", run_id="first")["data"] == planned
    with pytest.raises(TypeError):
        replace(binding, contextual={})


def test_contextual_budget_is_a_hard_limit(profile):
    params = investigation("tight")
    params["budget"] = Budget(evaluations=5)
    run = profile.improve(**params)
    assert run.recursion["stop_reason"] == "insufficient-budget"
    assert run.resource_usage["evaluations"] <= 5
    assert run.recursion["cost"] == 0


def test_contextual_history_integrity(profile, monkeypatch):
    """Changing a pinned training run during an interruption cannot retune the study."""
    params = investigation("snapshot")
    with monkeypatch.context() as patch:

        def abort(*args):
            raise KeyboardInterrupt

        patch.setattr(Journal, "selector", abort)
        with pytest.raises(KeyboardInterrupt):
            profile.improve(**params)
    with closing(sqlite3.connect(profile.directory / "investigations.sqlite")) as db, db:
        db.execute("UPDATE runs SET root='corrupt' WHERE id='grid-1'")
    with pytest.raises(ValueError, match="source changed"):
        profile.improve(**params)


def test_interrupted_selector_never_reopens_a_panel(profile, monkeypatch):
    params = investigation("partial")
    original = Journal.save

    def checkpoint(journal):
        original(journal)
        info = journal.state.get("learning", {})
        if (
            info.get("started")
            and not info.get("pending")
            and journal.ledger.usage["evaluations"] == 2
        ):
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(Journal, "save", checkpoint)
        with pytest.raises(KeyboardInterrupt):
            profile.improve(**params)
    partial = profile.improve(**params)
    assert partial.recursion["stop_reason"] == "interrupted-comparison"
    assert partial.recursion["cost"] == 1
    assert partial.experiments[0]["strategy"] == "random"
    assert partial.resource_usage["evaluations"] == len(partial.experiments) + 4


def test_unresolved_selector_dispatch_is_fenced(profile):
    params = investigation("interrupted")
    normal = params["evaluator"]
    disputed = []

    def fail(config, case):
        if config["wait"] != 63:
            disputed.append((config, case))
            raise KeyboardInterrupt
        return normal(config, case)

    params["evaluator"] = fail
    with pytest.raises(KeyboardInterrupt):
        profile.improve(**params)
    with pytest.raises(UnresolvedEvaluation, match="unresolved selector evaluation") as exc:
        profile.improve(**params)
    assert len(disputed) == 1

    assert exc.value.run_id == params["run_id"]
    receipt = dict(operation_id=exc.value.operation_id, additional_usage={"cost_usd": 0.25})

    def settle(**overrides):
        profile.reconcile_selector(params["target"], params["run_id"], **{**receipt, **overrides})

    with pytest.raises(ValueError, match="matching unresolved"):
        settle(operation_id="unknown")
    with pytest.raises(ValueError, match="provider meter"):
        settle(additional_usage={"evaluations": 1})
    with pytest.raises(KeyError):
        profile.reconcile_selector(params["target"], "missing", **receipt)
    with pytest.raises(ValueError, match="another target"):
        profile.reconcile_selector(
            replace(params["target"], version="changed"), params["run_id"], **receipt
        )
    settle()
    settle()
    params["evaluator"] = normal
    result = profile.improve(**params)
    assert result.recursion["stop_reason"] == "interrupted-comparison"
    assert result.recursion["settlement"].to_dict() == receipt
    assert result.resource_usage["cost_usd"] == 0.25
    assert result.recursion["cost"] == 1
    settle()
    with pytest.raises(ValueError, match="matching unresolved"):
        settle(additional_usage={})
    assert profile.improve(**params).to_dict() == result.to_dict()


@pytest.mark.parametrize("nested", [False, True])
def test_selector_callback_failure_is_paid(profile, nested):
    params = investigation("reject")
    normal = params["evaluator"]
    failed = []

    def fail(config, case, *, ledger):
        if config["wait"] != 63 and not failed:
            failed.append(config)
            if nested:
                ledger.charge(evaluations=1)
                pytest.fail("a callback added evaluations outside the matched comparison")
            raise ValueError("invalid measurement")
        return normal(config, case)

    params["evaluator"] = fail
    result = profile.improve(**params)
    assert failed
    assert result.recursion["stop_reason"] == "evaluation-failed"
    assert result.recursion["cost"] == 1
    assert not result.recursion["qualified"]
    assert result.experiments[0]["strategy"] == "random"
    assert result.resource_usage["evaluations"] == len(result.experiments) + 4


def test_contextual_uses_comparable_prefixes_before_limiting_history(tmp_path):
    profile = RSI.open(tmp_path)
    for method in ("grid", "random"):
        for seed in range(3):
            params = investigation(f"large-{method}-{seed}", strategy=method, seed=seed)
            params["budget"] = Budget(evaluations=20)
            result = profile.improve(**params)
            assert result.resource_usage["evaluations"] == 20
    # An unrelated problem cannot evict the last necessary example.
    other = investigation("other", strategy="grid")
    other["contextual"] = replace(other["contextual"], features={"size": 10})
    profile.improve(**other)
    params = investigation("similar")
    params["contextual"] = replace(params["contextual"], history_limit=6)
    result = profile.improve(**params)
    assert result.recursion["sources"] == 6 and result.recursion["qualified"]
    assert result.experiments[0]["strategy"] == "grid"
    assert profile.history()[0]["resource_usage"]["evaluations"] == 20
    another = investigation("next")
    another["contextual"] = replace(another["contextual"], history_limit=1)
    recent = profile.improve(**another)
    assert recent.recursion["sources"] == 1
    assert recent.recursion["stop_reason"] == "insufficient-support"


def test_contextual_compute_reserves_are_enforced(profile):
    params = investigation("limited")
    params["budget"] = Budget(evaluations=80, compute_units=23)
    assert not profile.plan(**params)["ready"]
    params["budget"] = Budget(evaluations=80, compute_units=40)
    plan = profile.plan(**params)
    assert plan["planned_samples"] == 40 and plan["recursive_evaluations"] == 16
    result = profile.improve(**params)
    assert result.recursion["cost"] == 0
    assert result.recursion["stop_reason"] == "insufficient-budget"
    assert len(result.experiments) == 3
    assert result.resource_usage["compute_units"] == 40
    params = investigation("just-enough")
    params["budget"] = Budget(evaluations=80, compute_units=78)
    approved = profile.improve(**params)
    assert approved.recursion["qualified"]
    assert len(approved.experiments) == 1
    assert approved.resource_usage["compute_units"] == 78
    assert approved.disposition == "qualified"
