"""Frozen routing policies tested through real dispatch and all-eligible direct evidence."""

import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery.invention import Artifact
from librsi.discovery.routing import (
    Arm,
    Expert,
    HumanBudget,
    Observation,
    Outcome,
    Qualification,
    Reply,
    Request,
    RouteMonitor,
    Router,
    Rule,
    Runtime,
    Trace,
    learn_router,
    qualify,
)
from librsi.discovery.tracing import Span
from librsi.discovery.tracing import Trace as ExecutionTrace
from librsi.identity import FrozenMap
from librsi.resources import Budget, Ledger
from librsi.sessions.metrics import Criterion, Goal, Metric

_DIRECT = Expert("direct", invoice={"cost_usd": 0.6, "compute_units": 1})
_MIRROR = Expert("mirror", invoice={"cost_usd": 0.2, "compute_units": 1})
_METHODS = (_DIRECT, _MIRROR)


def _traces():
    return tuple(
        Trace(
            f"train-{n}",
            {"n": n},
            {
                "direct": Observation(int(n <= 6), 0.6, n <= 6),
                "mirror": Observation(int(n > 6), 0.2, n > 6),
            },
            group="minority" if n > 8 else "usual",
            cluster=f"batch-{n}",
        )
        for n in range(1, 11)
    )


def _fit(traces=None, **kw):
    return learn_router(
        _traces() if traces is None else traces,
        features={"n": 0},
        routes=_METHODS,
        fallback="direct",
        **kw,
    )


def test_dsc_038_segments():
    fitted = _fit(cost_weight=0.05, split_cost=0.02)
    assert fitted.training["utility"] > fitted.training["static_utility"]
    assert fitted.choose({"n": 4.5}) == "direct" and fitted.choose({"n": 9.75}) == "mirror"
    assert fitted.select({}) == ("direct", None, True)
    assert fitted.select({"n": "later"}) == ("direct", None, True)
    assert fitted.training["groups"] == {"minority": 2, "usual": 8}
    assert fitted.root == _fit(_traces()[::-1], cost_weight=0.05, split_cost=0.02).root
    traces = (*_traces(), Trace("unlabeled", {}, _traces()[0].results))
    assert _fit(traces).training["groups"]["unknown"] == 1
    assert not _fit(split_cost=0.6).rules
    assert not _fit(min_support=8).rules
    homogeneous = tuple(
        replace(t, results={"direct": Observation(1, 8), "mirror": Observation(1, 1)})
        for t in traces
    )
    fixed = _fit(homogeneous, cost_weight=0.1)
    assert not fixed.rules and fixed.default == "mirror" and fixed.confidence is None
    tagged = tuple(
        replace(t, features={"n": "short" if t.features["n"] <= 6 else "long"}) for t in _traces()
    )
    categorical = _fit(tagged)
    assert categorical.choose({"n": "long"}) == "mirror"
    assert categorical.select({"n": "new"}) == ("direct", None, True)
    for feature, available in (("outcome", 0), ("response", 5)):
        with pytest.raises(ValueError, match="before dispatch"):
            learn_router(
                traces,
                features={feature: available},
                routes=_METHODS,
                fallback="direct",
                decision_time=2,
            )
    with pytest.raises(ValueError):
        replace(traces[0], source="verification")
    with pytest.raises(ValueError):
        _fit((replace(traces[0], features={"label": 1}),))
    with pytest.raises(ValueError):
        _fit((replace(traces[0], results={"direct": Observation(1, 0)}),))
    with pytest.raises(ValueError):
        _fit((tagged[0], traces[1]))
    with pytest.raises(ValueError):
        _fit((traces[0], traces[0]))
    with pytest.raises(ValueError):
        _fit(())
    recorded = ExecutionTrace(
        (
            Span(
                "dispatch",
                "router",
                1,
                0.1,
                features={"n": 8, "future": 100},
                available_at={"n": 1, "future": 2},
            ),
        ),
        ("n", "future"),
    )
    trace = Trace.from_execution("live", recorded, span_id="dispatch", results=traces[0].results)
    assert trace.features == {"n": 8}
    with pytest.raises(ValueError, match="not available"):
        _fit((trace,))
    with pytest.raises(ValueError, match="development"):
        Trace.from_execution(
            "heldout", replace(recorded, role="audit"), span_id="dispatch", results=trace.results
        )
    with pytest.raises(ValueError, match="span"):
        Trace.from_execution("unknown", recorded, span_id="absent", results=trace.results)
    with pytest.raises(ValueError, match="private"):
        replace(fitted, features={"n": 0, "heldout_success": 0})


def test_dsc_039_policy():
    experts = (
        Expert("cached", "cache", ttl=30),
        Expert("local", "deterministic"),
        Expert("short", "model", invoice={"model_calls": 1, "tokens": 5}),
        Expert(
            "extended",
            "model",
            invoice={"model_calls": 1, "tokens": 20},
            effort=4,
            checks=("math",),
        ),
        Expert("solve", "algorithm"),
        Expert("lookup", "tool"),
        Expert("ask", "clarification"),
        Expert("person", "human", invoice={"human_seconds": 3}),
        Expert("pass", "abstain"),
    )
    rules = tuple(Rule("intent", "eq", e.name, e.name, 0.8) for e in experts)
    route = Router(experts, rules, "local", "local", {"intent": 0}, mandatory=("valid",))
    policy = Router.from_dict(json.loads(json.dumps(route.to_dict())))
    assert route == policy
    prior = replace(route, rules=())
    assert (
        Artifact.create(
            "router", prior.to_dict(), route.to_dict(), goal="support", environment="local"
        ).candidate_root
        == route.root
    )
    with pytest.raises(ValueError):
        Artifact.create(
            "router",
            route.to_dict(),
            replace(prior, mandatory=()).to_dict(),
            goal="support",
            environment="local",
        )

    def expert(op, payload, ledger):
        return Reply(payload["request"], age=10, confirmed=True)

    checks = {"valid": lambda p, v, c: v == p["request"], "math": lambda p, v, c: v == 42}
    ledger = Ledger(Budget())
    humans = HumanBudget(6)
    bindings = {e.root: expert for e in experts}
    runtime = Runtime(ledger, bindings, checks=checks, humans=humans, human_seconds=3)
    for payload in (42, "order status"):
        for e in experts:
            decision = runtime.run(policy, Request("req", {"intent": e.name}, {"request": payload}))
            assert decision.route == decision.requested == e.name
            if e.kind == "abstain":
                assert decision.status == "abstained" and not decision.served
            elif e.kind == "clarification":
                assert decision.status == "clarification" and not decision.served
            elif e.name == "extended" and payload != 42:
                assert decision.status == "failed-check" and decision.output is None
            else:
                assert decision.served and decision.output == payload
                assert "valid" in decision.attempts[0]["verified"]
    assert humans.seconds == 6 and ledger.usage["tokens"] == 50
    offline = Runtime(ledger, {experts[1].root: expert}, checks=checks)
    for name in ("person", "lookup"):
        decision = offline.run(policy, Request("case", {"intent": name}, {"request": "pending"}))
        assert decision.fallback and decision.route == "local"
        assert decision.attempts[0]["status"] == "unavailable"
    human = experts[-2]
    pending = Runtime(
        ledger,
        {human.root: lambda e, x, m: Reply("simulated")},
        checks=checks,
        humans=HumanBudget(3),
        human_seconds=3,
    )
    event = pending.run(policy, Request("a", {"intent": "person"}))
    assert event.status == "escalated" and not event.served and event.output is None
    with pytest.raises(ValueError):
        Outcome(event, True)
    with pytest.raises(ValueError):
        Router.from_dict({**route.to_dict(), "schema": 2})
    with pytest.raises(ValueError):
        replace(policy, features={})
    with pytest.raises(ValueError):
        replace(policy, default="unregistered")
    with pytest.raises(ValueError):
        replace(policy, dispatch={})
    with pytest.raises(ValueError, match="automated dispatch"):
        replace(policy, dispatch={"compute_units": 1, "human_seconds": 0})
    with pytest.raises(ValueError):
        Rule("name", "le", "bad", "solve")


def test_dsc_040_runtime():
    cache = Expert("reuse", "cache", ttl=1)
    model = Expert(
        "answer", "model", invoice={"model_calls": 1, "tokens": 10, "cost_usd": 0.1}, retries=1
    )
    policy = Router((cache, model), (), "reuse", "answer", mandatory=("proof",))
    turns = []

    def retrieve(e, p, m):
        return Reply("obsolete", age=2)

    def answer(e, p, m):
        turns.append(e.name)
        if len(turns) == 1:
            raise OSError("transient")
        return Reply("fresh")

    bindings = {cache.root: retrieve, model.root: answer}
    checks = {"proof": lambda p, v, m: v == "fresh"}
    request = Request("ticket", {})
    ledger = Ledger(Budget(tokens=20, max_cost_usd=0.2))
    decision = Runtime(ledger, bindings, checks=checks).run(policy, request)
    assert decision.served and decision.output == "fresh" and decision.fallback
    assert [t["status"] for t in decision.attempts] == ["stale", "error", "answer"]
    # The complete cache, fallback and retry chain also reconciles in qualification.
    arm = Arm(policy, (Outcome(decision, True),))
    matched = qualify(
        Goal((_goal().criteria[0],)),
        [request],
        candidate=arm,
        incumbent=arm,
        static=arm,
        simple=arm,
        alpha=0.01,
        census=True,
    )
    assert matched.summaries["candidate"]["costs"]["tokens"] == 20
    assert (
        decision.usage["tokens"],
        decision.usage["cost_usd"],
        decision.usage["compute_units"],
    ) == (20, 0.2, 3)
    assert Runtime(ledger, bindings, checks=checks).run(policy, request).status == "limit"
    assert Runtime(ledger, bindings).run(policy, request).status == "missing-check"
    empty = Runtime(Ledger(Budget()), {}, checks=checks).run(policy, request)
    assert empty.status == "unavailable" and not empty.served

    direct = Router((model,), (), "answer", "answer")
    denied = Runtime(
        Ledger(Budget()),
        bindings,
        required=("proof",),
        checks=checks,
        budget=Budget(compute_units=1),
    )
    blocked = denied.run(direct, request)
    assert blocked.status == "limit" and not blocked.attempts[0]["charged"] and len(turns) == 2
    account = Ledger(Budget(tokens=60, max_cost_usd=0.6))
    batch = Runtime(account, bindings, budget=Budget(tokens=10)).run_many(
        direct, [Request(str(i), {}) for i in range(25)], workers=8
    )
    assert sum(d.served for d in batch) == 6
    assert account.usage["tokens"] == 60 and account.usage["cost_usd"] == 0.6

    ticking = [0.0]

    def delayed(e, p, m):
        ticking[0] += 3
        return Reply("late")

    deadline = Ledger(Budget(seconds=2), clock=lambda: ticking[0])
    runtime = Runtime(deadline, {model.root: delayed})
    late = runtime.run(direct, request)
    assert late.status == "limit" and late.output is None and late.usage["seconds"] == 3
    assert runtime.run(direct, request).usage["model_calls"] == 0
    deadline.cancel()
    assert runtime.run(direct, request).status == "cancelled"

    def recurse(e, p, m):
        return loops.run(direct, request)

    loops = Runtime(Ledger(Budget()), {model.root: recurse})
    event = loops.run(direct, request)
    assert event.status == "error" and event.usage["model_calls"] == 2
    person = Expert("person", "human", invoice={"human_seconds": 3, "cost_usd": 0.2})
    manual = Router((person,), (), "person", "person")
    reserved = Ledger(Budget())
    human = Runtime(
        reserved,
        {person.root: lambda e, p, m: Reply("human", confirmed=True)},
        human_seconds=3,
        humans=HumanBudget(3),
    )
    assert human.run(manual, request).served
    assert human.run(manual, request).status == "limit"
    assert reserved.usage["cost_usd"] == 0.2
    kwargs: dict[str, Any]
    for kwargs in (
        dict(kind="cache"),
        dict(kind="human"),
        dict(kind="model"),
        dict(invoice={"tokens": 0.5}),
        dict(invoice={"bandwidth": 1}),
        dict(invoice={}),
        dict(kind="unknown"),
        dict(retries=500),
    ):
        with pytest.raises(ValueError):
            Expert("invalid", **kwargs)


def _goal():
    def metric(name, kind="rate"):
        return Metric(
            name,
            "seconds" if kind == "p95" else "fraction",
            "minimize" if kind == "p95" else "maximize",
            name,
            "all eligible",
            "paired",
            "direct",
            aggregation=kind,
        )

    return Goal(
        (
            Criterion(metric("accuracy")),
            Criterion(
                metric("accuracy.minority"),
                "constraint",
                "level",
                target=1,
                scope="subgroup",
                subgroup="minority",
            ),
            Criterion(metric("coverage"), "constraint", "level", target=1),
            Criterion(metric("latency", "p95"), "constraint", tolerance=0),
        )
    )


def _requests(prefix):
    return [
        Request(f"{prefix}-{n}", {"n": n}, {"n": n}, group="minority" if n >= 9 else "usual")
        for n in range(1, 11)
    ]


def _arm(policy, requests, *, delay=False, reverse=False):
    time = [0.0]

    def provider(expert, payload, ledger):
        time[0] += 8 if delay and expert.name == "mirror" else 1
        n = payload["n"]
        if expert.name == "oracle":
            return Reply(True)
        return Reply((n <= 6) == (expert.name == "direct"))

    account = Ledger(Budget(), clock=lambda: time[0])
    runtime = Runtime(account, {e.root: provider for e in policy.routes})
    decisions = [runtime.run(policy, r) for r in requests]
    return Arm(
        policy, [Outcome(d, (bool(d.output) != reverse) if d.served else None) for d in decisions]
    )


def _qualification(prefix, *, delay=False, policy=None, alpha=0.01):
    requests = _requests(prefix)
    return qualify(
        _goal(),
        requests,
        candidate=_arm(policy or _fit(), requests, delay=delay),
        incumbent=_arm(Router(_METHODS, (), "mirror", "mirror"), requests),
        static=_arm(Router(_METHODS, (), "direct", "direct"), requests),
        simple=_arm(
            Router(_METHODS, (Rule("n", "le", 3, "direct"),), "mirror", "direct", {"n": 0}),
            requests,
        ),
        alpha=alpha,
        census=True,
    )


def test_dsc_041_routed():
    decision = _qualification("unseen")
    assert decision.qualified and len(decision.comparisons) == 3
    assert all(r["alpha"] == 0.01 / 3 for r in decision.comparisons.values())
    assert decision.comparisons["static"]["metrics"]["accuracy"]["denominator"] == 10
    assert decision.comparisons["static"]["metrics"]["accuracy.minority"]["denominator"] == 2
    assert decision.summaries["candidate"]["costs"]["compute_units"] == 20
    slow = _qualification("latency", delay=True)
    assert not slow.qualified and slow.comparisons["static"]["metrics"]["latency"]["hard_failed"]
    assert (
        slow.summaries["candidate"]["costs"]["cost_usd"]
        < slow.summaries["static"]["costs"]["cost_usd"]
    )
    oracle, pass_ = Expert("oracle"), Expert("skip", "abstain")
    skip = Router((oracle, pass_), (Rule("n", "le", 2, "skip"),), "oracle", "skip", {"n": 0})
    unsafe = _qualification("coverage", policy=skip)
    comparison = unsafe.comparisons["static"]
    assert comparison["gain"] > 0 and not unsafe.qualified
    assert comparison["metrics"]["coverage"]["candidate"] == 0.8
    assert unsafe.summaries["candidate"]["abstentions"] == 2
    unfair = replace(skip, rules=(Rule("n", "le", 8, "oracle"),), default="skip")
    assert _qualification("group", policy=unfair).comparisons["incumbent"]["metrics"][
        "accuracy.minority"
    ]["hard_failed"]

    requests = _requests("unseen")
    fixed = _arm(Router(_METHODS, (), "direct", "direct"), requests)
    challenger = _arm(_fit(), requests)

    def check(arm, eligible=requests, static=fixed):
        return qualify(
            _goal(),
            eligible,
            candidate=arm,
            incumbent=fixed,
            static=static,
            simple=fixed,
            alpha=0.01,
            census=True,
        )

    with pytest.raises(ValueError, match="eligible"):
        check(replace(challenger, outcomes=challenger.outcomes[:-1]))
    with pytest.raises(ValueError, match="missing feedback"):
        check(
            replace(
                challenger, outcomes=[replace(item, correct=None) for item in challenger.outcomes]
            )
        )
    with pytest.raises(ValueError, match="changed"):
        check(replace(challenger, policy=replace(challenger.policy, decision_time=1)))
    with pytest.raises(ValueError, match="fixed"):
        check(challenger, static=challenger)
    with pytest.raises(ValueError, match="best fixed"):
        check(challenger, static=_arm(Router(_METHODS, (), "mirror", "mirror"), requests))
    with pytest.raises(ValueError, match="hold out"):
        _qualification("train")
    with pytest.raises(ValueError, match="hold out"):
        check(challenger, [replace(r, cluster="batch-3") for r in requests])
    first, *others = challenger.outcomes
    altered = replace(first.decision, usage=FrozenMap({**first.decision.usage, "compute_units": 1}))
    with pytest.raises(ValueError, match="invoice"):
        check(Arm(challenger.policy, (Outcome(altered, True), *others)))
    with pytest.raises(ValueError, match="selection"):
        check(
            Arm(
                challenger.policy,
                (Outcome(replace(first.decision, requested="mirror"), True), *others),
            )
        )
    with pytest.raises(ValueError, match="unbound"):
        check(
            Arm(challenger.policy, (Outcome(replace(first.decision, output=None), True), *others))
        )
    attempt = first.decision.attempts[0]
    for changed, reason in (
        ({"usage": FrozenMap({**first.decision.usage, "seconds": -1})}, "measurement"),
        ({"usage": FrozenMap({"compute_units": 999})}, "invoice meters"),
        ({"attempts": ()}, "missing route"),
        ({"attempts": (attempt, attempt)}, "out-of-order"),
        ({"attempts": (FrozenMap({**attempt, "expert": "old"}),)}, "stale provider"),
        ({"attempts": (FrozenMap({**attempt, "status": "error"}),)}, "incomplete route"),
    ):
        invalid = replace(first.decision, **changed)
        with pytest.raises(ValueError, match=reason):
            check(Arm(challenger.policy, (Outcome(invalid, True), *others)))


def test_routing_cannot_trade_away_mandatory_checks():
    requests = _requests("proof")
    cost = Metric("compute_units.total", "units", "minimize", "work", "all", "runtime", "prior")
    goal = Goal((Criterion(cost),))
    current = Expert("direct", invoice={"compute_units": 2})
    faster = Expert("direct", revision="2")
    runtime = Runtime(
        Ledger(Budget()),
        {expert.root: (lambda e, p, m: Reply(True)) for expert in (current, faster)},
        checks={"proof": lambda p, v, m: v is True},
    )

    def measure(expert, checks):
        policy = Router((expert,), (), "direct", "direct", mandatory=checks)
        return Arm(policy, [Outcome(runtime.run(policy, request), True) for request in requests])

    baseline = measure(current, ("proof",))

    def assess(candidate):
        return qualify(
            goal,
            requests,
            candidate=candidate,
            incumbent=baseline,
            static=baseline,
            simple=baseline,
            alpha=0.01,
            census=True,
        )

    with pytest.raises(ValueError, match="mandatory"):
        assess(measure(current, ()))
    decision = assess(measure(faster, ("proof",)))
    assert decision.qualified
    # A dotted alias alone still uses every request.
    assert decision.comparisons["static"]["metrics"]["compute_units.total"]["count"] == 10


def test_route_monitor_rejects_mixed_qualification(tmp_path):
    good = _qualification("qualified")
    failed = _qualification("regression", policy=Router(_METHODS, (), "direct", "direct"))
    assert good.qualified and not failed.qualified
    monitor = RouteMonitor(tmp_path / "selection.sqlite")
    for changes in (
        {"policy": failed.policy},
        {"incumbent": failed.policy},
        {"cases": failed.cases},
        {"summaries": failed.summaries},
        {"training": ()},
    ):
        with pytest.raises(ValueError, match="inconsistent qualification"):
            replace(good, **changes)

    # Combining the same pieces through the public constructor cannot confer eligibility.
    unbound = Qualification(
        failed.policy,
        good.incumbent,
        good.goal,
        good.cases,
        good.clusters,
        good.training,
        good.controls,
        good.comparisons,
        good.summaries,
        good.alpha,
        good.census,
    )
    with pytest.raises(ValueError, match="inconsistent qualification"):
        monitor.register(unbound, fallback_evidence="prior", accuracy_floor=0.8)
    monitor.register(good, fallback_evidence="prior", accuracy_floor=0.8)
    assert monitor.current == good.policy


def test_dsc_042_monitor(tmp_path):
    monitor = RouteMonitor(tmp_path / "selection.sqlite")
    fresh = _qualification("first")
    monitor.register(
        fresh, fallback_evidence="prior-independent-report", accuracy_floor=0.8, max_drift=0.25
    )
    assert monitor.current == fresh.policy
    with pytest.raises(ValueError):
        monitor.register(fresh, fallback_evidence="other", accuracy_floor=0.8)
    requests = _requests("reversal")
    reversed_arm = _arm(fresh.policy, requests, reverse=True)
    result = monitor.observe(requests, reversed_arm.outcomes)
    assert result["suspended"] and result["reasons"] == ("accuracy",)
    assert result["summary"]["routes"]["direct"]["accuracy"] == 0
    assert result["summary"]["calibration"] == {"n": 10, "brier": 1}
    reopened = RouteMonitor(monitor.path)
    assert reopened.current == fresh.incumbent
    with pytest.raises(ValueError, match="fresh"):
        reopened.observe(requests, reversed_arm.outcomes)
    with pytest.raises(ValueError, match="fresh"):
        reopened.requalify(fresh)
    with pytest.raises(ValueError, match="fresh"):
        reopened.requalify(_qualification("reversal"))
    with pytest.raises(ValueError, match="changed"):
        reopened.requalify(replace(_qualification("new"), census=False))
    with pytest.raises(ValueError, match="inconsistent"):
        reopened.requalify(replace(_qualification("new"), alpha=0.001))
    assert reopened.latest["root"] == result["root"]
    assert reopened.requalify(_qualification("slow", delay=True))["suspended"]
    assert reopened.current == fresh.incumbent
    assert not reopened.requalify(_qualification("new"))["suspended"]
    assert monitor.current == fresh.policy
    pending = _requests("pending")
    missing = [replace(o, correct=None) for o in _arm(fresh.policy, pending).outcomes]
    assert monitor.observe(pending, missing)["reasons"] == ("missing-feedback",)
    assert monitor.current == fresh.incumbent
    with pytest.raises(ValueError, match="remaining error"):
        monitor.requalify(_qualification("over", alpha=0.04))
    with pytest.raises(ValueError, match="changed"):
        monitor.requalify(replace(fresh, goal=replace(fresh.goal, alpha=0.01)))
    with pytest.raises(ValueError):
        RouteMonitor(tmp_path / "other").register(
            _qualification("failed", delay=True), fallback_evidence="prior", accuracy_floor=0.8
        )
    assert not monitor.requalify(_qualification("again"))["suspended"]
    shifted = [replace(r, features={}) for r in _requests("unknown")]
    reasons = monitor.observe(shifted, _arm(fresh.policy, shifted).outcomes)["reasons"]
    assert "route-drift" in reasons
    with pytest.raises(ValueError, match="fresh"):
        RouteMonitor(monitor.path, target="fork").register(
            fresh, fallback_evidence="prior", accuracy_floor=0.8
        )
    manual_policy = replace(fresh.policy, training={})
    with pytest.raises(ValueError, match="fresh"):
        RouteMonitor(monitor.path, target="other").register(
            _qualification("train", policy=manual_policy),
            fallback_evidence="prior",
            accuracy_floor=0.8,
        )
    guarded = RouteMonitor(monitor.path, profile="other")
    with pytest.raises(ValueError, match="qualified"):
        _ = guarded.current
    guarded.register(
        fresh,
        fallback_evidence="prior",
        accuracy_floor=0.5,
        max_route_loss=0.15,
        max_unsupported=0,
        max_mean_cost_usd=0.5,
    )
    reasons = guarded.observe(shifted, _arm(fresh.policy, shifted).outcomes)["reasons"]
    assert set(reasons) == {"route-loss:direct", "unsupported", "cost"}
    assert guarded.current == fresh.incumbent
    with pytest.raises(ValueError, match="proportions"):
        guarded.register(fresh, fallback_evidence="prior", accuracy_floor=1.1)
