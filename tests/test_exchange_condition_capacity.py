"""Check prospective limits against the actual signed-outcome qualification rule."""

from dataclasses import replace

import pytest

from librsi.exchange.conditions import Feature, Outcome, Plan, capacity, fit
from librsi.exchange.portable import Fact, Input
from librsi.identity import digest

CONTRACT = Input(type="bool", unit="bool", definition="Reviewed mapping")


def plan_for(n: int, m: int) -> Plan:
    return Plan(
        package=digest("source"),
        valuation=Input(type="int", unit="probe", definition="Total probes avoided per family"),
        features=(Feature(name="checked", contract=CONTRACT, values=(False, True)),),
        training=tuple(digest(["training", i]) for i in range(n)),
        validation=tuple(digest(["validation", i]) for i in range(m)),
        bound=100,
    )


def qualifies(plan: Plan, a: int, b: int, upper: bool, gain: int, loss: int) -> bool:
    pin = plan.root

    def phase(ids: tuple[str, ...], count: int) -> list[Outcome]:
        return [
            Outcome(
                plan=pin,
                family=family,
                lineage=(digest(["origin", family]),),
                facts={
                    "checked": Fact(
                        value=i < count,
                        unit=CONTRACT.unit,
                        definition=CONTRACT.definition,
                        revision="v1",
                        status="observed",
                    )
                },
                started_at=1,
                measured_at=2,
                benefit=gain if (i < count) == upper else -loss,
                cost=0,
                alternatives=(),
            )
            for i, family in enumerate(ids)
        ]

    trained = fit(plan, phase(plan.training, a))
    if trained.selected is None:
        return False
    assert trained.selected.upper is upper
    return trained.validate(phase(plan.validation, b)).qualified


def test_per_cell_minimum_alone_does_not_imply_a_workable_study() -> None:
    small = capacity(plan_for(24, 24))
    assert not small.possible and small.training.minimum_inside == 13
    assert small.validation.minimum_outside == 13
    assert not capacity(plan_for(25, 26)).possible
    balanced = plan_for(26, 26)
    assert capacity(balanced).possible_sides == (False, True)
    assert capacity(balanced, training_upper=13, validation_upper=13).possible
    assert not capacity(balanced, training_upper=12).possible
    assert not capacity(balanced, validation_upper=14).possible
    # With unequal prime roster sizes exact frequency equality can be impossible,
    # even if both phases can clear all the arm constraints independently.
    exact = replace(plan_for(29, 31), max_shift_ppm=0)
    assert not capacity(exact).possible
    assert capacity(replace(exact, max_shift_ppm=10_000)).possible
    assert not capacity(replace(balanced, minimum=99)).possible
    assert not capacity(replace(balanced, screen_cost=1)).possible


@pytest.mark.parametrize(
    ("n", "m", "a", "b", "cost", "minimum", "gain", "loss", "ppm"),
    [
        (24, 24, 12, 12, 0, 0, 100, 100, 0),
        (26, 26, 13, 13, 0, 0, 100, 100, 0),
        (40, 40, 20, 20, 0, 0, 75, 95, 0),
        (40, 40, 17, 17, 0, 0, 75, 95, 0),
        (40, 40, 23, 23, 0, 0, 75, 95, 0),
        (60, 60, 20, 40, 2, 0, 100, 100, 333333),
        (60, 60, 20, 40, 2, 0, 100, 100, 333334),
        (47, 52, 20, 28, 4, 13, 100, 92, 200000),
        (48, 48, 24, 24, 12, 0, 100, 100, 0),
        (48, 48, 24, 24, 14, 0, 100, 100, 0),
    ],
)
def test_preflight_matches_complete_endpoint_trials(
    n: int, m: int, a: int, b: int, cost: int, minimum: int, gain: int, loss: int, ppm: int
) -> None:
    plan = replace(plan_for(n, m), screen_cost=cost, minimum=minimum, max_shift_ppm=ppm)
    forecast = capacity(plan, training_upper=a, validation_upper=b, gain=gain, loss=loss)
    assert forecast.plan == plan.root
    for side in (False, True):
        assert (side in forecast.possible_sides) == qualifies(plan, a, b, side, gain, loss)


def test_scenario_limits_and_unsupported_contracts_are_explicit() -> None:
    plan = plan_for(48, 48)
    assert capacity(plan).possible
    assert not capacity(plan, gain=0).possible
    assert capacity(plan, loss=1).validation.minimum_outside is None
    for field, value in (
        ("gain", -1),
        ("loss", 101),
        ("training_upper", True),
        ("validation_upper", 49),
    ):
        with pytest.raises(ValueError):
            capacity(plan, **{field: value})
    with pytest.raises(ValueError, match="complete mappings"):
        capacity(replace(plan, max_unmapped=1))
    with pytest.raises(ValueError, match="two-value"):
        capacity(replace(plan, features=(*plan.features, replace(plan.features[0], name="second"))))
