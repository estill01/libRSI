"""Reconcile measured storage and catch changes that keep the report internally sealed."""

from __future__ import annotations

import pytest

from docs.implementation.audit import review_pilot as review
from docs.implementation.audit.application_costs import root


def test_priced_screen_can_earn_its_cost_or_decline_at_a_loss() -> None:
    normal, answers, short, once = review.review(review.read())
    assert normal["forecast"]["pilot"] == "trace"
    assert normal["forecast"]["ordinary"] == "summary"
    assert normal["differences"]["ordinary"] == pytest.approx(49_654_442.67)
    assert answers["forecast"]["ordinary"] == answers["forecast"]["pilot"] == "summary"
    assert answers["differences"]["trace"] == 18_333_696
    for case in (normal, answers):
        assert case["vs_best_direct"] == -2_080_768 == -case["pilot"]
    assert short["forecast"]["pilot"] is None
    assert short["forecast"]["ready"]
    assert short["net"]["pilot"] == -4_734_976
    assert short["net"]["trace"] > 0
    assert short["panel"]["summary"]["grew"] == [406, 423]
    assert not once["forecast"]["ready"] and once["pilot"] == 0
    assert once["net"]["pilot"] == once["net"]["ordinary"] == -once["setup"]
    assert once["net"]["nothing"] == 0
    for row in (normal, answers, short, once):
        assert row["evaluation"] == sum(p["before"] + p["after"] for p in row["panel"].values())
        assert all(r["main_over"] == r["pilot_over"] == 0 for r in row["panel"].values())


@pytest.mark.parametrize(
    "change",
    [
        "input",
        "compression",
        "state",
        "pair",
        "group",
        "charge",
        "mix",
        "hold",
        "approval",
        "net",
        "qualify",
    ],
)
def test_reordering_omission_or_optimistic_repricing_cannot_pass_review(change: str) -> None:
    raw = review.read()
    run = raw["scenarios"][0]
    pilot = run["pilot"]
    if change == "input":
        run["order_digests"]["201"] = run["order_digests"]["101"]
    elif change == "compression":
        run["files"][-1]["compressed"] = 0
    elif change == "state":
        run["files"][-1]["root"] = run["files"][0]["root"]
    elif change == "pair":
        run["files"].pop()
    elif change == "group":
        pilot["observations"]["trace"]["groups"] = [0, 0, 1, 1]
    elif change == "charge":
        pilot["resource_usage"]["compute_units"] = 8
    elif change == "mix":
        run["counts"]["summary"] *= 10
    elif change == "hold":
        pilot = raw["scenarios"][3]["pilot"]
        pilot["selected"] = "summary"
    elif change == "approval":
        pilot["deployment_authorized"] = True
    elif change == "net":
        row = pilot["trials"]["trace"]
        row["net_ratio"][0] += 1
        row["screened_net"] += 1
    elif change == "qualify":
        run["trials"]["trace"]["qualification"]["metrics"]["work"]["lower"] += 1
    pilot["root"] = root(pilot)
    with pytest.raises(ValueError):
        review.review(raw)
