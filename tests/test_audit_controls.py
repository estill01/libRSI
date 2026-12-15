"""Focused regressions for accounting at cancellation and recovery boundaries."""

import json
from decimal import localcontext

import pytest

from librsi.reasoning.inference import Model, Reply
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger


@pytest.mark.parametrize("stop", ["cancel", "deadline", "overrun"])
def test_model_settles_the_entire_invoice_before_reporting_failure(stop):
    now = [0.0]
    ledger = Ledger(Budget(seconds=1, model_calls=1, tokens=8), clock=lambda: now[0])
    child = ledger.child("optimizer").child("model")

    def generate(_):
        if stop == "cancel":
            child.cancel()
        elif stop == "deadline":
            now[0] = 1.0
        return Reply("answer", tokens=9 if stop == "overrun" else 3, cost_usd=0.17)

    with pytest.raises(Cancelled if stop == "cancel" else BudgetExceeded):
        Model("test", generate, max_tokens=8).complete([], child)
    restored = Ledger.resume(json.loads(json.dumps(ledger.checkpoint())), clock=lambda: now[0])
    for account in (
        restored,
        restored.child("optimizer"),
        restored.child("optimizer").child("model"),
    ):
        assert account.usage["model_calls"] == 1
        assert account.usage["cost_usd"] == 0.17
        assert account.usage["tokens"] == (9 if stop == "overrun" else 3)
    if stop == "cancel":
        restored.child("sibling").check()
        with pytest.raises(Cancelled):
            restored.child("optimizer").child("model").check()
    elif stop == "deadline":
        with pytest.raises(BudgetExceeded, match="seconds"):
            restored.check()
    else:
        with pytest.raises(Cancelled):
            restored.check()


def test_cancellation_during_before_send_refunds_without_invoking_provider():
    ledger = Ledger(Budget(model_calls=1, tokens=8, max_cost_usd=1))
    child = ledger.child("model")
    calls = []

    def generate(messages):
        calls.append(messages)
        return Reply("answer", tokens=3, cost_usd=0.17)

    with pytest.raises(Cancelled):
        Model("test", generate, max_tokens=8, max_cost_usd=1).complete(
            [], child, before_send=child.cancel
        )
    assert not calls
    assert ledger.remaining_model_calls == 1
    assert ledger.remaining_tokens == 8
    assert ledger.remaining_cost_usd == 1


def test_meter_totals_and_caps_are_independent_of_host_decimal_precision():
    ledger = Ledger(Budget(max_cost_usd=1))
    ledger.child("first").charge(cost_usd=0.99, operation_id="first")
    with localcontext() as context:
        context.prec = 2
        with ledger.child("second").reserve(cost_usd=0.01) as hold:
            hold.settle(cost_usd=0.009)
        assert ledger.remaining_cost_usd == 0.001
        ledger.child("third").charge(cost_usd=0.001, operation_id="third")
        with pytest.raises(BudgetExceeded, match="cost_usd"):
            ledger.child("fourth").charge(cost_usd=0.001)
        restored = Ledger.resume(ledger.checkpoint())
    assert restored.remaining_cost_usd == 0
    with pytest.raises(BudgetExceeded, match="cost_usd"):
        restored.charge(cost_usd=1e-30)


def test_resume_preserves_elapsed_interval_when_clock_origin_changes():
    now = [0.0]
    ledger = Ledger(Budget(seconds=0.1), clock=lambda: now[0])
    now[0] = 0.1
    with pytest.raises(BudgetExceeded, match="seconds"):
        ledger.check()
    restored = Ledger.resume(ledger.checkpoint(), clock=lambda: 1_000_000.0)
    assert restored.usage["seconds"] == 0.1
    with pytest.raises(BudgetExceeded, match="seconds"):
        restored.charge(evaluations=1)


def test_uncapped_telemetry_cannot_bypass_an_ancestor_or_replace_a_declared_maximum():
    root = Ledger(Budget(model_calls=1, tokens=1))
    child = root.child("nested", Budget())
    with (
        pytest.raises(BudgetExceeded, match="upper bounds"),
        child.reserve(model_calls=1, uncapped=("tokens",)),
    ):
        pytest.fail("ancestor cap ignored")
    for meter in ("cost_usd", "unknown"):
        with (
            pytest.raises(ValueError, match="uncapped"),
            child.reserve(cost_usd=1, uncapped=(meter,)),
        ):
            pytest.fail("invalid reservation")
    assert root.remaining_model_calls == 1 and root.remaining_tokens == 1
    with child.reserve(model_calls=1, uncapped=("cost_usd",)) as hold:
        hold.settle(model_calls=1, cost_usd=0.25)
    assert root.usage["cost_usd"] == 0.25 and root.remaining_model_calls == 0


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_interrupted_search_never_reissues_work_from_a_stopped_branch(tmp_path, stop):
    from librsi.search import SearchSession, search

    now = [0.0]
    ledger = Ledger(Budget(evaluations=2), clock=lambda: now[0])
    branch = ledger.child("grid", Budget(seconds=1))
    options = dict(
        space={"x": [0, 1]},
        strategy="grid",
        checkpoint=tmp_path / "study.json",
        problem_id="fixed-v1",
    )
    ticket = SearchSession(**options, ledger=ledger).ask()
    assert ticket is not None and ticket.operation_id
    if stop == "cancel":
        branch.cancel()
    else:
        now[0] = 1.0
    restored = Ledger.resume(ledger.checkpoint(), clock=lambda: 0.0)
    calls = []

    def evaluate(point):
        calls.append(point)
        return (point["x"],)

    with pytest.raises(Cancelled if stop == "cancel" else BudgetExceeded):
        search(**options, ledger=restored, evaluate=evaluate)
    assert not calls
    assert restored.usage["evaluations"] == 1
    restored.child("sibling").charge(evaluations=1)
    assert restored.remaining_evaluations == 0


@pytest.mark.parametrize("field", ["ids", "payloads", "families"])
def test_evidence_resume_rejects_noncanonical_identity_aliases(field):
    from librsi.experimental import EvidenceLedger
    from librsi.identity import digest

    ledger = EvidenceLedger()
    ledger.reserve("training", [{"id": "a", "payload": "x"}], families=["household"])
    snapshot = json.loads(json.dumps(ledger.to_dict()))
    snapshot.pop("root")
    items = snapshot["splits"]["training"][field]
    items[0] = items[0].upper()
    with pytest.raises(ValueError, match="fingerprint"):
        EvidenceLedger.from_dict({**snapshot, "root": digest(snapshot)})


def test_aliases_of_one_bound_executor_do_not_establish_independent_replication():
    from librsi.experimental import Intervention, counterfactual

    class Runner:
        def score(self, settings, case, environment, seed):
            return settings["offset"] + case

    runner = Runner()
    ledger = Ledger(Budget())
    claim = Intervention("Offset increases output", {"offset": 0}, {"offset": 1})
    with pytest.raises(ValueError, match="distinct"):
        counterfactual(
            claim,
            [0, 1],
            {"first": runner.score, "alias": runner.score},
            environments=["normal"],
            ledger=ledger,
        )
    assert ledger.usage["evaluations"] == 0
    independent = counterfactual(
        claim,
        [0, 1],
        {"first": runner.score, "second": Runner().score},
        environments=["normal"],
        ledger=ledger,
    )
    assert independent.replicated and ledger.usage["evaluations"] == 8


def test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work():
    from dataclasses import replace

    from librsi.resources import AllocationPolicy, Opportunity, Return

    policy = AllocationPolicy(periods=2, window=2, patience=1, depth_discount=0.5)
    cheap = Opportunity(
        "predictor", "simplify", (500, 80, 120), (Return(0, 0.05, 4, True),), 2, 0.1
    )
    alternative = Opportunity(
        "selector", "tune", (100,), (Return(0.12, 0, 1, True),), 3, 0.1, depth=1
    )
    ledger = Ledger(Budget(max_cost_usd=10))
    ledger.child(cheap.target).child(cheap.strategy).charge(cost_usd=4, operation_id="pilot")
    ledger.child(alternative.target).charge(cost_usd=1, operation_id="trial")
    restored = Ledger.resume(json.loads(json.dumps(ledger.checkpoint())))
    assert restored.remaining_cost_usd == 5
    best = policy.choose([alternative, cheap], available=restored.remaining_cost_usd)
    assert best is not None and best.opportunity == cheap
    assert best.future_uses == 200 and best.expected_net == 8 and best.historical_cost == 4
    restored.child(cheap.target).child(cheap.strategy).charge(cost_usd=cheap.next_cost)
    failed = replace(cheap, returns=(*cheap.returns, Return(0, 1, 2, False)))
    assert policy.forecast(failed).decision == "stagnation"
    funded = policy.choose([failed, alternative], available=restored.remaining_cost_usd)
    assert funded is not None and funded.opportunity == alternative
    assert funded.marginal_gain_per_use == 0.1 and funded.expected_net == 7
    restored.child(alternative.target).charge(cost_usd=alternative.next_cost)
    assert restored.usage["cost_usd"] == 10
    assert policy.choose([cheap, alternative], available=restored.remaining_cost_usd) is None


def test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule():
    from librsi.search import Real, SearchSession

    def run(diversity, improving):
        ledger = Ledger(Budget(evaluations=5))
        session = SearchSession(
            {"x": Real(0, 1)},
            ledger=ledger,
            selector={"exploration": 0, "patience": 4, "diversity": diversity},
            baseline=(0,),
        )
        for trial in range(1, 6):
            ticket = session.ask()
            assert ticket is not None
            session.tell(ticket, (trial if improving else 1,))
        assert session.ask() is None and ledger.remaining_evaluations == 0
        result = session.result()
        for name in result.strategies:
            history = result.selector["history"][result.trials[0].forecast["context"]]
            assert history[name] == [item.reward for item in result.trials if item.strategy == name]
            assert ledger.child(name).usage["evaluations"] == len(history[name])
        return result.trials

    stalled = run(1, False)
    steady = run(1, True)
    control = run(0, False)
    assert [trial.strategy for trial in stalled[:4]] == ["scipy"] * 4
    assert stalled[-1].strategy == "local"
    assert steady[-1].strategy == control[-1].strategy == "scipy"
    # With three observations and one improvement, the posterior is Beta(2,3).
    estimate = stalled[3].forecast
    assert estimate["expected_gain"] == pytest.approx(1 / 3)
    assert estimate["success_probability"] == pytest.approx(2 / 5)
    assert estimate["uncertainty"] == pytest.approx(0.2)
    assert estimate["information_gain"] == pytest.approx(0.24 / 36)
    assert stalled[4].forecast["uncertainty"] > estimate["uncertainty"]
    assert stalled[4].forecast["index"] == pytest.approx(1.25)


def test_bounded_intervals_control_error_across_looks_under_independent_binary_sampling():
    from math import comb

    from librsi.experimental import paired_effect

    looks = (12, 24)
    candidates = 2
    family_error_bound = 0.0
    for count in looks:
        for wins in range(count + 1):
            effect = paired_effect(
                [1] * wins + [-1] * (count - wins),
                method="hoeffding",
                bounds=(-1, 1),
                looks=len(looks),
                comparisons=candidates,
            )
            assert effect.alpha == 0.05 / (len(looks) * candidates)
            if not effect.lower <= 0 <= effect.upper:
                family_error_bound += candidates * comb(count, wins) / (2**count)
    # Sum exact binomial tail probabilities for a fair independent sign on
    # each unit. The union bound remains valid when looks reuse earlier units.
    assert 0 < family_error_bound <= 0.05


def test_final_bayesian_probe_cannot_update_the_posterior_after_cancellation():
    from librsi.experimental import BayesianDesign, Probe

    prior = {"a": 0.5, "b": 0.5}
    study = BayesianDesign(prior, [Probe("pilot", "train", "low", 1, {"a": 1, "b": 0})])
    ledger = Ledger(Budget(evaluations=1, compute_units=1))

    def cancelled(probe):
        ledger.child(probe.name).cancel()
        return True

    with pytest.raises(Cancelled):
        study.investigate(cancelled, available=1, ledger=ledger)
    assert study.posterior == prior and not study.history
    assert ledger.remaining_evaluations == ledger.remaining_compute_units == 0


def test_final_counterfactual_measurement_cannot_claim_replication_after_deadline():
    from librsi.experimental import Intervention, counterfactual

    now = [0.0]
    ledger = Ledger(Budget(evaluations=8, seconds=1), clock=lambda: now[0])
    claim = Intervention("Offset increases output", {"offset": 0}, {"offset": 1})

    def first(settings, case, environment, seed):
        return settings["offset"] + case

    def second(settings, case, environment, seed):
        if ledger.remaining_evaluations == 0:
            now[0] = 1.0
        return settings["offset"] + case

    with pytest.raises(BudgetExceeded, match="seconds"):
        counterfactual(
            claim,
            [0, 1],
            {"first": first, "second": second},
            environments=["normal"],
            ledger=ledger,
        )
    assert ledger.usage["evaluations"] == 8
