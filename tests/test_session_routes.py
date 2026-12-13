"""Route choices through the real controller, admission checks and bill journal."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.resources import Ledger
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
    Route,
    Scope,
    Sessions,
)

type Record = dict[str, Any]


def _host(scores: tuple[float, ...], routes: tuple[Route, ...] = ()) -> Host:
    """One deterministic simulated workload per independent complete cohort."""
    metric = Metric(
        "quality",
        "fraction",
        "maximize",
        "mean utility",
        "simulated workloads",
        "quality-v1",
        "independent simulator",
        bounds=(0, 1),
    )

    def cohort(key: str) -> Cohort:
        return Cohort(key, (Case(key, {"workload": key}),))

    def evaluate(config: Record, split: Cohort) -> list[Record]:
        value = scores[config["variant"]]
        # The tempting cheap proposal can fail once direct evidence is opened.
        if split.name == "development" and value < 0.8:
            value = 0.92
        return [{"quality": value}]

    candidates = tuple({"variant": i} for i in range(1, len(scores)))
    return Host(
        "simulator",
        {"variant": 0},
        Scope({"variant": list(range(len(scores)))}),
        Cohorts(
            cohort("development"),
            tuple(cohort(f"confirmation-{i}") for i in range(len(scores))),
            tuple(cohort(f"verification-{i}") for i in range(len(scores))),
            (cohort("audit"), cohort("second-audit")),
        ),
        evaluate,
        {"quality": metric},
        {"dollars": 101},
        {
            "search": {"dollars": 8},
            "confirmation": {"dollars": 1},
            "verification": {"dollars": 1},
            "audit": {"dollars": 1},
        },
        candidates=candidates,
        goal=Goal((Criterion(metric, kind="relative", target=0.10),)),
        census=True,
        routes=routes,
    )


def test_session_least_cost_counts_failed_direct_evidence(tmp_path: Path) -> None:
    host = _host(
        (0.80, 0.88, 0.75, 0.88),
        (
            Route("expensive", probability=0.90, search_cost={"dollars": 18}),
            Route("probe", probability=0.50, search_cost={"dollars": 2}),
            Route("small", probability=0.50, search_cost={"dollars": 3}),
        ),
    )
    with Sessions(tmp_path / "fixed", host) as session:
        fixed = session.start("fixed", Request(policy=Policy(on_target="stop")))
    with Sessions(tmp_path / "cheap", host) as session:
        cheap = session.start("cheap", Request(policy=Policy(on_target="stop", least_cost=True)))
    assert fixed["reason"] == cheap["reason"] == "target_reached"
    assert fixed["audit"]["candidate"] == cheap["audit"]["candidate"] == 0.88
    assert [r["method"] for r in cheap["rounds"]] == ["probe", "small"]
    failed, win = cheap["rounds"]
    assert failed["search"]["target_met"] and not failed["confirmation"]["target_met"]
    assert failed["cost"] == 3 and "verification" not in failed
    assert win["cost"] == 5 and win["verification"]["target_met"]
    assert cheap["decision"]["trajectory"]["unsuccessful_spend"] == 3
    assert cheap["first_hit_cost"] == 8 and cheap["spent"]["dollars"] == 9
    assert fixed["first_hit_cost"] == 20 and fixed["spent"]["dollars"] == 21
    assert cheap["recommended"] == {"variant": 3} and cheap["active"] == {"variant": 0}


def test_session_economics_include_confirmation_and_verification(tmp_path: Path) -> None:
    host = _host(
        (0.80, 0.91, 0.90),
        (
            Route("expensive", expected_gain=0.10, search_cost={"dollars": 13}),
            Route("small", expected_gain=0.10, search_cost={"dollars": 7}),
        ),
    )
    policy = Policy(economic=True, periods=2, uses_per_period=30, dollars_per_unit=2)
    with Sessions(tmp_path, host) as session:
        missing = session.start("unpriced", Request(policy=replace(policy, dollars_per_unit=None)))
        assert missing["status"] == "needs-information"
        # The $9 attempt and a newly required $1 final audit leave exactly
        # $2 surplus. The declared margin must be strictly exceeded.
        declined = session.start("margin", Request(policy=replace(policy, margin=2)))
        assert declined["reason"] == "low_value" and declined["receipts"] == []
        report = session.start("run", Request(policy=policy))
    assert report["reason"] == "low_value" and report["target_met"]
    assert report["recommended"] == {"variant": 2}
    assert report["first_hit_cost"] == 9 and report["spent"]["dollars"] == 10
    [rejected] = report["decision"]["estimates"]
    assert rejected["method"] == "expensive" and rejected["cost"] == 15
    assert rejected["benefit"] == pytest.approx(12) and rejected["net"] == pytest.approx(-3)


@pytest.mark.parametrize(("preparation", "worthwhile"), [(2, False), (1, True)])
def test_session_preflights_economic_value_before_paid_preparation(
    tmp_path: Path, preparation: int, worthwhile: bool
) -> None:
    work: list[str] = []

    def prepare() -> Record:
        work.append("preparation")
        return {"notes": "Ready"}

    host = _host((0.80, 0.90), (Route("small", expected_gain=0.10, search_cost={"dollars": 7}),))
    host = replace(
        host, prepare=prepare, costs={**host.costs, "preparation": {"dollars": preparation}}
    )
    policy = Policy(economic=True, periods=2, uses_per_period=30, dollars_per_unit=2)
    with Sessions(tmp_path, host) as session:
        result = session.start("route", Request(policy=policy))
    # Gross $12, less search, direct evidence and the first mandatory audit
    # ($7 + $1 + $1 + $1). The two preparation quotes produce $0 and $1 net.
    if worthwhile:
        assert work == ["preparation"] and result["target_met"]
        assert result["spent"]["dollars"] == 11 and result["first_hit_cost"] == 10
    else:
        assert result["reason"] == "low_value"
        assert not work and result["receipts"] == [] and not any(result["spent"].values())


def test_session_discovery_and_caps_cover_every_stage(tmp_path: Path) -> None:
    operations: list[str] = []
    host = _host((0.8, 0.88, 0.9))

    def discover(*, ledger: Ledger, operation_id: str) -> Record:
        operations.append(operation_id)
        ledger.charge(model_calls=1, tokens=3, cost_usd=2, compute_units=4, memory_mb=5)
        return {"candidates": host.candidates, "notes": "Two frozen proposals"}

    stage = {"dollars": 1, "tokens": 1, "evaluations": 1}
    costs = {
        "preparation": dict(dollars=2, tokens=3, model_calls=1, compute_units=4, memory_mb=5),
        "search": dict(
            dollars=3, tokens=2, model_calls=1, compute_units=2, memory_mb=3, evaluations=1
        ),
        "confirmation": stage,
        "verification": stage,
        "audit": stage,
    }
    caps = dict(dollars=100, tokens=8, model_calls=2, compute_units=6, memory_mb=5, evaluations=4)
    metered = replace(host, candidates=(), prepare=discover, costs=costs, caps=caps)
    with Sessions(tmp_path, metered) as session:
        denied = session.start("no-room", Request(caps={"tokens": 7}))
        assert denied["status"] == "needs-information" and not operations
        plan = session.plan(Request())
        assert plan["projected_cost"]["minimum"] == {**caps, "dollars": 8}
        request = Request(expected_plan=plan["root"])
        report = session.start("route", request)
        assert session.start("route", request) == report
    assert len(operations) == 1
    assert report["reason"] == "budget_exhausted" and report["round_count"] == 1
    assert report["spent"] == {**caps, "dollars": 8}
    assert report["first_hit_cost"] == 7 and report["preparation"] == "Two frozen proposals"
    assert report["remaining"]["dollars"] == 92 and report["remaining"]["tokens"] == 0
    assert not any(report["reserved"].values())
    assert [quote["funded"] for quote in report["options"]] == [True, False, False]
    assert {r["stage"] for r in report["receipts"]} == set(costs)
    assert report["audit"]["target_met"] and report["recommended"] == {"variant": 1}


@pytest.mark.parametrize(
    ("cap", "reason"), [(91, "budget_exhausted"), (102, "diminishing_returns")]
)
def test_session_caps_take_precedence_over_a_supported_plateau(
    tmp_path: Path, cap: int, reason: str
) -> None:
    host = replace(_host((0.8, 0.88, *([0.9] * 9))), caps={"dollars": cap})
    policy = Policy(increment=10, min_gain=0.002, bound=0.2)
    with Sessions(tmp_path, host) as session:
        result = session.start("path", Request(policy=policy))
        assert session.report("path") == result
    assert result["decision"]["plateau"]["status"] == "low"
    assert result["reason"] == reason and result["round_count"] == 9
    assert result["status"] == ("paused" if cap == 102 else "completed")
    assert result["first_hit_cost"] == 10 and result["spent"]["dollars"] == 91
    assert result["target_met"] and result["best"]["candidate"] == 0.90
    assert result["audit"]["target_met"] and result["active"] == {"variant": 0}
    assert result["options"][1]["funded"] == (cap == 102)


def _sized(visits: list[tuple[str, int, int]], *, count: int = 60) -> Host:
    """Equal search quotes, different study sizes and prices. No census shortcuts."""
    base = _host((0.0, 1.0, 1.0))
    full = Route("large", probability=0.95, confirmation_cost={"dollars": 12})
    small = Route(
        "screen",
        probability=0.8,
        development_groups=12,
        confirmation_groups=count,
        confirmation_cost={"dollars": 2},
    )

    def panel(name: str) -> Cohort:
        return Cohort(
            name, tuple(Case(f"{name}-{i}", {"ticket": f"{name}-{i}"}) for i in range(80))
        )

    def evaluate(config, cohort):
        visits.append((cohort.name, config["variant"], len(cohort.cases)))
        return [{"quality": float(config["variant"] != 0)} for _ in cohort.cases]

    return replace(
        base,
        evaluate=evaluate,
        routes=(full, small),
        cohorts=Cohorts(
            panel("search"),
            [panel("confirm"), panel("next")],
            [panel("verify"), panel("verify2")],
            [panel("audit")],
        ),
        goal=Goal((Criterion(base.metrics["quality"], target=0.2),)),
        policy=Policy(on_target="stop", least_cost=True),
        census=False,
    )


def test_route_fidelity_and_confirmation_sizes_are_priced_before_outcomes(tmp_path, monkeypatch):
    from librsi.sessions.store import SessionStore

    visits: list[tuple[str, int, int]] = []
    host = _sized(visits)
    original = SessionStore.settle

    def interrupt(store, *args, **kwargs):
        result = original(store, *args, **kwargs)
        if result["stage"] == "search":
            raise KeyboardInterrupt
        return result

    with Sessions(tmp_path, host) as service, monkeypatch.context() as patch:
        patch.setattr(SessionStore, "settle", interrupt)
        with pytest.raises(KeyboardInterrupt):
            service.start("sized", Request())
    with Sessions(tmp_path, host) as service:
        result = service.start("sized", Request())
        assert service.start("sized", Request()) == result
    assert visits == [
        (stage, arm, size)
        for stage, size in (("search", 12), ("confirm", 60), ("verify", 80), ("audit", 80))
        for arm in (0, 2)
    ]
    assert result["target_met"] and result["audit_supported"]
    row = result["rounds"][0]
    assert row["method"] == "screen" and row["confirmation_cost"] == {"dollars": 2}
    assert row["distribution"] == row["search"]["cohort"] != host.cohorts.development.root
    assert row["confirmation"]["metrics"]["quality"]["n"] == 60
    assert result["spent"]["dollars"] == 12 and result["first_hit_cost"] == 11
    assert result["receipts"][1]["maximum"] == {"dollars": 2}
    assert host.root != _sized([], count=61).root
    assert (
        host.root
        != replace(
            host, routes=(host.routes[0], replace(host.routes[1], confirmation_cost={"dollars": 3}))
        ).root
    )


def test_low_fidelity_cannot_relax_confirmation_or_erase_failed_cost(tmp_path):
    host = _sized([], count=2)
    with Sessions(tmp_path, host) as service:
        result = service.start("strict", Request())
    first, second = result["rounds"]
    assert first["method"] == "screen" and not first["qualified"]
    assert first["confirmation"]["metrics"]["quality"]["candidate"] == 1
    assert "verification" not in first and first["cost"] == 10
    assert second["method"] == "large" and second["qualified"]
    assert result["first_hit_cost"] == 31 and result["spent"]["dollars"] == 32
    assert result["audit_supported"] and result["recommended"] == {"variant": 1}
    assert first["distribution"] != second["distribution"]
    assert result["first_hit_usage"]["dollars"] == first["cost"] + second["cost"]


def test_route_samples_keep_all_cluster_members_and_required_strata():
    base = _host((0.8, 0.9))
    cohort = Cohort(
        "history",
        [
            Case("a", 1, entity="shared", stratum="a"),
            Case("b", 2, stratum="b"),
            Case("c", 3, entity="shared", stratum="a"),
            Case("d", 4, stratum="b"),
        ],
    )
    host = replace(base, cohorts=replace(base.cohorts, development=cohort))
    route = Route(development_groups=2)
    assert host.route_cohort(route, cohort, "search").groups == ("shared", "b", "shared")
    assert host.route_cohort(Route(development_groups=3), cohort, "search") is cohort
    with pytest.raises(ValueError, match="stratum"):
        replace(host, routes=(Route(development_groups=1),))
    with pytest.raises(ValueError, match="group counts"):
        Route(confirmation_groups=True)
    with pytest.raises(ValueError, match="insufficient"):
        replace(host, routes=(Route(development_groups=4),))
    with pytest.raises(ValueError, match="census"):
        replace(_sized([]), census=True)
    with pytest.raises(ValueError, match="exploratory"):
        replace(_sized([]), exploratory=True)
    with pytest.raises(ValueError, match="fixed"):
        host.route_cohort(route, cohort, "verification")
