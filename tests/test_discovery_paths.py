"""An authorized development prerequisite competes on the full route's return."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import Action, DiscoverySpec
from librsi.discovery.reporting import public
from librsi.resources import BudgetExceeded
from librsi.service.discovery import RegisteredDiscovery
from librsi.sessions import Batch, Host, Policy, Request, Route, Schedule, Sessions
from librsi.sessions.planning import plan
from tests.test_session_routes import _host

_ECONOMIC = Policy(economic=True, uses_per_period=100, dollars_per_unit=1, on_target="stop")
_LEAST = Policy(least_cost=True, on_target="stop")


def _menu(*, alternative: bool = True, review: bool = False) -> Host:
    routes = (
        Route("setup", search_cost={"dollars": 8, "tokens": 1}),
        Route("replace", search_cost={"dollars": 2, "tokens": 1}, expected_gain=0.2, probability=1),
        Route("tune", search_cost={"dollars": 1}, expected_gain=0.06, probability=0.25),
    )
    base = (
        _host((0.8, 0.8, 1.0, 0.86), routes) if alternative else _host((0.8, 0.8, 1.0), routes[:2])
    )
    review_terms: dict[str, Any] = (
        dict(
            level="architecture",
            review_risks=("Changes behavior",),
            review_checks=("Confirm on independent workloads",),
        )
        if review
        else {}
    )
    discovery = DiscoverySpec(
        "example",
        "owner",
        actions={
            "setup": Action("probe", diagnostic=True, **review_terms),
            "replace": Action("implementation", requires=("setup",), **review_terms),
            "tune": Action("search"),
        },
    )
    return replace(base, discovery=discovery, caps={"dollars": 13})


@pytest.mark.parametrize("policy", [_ECONOMIC, _LEAST])
def test_rank_authorized_path_before_standalone_return(tmp_path: Path, policy: Policy) -> None:
    host = _menu()
    with Sessions(tmp_path, host) as session:
        report = session.start("test", Request(policy=policy))
        assert report["target_met"] and report["audit_supported"]
        assert report["spent"] == {"dollars": 13, "tokens": 2}
        setup, terminal = session.store.load("test")["state"]["rounds"]
        intent = setup["intent"]
        assert intent["chosen"] == "setup" and intent["eligible"] == ["setup", "tune"]
        assert intent["predictions"]["setup"]["gain"] is None
        assert intent["path"]["steps"] == ["setup", "replace"]
        assert intent["path"]["cost"] == report["spent"]
        if policy.economic:
            assert intent["path"]["net"] == 7
        else:
            assert intent["path"]["cost_per_success"] == 13
        assert terminal["intent"]["chosen"] == "replace"
        assert "path" not in terminal["intent"]
    with Sessions(tmp_path, host) as session:
        assert session.start("test", Request(policy=policy)) == report


@pytest.mark.parametrize("policy", [_ECONOMIC, _LEAST])
def test_opening_plan_binds_complete_priced_forecast(policy: Policy) -> None:
    host = _menu(alternative=False)
    request = Request(policy=policy)
    preview = plan(host, request)
    assert preview.ready
    opening = preview.to_dict()["resolution"]["opening"]
    assert opening["steps"] == [0, 1] and opening["route"] == 0
    assert opening["minimum"] == {"dollars": 13, "tokens": 2}
    assert opening["reserve"] == {"dollars": 3}
    assert not plan(replace(host, max_rounds=1), request).ready
    assert not plan(replace(host, caps={"dollars": 12}), request).ready
    assert not plan(replace(host, caps={"dollars": 13, "tokens": 1}), request).ready


def test_opening_compares_standalone_and_linked_forecasts(tmp_path: Path) -> None:
    base = _menu()
    direct = replace(base.routes[2], search_cost={"dollars": 15}, expected_gain=0.19)
    host = replace(base, routes=(*base.routes[:2], direct), caps={"dollars": 18, "tokens": 2})
    request = Request(policy=_ECONOMIC)
    preview = plan(host, request)
    opening = preview.to_dict()["resolution"]["opening"]
    assert preview.ready and opening["steps"] == [0, 1]
    assert opening["minimum"] == {"dollars": 13, "tokens": 2}
    with Sessions(tmp_path, host) as session:
        outcome = session.start("test", request)
    assert outcome["audit_supported"] and outcome["spent"] == opening["minimum"]

    # One token pays for the diagnostic in isolation. It cannot establish
    # the price for a path which needs two, so the direct quote wins here.
    narrow = replace(host, caps={"dollars": 18, "tokens": 1})
    alternate = plan(narrow, request).to_dict()["resolution"]["opening"]
    assert alternate["route"] == 2 and alternate["minimum"] == {"dollars": 18}
    assert "opening" not in plan(base, request).to_dict()["resolution"]


@pytest.mark.parametrize(("policy", "setup"), [(_ECONOMIC, 0), (_LEAST, 2)])
def test_paused_path_needs_a_complete_new_allowance(
    tmp_path: Path, policy: Policy, setup: int
) -> None:
    base = _menu(alternative=False)
    calls: list[str] = []

    def prepare() -> dict[str, Any]:
        calls.append("prepared")
        return {}

    caps = {"dollars": 13 + setup, "tokens": 2}
    schedule = Schedule(cadence=10, period_seconds=45, expires_at=120, period_caps=caps)
    host = replace(base, schedule=schedule, caps=caps)
    if setup:
        host = replace(
            host, prepare=prepare, costs={**base.costs, "preparation": {"dollars": setup}}
        )
    with Sessions(tmp_path, host, clock=lambda: 0) as session:
        session.start("test", Request(policy=policy))
        checkpoint = session.pause("test")["checkpoint"]
    with Sessions(tmp_path, host, clock=lambda: 0) as session:
        report = session.report("test", prices=(8 + setup, 12 + setup))
        short, enough = report["options"]
        assert short["dollars_funded"] and not short["funded"]
        assert enough["funded"] and enough["total_to_authorize"] == caps["dollars"]
        with pytest.raises(BudgetExceeded):
            session.resume("test", checkpoint, "short", short["total_to_authorize"])
        with pytest.raises(BudgetExceeded):
            session.resume("test", checkpoint, "tokens", {**caps, "tokens": 1})
        assert session.report("test", prices=(8 + setup, 12 + setup)) == report
        assert not calls and not report["receipts"]
        session.resume("test", checkpoint, "complete", caps["dollars"])
        first = session.run_due("test", worker="one")
        assert first["spent"] == {"dollars": 8 + setup, "tokens": 1}
    with Sessions(tmp_path, host, clock=lambda: 10) as session:
        session.resume("test", checkpoint, "complete", caps["dollars"])
        result = session.run_due("test", worker="two")
    assert result["spent"] == caps and result["audit_supported"]
    assert calls == (["prepared"] if setup else [])


def test_priced_continuation_rechecks_terminal_evidence_before_setup(tmp_path: Path) -> None:
    base = _menu(alternative=False)
    schedule = Schedule(cadence=10, period_seconds=45, expires_at=120, period_caps=base.caps)
    host = replace(base, schedule=schedule)
    now = 0
    with Sessions(tmp_path, host, clock=lambda: now) as session:
        session.start("waiting", Request(policy=_ECONOMIC))
        checkpoint = session.pause("waiting")["checkpoint"]
        assert session.report("waiting", prices=(12,))["options"][0]["funded"]
        session.start("other", Request(policy=_ECONOMIC))
        session.run_due("other", worker="one")
        now = 10
        assert session.run_due("other", worker="two")["audit_supported"]
    with Sessions(tmp_path, host, clock=lambda: now) as session:
        assert not session.report("waiting", prices=(12,))["options"][0]["funded"]
        with pytest.raises(BudgetExceeded):
            session.resume("waiting", checkpoint, "cannot-buy", 13)
        assert not session.report("waiting")["receipts"]


def test_pausing_after_scope_acceptance_keeps_the_terminal_quote(tmp_path: Path) -> None:
    base = _menu(alternative=False, review=True)
    schedule = Schedule(cadence=10, period_seconds=45, expires_at=120, period_caps=base.caps)
    host = replace(base, schedule=schedule)
    with Sessions(tmp_path, host, clock=lambda: 0) as session:
        session.start("test", Request(policy=_ECONOMIC))
        ask = session.run_due("test", worker="one")
        session.review_scope(
            "test",
            checkpoint=ask["checkpoint"],
            plan=ask["discovery"]["scope_review"]["plan"],
            approval_id="scope",
            accept=True,
        )
        checkpoint = session.pause("test")["checkpoint"]
    with Sessions(tmp_path, host, clock=lambda: 0) as session:
        short, enough = session.report("test", prices=(8, 12))["options"]
        assert not short["funded"] and enough["funded"]
        with pytest.raises(BudgetExceeded):
            session.resume("test", checkpoint, "short", 9)
        assert session.resume("test", checkpoint, "full", 13)["receipts"] == []
    with Sessions(tmp_path, host, clock=lambda: 10) as session:
        result = session.run_due("test", worker="two")
    assert result["spent"]["dollars"] == 8


def test_discovery_public_costs_retain_registered_numeric_meters(tmp_path: Path) -> None:
    base = _menu(alternative=False, review=True)

    def evaluate(config, cohort) -> Batch:
        rows = base.evaluate(config, cohort)
        assert not isinstance(rows, Batch)
        return Batch(rows, evidence={"labels": "private-marker", "spent": {"rows": 98765}})

    caps = {"dollars": 13, "labels": 4, "rows": 2}
    host = replace(
        base,
        evaluate=evaluate,
        policy=_ECONOMIC,
        routes=(
            replace(base.routes[0], search_cost={"dollars": 8, "labels": 1}),
            replace(
                base.routes[1],
                search_cost={"dollars": 2, "labels": 1},
                confirmation_cost={"dollars": 1, "rows": 2},
            ),
        ),
        caps=caps,
        costs={
            **base.costs,
            "verification": {"dollars": 1, "labels": 1},
            "audit": {"dollars": 1, "labels": 1},
        },
    )
    service = RegisteredDiscovery(tmp_path, {"app": host})
    request = {"request": Request().to_dict()}
    sid = {"request_id": "review"}
    preview = service.request("preview", "app", request)["data"]
    assert preview["caps"] == preview["discovery"]["limits"] == caps
    assert preview["resolution"]["opening"]["minimum"] == caps
    assert preview["projected_cost"]["routes"][1]["confirmation_cost"]["rows"] == 2
    start = {**request, **sid, "plan_root": preview["root"]}
    result = service.request("run", "app", start, role="apply")["data"]
    assert result["decision"]["discovery"]["estimates"]["replace"]["attempt"]["labels"] == 3
    for name, labels in [("setup", 2), ("replace", 3)]:
        offer = result["discovery"]["scope_review"]
        assert offer["method"] == name and offer["final_reserve"]["labels"] == 1
        [next_step] = [a for a in result["discovery"]["next"] if a["funded"]]
        assert next_step["cost"]["labels"] == labels
        consent = dict(
            sid, plan=offer["plan"], checkpoint=result["checkpoint"], approval_id=name, accept=True
        )
        result = service.request("review_scope", "app", consent, role="apply")["data"]
    for role in ("read", "mutate", "apply"):
        report = service.request("report", "app", sid, role=role)["data"]
        replay = service.request("replay", "app", sid, role=role)["data"]
        assert report["spent"] == report["review"]["spent"] == replay["invoice"]["spent"] == caps
        assert report["review"]["by_stage"] == replay["invoice"]["by_stage"]
        assert report["review"]["by_stage"]["confirmation"]["rows"] == 2
        assert report["receipts"][0]["actual"]["labels"] == 1
        assert report["rounds"][0]["intent"]["path"]["cost"] == caps
        assert replay["decisions"][0]["path"]["cost"] == caps
        assert ("checkpoint" in report) == (role != "read")
        assert "private-marker" not in json.dumps(report)
        assert "evidence" not in report["best"]
    # Only actual numbers directly in recognized amount maps are public.
    other = {"spent": {"labels": False, "rows": [5]}, "debug": {"spent": {"labels": 9}}}
    assert public(other, "read") == {"spent": {}, "debug": {"spent": {}}}


@pytest.mark.parametrize(
    "barrier", ["dollars", "tokens", "rounds", "panels", "dynamic", "duplicate"]
)
def test_only_bounded_unambiguous_static_paths_compete(tmp_path: Path, barrier: str) -> None:
    host = _menu()
    spec = host.discovery
    assert spec
    if barrier == "dollars":
        host = replace(host, caps={"dollars": 12})
    elif barrier == "tokens":
        host = replace(host, caps={"dollars": 13, "tokens": 1})
    elif barrier == "rounds":
        host = replace(host, max_rounds=1)
    elif barrier == "panels":
        # Both actions may need direct evidence. One panel cannot support both.
        actions = {**spec.actions, "setup": Action("search")}
        host = replace(
            host,
            discovery=replace(spec, actions=actions),
            caps={"dollars": 15},
            cohorts=replace(host.cohorts, confirmations=host.cohorts.confirmations[:1]),
        )
    elif barrier == "dynamic":
        host = replace(host, discovery=replace(spec, propose=lambda _: ()))
    else:
        base = _host((0.8, 0.8, 1.0, 0.86, 0.8), (*host.routes, host.routes[0]))
        host = replace(base, discovery=spec, caps=host.caps)
    with Sessions(tmp_path, host) as session:
        session.start("test", Request(policy=_ECONOMIC))
        rows = session.store.load("test")["state"]["rounds"]
        assert [r["method"] for r in rows] == ["tune"]
        assert "path" not in rows[0]["intent"]


@pytest.mark.parametrize(("gain", "funded"), [(0.15, False), (0.16, True)])
def test_one_preparation_and_one_audit_before_spending(
    tmp_path: Path, gain: float, funded: bool
) -> None:
    calls: list[str] = []

    def prepare() -> dict[str, Any]:
        calls.append("prepare")
        return {"notes": "ready"}

    base = _menu(alternative=False)
    host = replace(
        base,
        prepare=prepare,
        costs={**base.costs, "preparation": {"dollars": 2}},
        routes=(base.routes[0], replace(base.routes[1], expected_gain=gain)),
        caps={"dollars": 15},
    )
    with Sessions(tmp_path, host) as session:
        result = session.start("test", Request(policy=_ECONOMIC))
        if funded:
            assert calls == ["prepare"] and result["spent"]["dollars"] == 15
            assert result["audit_supported"]
        else:
            assert not calls and result["reason"] == "low_value"
            assert not result["spent"].get("dollars", 0)


def test_each_leg_needs_independent_scope_consent(tmp_path: Path) -> None:
    host = _menu(alternative=False, review=True)
    with Sessions(tmp_path, host) as session:
        result = session.start("test", Request(policy=_ECONOMIC))
    for method, cost, prior in [("setup", 8, 0), ("replace", 4, 8)]:
        assert result["reason"] == "scope_review"
        pending = result["discovery"]["scope_review"]
        assert pending["method"] == method and pending["cost"]["dollars"] == cost
        assert result["spent"].get("dollars", 0) == prior
        funded = [row for row in result["discovery"]["next"] if row["funded"]]
        assert [row["name"] for row in funded] == [method]
        assert funded[0]["cost"]["dollars"] == cost + 1
        with Sessions(tmp_path, host) as session:
            result = session.review_scope(
                "test",
                plan=pending["plan"],
                accept=True,
                approval_id=method,
                checkpoint=result["checkpoint"],
            )
    assert result["spent"]["dollars"] == 13 and result["audit_supported"]


def test_failed_prerequisite_never_unlocks_the_funded_route(tmp_path: Path) -> None:
    base = _menu()
    calls: list[int] = []

    def measure(point, panel):
        calls.append(point["variant"])
        if point["variant"] == 1:
            raise ValueError("diagnostic failed")
        return base.evaluate(point, panel)

    with Sessions(tmp_path, replace(base, evaluate=measure)) as session:
        session.start("test", Request(policy=_ECONOMIC))
        rows = session.store.load("test")["state"]["rounds"]
    assert "error" in rows[0]["search"] and 2 not in calls
    assert [row["method"] for row in rows] == ["setup", "tune"]


def test_shared_prerequisite_paid_once_and_repriced_after_each_step(tmp_path: Path) -> None:
    base = _host(
        (0.8, 0.8, 0.8, 0.8, 1.0),
        (
            Route("diagnose"),
            Route("left"),
            Route("right"),
            Route("joint", expected_gain=0.2),
        ),
    )
    costs = {
        **base.costs,
        "search": {"dollars": 1, "memory_mb": 5, "tokens": 2},
        "audit": {"dollars": 1, "memory_mb": 4, "tokens": 1},
    }
    spec = DiscoverySpec(
        "example",
        "owner",
        actions={
            "diagnose": Action("probe", diagnostic=True),
            "left": Action("probe", diagnostic=True, requires=("diagnose",)),
            "right": Action("probe", diagnostic=True, requires=("diagnose",)),
            "joint": Action("implementation", requires=("left", "right")),
        },
    )
    caps = {"dollars": 7, "memory_mb": 5, "tokens": 9}
    host = replace(base, discovery=spec, caps=caps, costs=costs, max_rounds=4)
    with Sessions(tmp_path, host) as session:
        result = session.start("test", Request(policy=_ECONOMIC))
        rows = session.store.load("test")["state"]["rounds"]
    assert result["spent"] == caps and result["audit_supported"]
    assert [row["method"] for row in rows] == ["diagnose", "left", "right", "joint"]
    assert rows[0]["intent"]["path"]["cost"] == caps
    assert [row["intent"]["path"]["cost"]["dollars"] for row in rows[:-1]] == [7, 6, 5]
    assert rows[1]["intent"]["path"]["steps"] == ["left", "right", "joint"]


@pytest.mark.parametrize(("expiry", "first"), [(10, "tune"), (11, "setup")])
def test_scheduled_route_needs_a_slot_before_expiry(
    tmp_path: Path, expiry: int, first: str
) -> None:
    host = _menu()
    schedule = Schedule(cadence=10, expires_at=expiry, period_seconds=20, period_caps=host.caps)
    now = 0
    with Sessions(tmp_path, replace(host, schedule=schedule), clock=lambda: now) as session:
        session.start("test", Request(policy=_ECONOMIC))
        session.run_due("test", worker="one")
        rows = session.store.load("test")["state"]["rounds"]
        assert [row["method"] for row in rows] == [first]
        if first == "setup":
            now = 10
            session.run_due("test", worker="two")
            rows = session.store.load("test")["state"]["rounds"]
            assert [row["method"] for row in rows] == ["setup", "replace"]
