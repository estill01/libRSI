"""Priced alternatives, information and genuinely prospective diagnostics."""

from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery.calibration import backtest, prospect, resolve, summarize
from librsi.discovery.economics import Option, information, quote_probe, rank
from librsi.identity import canonical_json
from librsi.sessions import Exploration, Policy


def _option(name: str, gain: float, cost: float = 1, **kwargs: Any) -> Option:
    return Option(name, "repair", {"dollars": cost}, {"quality": gain}, **kwargs)


def test_dsc_022_alternatives() -> None:
    feasible = [
        Option(k, k, {"dollars": 1}, {"quality": 0.1}, risk=0.2, uncertainty={"quality": 0.01})
        for k in (
            "diagnosis",
            "optimization",
            "structural",
            "acquisition",
            "research",
            "replication",
            "wait",
        )
    ]
    blocked = [
        _option("missing", 1, requires=("absent_source",)),
        _option("private", 1, feasible=False),
        _option("illustrative", 2, funded=False),
        _option("unverified", 5, checks={"dollars": 8}),
        _option("unavailable", 5, checks={"tokens": 1}),
        _option("deferred", 3, delay=12, checks={"seconds": 15}),
    ]
    options = feasible + blocked
    menu = [Option.from_dict(o.to_dict()) for o in options]
    assert [o.root for o in menu] == [o.root for o in options]
    available = {"dollars": 10, "seconds": 8}
    required = {"dollars": 2}
    result = rank(menu, available=available, mandatory=required)
    assert canonical_json(result) == canonical_json(
        rank(options[::-1], available=available, mandatory=required)
    )
    assert result["choice"] == "acquisition"
    assert set(result["ranking"]) == {k.name for k in feasible} | {"stop"}
    assert result["stop"]["retains_incumbent"]
    quotes = result["estimates"]
    assert [quotes[o.name]["reasons"] for o in blocked] == [
        ["missing:absent_source"],
        ["infeasible:private"],
        ["unfunded:illustrative"],
        ["cap:dollars"],
        ["cap:tokens"],
        ["cap:seconds"],
    ]
    assert quotes["unverified"]["cost"]["dollars"] == 11
    assert rank(options, available=available, remaining=0)["choice"] is None
    assert rank(options, available=available, hard_stop="expired")["reason"] == "expired"
    assert rank(blocked, available=available, mandatory=required)["ranking"] == ["stop"]


def test_dsc_023_information() -> None:
    policy = Policy(economic=True, uses_per_period=1, dollars_per_unit=1)

    def assess(cost: float, **kwargs: Any) -> dict[str, Any]:
        return quote_probe(
            Option("trial", "probe", {"dollars": cost}, {}),
            [_option("current", 10)],
            {
                "high": [
                    _option("high", 21, requires=("trial",)),
                    _option("unsafe", 100, feasible=False),
                ],
                "low": [_option("low", 5), _option("unaffordable", 100, 19)],
            },
            probabilities={"high": 0.5, "low": 0.5},
            policy=policy,
            available={"dollars": 20},
            family="panel",
            **kwargs,
        )

    small, large = assess(2), assess(4)
    assert small["prior"] == 9 and small["posterior"] == 12
    assert small["gross"] == large["gross"] == 3
    assert small["net"] == 1 and small["buy"] and large["net"] == -1 and not large["buy"]
    assert small["decisions"]["high"] == {"route": "high", "value": 20}
    noisy = information(9, {"a": 9, "b": 9}, probabilities={"a": 0.5, "b": 0.5}, cost=3)
    assert noisy["gross"] == 0 and noisy["net"] == -3 and not noisy["buy"]
    assert assess(2, observed=["panel"])["reason"] == "already_observed"
    assert assess(2, sensitivity=[{"high": 0.2, "low": 0.8}])["net"] is None
    assert assess(30)["reason"] == "ineligible_probe"
    assert information(9, 12, cost=2, delay_cost=1, risk=0.5)["net"] == -1.5
    assert information(9, 12, cost=2, reliable=False)["net"] is None
    # A branch with only harmful changes retains the incumbent.
    assert (
        information(0, {"a": -100, "b": 5}, probabilities={"a": 0.4, "b": 0.6}, cost=1)["net"] == 2
    )


def test_information_prices_share_units_across_all_answer_menus() -> None:
    trial = Option("observe", "probe", {"dollars": 1}, {})
    quality = _option("accurate", 0.2)
    faster = Option("faster", "repair", {"dollars": 1}, {"ms_saved": 10})
    policy = Policy(economic=True, uses_per_period=10, dollars_per_unit=1)

    def assess(prices: dict[str, float], alternative: Option = faster) -> dict[str, Any]:
        return quote_probe(
            trial,
            [quality],
            {"yes": [alternative], "no": [quality]},
            family="lookup",
            available={"dollars": 10},
            probabilities={"yes": 0.5, "no": 0.5},
            policy=policy,
            prices=prices,
        )

    for missing in ({}, {"quality": 1.0}, {"ms_saved": 0.1}):
        with pytest.raises(ValueError, match="conversion"):
            assess(missing)
    priced = assess({"quality": 1, "ms_saved": 0.1})
    assert priced["prior"] == 1 and priced["posterior"] == 5
    assert priced["net"] == 3 and priced["buy"]
    assert not assess({"quality": 1, "ms_saved": 0})["buy"]
    # A menu that cannot run cannot introduce a second unit of value.
    assert not assess({}, replace(faster, feasible=False))["buy"]
    assert not assess({}, replace(faster, checks={"dollars": 9}))["buy"]


def test_unpriced_route_risk_includes_each_unfinished_prerequisite_once() -> None:
    setup = Option("setup", "research", {"dollars": 1}, {}, risk=0.75)
    direct = _option("direct", 0.1)
    candidate = _option("combined", 0.2, requires=("setup",))
    menu, available = [setup, candidate, direct], {"dollars": 10}
    for prices in ({}, {"quality": 1}):
        start = rank(menu, available=available, prices=prices)
        estimate = start["estimates"]["combined"]
        assert estimate["score"] == 0.05 and estimate["risk"] == 0.75
        assert start["route"] == "direct"
        ready = rank(menu, available=available, completed=["setup"], prices=prices)
        assert ready["route"] == "combined" and ready["estimates"]["combined"]["risk"] == 0


def test_dsc_024_frontier() -> None:
    setup = Option("setup", "research", {"dollars": 10, "memory_mb": 10}, {})
    first = Option(
        "labels", "acquisition", {"dollars": 1, "memory_mb": 15}, {}, requires=("setup",)
    )
    second = Option("probe", "diagnosis", {"dollars": 2}, {}, requires=("setup",))
    linked = _option("novel", 0.20, 1, requires=("labels", "probe"), savings_per_use=0.05, delay=2)
    direct = _option("direct", 0.10, 2, probability=0.8)
    unsafe = _option("unsafe", 1, feasible=False)
    menu = [setup, first, second, linked, direct, unsafe]
    room = {"dollars": 20, "memory_mb": 15}
    policy = Policy(economic=True, uses_per_period=100, dollars_per_unit=1)
    big = rank(menu, policy=policy, available=room, delay_price=0.5)
    assert (big["choice"], big["route"]) == ("setup", "novel")
    quote = big["estimates"]["novel"]
    assert quote["steps"] == ["setup", "labels", "probe", "novel"]
    assert quote["cost"] == {"dollars": 14, "memory_mb": 15}
    assert quote["net"] == 10 and big["estimates"]["direct"]["net"] == 8
    assert "unsafe" not in big["frontier"]
    next_step = rank(menu, policy=policy, available=room, completed=["setup"])
    assert next_step["choice"] == "labels" and next_step["estimates"]["novel"]["net"] == 21
    assert (
        rank(menu, policy=replace(policy, uses_per_period=30), available=room)["choice"] == "direct"
    )
    assert (
        rank(menu, policy=replace(policy, uses_per_period=1), available=room)["reason"]
        == "low_value"
    )
    assert (
        rank(menu, policy=Policy(economic=True), available=room)["reason"]
        == "insufficient_information"
    )

    trade = [
        Option("fast", "repair", {}, {"quality": 1, "throughput": 4}),
        Option("correct", "repair", {}, {"quality": 3, "throughput": 0}),
        Option("dominated", "repair", {}, {"quality": 0, "throughput": 1}),
    ]
    review = rank(trade, available=room)
    assert review["choice"] is review["decision"]["choice"] is None
    assert review["reason"] == "tradeoff_review" and review["frontier"] == ["correct", "fast"]
    assert (
        rank(trade, available=room, prices={"quality": 3, "throughput": 1})["choice"] == "correct"
    )
    assert rank(trade, available=room, prices={"quality": 1, "throughput": 3})["choice"] == "fast"
    assert (
        rank([direct, replace(trade[0], feasible=False)], available=room, policy=policy)["choice"]
        == "direct"
    )


def test_existing_policies_filter_every_kind_before_dispatch() -> None:
    room = {"dollars": 20}
    menu = [_option("cheap", 0.05, 2, probability=0.6), _option("large", 0.09, 8, probability=0.9)]
    assert rank(menu, available=room)["choice"] == "large"
    assert rank(menu, available=room, due=False)["reason"] == "not_due"
    least = Policy(least_cost=True)
    assert rank(menu, available=room, policy=least)["choice"] == "cheap"
    assert (
        rank([_option("x", 1)], available=room, policy=least)["reason"]
        == "insufficient_information"
    )
    hit = [dict(cost=10, gain=0.08, target_met=True)]
    assert rank(menu, available=room, policy=least, history=hit)["choice"] == "large"
    stop = Policy(on_target="stop")
    assert rank(menu, available=room, policy=stop, history=hit)["reason"] == "target_reached"
    flat: list[dict[str, Any]] = [
        *hit,
        *[dict(cost=10, gain=0.1, method="large") for _ in range(8)],
    ]
    review = Policy(increment=10, min_gain=0.002)
    assert rank(menu, available=room, policy=review, history=flat)["reason"] == "alternative"
    assert (
        rank(menu[1:], available=room, policy=review, history=flat)["reason"]
        == "diminishing_returns"
    )
    investigate = replace(review, exploration=Exploration(reserve=10, max_probes=1))
    result = rank(menu, available=room, policy=investigate, history=flat, space_size=15)
    assert result["reason"] == "probe" and result["decision"]["exploration"]["selected"]


def test_dsc_025_calibration() -> None:
    predictions = {"a": dict(kind="search", gain=1, width=0.2), "b": dict(kind="routing", gain=2)}

    def seal(i: int, regime: str = "v1") -> dict[str, Any]:
        return prospect(str(i), predictions, "a", family="alpha", regime=regime, horizon=10)

    records = [resolve(seal(i), {"a": 1}) for i in range(3)]
    assert records[0]["outcomes"]["b"] is records[0]["regret"] is None
    stable = summarize(records)
    assert stable["observed_regret"] == 0 and stable["mean_regret"] is None
    assert stable["strata"][0]["coverage"] == 1 and stable["strata"][0]["width"] == 0
    assert stable["strata"][1]["unobserved"] == 3
    shifted = [resolve(seal(i), {"a": -1, "b": 3}) for i in range(3, 6)]
    result = summarize([*records, *shifted])
    assert result["mean_regret"] == 4 and result["observed_regret"] == 3
    assert result["strata"][0]["status"] == "shifted" and result["strata"][0]["width"] is None
    missing = resolve(seal(6, "v2"), {})
    changed = summarize([*records, missing])
    assert changed["strata"][0]["status"] == "stale"
    assert changed["strata"][2]["censored"] == 1
    assert changed["strata"][2]["status"] == "insufficient_evidence"
    with pytest.raises(ValueError, match="changed"):
        resolve(dict(seal(0), chosen="b"), {"b": 3})
    with pytest.raises(PermissionError):
        resolve(seal(0), {"a": 1}, role="audit")
    with pytest.raises(ValueError, match="already"):
        summarize([*records, *records])
    with pytest.raises(ValueError, match="inconsistent"):
        summarize([dict(records[0], regret=100)])
    journal = [
        dict(
            gain=i + 1,
            search={"source": "development"},
            intent=dict(id=str(i), predictions=predictions, chosen="a"),
        )
        for i in range(3)
    ]
    assert backtest(journal, family="alpha", regime="v1", horizon=10) == stable
    with pytest.raises(PermissionError):
        backtest([dict(journal[0], search={"source": "verification"})])


def test_invalid_economic_quotes() -> None:
    item = _option("step", 0.1)
    for kw in (
        {"name": "stop"},
        {"risk": 2},
        {"uncertainty": {"x": 1}},
        {"delay": -1},
        {"funded": 1},
        {"requires": ("a", "a")},
    ):
        with pytest.raises(ValueError):
            replace(item, **kw)
    with pytest.raises(ValueError, match="cyclic"):
        rank([replace(item, requires=("step",))], available={})
    with pytest.raises(ValueError, match="unique"):
        rank([item, item], available={})
    with pytest.raises(ValueError, match="due"):
        rank([], available={}, due=1)  # type: ignore[arg-type]
    invalid: list[tuple[Any, Any]] = [({"x": 1}, {"x": 0.9}), ({"x": 1}, None), (1, {"x": 1})]
    for values, probabilities in invalid:
        with pytest.raises(ValueError):
            information(0, values, cost=1, probabilities=probabilities)
    with pytest.raises(ValueError, match="reliable"):
        information(0, 1, cost=1, reliable=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="conversion"):
        quote_probe(
            Option("probe", "observation", {"memory_mb": 1}, {}),
            [item],
            {"yes": []},
            probabilities={"yes": 1},
            available={"dollars": 5, "memory_mb": 5},
            policy=Policy(),
            family="x",
        )
    assert (
        rank([item, Option("other", "research", {}, {"x": 1})], available={"dollars": 1})["reason"]
        == "tradeoff_review"
    )


def test_calibration_invalid_and_missing_receipts() -> None:
    def intent(name: str = "x", key: str = "x", horizon: int = 1) -> dict[str, Any]:
        return prospect(
            "cp", {key: {"kind": "a", "gain": 0.1}}, name, family="f", regime="v", horizon=horizon
        )

    with pytest.raises(ValueError, match="horizon"):
        intent(horizon=0)
    with pytest.raises(ValueError, match="chosen|choice"):
        intent("unknown")
    with pytest.raises(ValueError, match="stop"):
        intent("stop", "stop")
    with pytest.raises(ValueError, match="matching"):
        resolve(intent(), {"y": 0.4})
    with pytest.raises(ValueError, match="window"):
        summarize([], recent=1)
    item = intent()
    late = backtest(
        [
            dict(gain=0, search={}),
            dict(gain=0, search={"error": "failed"}, intent=dict(item, id="failed")),
        ]
    )
    assert late["strata"][0]["censored"] == 1


def test_backtest_segmentation_and_role_guards() -> None:
    rows = [
        dict(
            gain=0.1,
            distribution=regime,
            search={"source": "development"},
            intent=dict(id=regime, chosen="a", predictions={"a": {"kind": "probe", "gain": 0.1}}),
        )
        for regime in ("a", "b")
    ]
    assert backtest(rows)["strata"][-1]["bias"] == 0
    with pytest.raises(PermissionError):
        backtest([dict(rows[0], search={})])
