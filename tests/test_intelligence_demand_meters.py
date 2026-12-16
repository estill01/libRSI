"""A local meter establishes a mean, without inventing observations or authority."""

from dataclasses import replace
from typing import Any

import pytest

from librsi.autonomous import Objective
from librsi.discovery.diagnosis import Observation
from librsi.identity import digest
from librsi.intelligence.demand import MeanWindow, Target, derive
from librsi.tuning import Activity

TARGET = Target(
    owner="operator",
    purpose="optimize",
    revision=digest("next-day-work"),
    criterion=digest("mean-over-observed-requests"),
    baseline=digest("current"),
    objective=Objective(minimize="cost"),
    desired=4,
    unit="ms",
    horizon=120,
    currency="ticks",
    topic="sorting",
)
WINDOW = MeanWindow(
    target=TARGET.root,
    source=digest("approved-development-window"),
    metric="cost",
    unit="ms",
    total=1215,
    samples=3,
    scale=100,
    complete=True,
    failures=0,
)


def test_one_aggregate_preserves_the_exact_mean_and_counts_once():
    result = derive(TARGET, mean=WINDOW)
    assert (result.status, result.observed, result.gap) == ("shortfall", 4.05, 0.05)
    assert result.support == 1 and result.evidence == WINDOW.root
    assert [(n.kind, n.subject) for n in result.requirements] == [("method", "cost")]
    same_mean = replace(WINDOW, total=2430, samples=6)
    later = replace(WINDOW, source=digest("later"))
    assert len({derive(TARGET, mean=x).root for x in (WINDOW, same_mean, later)}) == 3
    for row in (WINDOW, same_mean, later):
        uncertain = derive(TARGET, mean=row, minimum_support=2)
        assert uncertain.status == "unresolved" and uncertain.missing == ("support",)
    assert "1215" not in repr(WINDOW)


def test_meter_threshold_uses_the_fraction_before_display_rounding():
    # These neighboring rational measurements have the same floating point display.
    goal = replace(TARGET, desired=0.1, objective=Objective(minimize="cost", minimum_effect=1e-17))
    samples = 8_999_999_999_999_999
    above = replace(WINDOW, target=goal.root, total=900_000_000_000_000, samples=samples, scale=1)
    at = replace(above, samples=samples + 1)
    assert derive(goal, mean=at).status == "satisfied"
    result = derive(goal, mean=above)
    assert result.observed == derive(goal, mean=at).observed == 0.1
    assert result.status == "shortfall" and result.gap == 1 / (10 * samples)
    margin = replace(goal, objective=Objective(minimize="cost", minimum_effect=0.01))
    assert derive(margin, mean=replace(above, target=margin.root)).status == "satisfied"
    gain = replace(TARGET, objective=Objective(maximize="gain"), desired=-2)
    window = replace(WINDOW, target=gain.root, metric="gain", total=-900)
    assert derive(gain, mean=window).gap == 1


def test_a_mean_does_not_settle_constraints_or_missing_observations():
    target = replace(
        TARGET, objective=Objective(minimize=("cost", "delay"), constraints=["cost <= 8"])
    )
    window = replace(WINDOW, target=target.root, complete=False, failures=None, total=0)
    need = derive(target, mean=window, explore=True)
    assert need.status == "unresolved" and need.gap == 0
    assert need.missing == ("case_constraints", "coverage", "delay", "outcome:failure")
    assert [r.subject for r in need.requirements if r.kind == "evidence"] == list(need.missing)
    repair = derive(target, mean=replace(window, failures=1))
    assert repair.guards == ("failure",) and repair.status == "repair"
    assert repair.missing == ("case_constraints", "coverage", "delay")
    assert repair.requirements[0].kind == "repair"


def test_rebind_the_measurement_after_a_change_and_never_mix_sources():
    for changed in (
        replace(TARGET, desired=5),
        replace(TARGET, owner="another"),
        replace(TARGET, revision=digest("replacement")),
        replace(TARGET, criterion=digest("single-use")),
    ):
        with pytest.raises(ValueError, match="match"):
            derive(changed, mean=WINDOW)
    for row in (replace(WINDOW, unit="s"), replace(WINDOW, metric="delay")):
        with pytest.raises(ValueError, match="match"):
            derive(TARGET, mean=row)
    activity = Activity()
    activity.record_total("x", calls=10, elapsed_ns=7, work=30)
    (opportunity,) = activity.rank(focus="work")
    with pytest.raises(ValueError, match="one measurement"):
        derive(TARGET, mean=WINDOW, opportunity=opportunity)
    with pytest.raises(ValueError, match="one measurement"):
        derive(TARGET, [Observation("x", "sample", {"cost": 2})], mean=WINDOW)


@pytest.mark.parametrize(
    "bad",
    [
        {"target": "opaque"},
        {"source": None},
        {"role": "holdout"},
        {"complete": 1},
        {"metric": ""},
        {"unit": ""},
        {"samples": 0},
        {"samples": False},
        {"samples": 2**53},
        {"scale": 0},
        {"scale": -2},
        {"scale": 5.0},
        {"total": True},
        {"total": 0.25},
        {"total": -(2**53)},
        {"total": 2**53},
        {"failures": -1},
        {"failures": True},
        {"failures": 4},
    ],
)
def test_reject_unavailable_non_development_and_invalid_counts(bad: dict[str, Any]):
    with pytest.raises(ValueError):
        replace(WINDOW, **bad)
