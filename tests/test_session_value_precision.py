"""Session admission uses quoted amounts before rounding any display."""

import json
from dataclasses import replace
from decimal import ROUND_UP, localcontext
from pathlib import Path

import pytest

from librsi.sessions import Policy, Request, Route, Sessions
from librsi.sessions.host import total
from tests.test_session_routes import _host

BASE = 2**53
ECONOMIC = Policy(economic=True, uses_per_period=1, dollars_per_unit=1)


def test_large_integer_traffic_gain_and_margin_ties_never_buy() -> None:
    tied = BASE + 3
    for policy, gain in ((ECONOMIC, tied), (replace(ECONOMIC, uses_per_period=tied), 1)):
        decision = policy.decide([], [dict(cost=tied, expected_gain=gain)])
        assert decision["reason"] == "low_value" and decision["choice"] is None
        (estimate,) = decision["estimates"]
        assert estimate["benefit"] == tied and estimate["net"] == 0
        assert type(estimate["benefit"]) is int
        assert estimate["uses"] == policy.uses_per_period
        assert estimate["expected_gain"] == gain
    decision = replace(ECONOMIC, margin=tied).decide([], [dict(cost=1, expected_gain=tied + 1)])
    assert decision["reason"] == "low_value" and decision["estimates"][0]["net"] == tied


def test_exact_net_order_and_strict_margin_survive_equal_display_values() -> None:
    offers = [dict(cost=0.1, expected_gain=1.1, savings_per_use=n) for n in (0, 1e-18)]
    with localcontext(prec=2, rounding=ROUND_UP):
        policy = replace(ECONOMIC, margin=1)
        result = policy.decide([], offers)
        assert result["choice"] == 1
        assert [row["net"] for row in result["estimates"]] == [1.0, 1.0]
        assert "net_ratio" not in result["estimates"][0]
        assert result["estimates"][1]["net_ratio"] == [10**18 + 1, 10**18]
        assert ECONOMIC.decide([], offers)["choice"] == 1
        assert (
            ECONOMIC.decide([], [dict(cost=0, expected_gain=BASE + i) for i in (0, 1)])["choice"]
            == 1
        )
    replay = Policy.from_dict(json.loads(json.dumps(policy.to_dict())))
    assert replay.decide([], offers) == json.loads(json.dumps(result))
    tied = dict(cost=0.1, expected_gain=0.1, savings_per_use=1.3e-17)
    assert replace(ECONOMIC, margin=1.3e-17).decide([], [tied])["reason"] == "low_value"
    assert ECONOMIC.decide([], [tied])["estimates"][0]["net"] == 1.3e-17


def test_underflowing_surplus_requests_no_further_intervention() -> None:
    policy = replace(ECONOMIC, dollars_per_unit=1e-200)
    report = policy.decide([], [dict(cost=0, expected_gain=1e-150)])
    assert report["reason"] == "low_value" and report["choice"] is None
    estimate = report["estimates"][0]
    assert estimate["net"] == 0 and estimate["net_ratio"] == [1, 10**350]
    fraction = Policy(least_cost=True).decide([], [dict(cost=1, probability=0.3)])
    assert fraction["estimates"][0]["cost_per_success_ratio"] == [10, 3]


def test_rank_exact_cost_per_success_before_stable_ties() -> None:
    policy = Policy(least_cost=True)
    offers = [dict(cost=BASE + i, probability=1) for i in (1, 0)]
    result = policy.decide([], offers)
    assert result["choice"] == 1 and result["estimates"][0]["cost_per_success"] == BASE + 1
    same: list[dict[str, float]] = [dict(cost=3, probability=1), dict(cost=0.3, probability=0.1)]
    tied = policy.decide([], same)
    assert tied["choice"] == 0
    assert [row["cost_per_success"] for row in tied["estimates"]] == [3.0, 3.0]
    # Economic ranking remains the secondary order when the quotients tie.
    both = replace(ECONOMIC, least_cost=True)
    assert both.decide([], [dict(row, expected_gain=5) for row in same])["choice"] == 1


def test_risk_retains_adverse_costs_and_all_invoice_components() -> None:
    policy = replace(ECONOMIC, risk=0.5, periods=3)
    loss = BASE + 3
    offers = [
        dict(cost=2, expected_gain=2 * loss, savings_per_use=-loss),
        dict(cost=2, expected_gain=-loss, savings_per_use=4 * loss, depth=1),
        dict(cost=2, expected_gain=1, savings_per_use=-1, depth=10**12),
    ]
    with localcontext(prec=2, rounding=ROUND_UP):
        result = policy.decide([], offers)
    assert result["reason"] == "low_value"
    assert [row["net"] for row in result["estimates"]] == [-2, -2, -5]
    assert total({"dollars": BASE}, {"dollars": 1}) == {"dollars": BASE + 1}
    assert type(total({"dollars": 3})["dollars"]) is float


@pytest.mark.parametrize(
    ("search", "check", "final", "gain", "margin", "net"),
    [
        (BASE + 3, 1, 1, BASE + 6, 0, 0),
        (0.1, 3e-18, 0, 0.11, 0.009999999999999998, 0.009999999999999997),
    ],
)
def test_session_rejects_full_obligation_before_dispatch_and_on_reopen(
    tmp_path: Path, search, check, final, gain, margin, net
) -> None:
    route = Route("tied", expected_gain=gain, search_cost={"dollars": search})
    host = _host((0.8, 0.9), (route,))
    host = replace(
        host,
        caps={"dollars": BASE + 100},
        costs={
            **host.costs,
            "confirmation": {"dollars": check},
            "verification": {"dollars": final},
            "audit": {"dollars": final},
        },
    )
    request = Request(policy=replace(ECONOMIC, margin=margin))
    with Sessions(tmp_path, host) as session:
        report = session.start("value", request)
    assert report["reason"] == "low_value" and report["receipts"] == []
    assert report["decision"]["estimates"][0]["net"] == net
    if check == 3e-18:
        assert report["decision"]["estimates"][0]["cost_ratio"] == [10**17 + 3, 10**18]
    assert not any(report["spent"].values())
    with Sessions(tmp_path, host) as reopened:
        assert reopened.start("value", request) == report


def test_session_least_cost_distinguishes_small_confirmation_prices(tmp_path: Path) -> None:
    routes = tuple(
        Route(
            name,
            probability=1,
            search_cost={"dollars": 0.1},
            confirmation_cost={"dollars": fee},
        )
        for name, fee in (("higher", 3e-18), ("lower", 1e-18))
    )
    host = _host((0.8, 0.9, 0.9), routes)
    with Sessions(tmp_path, host) as session:
        request = Request(policy=Policy(least_cost=True, on_target="stop"))
        report = session.start("cost", request)
    assert report["reason"] == "target_reached"
    assert [row["method"] for row in report["rounds"]] == ["lower"]
    assert [r["actual"]["dollars"] for r in report["receipts"]] == [0.1, 1e-18, 1, 1]


def test_unaffordable_fractional_charge_cannot_displace_a_funded_route(tmp_path: Path) -> None:
    routes = (
        Route("excess", expected_gain=2, search_cost={"dollars": 0.1}),
        Route("fits", expected_gain=1, search_cost={"dollars": 0.09}),
    )
    host = _host((0.8, 0.9, 0.9), routes)
    host = replace(
        host,
        caps={"dollars": 0.1},
        costs={
            **host.costs,
            "confirmation": {"dollars": 3e-18},
            "verification": {"dollars": 0},
            "audit": {"dollars": 0},
        },
    )
    with Sessions(tmp_path, host) as session:
        report = session.start("fractional", Request(policy=replace(ECONOMIC, on_target="stop")))
    assert report["target_met"] and [row["method"] for row in report["rounds"]] == ["fits"]
    assert [r["actual"]["dollars"] for r in report["receipts"]] == [0.09, 3e-18, 0, 0]
