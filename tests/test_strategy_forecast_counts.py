"""Round trips and spending decisions for selector history with large counts."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.contextual import ReuseEconomics, optimize_contextual
from librsi.identity import digest
from librsi.search import search
from librsi.strategy_memory import SelectorRevision, StrategyMemory
from tests.test_contextual_recursion import _learn, _ledger, _problem, _tasks

BASE = 10**18


def _trace(task, method):
    return search(
        task.space,
        task.evaluate,
        ledger=_ledger(task.trials),
        seed=task.seed,
        baseline=task.baseline,
        strategy=method,
        max_trials=task.trials,
    ).trials


def _task(i, *, price=0.0, baseline=0, control=BASE + 64, challenger=BASE + 65):
    # Grid sees a positive first point and another improvement. Random sees
    # only the plateau on these four seeds. Each arm pays for all three probes.
    def score(point):
        return ({0: challenger // 2, 1: challenger}.get(point["x"], control),)

    return replace(_problem(i), evaluate=score, baseline=(baseline,), cost_weight=price)


def _history(*, surcharge=0, gains=(BASE + 65,) * 4, **options):
    memory = StrategyMemory()
    for i, value in enumerate(gains):
        for method in ("grid", "random"):
            task = replace(_task(i, challenger=value, **options), name=f"{method}-{i}")
            cost = 3 + surcharge if method == "grid" else 3
            memory.observe(task, _trace(task, method), cost=cost)
    return memory


def test_history_cannot_authorize_a_72_call_invoice_on_a_one_count_advantage():
    memory = _history()
    proposals = memory.propose(_problem(0), limit=1)
    (revision,) = proposals
    assert revision.expected_gain == 1 and revision.variance == 0 and revision.sample_count == 4
    calls: list[int] = []
    result = optimize_contextual(
        *_tasks(calls),
        proposals=proposals,
        economics=ReuseEconomics(1, 1, 1, 1),
        direct_controls=("random",),
        minimum_gain=10,
        ledger=_ledger(),
    )
    assert result.forecast["expected_net"] == -71
    assert not calls and not result.cost and result.stop_reason == "not-worthwhile"


def test_mixed_search_preserves_ties_dispersion_and_success_credit():
    memory = StrategyMemory()
    for i in range(4):

        def score(point, extra=i):
            return (BASE + 64 + extra * (point["x"] == 0),)

        problem = replace(_problem(i, prefix="mixed"), evaluate=score)
        grid, random = (_trace(problem, method)[0] for method in ("grid", "random"))
        memory.observe(problem, [grid, random])
    revision = memory.propose(_problem(0), limit=1)[0]
    assert revision.sample_count == 4 and revision.expected_gain == 1.5
    assert revision.variance == pytest.approx(5 / 3)
    assert revision.success_probability == pytest.approx(4 / 6)
    assert revision.evidence["forecast_ratios"]["variance"] == (5, 3)


def test_equal_int_and_float_endpoints_cannot_duplicate_a_trace_or_round_a_paid_count():
    task = replace(_problem(0), evaluate=lambda _: (BASE + 128,), baseline=(float(BASE),))
    trial = _trace(task, "grid")[0]
    memory = StrategyMemory()
    row = memory.observe(task, [trial], cost=BASE + 65)
    assert row["samples"][0]["gain"] == 128
    copy = replace(task, name="copy", baseline=(BASE,))
    with pytest.raises(ValueError, match="duplicate"):
        memory.observe(copy, [replace(trial, scores=(float(BASE + 128),))])
    memory.observe(_problem(1), (), failed=True, cost=3)
    assert StrategyMemory.from_dict(memory.to_dict()).total_cost == BASE + 68
    economics = ReuseEconomics(1, 1, 1, 1, fixed_cost=BASE + 65)
    assert economics.benefit(BASE + 68) == economics.effort(3) == BASE + 68


def _reseal(row):
    row["root"] = digest({k: v for k, v in row.items() if k != "root"})


def test_historical_decimal_subtraction_and_unequal_invoices_survive_disk(tmp_path):
    memory = _history(price=0.1, baseline=0.25, surcharge=1)
    path = tmp_path / "memory.json"
    memory.save(path)
    restored = StrategyMemory.load(path)
    assert restored.root == memory.root and restored.total_cost == 28
    raw = restored.to_dict()
    row = raw["observations"][0]
    ratio = row["samples"][1]["ratios"]["gain"]
    assert Fraction(*ratio) == BASE + Fraction(259, 4)
    revision = restored.propose(_task(0, price=0.1), limit=1)[0]
    assert revision.expected_gain == 0.9 and revision.variance == 0
    assert SelectorRevision.from_dict(json.loads(json.dumps(revision.to_dict()))) == revision
    ratio[1] = 0
    _reseal(row)
    _reseal(raw)
    with pytest.raises(ValueError, match="ratio"):
        StrategyMemory.from_dict(raw)


def test_legacy_rounded_large_gain_retains_memory_but_cannot_fund_comparison():
    old = _history().to_dict()
    row = old["observations"][0]
    sample = row["samples"][1]
    sample["gain"] = float(sample["gain"])
    _reseal(row)
    _reseal(old)
    memory = StrategyMemory.from_dict(old)
    assert memory.root == old["root"]
    proposals = memory.propose(_problem(0), limit=1)
    assert proposals and not proposals[0].sample_count
    costs = ReuseEconomics(100, 1, 1, 1)
    result = optimize_contextual(*_tasks(), proposals=proposals, economics=costs, ledger=_ledger())
    assert result.stop_reason == "insufficient-support" and result.cost == 0
    funded = optimize_contextual(
        *_tasks(), proposals=proposals, economics=replace(costs, prior_gain=1), ledger=_ledger()
    )
    assert funded.forecast["source"] == "explicit-prior" and funded.cost > 0


def _compare(proposals, gross, baseline, effort, minimum, *, prior=None):
    def task(problem):
        return replace(
            problem,
            baseline=(baseline,),
            evaluate=lambda c: (gross if c["x"] == 0 else 0,),
            seed=0,
        )

    return optimize_contextual(
        *(tuple(task(p) for p in split) for split in _tasks()),
        proposals=proposals,
        economics=ReuseEconomics(1, 1, 1, 1, fixed_cost=effort - 72, prior_gain=prior),
        direct_controls=("random",),
        minimum_gain=minimum,
        ledger=_ledger(72),
    )


def test_shifted_estimate_applies_student_radius_before_pricing():
    memory = _history(control=0, gains=tuple(BASE + i for i in (3, 4, 5, 6)))
    revision = memory.propose(_problem(0), limit=1)[0]
    assert Fraction(*revision.evidence["forecast_ratios"]["expected_gain"]) == BASE + Fraction(9, 2)
    raw = json.loads(json.dumps(revision.to_dict()))
    revision = SelectorRevision.from_dict(raw)
    study = _compare((revision,), BASE + 4, 0, BASE + 2, BASE + 2)
    lower = Fraction(*study.forecast["estimates"][0]["ratios"]["lower"])
    assert BASE + 2 < lower < BASE + 3 and study.qualified and study.cost == 72
    assert study.forecast["expected_net"] == pytest.approx(float(lower - BASE - 2))
    stopped = _compare((revision,), BASE + 4, 0, BASE + 3, BASE + 2)
    assert stopped.stop_reason == "not-worthwhile" and stopped.cost == 0
    raw["evidence"]["forecast_ratios"]["expected_gain"][0] += 1000
    _reseal(raw)
    with pytest.raises(ValueError, match="ratio"):
        SelectorRevision.from_dict(raw)


@pytest.mark.parametrize("extra,invoice,net", [(1, 0, 0.75), (65, 65, -0.25)])
def test_exact_protected_margin_and_repayment_share_one_floor(extra, invoice, net):
    result = _compare(_learn(), BASE + extra, 0.25, BASE + invoice, BASE, prior=2 * BASE)
    assert result.confirmation and result.confirmation["accepted"]
    assert result.qualified == (net > 0) and result.effort_cost == BASE + invoice
    repayment = result.confirmation["repayment"]
    assert repayment["net"] == net
    assert Fraction(*repayment["ratios"]["gain_lower"]) == BASE + extra - Fraction(1, 4)
    assert digest(json.loads(json.dumps(result.to_dict()))) == result.root
