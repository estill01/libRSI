"""The local selector quote bounds spend before opening development comparisons."""

from dataclasses import replace
from fractions import Fraction

import pytest

from examples.selector_preflight import scenario
from examples.strategy_reuse import investigation, populate
from librsi.autonomous import RSI, Budget, SelectorPreflight
from librsi.contextual import ReuseEconomics
from librsi.identity import digest
from librsi.reuse import ReuseBounds


def _bound(floor=0, setup=0):
    return ReuseBounds(source="contract", setup_cost=setup, net_per_job=(floor, None))


def _request(name, *, funded=400, method=None, floor=0, terms=None):
    params = investigation(name)
    controls = {"original": _bound(), "reinvest": _bound()}
    if method:
        controls[method] = _bound(floor)
        params["budget"] = Budget(evaluations=100)
    guard = SelectorPreflight(
        source="scheduled jobs/v1",
        funded_searches=funded,
        cases_per_search=1,
        trials_per_search=3,
        alternatives=controls,
        maximum_gain=1,
    )
    params["contextual"] = replace(
        params["contextual"],
        preflight=guard,
        economics=terms or params["contextual"].economics,
        direct_controls=(method,) if method else (),
    )
    return params


def test_profile_cannot_supply_the_assumed_searches_or_count_target_calls(tmp_path):
    profile = RSI.open(tmp_path / "unused")
    original = profile.plan(**investigation("few"))
    assert original["contextual"]["schema"] == 1 and "recursion" not in original
    params = _request("few", funded=1)
    plan = profile.plan(**params)
    quote = plan["recursion"]["preflight"]
    assert plan["ready"] and not plan["recursion"]["ready"]
    assert quote["blockers"] == ["unfunded-forecast"]
    assert (quote["forecast_searches"], quote["credited_searches"]) == (400, 1)
    assert quote["first_possible"] == 55
    assert quote["quote_evaluations"] == quote["setup_cost"] == 54
    assert quote["controls"]["unchanged"] == dict(
        one_search_net=-53, forecast_net=346, funded_net=-53
    )
    assert quote["current_search"] == dict(
        cases=8,
        trials_if_held=77,
        trials_after_quote=23,
        comparable=False,
        automatic_future_searches=0,
    )
    assert plan["recursive_evaluations"] == 0 and plan["search_evaluations"] == 77
    assert not profile.directory.exists()
    unfunded = profile.plan(**_request("none", funded=0))["recursion"]["preflight"]
    assert unfunded["controls"]["unchanged"]["funded_net"] == -54
    assert not unfunded["ready"]
    params["contextual"] = replace(params["contextual"], preflight=None)
    assert profile.plan(**params) == original


def test_depth_workload_and_real_compute_limits_veto_a_good_forecast(tmp_path):
    profile = RSI.open(tmp_path / "unused")
    params = _request("shape")
    with_guard = params["contextual"]
    for change, reason in [
        (dict(trials_per_search=23), "depth-mismatch"),
        (dict(cases_per_search=8), "workload-mismatch"),
    ]:
        params["contextual"] = replace(
            with_guard, preflight=replace(with_guard.preflight, **change)
        )
        quote = profile.plan(**params)["recursion"]["preflight"]
        assert not quote["ready"] and reason in quote["blockers"]
        assert quote["credited_searches"] == 0 and quote["controls"]["original"]["funded_net"] < 0
    params.update(contextual=with_guard, budget=Budget(evaluations=80, compute_units=32))
    constrained = profile.plan(**params)
    assert constrained["ready"] and constrained["search_evaluations"] == 2
    assert constrained["recursion"]["preflight"]["blockers"] == ["comparison-unavailable"]
    assert constrained["recursive_evaluations"] == 0
    gated = _request("minimum", method="random")
    gated["recursion_policy"] = replace(gated["recursion_policy"], minimum_gain=1)
    quote = profile.plan(**gated)["recursion"]["preflight"]
    assert quote["blockers"] == ["insufficient-utility-ceiling"] and not quote["ready"]


def test_immutable_bounds_require_all_direct_options_and_finite_amounts():
    settings = _request("bounds", method="grid")["contextual"]
    original = settings.preflight
    complete = dict(original.alternatives)
    snapshot = replace(original, alternatives=complete)
    complete.clear()
    assert snapshot.to_dict() == original.to_dict()
    changes: list[dict[str, object]] = [
        dict(funded_searches=True),
        dict(cases_per_search=0),
        dict(trials_per_search=-1),
        dict(maximum_gain=float("inf")),
        dict(alternatives={"original": _bound()}),
        dict(alternatives={**original.alternatives, "unchanged": _bound()}),
        dict(alternatives={**original.alternatives, "reinvest": _bound(setup=(0, None))}),
    ]
    for field in changes:
        with pytest.raises(ValueError):
            replace(original, **field)
    with pytest.raises(ValueError, match="every direct"):
        replace(settings, direct_controls=("ordered",))


def test_price_risk_discount_and_independent_direct_invoices_apply_before_history(tmp_path):
    profile = RSI.open(tmp_path / "prices")
    params = _request("tie", terms=ReuseEconomics(5, 1, 1, 0.1, fixed_cost=0.2))
    # The cheapest one-candidate quote costs 48 × 0.1 + 0.2, exactly five.
    quote = profile.plan(**params)["recursion"]["preflight"]
    assert quote["setup_cost"] == 5 and quote["first_possible"] == 6
    assert quote["controls"]["unchanged"]["forecast_net"] == 0 and not quote["ready"]
    terms = ReuseEconomics(100, 2, 2, 0.1, fixed_cost=1, risk=0.25, discount_rate=0.1)
    params = _request("discount", terms=terms)
    settings = params["contextual"]
    easier = {**settings.preflight.alternatives, "reinvest": _bound(floor=0.5, setup=0.25)}
    params["contextual"] = replace(
        settings, preflight=replace(settings.preflight, alternatives=easier)
    )
    quote = profile.plan(**params)["recursion"]["preflight"]
    assert quote["ready"] and quote["setup_cost"] == 6.4
    row = quote["controls"]["reinvest"]
    assert row["forecast_net"] == pytest.approx(1.5 * 0.75 * terms.discounted_uses + 0.25 - 6.4)
    assert Fraction(*row["ratios"]["one_search_net"]) == Fraction(9, 8) / Fraction(
        "1.1"
    ) + Fraction("0.25") - Fraction("6.4")


def test_discount_roundoff_cannot_fund_a_tie_against_a_direct_alternative(tmp_path):
    profile = RSI.open(tmp_path / "prices")
    params = _request("rounding", terms=ReuseEconomics(144, 1, 1, 1, discount_rate=0.5))
    settings = params["contextual"]
    # 144 / 1.5 = 96 paid uses. Half a unit per use just repays the
    # smallest 48-evaluation quote, even if the annuity rounds upward.
    options = {**settings.preflight.alternatives, "original": _bound(floor=0.5)}
    params["contextual"] = replace(
        settings, preflight=replace(settings.preflight, alternatives=options)
    )
    quote = profile.plan(**params)["recursion"]["preflight"]
    assert quote["controls"]["unchanged"]["forecast_net"] > 0
    assert not quote["ready"] and quote["candidate_limit"] == 0
    assert quote["blockers"] in (["discount-roundoff"], ["quote-not-repaid/original"])


def test_paid_comparison_respects_the_affordable_candidate_limit_and_replays(tmp_path):
    profile = RSI.open(tmp_path)
    assert populate(profile) == 48
    params = _request("paid", method="random", terms=ReuseEconomics(200, 2, 1, 5.25))
    plan = profile.plan(**params)
    quote = plan["recursion"]["preflight"]
    assert quote["ready"] and quote["candidate_limit"] == 1
    assert quote["quote_evaluations"] == plan["recursive_evaluations"] == 72
    assert quote["controls"]["random"]["forecast_net"] == 22
    assert plan["recursion"]["maximum_quote"] == 78
    result = profile.improve(**params)
    study = result.recursion
    assert study["qualified"] and study["cost"] == 72
    assert study["confirmation"]["repayment"]["net"] == 22
    assert study["preflight"].to_dict() == quote
    assert digest({k: v for k, v in quote.items() if k != "root"}) == quote["root"]
    assert result.resource_usage["evaluations"] == 72 + len(result.experiments) + 3
    reopened = RSI.open(tmp_path)
    assert reopened.improve(**params).to_dict() == result.to_dict()
    settings = params["contextual"]
    params["contextual"] = replace(
        settings, preflight=replace(settings.preflight, funded_searches=399)
    )
    with pytest.raises(ValueError, match="run id"):
        reopened.improve(**params)


def test_strong_direct_option_holds_selector_only_and_ordinary_search_still_runs(tmp_path):
    profile = RSI.open(tmp_path)
    params = _request("hold", method="grid", floor=1)
    plan = profile.plan(**params)
    quote = plan["recursion"]["preflight"]
    assert quote["blockers"] == ["quote-not-repaid/grid"] and quote["first_possible"] is None
    assert plan["ready"] and plan["search_evaluations"] == 97
    result = profile.improve(**params)
    assert result.recursion["stop_reason"] == "preflight-hold"
    assert result.recursion["preflight"].to_dict() == quote
    assert result.recursion["cost"] == 0 and result.experiments
    assert result.resource_usage["evaluations"] == len(result.experiments) + 3
    assert RSI.open(tmp_path).improve(**params).to_dict() == result.to_dict()


def test_plausible_forecast_cannot_bypass_an_observed_direct_veto(tmp_path):
    profile = RSI.open(tmp_path)
    assert populate(profile) == 48
    params = _request("measured", method="grid")
    params["budget"] = Budget(evaluations=100, compute_units=110)
    plan = profile.plan(**params)
    assert plan["recursive_evaluations"] == 78
    assert plan["recursion"]["preflight"]["ready"]
    result = profile.improve(**params)
    study = result.recursion
    assert not study["qualified"] and study["stop_reason"] == "direct-control"
    assert study["cost"] == study["development"]["cost"] == 24
    assert study["qualification"] is None and study["confirmation"] is None
    assert result.resource_usage["evaluations"] == len(result.experiments) + 3 + 24
    assert result.resource_usage["compute_units"] <= 110


def test_example_keeps_an_open_question_separate_from_funded_evidence(tmp_path):
    profile = RSI.open(tmp_path / "unused")
    assert scenario(profile, funded=1, known_first=False)["selector_allowance"] == 0
    assert scenario(profile, funded=400, known_first=True)["first_possible"] is None
    possible = scenario(profile, funded=400, known_first=False)
    assert possible["consider_comparison"] and possible["first_possible"] == 79
    assert possible["selector_allowance"] == 78
    assert not profile.directory.exists()
