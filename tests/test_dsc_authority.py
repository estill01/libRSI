"""Admission and charging when generated and registered prices coexist."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import Action, DiscoverySpec, Inquiry, Proposal, Snapshot
from librsi.sessions import Case, Cohort, Host, Policy, Request, Route, Schedule, Sessions
from librsi.sessions.planning import admit, plan
from tests.test_session_routes import _host

_COSTS = {
    "search": {"dollars": 2, "seconds": 2},
    "confirmation": {"dollars": 3, "seconds": 2},
    "verification": {"dollars": 1, "seconds": 1},
    "audit": {"dollars": 1, "seconds": 1},
}
_FIXED = Route(
    "try",
    expected_gain=0.05,
    search_cost={"dollars": 6, "seconds": 2},
    confirmation_cost={"dollars": 1, "seconds": 2},
)


def _menu(kind: str, **changes: Any) -> Host:
    base = _host((0.8, 0.88, 0.94))
    fixed = kind != "generated"
    spec = DiscoverySpec(
        "local",
        "tester",
        actions={"try": Action("search")},
        propose=None
        if kind == "fixed"
        else lambda _: [Proposal({"variant": 2}, Route("try", expected_gain=0.1))],
    )
    return replace(
        replace(
            base,
            caps={"dollars": 9, "seconds": 6},
            costs=_COSTS,
            routes=(_FIXED,) if fixed else (),
            candidates=({"variant": 1},) if fixed else (),
            discovery=spec,
            max_rounds=1,
        ),
        **changes,
    )


@pytest.mark.parametrize("kind", ["fixed", "generated", "shared"])
def test_dsc_route_quote_and_charge(tmp_path: Path, kind: str) -> None:
    """One method can price static candidates separately from generated candidates."""
    adapter = _menu(kind)
    seen: list[float] = []

    def observe(point, group, ledger):
        assert ledger.budget.seconds is not None
        seen.append(ledger.budget.seconds)
        return adapter.evaluate(point, group)

    costs = dict(_COSTS)
    if kind == "fixed":
        # An unused default may be absent, even under an elapsed-time cap.
        del costs["search"]
        costs["confirmation"] = {}
    host = replace(adapter, costs=costs, evaluate=observe)
    quote = {"dollars": 9 if kind == "fixed" else 7, "seconds": 6}
    request = Request(caps=quote)
    preview = admit(host, request)
    assert preview.projected_cost["minimum"] == quote
    if kind == "shared":
        registered, dynamic = preview.projected_cost["routes"]
        assert not registered["funded"] and dynamic["funded"] and dynamic["generated"]
        assert registered["minimum"]["dollars"] == 9
        assert dynamic["search_cost"] == _COSTS["search"]
        assert dynamic["confirmation_cost"] == _COSTS["confirmation"]
        assert preview.reserve == {"dollars": 5, "seconds": 4}
    with Sessions(tmp_path, host) as session:
        result = session.start("one", replace(request, expected_plan=preview.root))
        assert result["recommended"] == {"variant": 1 if kind == "fixed" else 2}
        assert result["spent"] == quote and result["audit_supported"]
        assert len(seen) == 8 and all(0 < limit <= 2 for limit in seen)
        invoice = session.replay("one")["invoice"]
        assert invoice["complete"] and invoice["spent"] == quote
        assert invoice["by_stage"]["search"] == (
            _FIXED.search_cost if kind == "fixed" else _COSTS["search"]
        )
    if kind == "shared":
        # Repricing only the generated route invalidates the original approval.
        changed = replace(host, costs={**costs, "search": {"dollars": 1, "seconds": 2}})
        with Sessions(tmp_path, changed) as session, pytest.raises(ValueError, match="binding"):
            session.start("one", replace(request, expected_plan=preview.root))


@pytest.mark.parametrize("stage", ["search", "confirmation"])
@pytest.mark.parametrize("kind", ["generated", "shared"])
def test_dsc_generated_price_preflight(tmp_path: Path, stage: str, kind: str) -> None:
    host = _menu(kind)
    assert host.discovery
    generated: list[bool] = []

    def propose(_):
        generated.append(True)
        return []

    host = replace(host, discovery=replace(host.discovery, propose=propose))
    for bad in (None, {"dollars": 1}, {"dollars": 1, "seconds": 0}, {"seconds": 2}):
        prices = dict(_COSTS)
        if bad is None:
            del prices[stage]
        else:
            prices[stage] = bad
        candidate = replace(host, costs=prices)
        with Sessions(tmp_path / "blocked", candidate) as session:
            preview = session.start("job", Request(policy=Policy(increment=1, min_gain=0.01)))
            assert preview["status"] == "needs-information"
            assert any(stage in item for item in preview["questions"])
        assert not generated and not (tmp_path / "blocked").exists()
    # A per-period cap is a real deadline even without a lifetime time cap.
    schedule = Schedule(cadence=1, period_seconds=10, period_caps={"seconds": 6}, expires_at=30)
    scheduled = replace(host, schedule=schedule, caps={"dollars": 9})
    assert admit(scheduled, Request()).ready
    missing = replace(scheduled, costs={**_COSTS, stage: {"dollars": 1}})
    assert not plan(missing, Request()).ready
    assert not generated


@pytest.mark.parametrize("dynamic", [False, True])
def test_dsc_inquiry_and_search_deadlines(tmp_path: Path, dynamic: bool) -> None:
    base = _host((0.8, 0.95))
    snapshot = Snapshot("operator", {"index": "table-ref"}, {"dollars": 2})
    grant = Inquiry(
        "index",
        snapshot.version,
        "document",
        respondent="operator",
        handler=snapshot,
        maximum={"dollars": 2, "seconds": 1},
        allow=("document",),
        fields={"document": "index"},
        permitted=True,
        operational=True,
        retention=30,
        expires_at=40,
    )
    spec = DiscoverySpec(
        "local",
        "tester",
        actions={"lookup": Action("acquisition", source="index")},
        sources={"index": snapshot.version},
        inquiries={"lookup": grant},
        propose=(lambda _: [Proposal({"variant": 1}, Route("lookup"))]) if dynamic else None,
    )

    def observe(point, group, information=None):
        if point["variant"]:
            assert information["reference"] == "table-ref"
        return base.evaluate(point, group)

    host = replace(
        base,
        discovery=spec,
        costs=_COSTS,
        caps={"dollars": 9, "seconds": 7},
        evaluate=observe,
        routes=() if dynamic else (Route("lookup"),),
        candidates=() if dynamic else base.candidates,
    )
    preview = admit(host, Request())
    assert preview.projected_cost["minimum"] == host.caps
    if dynamic:
        (route,) = preview.projected_cost["routes"]
        assert route["acquisition_cost"] == grant.maximum
        assert route["search_cost"] == _COSTS["search"]
    for invalid in ({"dollars": 2}, {"dollars": 2, "seconds": 0}):
        search = replace(host, costs={**_COSTS, "search": invalid})
        assert any(
            "search" in row and "seconds" in row for row in plan(search, Request()).questions
        )
        inquiry = replace(spec, inquiries={"lookup": replace(grant, maximum=invalid)})
        questions = plan(replace(host, discovery=inquiry), Request()).questions
        assert any("acquisition" in row and "seconds" in row for row in questions)
    unpriced = replace(spec, inquiries={"lookup": replace(grant, maximum={"seconds": 1})})
    request = Request(policy=Policy(increment=1, min_gain=0.1))
    assert any("inquiry" in q for q in plan(replace(host, discovery=unpriced), request).questions)
    with Sessions(tmp_path, host, clock=lambda: 1) as session:
        result = session.start("priced", Request(expected_plan=preview.root))
        assert result["target_met"] and result["spent"]["dollars"] == 9
        stages = session.replay("priced")["invoice"]["by_stage"]
        assert stages["search"] == _COSTS["search"]
        assert 0 < stages["acquisition"]["seconds"] <= 1
        assert result["spent"]["seconds"] == pytest.approx(6 + stages["acquisition"]["seconds"])


def test_dsc_retrieval_registration_deadline() -> None:
    """Build a future registration from public software and an in-memory toy index."""
    from benchmarks.discovery.applications import Retrieval
    from benchmarks.discovery.investigate import registration

    adapter = Retrieval({}, {"a": "average", "b": "mean"})
    spec = registration(adapter, "discovery")
    inquiry = spec.inquiries["expand"]
    assert isinstance(inquiry.handler, Snapshot)
    assert inquiry.maximum == {"dollars": 0, "seconds": 1}
    assert not registration(adapter, "without_information").inquiries
    host = _menu("generated", discovery=spec, caps={"dollars": 9, "seconds": 7})
    preview = admit(host, Request())
    expand = next(r for r in preview.projected_cost["routes"] if r["method"] == "expand")
    assert expand["generated"] and expand["minimum"]["seconds"] == 7


def test_dsc_initial_funding_and_application_deadline() -> None:
    """Only an immediately executable action may set the opening minimum."""
    checks = _menu("generated")
    assert checks.discovery
    requires_probe = replace(
        checks.discovery,
        actions={
            "try": Action("search"),
            "later": Action("probe", diagnostic=True, requires=("try",)),
        },
    )
    host = replace(checks, discovery=requires_probe)
    preview = plan(host, Request(caps={"dollars": 6}))
    assert not preview.ready and preview.projected_cost["minimum"]["dollars"] == 7
    later, first = preview.projected_cost["routes"]
    assert not later["eligible"] and first["eligible"]

    monitoring = Cohort("watch", (Case("m", {"workload": "m"}),))
    prices = {**_COSTS, "monitoring": {"seconds": 1}, "adoption": {"dollars": 1}}
    deployable = replace(
        host,
        allow_adoption=True,
        cohorts=replace(host.cohorts, monitoring=(monitoring,)),
        costs=prices,
    )
    assert any("adoption" in q and "seconds" in q for q in plan(deployable, Request()).questions)
    assert admit(replace(deployable, allow_adoption=False), Request()).ready
    covered = replace(deployable, costs={**prices, "adoption": {"dollars": 1, "seconds": 1}})
    assert admit(covered, Request()).ready
