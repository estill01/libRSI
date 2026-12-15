"""Scenario pricing uses only the original paid evidence and grants no authority."""

from __future__ import annotations

import math
from dataclasses import replace
from decimal import Inexact, Rounded, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy, Result, Target
from librsi.autonomous.scenario import original_cost
from librsi.identity import FrozenMap, digest
from librsi.tuning import Case, prepare


def score(value: float, case: Case) -> dict[str, float]:
    return {"gain": value}


def test_short_horizon_reverses_the_verification_projection_without_another_call() -> None:
    calls = []

    def work(item: int, *, mode: Literal[0, 1] = 0) -> int:
        calls.append(item)
        return 100 if not mode else 1 if item < 100 else 99

    trial = prepare(
        work,
        [Case(i) for i in range(10, 20)],
        objective="minimize reads",
        measure=lambda value, case: {"reads": value},
        verification=[Case(i) for i in range(100, 108)],
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0, setup_cost=50),
    )
    recommendation = trial.run()
    result = recommendation.result
    before = result.to_dict()
    # The qualification cohort gained 99 reads. Verification gained just one.
    assert recommendation.net_lower(uses=1, value_per_unit=1, investigation_cost=50) == 49
    scenario = result.reprice_impact(uses=1)
    assert scenario and scenario["source_root"] == result.verification["root"]
    assert recommendation.reprice_impact(uses=1) == scenario
    with pytest.raises(ValueError, match="positive clock price"):
        recommendation.reprice_impact(host_seconds=100)
    assert scenario["observed_root"] == result.verification["observed_root"]
    assert scenario["original"]["accepted"] and not scenario["accepted"]
    assert not scenario["clears_net"] and not scenario["deployment_authorized"]
    assert scenario["first_passing_use"] == 51
    assert scenario["worst"] == {"panel": "all", "control": "baseline", "lower": -49}
    pair = scenario["panels"]["all"]["baseline"]
    assert pair["projection"]["lower"] == -49 and pair["original_projection"]["lower"] == 50
    assert scenario["reasons"][0]["reason"] == "scenario-net"
    assert scenario["root"] == digest({k: v for k, v in scenario.items() if k != "root"})
    assert Result.from_dict(before).reprice_impact(uses=1) == scenario
    assert result.to_dict() == before and trial.choice() == {"mode": 1}
    assert result.active == {"mode": 0} and not result.adopted and len(calls) == 36


@pytest.fixture(scope="module")
def multiple() -> Result:
    def task(item: int, *, mode: Literal[0, 1, 2] = 0) -> int:
        return 10 * mode

    return (
        prepare(
            task,
            [Case(i) for i in range(4)],
            qualification=[Case(4), Case(5)],
            objective="maximize gain",
            measure=score,
            verification={"zeta": [Case(6), Case(7)], "alpha": [Case(8), Case(9)]},
            impact=ImpactPolicy(
                uses=1_000,
                value_per_unit=1,
                compute_unit_cost=0.25,
                controls={"direct": {"mode": 1}},
                minimum_net=1,
                setup_cost=2,
                cost_per_second=2,
                per_use_cost=0.3,
            ),
        )
        .run()
        .result
    )


def test_inclusive_host_time_and_advice_cost_apply_once_to_every_panel(multiple: Result) -> None:
    review = multiple.verification
    charged = review["charged_through_measurement"]
    assert charged["compute_units"] == 28
    paid = original_cost(review)
    recorded = Fraction(str(charged["seconds"]))
    assert paid == 9 + recorded * 2
    first = multiple.reprice_impact(host_seconds=charged["seconds"])
    assert first and first["extra_elapsed_cost"] == 0
    assert first["total_cost"] == review["total_cost"]
    host = math.ceil(recorded) + 2
    scenario = multiple.reprice_impact(
        uses=3, value_per_unit=2, extra_cost=3, extra_per_use_cost=0.7, host_seconds=host
    )
    cost = 12 + 2 * host
    assert scenario and scenario["total_cost"] == cost and scenario["per_use_cost"] == 1
    assert scenario["extra_elapsed_cost"] == float(2 * (host - recorded))
    assert set(scenario["panels"]) == {"zeta", "alpha"}
    for name, panel in scenario["panels"].items():
        for control, delta in (("direct", 10), ("baseline", 20)):
            row = panel[control]
            original = review["panels"][name][control]
            assert row["comparison"] == original["comparison"]
            assert row["original_projection"] == original["projection"]
            assert row["projection"]["lower"] == 3 * (2 * delta - 1) - cost
    assert scenario["first_passing_use"] == (cost + 1) // 19 + 1
    assert scenario["worst"] == {"panel": "alpha", "control": "direct", "lower": 57 - cost}
    fixed = multiple.reprice_impact(extra_per_use_cost=10)
    assert fixed and not fixed["accepted"] and fixed["first_passing_use"] is None


def test_original_vetoes_survive_improving_prices() -> None:
    def work(item: int, *, mode: Literal[0, 1] = 0) -> int:
        return (-1 if item == 25 else 10) * mode

    result = (
        prepare(
            work,
            [Case(i) for i in range(6)],
            objective="maximize gain",
            measure=score,
            verification=[Case(i) for i in range(20, 32)],
            impact=ImpactPolicy(
                uses=1, value_per_unit=1, compute_unit_cost=0, max_case_loss=0, setup_cost=100
            ),
        )
        .run()
        .result
    )
    scenario = result.reprice_impact(uses=1000)
    assert scenario and scenario["clears_net"] and not scenario["accepted"]
    assert scenario["reasons"] == result.verification["reasons"]
    assert {row["reason"] for row in scenario["reasons"]} == {"case-loss", "net"}
    assert result.disposition == "impact-hold" and result.active == {"mode": 0}


def test_rounded_worst_gain_cannot_rewrite_the_original_case_limit() -> None:
    limit = 2**54 + 3

    def work(item: int, *, mode: Literal[0, 1] = 0) -> float:
        if item == 100:
            return 0.01 if mode else limit
        return mode * (100 * limit)

    result = (
        prepare(
            work,
            [Case(i) for i in range(10)],
            verification=[Case(i) for i in range(100, 108)],
            objective="maximize gain",
            measure=score,
            impact=ImpactPolicy(uses=1, value_per_unit=1, compute_unit_cost=0, max_case_loss=limit),
        )
        .run()
        .result
    )
    pair = result.verification["panels"]["all"]["baseline"]
    # Exact loss is limit - 0.01, displayed one unit above the limit.
    assert result.verification["accepted"] and -pair["worst_gain"] > limit
    scenario = result.reprice_impact()
    assert scenario and scenario["accepted"]


def test_exact_group_bound_and_extra_per_use_cost_preserve_strict_ties() -> None:
    def work(item: int, *, mode: Literal[0, 1] = 0) -> int:
        return (3 if item % 3 == 0 else 1) * mode

    def groups(first: int) -> list[Case]:
        return [Case(i, group=str(i // 3)) for i in range(first, first + 6)]

    result = (
        prepare(
            work,
            groups(0),
            qualification=groups(6),
            verification=groups(12),
            objective="maximize gain",
            measure=score,
            impact=ImpactPolicy(
                uses=6,
                value_per_unit=1,
                compute_unit_cost=0,
                per_use_cost=0.1,
                setup_cost=3.1,
                minimum_net=1,
            ),
        )
        .run()
        .result
    )
    # 3 * (5/3 - 0.1 - 0.2) - 3.1 == 1, exactly the required floor.
    scenario = result.reprice_impact(uses=3, extra_per_use_cost=0.2)
    assert scenario and scenario["worst"]["lower"] == 1 and not scenario["clears_net"]
    assert scenario["first_passing_use"] == 4
    prior = result.reprice_impact()
    assert prior and prior["accepted"]
    pair = prior["panels"]["all"]["baseline"]
    assert pair["projection"] == pair["original_projection"]


def test_exact_prior_bill_survives_round_trip_and_low_decimal_precision(tmp_path: Path) -> None:
    def judge(config: Any, row: int, *, ledger: Any) -> dict[str, int]:
        if not config["mode"] and row < 2:
            ledger.charge(cost_usd=1 if row == 0 else 1.1e-16)
        return {"gain": config["mode"]}

    result = RSI.open(tmp_path).improve(
        target=Target("exact", {"mode": 0}, {"mode": [0, 1]}),
        evaluator=judge,
        objective="maximize gain",
        development_cases=[0, 1],
        qualification_cases=[2, 3],
        verification_cases=[4, 5],
        impact=ImpactPolicy(uses=6, value_per_unit=0.33333333333333337, compute_unit_cost=0),
        budget=Budget(evaluations=6, compute_units=12),
        search="grid",
        transfer=False,
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = context.traps[Rounded] = True
        scenario = Result.from_dict(result.to_dict()).reprice_impact(uses=3)
    assert scenario and scenario["total_cost"] == 1 and scenario["worst"]["lower"] == 0
    assert not scenario["clears_net"] and scenario["first_passing_use"] == 4
    assert original_cost(result.verification) == 1 + Fraction("1.1e-16")
    assert Fraction(*scenario["cost_ratios"]["total"]) == original_cost(result.verification)


def test_missing_paid_impact_is_distinct_from_a_bad_receipt(multiple: Result) -> None:
    def work(item: int, *, mode: Literal[0, 1] = 0) -> int:
        return mode

    unpaid = prepare(work, [Case(i) for i in range(6)], objective="maximize gain", measure=score)
    assert unpaid.run().result.reprice_impact() is None
    with pytest.raises(ValueError, match="missing impact"):
        replace(multiple, verification=FrozenMap()).reprice_impact()
    assert multiple.best_candidate is not None
    with pytest.raises(ValueError, match="result and comparison"):
        replace(multiple, active=multiple.best_candidate).reprice_impact()
    review = multiple.verification.to_dict()
    review["policy"]["uses"] = 1
    with pytest.raises(ValueError, match="root"):
        replace(multiple, verification=FrozenMap(review)).reprice_impact()
    # Even if a checksum is recomputed, inconsistent amounts, panels and projections fail.
    for update in (
        {"policy": review["policy"]},
        {"panels": {"alpha": review["panels"]["alpha"]}},
        {"cost_ratios": {"total": [1, 0]}},
        {"total_cost": 0},
        {"configurations": 2},
    ):
        changed = multiple.verification.to_dict() | update
        changed.pop("root")
        changed["root"] = digest(changed)
        with pytest.raises(ValueError, match="impact receipt"):
            replace(multiple, verification=FrozenMap(changed)).reprice_impact()


def test_nonsensical_or_nonfinite_scenarios_fail_closed(multiple: Result) -> None:
    for name, bad in [
        ("uses", 0),
        ("uses", 1 << 63),
        ("uses", True),
        ("uses", 1.5),
        ("value_per_unit", 0),
        ("value_per_unit", math.inf),
        ("extra_cost", True),
        ("extra_cost", -1),
        ("extra_per_use_cost", math.nan),
        ("host_seconds", 0),
    ]:
        parameters: dict[str, Any] = {name: bad}
        with pytest.raises(ValueError):
            multiple.reprice_impact(**parameters)
