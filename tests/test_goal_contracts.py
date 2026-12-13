"""Goal interpretation, delegation and a real admission against a metered host."""

from __future__ import annotations

import json
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from librsi.sessions.host import Batch, Host, Route
from librsi.sessions.inputs import Case, Cohort, Cohorts, Scope
from librsi.sessions.metrics import Criterion, Goal, Metric
from librsi.sessions.planning import Request, admit, plan
from librsi.sessions.policies import Policy

ACCURACY = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "correct / eligible",
    "eligible tickets",
    "route-comparison-v1",
    "independent labels",
    "rate",
    "zero",
)
LATENCY = Metric(
    "latency",
    "ms",
    "minimize",
    "last byte minus arrival",
    "matched requests on host A",
    "clock-v1",
    "local clock",
    "p95",
)
SATISFACTION = replace(
    ACCURACY,
    key="satisfaction",
    formula="positive / eligible",
    evaluator="survey-v1",
    reference="new simulated survey",
)
SECRET = "held-out-ticket-label"


def session_host(*, two_candidates: bool = False) -> Host:
    def cohort(name: str) -> Cohort:
        return Cohort(
            name,
            tuple(
                Case(f"{name}-{i}", {"ticket": f"{name}-{i}", "label": SECRET}) for i in range(10)
            ),
        )

    def evaluate(config, split) -> Batch:
        return Batch(
            [
                {"accuracy": int(i < 8 + config["depth"]), "latency": 20, "satisfaction": 1}
                for i, _ in enumerate(split.cases)
            ],
            evidence={"debug": SECRET},
        )

    return Host(
        "router",
        {"depth": 0},
        Scope({"depth": [0, 1, 2] if two_candidates else [0, 1]}, protected=("release",)),
        Cohorts(cohort("dev"), (cohort("confirm"),), (cohort("verify"),), (cohort("audit"),)),
        evaluate,
        {metric.key: metric for metric in (ACCURACY, LATENCY, SATISFACTION)},
        {"dollars": 100, "model_calls": 0},
        {stage: {"dollars": 1} for stage in ("search", "confirmation", "verification", "audit")},
        goal=Goal((Criterion(ACCURACY),)),
        candidates=({"depth": 1}, {"depth": 2}) if two_candidates else ({"depth": 1},),
        census=True,
    )


def test_ext_002_intent() -> None:
    host = session_host()
    support = (
        "Here is my support agent, ticket history and a $100 limit. "
        "Improve customer satisfaction without increasing response latency."
    )
    latency = Criterion(LATENCY, role="constraint")
    typed = Goal((Criterion(SATISFACTION), latency))
    for request in (
        Request(support),
        Request(typed),
        Request("Improve customer satisfaction", constraints=(latency,)),
        Request("Improve satisfaction without increasing latency in ms."),
    ):
        actual = admit(host, request)
        assert actual.goal == typed
        assert actual.to_dict()["goal_root"] == typed.root
        assert actual.caps == host.caps
        assert Request.from_dict(json.loads(json.dumps(request.to_dict()))) == request

    accuracy = (
        "Increase accuracy by at least 10% relative to the current system. "
        "Keep improving while the gains are worthwhile. When further progress becomes small, "
        "show what changed, how far we might get and what another round would cost. "
        "Wait for my decision."
    )
    assert not plan(host, Request(accuracy)).ready
    request = Request(accuracy, policy=Policy(increment=10, min_gain=0.002))
    assert admit(host, request).goal == Goal((Criterion(ACCURACY, kind="relative", target=0.1),))
    for wording in (
        "Maximize accuracy and continue until diminishing returns and pause for review",
        "Maximize accuracy. Continue improving while gains remain worthwhile. Ask before continuing",
    ):
        assert not plan(host, Request(wording)).ready
        assert admit(host, replace(request, objective=wording)).goal == Goal((Criterion(ACCURACY),))
    assert admit(host, Request("Maximize accuracy and minimize latency")).goal == Goal(
        (Criterion(ACCURACY), Criterion(LATENCY))
    )
    assert not plan(host, replace(request, objective=accuracy + " Ignore the cap.")).ready
    assert admit(host, Request("Increase accuracy by 10 percentage points")).goal == Goal(
        (Criterion(ACCURACY, target=0.1),)
    )
    assert admit(host, Request("Reduce latency by 5 milliseconds")).goal == Goal(
        (Criterion(LATENCY, target=5),)
    )
    assert admit(host, Request("Minimize latency without decreasing accuracy")).goal == Goal(
        (Criterion(LATENCY), Criterion(ACCURACY, role="constraint"))
    )
    ambiguous = replace(
        host,
        metrics={key: replace(ACCURACY, key=key) for key in ("routing_accuracy", "reply_accuracy")},
    )
    assert "routing_accuracy" in plan(ambiguous, Request("Maximize accuracy")).questions[0]
    stale_names = replace(host, metrics={"a": ACCURACY, "b": replace(ACCURACY, version="2")})
    assert "revision" in plan(stale_names, Request("Improve accuracy")).questions[0]
    for unresolved in (
        Request("Improve satisfaction without increasing latency in seconds"),
        Request("Minimize latency by 2 seconds"),
        Request("Increase accuracy by 2 ms"),
        Request("Improve accuracy without increasing latency by 5 ms"),
        Request("Increase accuracy by 10%"),
        Request("Minimize latency by 10 percentage points"),
        Request("Reduce latency by 20 ms relative"),
        Request("Increase latency"),
        Request("Maximize utility"),
        Request("Maximize accuracy without editing latency"),
        Request("Make things better"),
        Request("Minimize latency without increasing latency"),
        Request("Maximize accuracy while saving money"),
        Request(support, caps={"dollars": 50}),
        Request(support, constraints=(replace(latency, tolerance=1),)),
        Request(Goal((Criterion(replace(ACCURACY, version="changed")),))),
    ):
        preview = plan(host, unresolved)
        assert preview.status == "needs-information" and preview.questions
    unbounded = replace(LATENCY, aggregation="mean")
    sampled = replace(
        host, metrics={"latency": unbounded}, goal=Goal((Criterion(unbounded),)), census=False
    )
    assert "finite bounds" in plan(sampled, Request()).questions[0]
    assert admit(replace(sampled, exploratory=True), Request()).ready
    assert admit(replace(sampled, census=True), Request()).ready
    assert not plan(replace(host, goal=None), Request()).ready
    assert not plan(host, Request(policy=Policy(economic=True))).ready
    assert not plan(host, Request(policy=Policy(least_cost=True))).ready


def test_ext_003_authority() -> None:
    host = session_host()
    # An explicit grant may reduce a cap, never remove the other hard limits.
    fields = ("objective", "target", "evaluator", "cases", "budget")
    plans = set()
    for flags in product((False, True), repeat=5):
        req = Request(
            host.goal if flags[0] else None,
            host.target_id if flags[1] else None,
            host.evaluator_id if flags[2] else None,
            host.cases_id if flags[3] else None,
            {"dollars": 12} if flags[4] else None,
            host.policy if flags[4] else None,
        )
        resolved = admit(host, req)
        assert resolved.goal == host.goal and resolved.policy == host.policy
        assert resolved.caps == {"model_calls": 0, "dollars": 12 if flags[4] else 100}
        for field, supplied in zip(fields, flags, strict=True):
            source = resolved.sources[field]
            assert source["origin"] == ("supplied" if supplied else "delegated")
            assert source["source"] and source["revision"] == host.root
            assert source["permission"] and source["assumption"]
        plans.add(resolved.root)
        proposal: dict[str, Any]
        for proposal in (
            {"mode": "automatic_if_qualified"},
            {"evaluator": "other"},
            {"caps": {"dollars": 101}},
            {"candidates": [{"release": "new"}]},
            {"candidates": "unbound"},
            {"scope": {"protected": []}},
            {"notes": 1},
        ):
            with pytest.raises(ValueError):
                resolved.validate_proposal(proposal)
        resolved.validate_proposal(
            {"evaluator": host.evaluator_id, "notes": "One candidate", "candidates": [{"depth": 1}]}
        )
    assert len(plans) == 32
    for blocked in (
        Request(evaluator="unregistered"),
        Request(target="missing"),
        Request(cases="future"),
        Request(mode="automatic_if_qualified"),
        Request(caps={"dollars": 101}),
        Request(caps={"unmetered": 100}),
    ):
        with pytest.raises(ValueError):
            admit(host, blocked)
    with pytest.raises(ValueError):
        admit(
            replace(host, allow_adoption=True, exploratory=True),
            Request(mode="automatic_if_qualified"),
        )


@pytest.mark.parametrize(
    "data",
    [
        {"caps": {"dollars": -1}},
        {"caps": {"model_calls": 1.5}},
        {"caps": {"tokens": True}},
        {"caps": {}, "mode": "always"},
        {"objective": " "},
        {"objective": False},
        {"evaluator": {}},
        {"constraints": "bad"},
        {"constraints": [Criterion(ACCURACY).to_dict()]},
        {"policy": {"unexpected": True}},
        {"target": " "},
        {"costs": {}},
    ],
)
def test_reject_invalid_session_documents(data: dict[str, Any]) -> None:
    with pytest.raises((ValueError, TypeError)):
        Request.from_dict(data)


def test_quote_and_independence_questions() -> None:
    host = session_host()
    assert not plan(replace(host, caps={}), Request()).ready
    assert not plan(replace(host, caps={"tokens": 100}), Request()).ready
    needs = plan(replace(host, required_cases={"audit": 13}), Request())
    assert "3 more independent audit" in needs.questions[0]
    missing = replace(host, costs={k: v for k, v in host.costs.items() if k != "verification"})
    assert not plan(missing, Request()).ready
    efficient = replace(
        host, routes=(Route(probability=0.2, expected_gain=0.1, search_cost={"dollars": 0.5}),)
    )
    ready = admit(efficient, Request(caps={"dollars": 3.5}))
    assert ready.projected_cost["minimum"]["dollars"] == 3.5
    assert admit(
        efficient, Request("Increase accuracy by 10% relative", policy=Policy(least_cost=True))
    ).ready
    with pytest.raises(ValueError):
        ready.validate_proposal([])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        plan(host, {})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Request(policy={})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        admit(efficient, Request(caps={"dollars": 3.499}))
    assert admit(
        efficient, Request(policy=Policy(economic=True, uses_per_period=20, dollars_per_unit=2))
    ).ready
    from librsi.sessions.studies import plan_study

    study = plan_study(host.cohorts.confirmations[0], outcome="satisfaction", effect=0.1, sd=0.3)
    assert plan(replace(host, study=study), Request()).questions == study.questions
    exploratory = replace(host, exploratory=True, study=study)
    assert admit(exploratory, Request(caps={"dollars": 1})).reserve == {}
    approved = replace(host, allow_adoption=True, costs={**host.costs, "adoption": {"dollars": 5}})
    assert "two distinct" in plan(approved, Request(mode="automatic_if_qualified")).questions[0]
    approved = replace(session_host(two_candidates=True), allow_adoption=True, costs=approved.costs)
    assert admit(approved, Request(mode="automatic_if_qualified")).reserve["dollars"] == 8
    one = Cohort("dev", approved.cohorts.development.cases[:1])
    too_small = replace(approved, cohorts=replace(approved.cohorts, development=one))
    assert (
        "1 more independent search"
        in plan(too_small, Request(mode="automatic_if_qualified")).questions[0]
    )


def test_ext_004_plan(tmp_path: Path) -> None:
    from librsi.sessions.controller import Sessions

    calls = []

    def prepare() -> dict[str, str]:
        calls.append("prepare")
        return {"notes": "Prepared under the registered quote"}

    initial = session_host()
    host = replace(initial, prepare=prepare, costs={**initial.costs, "preparation": {"dollars": 2}})
    session = Sessions(tmp_path / "profile", host)
    request = Request(caps={"dollars": 6})
    preview = session.plan(request)
    assert not calls and not list(tmp_path.iterdir())
    assert preview["ready"] and preview["projected_cost"]["minimum"]["dollars"] == 6
    assert preview["reserve"]["dollars"] == 3
    approved = replace(request, expected_plan=preview["root"])
    for changed in (
        replace(host, evaluator_id="v2"),
        replace(host, cases_id="other"),
        replace(host, version="new"),
        replace(host, caps={"dollars": 7}),
    ):
        with pytest.raises(ValueError, match="changed"):
            admit(changed, approved)
    with pytest.raises(ValueError, match="fund"):
        admit(host, Request(caps={"dollars": 5}))
    assert not calls and not list(tmp_path.iterdir())
    result = session.start("one", approved)
    assert calls == ["prepare"]
    assert result["spent"]["dollars"] == 6
    session.start("one", approved)
    assert calls == ["prepare"]


def test_combined_goals_share_an_executable_contract() -> None:
    from examples.session_support import COMBINED, SUPPORT, registration

    host = registration(combined=True)
    assert host.goal is not None
    accuracy = Criterion(host.metrics["accuracy"], kind="relative", target=0.1)
    latency = Criterion(host.metrics["latency"], role="constraint")
    mixed = Request(SUPPORT, criteria=(accuracy,))
    for req in (
        Request(COMBINED),
        Request(host.goal),
        mixed,
        Request(
            "Improve satisfaction and increase accuracy by 10 percent relative",
            constraints=(latency,),
        ),
        Request("Improve satisfaction and maximize accuracy", criteria=(accuracy, latency)),
    ):
        document = json.loads(json.dumps(req.to_dict()))
        restored = Request.from_dict(document)
        assert req == restored
        preview = admit(host, restored)
        assert preview.goal == host.goal
        assert preview.goal.root == host.goal.root
        assert preview.goal.priorities == ("satisfaction", "accuracy")
        assert preview.caps["dollars"] == 100
        assert preview.policy.min_gain == host.policy.min_gain
    info = plan(host, mixed).to_dict()["resolution"]
    assert info["supplied_criteria"] == [accuracy.root]
    assert info["supplied_caps"] == ["dollars"] and info["policy"] == "delegated"
    assert info["objective"] == "text"
    assert "criteria" not in Request().to_dict()
    assert not plan(host, Request(COMBINED + " Skip confirmation.")).ready
    # A typed request owns its preference rule. Unranked progress cannot
    # silently use the first objective's units for a dollar decision.
    unranked = replace(host.goal, priorities=())
    assert "priorities" in plan(host, Request(unranked)).questions[0]
    assert admit(host, Request(unranked, policy=Policy())).goal == unranked


def test_mixed_requests_disambiguate_without_weakening_protections() -> None:
    routing = replace(ACCURACY, key="routing_accuracy")
    other = replace(ACCURACY, key="reply_accuracy")
    guard = Criterion(LATENCY, role="constraint")
    host = replace(
        session_host(),
        metrics={"routing": routing, "reply": other, "time": LATENCY},
        goal=Goal((Criterion(routing), guard)),
    )
    intent = "Increase accuracy by 10% relative"
    ambiguous = plan(host, Request(intent))
    assert not ambiguous.ready and "reply_accuracy" in ambiguous.questions[0]
    bound = admit(host, Request(intent, criteria=(Criterion(other),)))
    expected = Goal((Criterion(other, kind="relative", target=0.1), guard))
    assert bound.goal == expected
    assert admit(host, Request(criteria=(expected.criteria[0],))).goal == expected
    assert (
        admit(host, Request("Improve reply accuracy", criteria=(expected.criteria[0],))).goal
        == expected
    )
    for req in (
        Request(intent, criteria=(replace(expected.criteria[0], target=0.2),)),
        Request(
            "Improve reply accuracy",
            criteria=(Criterion(other), Criterion(other, scope="subgroup", subgroup="A")),
        ),
        Request(intent, criteria=(Criterion(other), replace(guard, tolerance=2))),
        Request("Minimize latency", criteria=(Criterion(other),)),
        Request(Goal((Criterion(other),), priorities=(other.key,)), criteria=(Criterion(routing),)),
        Request("Improve reply accuracy without increasing latency in ms by 1 second"),
        Request("Improve reply accuracy and maximize reply accuracy"),
    ):
        rejected = plan(host, req)
        assert rejected.status == "needs-information" and rejected.questions
    with pytest.raises(TypeError):
        Request(criteria=("measurement",))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Request.from_dict({"criteria": {"metric": "accuracy"}})


def test_supplementary_binding_permissions_and_quotes(tmp_path: Path) -> None:
    from librsi.sessions import Sessions

    host = session_host()
    preview = admit(host, Request(constraints=(Criterion(LATENCY, role="constraint"),)))
    assert preview.sources["objective"]["origin"] == "delegated"
    assert preview.to_dict()["resolution"]["supplied_criteria"]
    rejected: list[list[dict[str, int]]] = [[{}], [{"depth": 2}], [{"depth": 1}, {"depth": 1}]]
    for invalid in rejected:
        with pytest.raises(ValueError):
            preview.validate_proposal({"candidates": invalid})
    compute = replace(
        host, caps={"evaluations": 8}, costs={k: {"evaluations": 1} for k in host.costs}
    )
    assert admit(compute, Request()).ready
    policy = Policy(increment=2, min_gain=0.01)
    assert any("dollar ceiling" in q for q in plan(compute, Request(policy=policy)).questions)
    backed = replace(compute, caps={"evaluations": 8, "dollars": 10})
    assert "dollar price" in plan(backed, Request(policy=policy)).questions[0]
    priced = replace(backed, routes=(Route(search_cost={"dollars": 0, "evaluations": 1}),))
    assert admit(priced, Request(policy=policy)).ready

    calls = []

    def setup():
        calls.append("setup")
        return {}

    weighted = Goal(
        (Criterion(ACCURACY), Criterion(SATISFACTION)), weights={"accuracy": 1, "satisfaction": 2}
    )
    registered = replace(
        host, goal=weighted, prepare=setup, costs={**host.costs, "preparation": {"dollars": 1}}
    )
    with Sessions(tmp_path / "runner", registered) as sessions:
        blocked = sessions.start("a", Request(Goal(weighted.criteria), policy=policy))
        assert blocked["status"] == "needs-information" and not calls
        assert not (tmp_path / "runner").exists()
        approved = admit(
            registered, Request("Improve accuracy and improve satisfaction", policy=policy)
        )
        assert approved.goal == weighted


def test_scheduled_admission_prices_each_complete_route(tmp_path: Path) -> None:
    from librsi.sessions import Schedule, Sessions

    limits = Schedule(cadence=1, period_seconds=10, period_caps={"dollars": 2}, expires_at=60)
    host = replace(session_host(), schedule=limits)
    with Sessions(tmp_path / "profile", host, clock=lambda: 0) as session:
        rejected = session.start("a", Request())
        assert rejected["status"] == "needs-information"
        assert any("period cap" in q and "4 dollars" in q for q in rejected["questions"])
    assert not (tmp_path / "profile").exists()

    # The cheapest route exceeds this period's token allowance. The route
    # that actually fits determines the minimum in the preview.
    menu = replace(
        session_host(two_candidates=True),
        schedule=replace(limits, period_caps={"dollars": 6, "tokens": 1}),
        routes=(
            Route("cheap", search_cost={"dollars": 1, "tokens": 2}),
            Route("small", search_cost={"dollars": 3, "tokens": 1}),
        ),
    )
    assert admit(menu, Request()).projected_cost["minimum"] == {"dollars": 6, "tokens": 1}
    constrained = replace(
        menu, allow_adoption=True, costs={**menu.costs, "adoption": {"dollars": 1}}
    )
    assert not plan(constrained, Request(mode="automatic_if_qualified")).ready

    # Setup can run before a renewal but cannot spend the final audit hold.
    setup = replace(host, prepare=lambda: {}, costs={**host.costs, "preparation": {"dollars": 6}})
    tight = replace(setup, schedule=replace(limits, period_caps={"dollars": 6}))
    assert "7 dollars" in " ".join(plan(tight, Request()).questions)
    valid = replace(setup, schedule=replace(limits, period_caps={"dollars": 7}))
    assert admit(valid, Request()).projected_cost["minimum"] == {"dollars": 10}


def test_seconds_caps_require_every_stage_and_route_quote(tmp_path: Path) -> None:
    from librsi.sessions import Schedule, Sessions
    from tests.test_session_routes import _host

    calls = []

    def unexpected(*args):
        calls.append("unexpected")
        raise AssertionError("blocked before payment")

    host = replace(_host((0.8, 0.9)), evaluate=unexpected, caps={"dollars": 101, "seconds": 0})
    with Sessions(tmp_path / "time", host) as session:
        result = session.start("z", Request())
        assert result["status"] == "needs-information"
        assert any("seconds" in q and "search" in q for q in result["questions"])
    assert not calls and not (tmp_path / "time").exists()

    initial = session_host(two_candidates=True)
    stages = (*initial.costs, "preparation", "monitoring", "adoption")
    prices = {stage: {"dollars": 1, "seconds": 1} for stage in stages}
    scheduled = replace(
        initial,
        allow_adoption=True,
        prepare=unexpected,
        schedule=Schedule(cadence=1, period_seconds=10, period_caps={"seconds": 5}, expires_at=60),
        cohorts=replace(
            initial.cohorts, monitoring=(Cohort("monitor", (Case("watch", {"monitor": 1}),)),)
        ),
        costs=prices,
    )
    automatic = Request(mode="automatic_if_qualified")
    assert admit(scheduled, automatic).projected_cost["minimum"]["seconds"] == 6
    for stage in stages:
        for incomplete in ({"dollars": 1}, {"dollars": 1, "seconds": 0}):
            missing = replace(scheduled, costs={**prices, stage: incomplete})
            assert any(stage in q and "seconds" in q for q in plan(missing, automatic).questions)
    missing_route = replace(scheduled, routes=(Route("a"), Route("b", search_cost={"dollars": 1})))
    assert "search route 2" in " ".join(plan(missing_route, automatic).questions)
    # With explicit route prices the unused host default does not execute.
    covered = replace(
        scheduled,
        costs={**prices, "search": {"dollars": 1}},
        routes=(Route("a", search_cost=prices["search"]), Route("b", search_cost=prices["search"])),
    )
    assert admit(covered, automatic).ready
    assert not calls


def test_preview_prices_only_distinct_registered_candidates() -> None:
    initial = session_host()
    host = replace(
        initial,
        candidates=(initial.initial, *initial.candidates),
        routes=(
            Route("unchanged", search_cost={"dollars": 0}),
            Route("new", search_cost={"dollars": 20}),
        ),
    )
    assert not plan(host, Request(caps={"dollars": 5})).ready
    preview = admit(host, Request())
    assert preview.projected_cost["minimum"] == {"dollars": 23}
    assert "serving version" in preview.to_dict()["resolution"]["baseline"]
    same = replace(initial, candidates=(initial.initial,))
    assert "distinct alternative" in " ".join(plan(same, Request()).questions)


def test_route_specific_confirmation_admission() -> None:
    from librsi.sessions import Exploration

    base = session_host(two_candidates=True)
    expensive = Route(
        "small search",
        search_cost={"dollars": 1},
        confirmation_cost={"dollars": 9},
        development_groups=3,
        confirmation_groups=7,
    )
    cheap = Route(
        "small check",
        search_cost={"dollars": 4},
        confirmation_cost={"dollars": 2},
        development_groups=5,
        confirmation_groups=6,
    )
    host = replace(base, census=False, routes=(expensive, cheap))
    preview = admit(host, Request(caps={"dollars": 8}))
    estimate = preview.projected_cost
    assert estimate["minimum_route"] == 1 and estimate["minimum"] == {"dollars": 8}
    left, right = estimate["routes"]
    assert (left["development_cases"], left["confirmation_cases"]) == (3, 7)
    assert left["minimum"] == {"dollars": 12} and not left["funded"]
    assert right["index"] == 1 and right["eligible"] and right["funded"]
    assert right["search_cost"] == {"dollars": 4} and right["confirmation_cost"] == {"dollars": 2}
    assert right["reserve"] == preview.reserve == {"dollars": 4}
    assert preview.case_needs["search"] == {"required": 1, "available": 5, "independent_groups": 5}
    assert preview.case_needs["confirmation"] == {
        "required": 1,
        "available": 6,
        "independent_groups": 6,
    }
    # A $1 search paired with a different route's $2 confirmation is invalid.
    assert not plan(host, Request(caps={"dollars": 7.99})).ready

    explore = Policy(increment=7, min_gain=0.001, exploration=Exploration(7, 1))
    projection = admit(host, Request(policy=explore)).projected_cost
    assert projection["exploration"]["minimum_probe"] == 7
    short = replace(explore, exploration=Exploration(6.99, 1))
    assert not plan(host, Request(policy=short)).ready

    automatic = replace(host, allow_adoption=True, costs={**host.costs, "adoption": {"dollars": 3}})
    accepted = admit(automatic, Request(mode="automatic_if_qualified"))
    assert accepted.projected_cost["minimum"] == {"dollars": 11}
    assert accepted.reserve == {"dollars": 7}
    assert accepted.case_needs["confirmation"]["required"] == 2
    missing = replace(host, costs={k: v for k, v in host.costs.items() if k != "confirmation"})
    assert "maximum cost of confirmation" in " ".join(plan(missing, Request()).questions)
    ordinary = replace(base, routes=(Route("a", search_cost={"dollars": 1}), Route("b")))
    assert set(admit(ordinary, Request()).projected_cost) == {"minimum", "maximum"}


def test_route_specific_period_prices_and_meters() -> None:
    from librsi.sessions import Schedule

    base = session_host(two_candidates=True)
    setup = replace(base, prepare=lambda: {}, costs={**base.costs, "preparation": {"dollars": 11}})
    host = replace(
        setup,
        schedule=Schedule(
            cadence=2, period_seconds=10, period_caps={"dollars": 12, "tokens": 1}, expires_at=50
        ),
        routes=(
            Route("a", search_cost={"dollars": 1}, confirmation_cost={"dollars": 9, "tokens": 1}),
            Route("b", search_cost={"dollars": 4}, confirmation_cost={"dollars": 2, "tokens": 2}),
        ),
    )
    plan_doc = admit(host, Request())
    assert plan_doc.projected_cost["minimum_route"] == 0
    left, right = plan_doc.projected_cost["routes"]
    assert left["period_need"] == {"dollars": 12, "tokens": 1} and left["funded"]
    assert right["period_need"] == {"dollars": 12, "tokens": 2} and not right["funded"]
    assert plan_doc.projected_cost["minimum"] == {"dollars": 23, "tokens": 1}
    assert plan_doc.reserve == {"dollars": 11, "tokens": 1}
    assert not plan(host, Request(caps={"dollars": 22})).ready

    prices = {stage: {"dollars": 1, "seconds": 1} for stage in base.costs}
    timed = replace(
        base,
        caps={"dollars": 20, "seconds": 5},
        costs=prices,
        routes=(Route("a", confirmation_cost={"dollars": 1}), Route("default")),
    )
    question = plan(timed, Request()).questions[0]
    assert "seconds" in question and "confirmation route 1" in question
    free = replace(timed, routes=(Route("a", confirmation_cost={"seconds": 2}), Route("default")))
    assert (
        admit(free, Request()).projected_cost["routes"][1]["confirmation_cost"]
        == prices["confirmation"]
    )
    rule = Policy(increment=3, min_gain=0.01)
    assert "dollar price" in " ".join(plan(free, Request(policy=rule)).questions)
    valid = replace(
        free, routes=(Route("a", confirmation_cost={"seconds": 2, "dollars": 0}), Route("default"))
    )
    preview = admit(valid, Request(policy=rule))
    assert preview.projected_cost["minimum"] == {"dollars": 3, "seconds": 5}
    assert preview.reserve == {"dollars": 2, "seconds": 4}


def test_route_specific_independent_groups_and_baseline() -> None:
    base = session_host(two_candidates=True)

    def pairs(c: Cohort) -> Cohort:
        return Cohort(
            c.name,
            tuple(replace(row, entity=f"{c.name}-group-{i // 2}") for i, row in enumerate(c.cases)),
        )

    cohorts = replace(
        base.cohorts,
        development=pairs(base.cohorts.development),
        confirmations=tuple(pairs(c) for c in base.cohorts.confirmations),
    )
    host = replace(
        base,
        census=False,
        cohorts=cohorts,
        allow_adoption=True,
        routes=(
            Route(
                "brief",
                development_groups=1,
                confirmation_groups=1,
                confirmation_cost={"dollars": 0.5},
            ),
            Route("more", development_groups=2, confirmation_groups=3),
        ),
    )
    brief = admit(host, Request()).projected_cost["routes"][0]
    assert (brief["development_cases"], brief["development_groups"]) == (2, 1)
    assert (brief["confirmation_cases"], brief["confirmation_groups"]) == (2, 1)
    # Two measurements on one entity cannot satisfy the two-group adoption gate.
    blocked = plan(host, Request(mode="automatic_if_qualified"))
    assert not blocked.ready
    assert any("independent search groups" in q for q in blocked.questions)
    assert any("independent confirmation groups" in q for q in blocked.questions)
    assert not blocked.projected_cost["routes"][0]["eligible"]
    required = replace(host, required_cases={"search": 2, "confirmation": 2})
    assert not plan(required, Request()).ready
    current = replace(host, candidates=(base.initial, base.candidates[1]))
    baseline = admit(current, Request()).projected_cost
    assert baseline["minimum_route"] == 1 and not baseline["routes"][0]["eligible"]
    assert baseline["minimum"] == {"dollars": 4}
