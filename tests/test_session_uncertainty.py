"""Regression checks for forecasts, protected measurements and bounded alternatives."""

from pathlib import Path
from typing import Any

from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Policy,
    Request,
    Scope,
    Sessions,
)
from librsi.sessions.forecast import forecast


def test_low_returns_try_each_affordable_method_once() -> None:
    policy = Policy(increment=10, min_gain=0.002, patience=1)
    options = [dict(cost=10, method=method) for method in ("a", "b", "c", "d")]
    history = [dict(options[i % 2], gain=gain) for i, gain in enumerate([0.08] + [0.10] * 10)]
    # Waiting for one method to dominate the recent history overlooks c and d.
    for index in (2, 3):
        step = policy.decide(history, options)
        assert step["reason"] == "alternative" and step["choice"] == index
        history.append(dict(options[index], gain=0.10))
    stopped = policy.decide(history, options)
    assert stopped["reason"] == "diminishing_returns" and stopped["choice"] is None
    assert policy.decide(history, options, after_review=len(history))["choice"] == 0


def test_hit_probability_counts_failures_and_requires_the_quoted_spend() -> None:
    rows: list[dict[str, Any]] = []
    for i, level in enumerate((1, 2, 3, 4, None, 5, None, 6, 7, 8)):
        rows.append(
            dict(
                gain=0.01 * (i + 1),
                cost=10,
                successful=level is not None,
                confirmed_gain=level / 100 if level is not None else None,
            )
        )
    result = forecast(rows, increment=10, target_gain=0.085)
    assert result["probability_trials"] == 8
    assert result["probability"] == 0.75
    costly = forecast([dict(row, cost=20) for row in rows], increment=10, target_gain=0.085)
    assert costly["probability"] is None and costly["probability_trials"] == 0
    # Missing observations are distinct from known failed attempts.
    rows[4].pop("successful")
    assert forecast(rows, increment=10, target_gain=0.085)["probability"] is None


def test_proxy_gains_need_a_separate_downstream_estimate() -> None:
    policy = Policy(economic=True, uses_per_period=1000, dollars_per_unit=10)
    rows = [dict(cost=10, method="router", gain=i * 0.01, proxy=True) for i in range(1, 11)]
    proposal = dict(method="router", cost=10)
    decision = policy.decide(rows, [proposal])
    assert decision["forecast"]["gain"] > 0
    assert decision["reason"] == "insufficient_information" and decision["choice"] is None
    assert policy.preview(rows, [10], remaining=10)[0]["net"] is None
    explicit = policy.decide(rows, [dict(proposal, expected_gain=0.01)])
    assert explicit["estimates"][0]["benefit"] == 100 and explicit["choice"] == 0
    direct = [dict(row, proxy=False) for row in rows]
    assert policy.decide(direct, [proposal])["choice"] == 0


def test_losing_challenger_cannot_replace_retained_uncertainty(tmp_path: Path) -> None:
    quality = Metric(
        "quality",
        "score",
        "maximize",
        "mean score",
        "requests",
        "judge-v1",
        "labels-v1",
        bounds=(0, 1),
    )

    def cohort(name: str) -> Cohort:
        return Cohort(name, [Case(f"{name}-{i}", [name, i]) for i in range(16)])

    def trial(point: dict[str, Any], split: Cohort) -> list[dict[str, float]]:
        return [{"quality": (0.1, 0.5, 0.0)[point["design"]]} for _ in split.cases]

    host = Host(
        "sampled",
        {"design": 0},
        Scope({"design": [0, 1, 2]}),
        Cohorts(
            cohort("dev"),
            [cohort("first"), cohort("second")],
            [cohort("verify")],
            [cohort("audit")],
        ),
        trial,
        {"quality": quality},
        {"dollars": 20},
        {key: {"dollars": 1} for key in ("search", "confirmation", "verification", "audit")},
        development=lambda point, group: trial(point, group),
        goal=Goal((Criterion(quality),)),
        candidates=({"design": 1}, {"design": 2}),
    )
    with Sessions(tmp_path, host) as client:
        result = client.start("measured", Request())
    winner, loser = result["rounds"]
    assert winner["proxy"] and loser["proxy"]
    assert winner["gain"] == loser["gain"] == 0.4
    assert winner["uncertainty"] > loser["search"]["uncertainty"]
    assert loser["uncertainty"] == winner["uncertainty"]
