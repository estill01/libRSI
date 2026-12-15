"""Exercise paid probe dispatch and the evidence used for replication claims."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, Inexact, localcontext
from functools import partial
from threading import Event

import pytest

from librsi.experimental import (
    BayesianDesign,
    EvidenceLedger,
    Intervention,
    Probe,
    counterfactual,
    sample_balance,
)
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger

PRIOR = {"a": 0.5, "b": 0.5}
CLAIM = Intervention("Offset helps", {"offset": 0}, {"offset": 1})


def _study(pilot: float = 1, reference: float = 10) -> BayesianDesign:
    return BayesianDesign(
        PRIOR,
        [
            Probe("pilot", "training", "low", pilot, {"a": 0.9, "b": 0.1}),
            Probe("reference", "audit", "high", reference, {"a": 1, "b": 0}),
        ],
    )


@pytest.mark.parametrize(
    "pilot,reference,available,executions,invoice",
    [
        (0.1, 0.2, 0.3, ["pilot", "reference"], "0.3"),
        (0.10000000000000002, 0.9, 1, ["pilot"], "0.10000000000000002"),
        (0.25, 2**53, 2**53, ["pilot"], "0.25"),
    ],
)
def test_local_allowance_matches_exact_probe_invoices(
    pilot, reference, available, executions, invoice
):
    # Leave the parent uncapped so it cannot conceal a local overrun.
    ledger = Ledger(Budget())
    study = _study(pilot, reference)
    calls = []

    def execute(probe):
        calls.append(probe.name)
        return True

    with localcontext() as host:
        host.prec = 2
        host.traps[Inexact] = True
        history = study.investigate(execute, available=available, ledger=ledger)
    assert calls == [step.probe.name for step in history] == executions
    root = ledger.checkpoint()["body"]["nodes"][0]
    assert root["usage"]["evaluations"] == str(len(executions))
    assert Decimal(root["usage"]["compute_units"]) == Decimal(invoice) <= Decimal(str(available))


@pytest.mark.parametrize("cheaper,dearer", [(2**53, 2**53 + 1), (5e-324, 1e-323)])
def test_equal_information_prefers_lower_cost_even_when_float_ratios_tie(cheaper, dearer):
    perfect = {"a": 1, "b": 0}
    first = Probe("a", "audit", "high", dearer, perfect)
    second = Probe("b", "training", "low", cheaper, perfect)
    design = BayesianDesign(PRIOR, [first, second])
    assert design.choose(dearer) == second


@pytest.mark.parametrize(
    "failure,error", [("callback", LookupError), ("invalid", ValueError), ("cancel", Cancelled)]
)
def test_only_dispatched_attempts_consume_a_family_even_on_failure(failure, error):
    study = BayesianDesign(
        PRIOR,
        [
            Probe("pilot", "sample", "low", 1, {"a": 0.9, "b": 0.1}),
            Probe("full", "sample", "high", 10, {"a": 1, "b": 0}),
        ],
    )
    denied = Ledger(Budget(evaluations=0))
    with pytest.raises(BudgetExceeded):
        study.investigate(lambda _: pytest.fail("denied probe ran"), available=1, ledger=denied)
    assert not study.exposed_families
    assert denied.usage["compute_units"] == 0
    ledger = Ledger(Budget())

    def attempt(probe):
        assert study.exposed_families == {"sample"}
        if failure == "callback":
            raise LookupError("unavailable")
        if failure == "cancel":
            ledger.child(probe.name).cancel()
            return True
        return 1

    with pytest.raises(error):
        study.investigate(attempt, available=1, ledger=ledger)
    assert ledger.usage["compute_units"] == ledger.usage["evaluations"] == 1
    assert study.posterior == PRIOR and not study.history
    assert study.exposed_families == {"sample"}
    assert study.choose(10) is None
    with pytest.raises(ValueError, match="fresh"):
        study.observe("full", True)
    retry = Ledger(Budget())
    assert not study.investigate(lambda _: pytest.fail("reused family"), available=10, ledger=retry)
    assert retry.usage["evaluations"] == 0


def test_concurrent_and_reentrant_writers_cannot_duplicate_probe_work():
    ledger = Ledger(Budget())
    study = _study()
    entered, finish = Event(), Event()
    calls = []

    def execute(probe):
        calls.append(probe.name)
        with pytest.raises(RuntimeError, match="in progress"):
            study.investigate(lambda _: True, available=10, ledger=ledger)
        entered.set()
        assert finish.wait(timeout=5)
        return True

    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(study.investigate, execute, available=1, ledger=ledger)
        try:
            assert entered.wait(timeout=5)
            assert study.exposed_families == {"training"}
            assert study.posterior == PRIOR and not study.history
            with pytest.raises(RuntimeError, match="in progress"):
                study.observe("reference", False)
            with pytest.raises(RuntimeError, match="in progress"):
                study.investigate(lambda _: True, available=1, ledger=ledger)
        finally:
            finish.set()
        assert running.result(timeout=5) == study.history
    assert calls == ["pilot"]
    assert len(study.history) == ledger.usage["evaluations"] == ledger.usage["compute_units"] == 1
    assert study.observe("reference", False).posterior == {"a": 0, "b": 1}


def test_one_executor_cannot_add_a_replica_during_measurement():
    ledger = Ledger(Budget())

    def measure(settings, case, env, seed):
        runners["late"] = lambda *_: pytest.fail("undeclared runner")
        return settings["offset"]

    runners = {"original": measure}
    result = counterfactual(CLAIM, [1, 2], runners, environments=["local"], ledger=ledger)
    assert result.robust and not result.replicated
    assert [row.executor for row in result.runs] == ["original"]
    assert result.runs[0].effect.alpha == 0.05
    assert ledger.usage["evaluations"] == 4


def test_later_executor_cannot_become_an_alias_of_the_first_at_dispatch():
    ledger = Ledger(Budget())

    def measure(settings, case, env, seed, *, scale):
        other.keywords["scale"] = 1
        return settings["offset"] * scale

    first = partial(measure, scale=1)
    other = partial(measure, scale=2)
    with pytest.raises(ValueError, match="remain distinct"):
        counterfactual(
            CLAIM, [1, 2], {"first": first, "other": other}, environments=["local"], ledger=ledger
        )
    assert ledger.usage["evaluations"] == 4


def test_callbacks_cannot_drop_an_unfavorable_cell_or_change_the_reference_population():
    cases = [{"value": i} for i in (1, 2, 3)]
    families = ["shared", "shared", "other"]
    environments = ["normal", "loaded"]
    case_root = EvidenceLedger().reserve("controlled", cases, families=families)
    ledger = Ledger(Budget())

    def first(settings, case, env, seed):
        environments[:] = ["normal"]
        cases[-1]["value"] = 999
        families[-1] = "shared"
        runners.clear()
        return case["value"] + settings["offset"]

    def second(settings, case, env, seed):
        return case["value"] + settings["offset"] * (1 if env == "normal" else -1)

    runners = {"first": first, "second": second}
    result = counterfactual(
        CLAIM, cases, runners, families=families, environments=environments, ledger=ledger
    )
    assert result.cases == case_root and result.seeds == (0, 1, 2)
    assert not result.robust and not result.replicated
    assert ledger.usage["evaluations"] == 24
    assert {(r.executor, r.environment): r.effect.lower for r in result.runs} == {
        ("first", "loaded"): 1,
        ("first", "normal"): 1,
        ("second", "loaded"): -1,
        ("second", "normal"): 1,
    }
    for row in result.runs:
        assert row.effect.n == 2 and row.effect.alpha == 0.05 / 4
        assert [before for before, _ in row.scores] == [1, 2, 3]


@pytest.mark.parametrize(
    "control,treatment,threshold", [(2**53 + 1, 2**53 + 2, 1), (0.1, 0.4, 0.3)]
)
def test_equal_gain_does_not_clear_the_counterfactual_threshold(control, treatment, threshold):
    def runner(settings, case, env, seed):
        return treatment if settings["offset"] else control

    result = counterfactual(
        CLAIM,
        [1, 2],
        {"one": runner},
        environments=["local"],
        threshold=threshold,
        ledger=Ledger(Budget()),
    )
    assert result.runs[0].scores == ((control, treatment),) * 2
    assert result.runs[0].effect.lower == threshold
    assert not result.robust


@pytest.mark.parametrize("families", [None, ["first", "first", "second", "second"]])
def test_finite_population_mean_equal_to_the_gate_is_not_a_robust_gain(families):
    def measure(settings, case, env, seed):
        return settings["offset"] * (0.2 if case % 2 else 0.1)

    result = counterfactual(
        CLAIM,
        [1, 2, 3, 4],
        {"local": measure},
        environments=["normal"],
        families=families,
        method="finite",
        threshold=0.15,
        ledger=Ledger(Budget()),
    )
    assert result.runs[0].effect.mean == pytest.approx(0.15)
    assert not result.robust


def test_population_comparison_requires_labels_and_normalizes_roundoff():
    with pytest.raises(ValueError, match="strata"):
        sample_balance("ab", {"a": 0.5, "b": 0.5})
    with pytest.raises(ValueError, match="probabilities"):
        sample_balance(["a"], {"a": 1.0000000001})
    target = {"a": 0.5000000001, "b": 0.5000000001}
    assert sample_balance(["other"], target).total_variation == 1
    assert not sample_balance(["a", "b"], target).underrepresented
