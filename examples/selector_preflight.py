"""Price a hypothetical selector study locally without opening a profile or running a job."""

from __future__ import annotations

import json
from typing import Any

from librsi.autonomous import RSI, Budget, ContextualPolicy, SelectorPreflight, Target
from librsi.contextual import ReuseEconomics
from librsi.recursion import RecursionPolicy
from librsi.reuse import ReuseBounds


def _unused(*args: Any) -> None:
    raise AssertionError("planning must not run the evaluator")


def scenario(profile: RSI, *, funded: int, known_first: bool) -> dict[str, Any]:
    """One unit for finding a good slot. Assume the running probes are prepaid."""
    fallback = ReuseBounds(source="retain incumbent", setup_cost=0, net_per_job=(0, 1))
    grid = (
        ReuseBounds(source="first slot guaranteed", setup_cost=0, net_per_job=1)
        if known_first
        else fallback
    )
    screen = SelectorPreflight(
        source="illustrative three-probe searches",
        funded_searches=funded,
        trials_per_search=3,
        cases_per_search=1,
        maximum_gain=1,
        alternatives={"original": fallback, "reinvest": fallback, "grid": grid},
    )
    plan = profile.plan(
        target=Target("slot", {"slot": 63}, {"slot": list(range(64))}),
        evaluator=_unused,
        objective="maximize success",
        development_cases=list(range(8)),
        qualification_cases=list(range(8, 12)),
        budget=Budget(evaluations=100),
        recursive=True,
        recursion_policy=RecursionPolicy(fraction=0.9, downstream_trials=3),
        contextual=ContextualPolicy(
            panel_size=3,
            economics=ReuseEconomics(
                uses_per_period=200, periods=2, value_per_unit=1, cost_per_evaluation=1
            ),
            direct_controls=("grid",),
            preflight=screen,
        ),
    )
    quote = plan["recursion"]["preflight"]
    return dict(
        consider_comparison=quote["ready"],
        blockers=quote["blockers"],
        quote=quote["quote_evaluations"],
        first_possible=quote["first_possible"],
        net_ceiling_vs_grid=quote["controls"]["grid"]["funded_net"],
        selector_allowance=plan["recursive_evaluations"],
    )


if __name__ == "__main__":
    local = RSI.open("unused-plan-directory")
    print(
        json.dumps(
            {
                "one_funded_search": scenario(local, funded=1, known_first=False),
                "guaranteed_grid": scenario(local, funded=400, known_first=True),
                "open_question": scenario(local, funded=400, known_first=False),
            },
            indent=2,
        )
    )
