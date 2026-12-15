"""Public preflight, pinned pre-extraction outputs and a separate exhaustive reference."""

from dataclasses import replace
from typing import Any

import pytest

from docs.implementation.audit.field_plan import demo
from librsi.exchange.conditions import Plan
from librsi.exchange.field import Design, Limits, assess, first_size, planning
from librsi.identity import digest


@pytest.mark.parametrize(
    ("sensitivity", "prior"),
    [
        (False, "767049fc3e86154af11ba4489a42eb2e1395001d3c74ad158760afc37cf75a60"),
        (True, "41d406cd311a12040c0573ff891ee0b220f3b884b99445fd417d3444ad8f6001"),
    ],
)
def test_preserve_original_scenario_and_projection_in_logarithmic_work(
    sensitivity: bool, prior: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Full reports from the linear preflight at 87eb8ba, including the first
    # feasible allocation, reasons and lack of study or deployment authority.
    calls = 0

    def counted(*a: Any, **kw: Any) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return assess(*a, **kw)

    monkeypatch.setattr(planning, "assess", counted)
    result = planning.scenario(demo(sensitivity=sensitivity))
    assert digest(result) == prior
    assert not result["authorized"] and result["scope"] == []
    assert 1 <= calls <= 15


@pytest.mark.parametrize(
    ("budget_n", "effect", "censored", "charge"),
    [(1027, 30, 0, 66), (1028, 30, 0, 66), (4096, 30, 3, 66), (4096, 13, 1, 0), (3, 30, 0, 66)],
)
def test_first_size_matches_exhaustive_affordable_multiples(
    budget_n: int, effect: int, censored: int, charge: int
) -> None:
    source = demo(sensitivity=True)
    plan = Plan.from_dict(source["plan"])
    limits = Limits(gain=126, loss=66)
    design = replace(
        Design.from_dict(source["design"]),
        effect=effect,
        max_censored=censored,
        budget=budget_n * charge,
        per_family=charge,
    )

    def cells(n: int) -> dict[tuple[str, str], tuple[int, int]]:
        return {("pilot", "small"): (n, n // 2)}

    # The supplied allocation can be much larger than the study can afford.
    result = first_size(plan, design, limits, cells(3500))
    # The exhaustive oracle intentionally uses the original linear walk.
    limit = budget_n if charge else 4096
    expected = next(
        (n for n in range(2, limit + 1, 2) if assess(plan, design, limits, cells(n))["possible"]),
        None,
    )
    if expected is None:
        assert result is None
    else:
        assert result is not None and result["families"] == expected
        assert result["reservation"] == expected * charge
        assert result["projection"] == assess(plan, design, limits, cells(expected))["projection"]


def test_preserve_every_cell_including_held_and_sparse_populations() -> None:
    source = demo(sensitivity=True)
    plan = Plan.from_dict(source["plan"])
    design = replace(
        Design.from_dict(source["design"]), populations=("current", "future"), effect=30
    )
    limits = Limits(gain=126, loss=66)
    mix = {("current", "small"): (240, 120), ("future", "small"): (300, 150)}
    result = first_size(plan, design, limits, mix)
    assert result is not None
    current, future = result["cells"]
    assert 5 * current["families"] == 4 * future["families"]
    assert all(c["families"] == 2 * c["selected"] for c in result["cells"])
    mix.pop(("future", "small"))
    assert first_size(plan, design, limits, mix) is None
    assert first_size(plan, design, limits, {}) is None
