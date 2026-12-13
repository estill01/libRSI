"""Experimental design, exposure and simultaneous inference through public APIs."""

import json
from dataclasses import dataclass, replace

import pytest

from librsi.experimental import (
    BayesianDesign,
    EvidenceLedger,
    Intervention,
    Probe,
    SequentialStudy,
    counterfactual,
    paired_effect,
    paired_power,
    sample_balance,
    sample_size,
)
from librsi.identity import digest
from librsi.resources import Budget, BudgetExceeded, Ledger


def _checkpoint(value):
    return json.loads(json.dumps(value.to_dict()))


def _resign(data):
    data.pop("root")
    return {**data, "root": digest(data)}


def test_split_families_binding_and_exposures_survive_restart_without_payloads():
    ledger = EvidenceLedger()
    cases = [{"id": "u1", "payload": "private-1"}, {"id": "u2", "payload": "private-2"}]
    key = ledger.reserve("development", cases, families=["same", "same"])
    assert key == ledger.reserve("development", cases, families=["same", "same"])
    ledger.expose("development", "optimizer", purpose="development")
    for conflict in (
        [{"id": "other", "payload": "private-2", "expected": 99}],
        [{"task_id": "u1", "payload": "fresh"}],
    ):
        with pytest.raises(ValueError, match="overlap"):
            ledger.reserve("validation", conflict)
    with pytest.raises(ValueError, match="overlap"):
        ledger.reserve("validation", ["fresh"], families=["same"])
    ledger.reserve("qualification", ["fresh"])
    with pytest.raises(ValueError, match="protected"):
        ledger.expose("qualification", "tester", purpose="assessment")
    seal = ledger.seal("qualification", candidates=["b", "a"], scorer="v2")
    with pytest.raises(ValueError, match="protected"):
        ledger.expose("qualification", "optimizer", purpose="development")
    ledger.expose("qualification", "tester", purpose="assessment")
    ledger.expose("qualification", "reviewer", purpose="audit")
    snapshot = _checkpoint(ledger)
    assert "private" not in json.dumps(snapshot)
    resumed = EvidenceLedger.from_dict(snapshot)
    assert resumed.exposures == ledger.exposures
    assert resumed.seal("qualification", candidates=["a", "b"], scorer="v2") == seal
    with pytest.raises(ValueError, match="sealed"):
        resumed.seal("qualification", candidates=["c"], scorer="v2")
    with pytest.raises(ValueError, match="changed"):
        resumed.reserve("qualification", ["different"])
    with pytest.raises(ValueError, match="digest"):
        EvidenceLedger.from_dict(dict(snapshot, exposures=[]))
    with pytest.raises(ValueError, match="inconsistent"):
        EvidenceLedger.from_dict(_resign(dict(snapshot, extra=True)))
    snapshot["splits"]["qualification"]["ids"][0] = "bad"
    with pytest.raises(ValueError, match="fingerprint"):
        EvidenceLedger.from_dict(_resign(snapshot))


def test_split_validation_and_typed_cases():
    @dataclass
    class Case:
        case_id: str
        payload: str

    ledger = EvidenceLedger()
    for invalid in ("a", [], [Case("id", "one"), Case("id", "two")], ["x", "x"], [Case(" ", "x")]):
        with pytest.raises(ValueError):
            ledger.reserve("training", invalid)
    with pytest.raises(ValueError, match="family"):
        ledger.reserve("training", [1, 2], families=["a"])
    ledger.reserve("training", [Case("case", "text")])
    with pytest.raises(ValueError, match="overlap"):
        ledger.reserve("test", [{"case_id": "changed", "payload": "text"}])
    with pytest.raises(ValueError):
        ledger.expose("test", "a", purpose="unknown")
    with pytest.raises(ValueError):
        ledger.seal("test", candidates=(), scorer="v1")
    with pytest.raises(ValueError, match="distinct"):
        ledger.seal("training", candidates=["a", "a"], scorer="v1")


def test_signed_differences_power_and_smallest_sample():
    result = paired_effect([1, 0, -1], comparisons=2, looks=3)
    assert result.wins == result.losses == result.ties == 1
    assert result.lower == pytest.approx(-result.upper)
    assert result.alpha == pytest.approx(0.05 / 6)
    assert result.to_dict()["n"] == 3
    assert paired_effect([1], method="finite").lower == 1
    assert paired_power(10, effect=0, sd=1) == pytest.approx(0.05)
    assert sample_size(effect=0.4, sd=1) == 52
    # A large noncentrality with few degrees of freedom can give a NaN
    # opposite-tail CDF even though the two-sided power is well resolved.
    assert paired_power(4, effect=0.5, sd=0.1, comparisons=6, looks=3) == pytest.approx(
        0.6849976556
    )
    assert sample_size(effect=0.5, sd=0.1, comparisons=6, looks=3) == 5
    settings = dict(effect=-0.7, sd=2, comparisons=3, looks=2)
    required = sample_size(**settings)
    assert paired_power(required, **settings) >= 0.8 > paired_power(required - 1, **settings)
    with pytest.raises(ValueError, match="cap"):
        sample_size(effect=0.001, sd=1, maximum=10)
    with pytest.raises(ValueError, match="nonzero"):
        sample_size(effect=0, sd=1)
    with pytest.raises(ValueError, match="positive"):
        paired_power(1, effect=0.1, sd=0)


@pytest.mark.parametrize(
    "values,kwargs",
    [
        ([1], {}),
        ([1, 2], {"bounds": (0, 1)}),
        ([1, True], {}),
        ([], {"method": "finite"}),
        ([1, 2], {"method": "hoeffding"}),
        ([float("nan")], {}),
    ],
)
def test_invalid_effects(values, kwargs):
    with pytest.raises(ValueError):
        paired_effect(values, **kwargs)


@pytest.mark.parametrize("score,expected", [(1, "superior"), (-1, "futile"), (0, "inconclusive")])
def test_sequential_interim_spending_checkpoint_and_terminal_stop(score, expected):
    study = SequentialStudy(candidates=["a", "b"], looks=[2, 20, 30], bounds=(-1, 1))
    item = {"a": score, "b": score}
    assert study.observe("0", item) is None
    initial = study.observe("1", item)
    assert initial.disposition == "continue"
    assert initial.effects[0][1].alpha == pytest.approx(0.05 / 6)
    snapshot = _checkpoint(study)
    study = SequentialStudy.from_dict(snapshot)
    with pytest.raises(ValueError):
        SequentialStudy.from_dict(dict(snapshot, units=[]))
    with pytest.raises(ValueError):
        study.observe("0", item)
    with pytest.raises(ValueError):
        study.observe("2", {"a": 1})
    with pytest.raises(ValueError):
        study.observe("2", {"a": 1, "b": -2})
    for i in range(2, 30):
        study.observe(str(i), item)
        if study.stopped:
            break
    final = study.history[-1]
    assert final.disposition == expected
    assert final.n == (30 if expected == "inconclusive" else 20)
    assert SequentialStudy.from_dict(_checkpoint(study)).history == study.history
    with pytest.raises(RuntimeError, match="stopped"):
        study.observe("31", item)


@pytest.mark.parametrize("looks,threshold", [([1, 1], 0), ([3, 1], 0), ([1, 2], -2)])
def test_invalid_sequential_schedule(looks, threshold):
    with pytest.raises(ValueError):
        SequentialStudy(candidates=["a"], looks=looks, bounds=(-1, 1), threshold=threshold)


def test_bayesian_information_cost_chooses_fidelities_and_reallocates():
    cheap = Probe("pilot", "dev", "low", 1, {"a": 0.9, "b": 0.1})
    exact = Probe("reference", "audit", "high", 10, {"a": 1, "b": 0})
    correlated = replace(exact, name="another", family="dev")
    null = replace(cheap, name="null", family="uniform", predictions={"a": 0.6, "b": 0.6})
    designer = BayesianDesign({"a": 0.5, "b": 0.5}, [exact, cheap, correlated, null])
    assert designer.information_gain("reference") == 1
    assert designer.information_gain("pilot") == pytest.approx(0.5310044064)
    assert designer.choose(0.5) is None and designer.choose(11) == cheap
    ledger = Ledger(Budget())
    pilot = designer.investigate(lambda _: True, available=1, ledger=ledger)
    assert pilot[0].posterior["a"] == 0.9
    assert designer.choose(11) == exact
    assert designer.information_gain("reference") < 1
    with pytest.raises(ValueError, match="fresh"):
        designer.observe("another", True)
    history = designer.investigate(lambda _: False, available=20, ledger=ledger)
    assert len(history) == 1 and designer.posterior["b"] == 1
    assert len(designer.history) == 2
    assert ledger.usage["compute_units"] == 11 and ledger.usage["evaluations"] == 2
    assert designer.choose(40) is None


def test_discovery_preconditions_and_impossible_results():
    a = Probe("a", "domain", "fast", 3, {"x": 1, "y": 1})
    with pytest.raises(ValueError):
        replace(a, cost=-1)
    with pytest.raises(ValueError):
        replace(a, predictions={"x": 2, "y": 1})
    prior = {"x": 0.2, "y": 0.8}
    with pytest.raises(ValueError):
        BayesianDesign(prior, [a, a])
    with pytest.raises(ValueError):
        BayesianDesign({"x": 0.1, "y": 0.2}, [a])
    with pytest.raises(ValueError):
        BayesianDesign({"x": 1}, [a])
    designer = BayesianDesign(prior, [a])
    with pytest.raises(ValueError, match="negative"):
        designer.choose(-0.01)
    with pytest.raises(ValueError, match="contradicts"):
        designer.observe("a", False)
    assert not designer.history


def test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift():
    claim = Intervention("The setting reduces score", {"adjust": 0, "keep": 3}, {"adjust": 2})
    calls = []

    def measure(config, case, env, seed):
        calls.append((config["adjust"], case, env, seed))
        return case * 10 + seed + config["keep"] - config["adjust"]

    def separate(config, case, env, seed):
        return case * 10 + seed + 3 - config["adjust"]

    cases = [1, 2, 3]
    ledger = Ledger(Budget())
    result = counterfactual(
        claim,
        cases,
        {"first": measure, "replicate": separate},
        environments=["a", "b"],
        seed=3,
        ledger=ledger,
        higher_is_better=False,
        families=["unit", "unit", "other"],
    )
    assert result.robust and result.replicated
    assert result.to_dict()["intervention"] == claim.root
    assert result.seeds == (3, 4, 5)
    assert ledger.usage["evaluations"] == 24
    assert calls[:4] == [(0, 1, "a", 3), (2, 1, "a", 3), (2, 2, "a", 4), (0, 2, "a", 4)]
    for row in result.runs:
        assert row.effect.n == 2 and row.effect.lower == 2
        assert row.effect.alpha == pytest.approx(0.05 / 4)
    changed = counterfactual(
        claim,
        cases,
        {"unreliable": lambda cfg, x, env, seed: cfg["adjust"] * (1 if env == "a" else -1)},
        environments=["a", "b"],
        ledger=Ledger(Budget()),
    )
    assert not changed.robust and not changed.replicated
    assert changed.runs[0].effect.lower > 0 and changed.runs[1].effect.upper < 0
    with pytest.raises(ValueError, match="distinct"):
        counterfactual(
            claim, cases, {"a": measure, "b": measure}, environments=["a"], ledger=ledger
        )
    with pytest.raises(BudgetExceeded):
        counterfactual(
            claim, cases, {"a": measure}, environments=["a"], ledger=Ledger(Budget(evaluations=2))
        )
    with pytest.raises(ValueError):
        replace(claim, changes={"unknown": 3})
    with pytest.raises(ValueError):
        replace(claim, changes={"adjust": 0})


def test_sample_shift_and_missing_strata():
    result = sample_balance(["small", "small", "misc"], {"large": 0.5, "small": 0.5})
    assert result.total_variation == pytest.approx(0.5)
    assert result.underrepresented == result.missing == ("large",)
    with pytest.raises(ValueError):
        sample_balance(["a"], {"a": 0})
