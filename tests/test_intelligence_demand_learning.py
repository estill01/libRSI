"""Only attributable, separately permitted outcomes can inform later actions."""

from dataclasses import replace

import pytest

from librsi.discovery.learning import ResearchMemory, ResearchPolicy
from librsi.identity import digest
from librsi.intelligence.demand import (
    Check,
    Outcome,
    Realization,
    Window,
    compare,
    episode,
)
from librsi.intelligence.selection import PolicyBinding
from librsi.resources import Budget, Ledger

from .test_intelligence_demand import NEED, allow
from .test_intelligence_demand_menu import BUY, LOCAL, RESEARCH


def menu(pilot=False):
    # Same eligible sources, changing prior forecasts.
    method = BUY if pilot else replace(BUY, offer=replace(BUY.offer, benefit=10))
    lab = replace(RESEARCH, offer=replace(RESEARCH.offer, benefit=5))
    return [LOCAL, method, lab]


def choice(routes, policy=None, permit=allow):
    return compare(NEED, routes, now=20, permit=permit, available=8, policy=policy)


def observations(family, gain, pilot=True):
    routes = menu(pilot)
    plan = choice(routes)
    assert plan.choice == ("buy" if pilot else "try")
    window = Window(
        demand=NEED.root,
        selection=plan.root,
        intervention=digest([family, plan.choice]),
        start=40,
        end=60,
        scale=1,
        estimate=7,
    )
    result = Outcome(
        window=window.root,
        status="adverse" if gain < 0 else "observed",
        actual=14 if gain < 0 else 7,
        samples=10,
        evidence=digest(["measure", family]),
    )
    value = Realization(
        window=window.root,
        outcome=result.root,
        family=family,
        evidence=digest(["pair", family]),
        before=20,
        after=20 + gain,
        cost=6 if pilot else 2,
        uncertainty=0.25,
        role="development",
    )
    return NEED, routes, plan, window, result, value


def test_realized_comparison_requires_both_an_attribution_and_learning_permission():
    need, routes, plan, window, result, value = observations("breakage", -2)
    args = (need, routes, plan, window)
    allowed = Check(NEED.root, "learn-outcome", value.root)
    pair = episode(*args, result, value, permit=lambda c: c == allowed, now=65)
    assert (pair.reward, pair.cost) == (-2, 6)
    assert {value.root, value.family, value.evidence, result.root, result.evidence} <= pair.ids
    with pytest.raises(PermissionError):
        replace(value, role="qualification")
    with pytest.raises(PermissionError):
        episode(*args, result, value, permit=lambda _: False, now=65)
    rights = iter([True, False])
    with pytest.raises(PermissionError):
        episode(*args, result, value, permit=lambda _: next(rights), now=65)
    with pytest.raises(ValueError, match="positive"):
        episode(*args, result, replace(value, after=21), permit=allow, now=65)
    with pytest.raises(ValueError, match="wrong"):
        episode(*args, result, replace(value, window=digest("unrelated")), permit=allow, now=65)
    for status in ("unknown", "withdrawn"):
        held = replace(result, status=status, actual=None, samples=0)
        with pytest.raises(ValueError, match="unavailable"):
            episode(*args, held, replace(value, outcome=held.root), permit=allow, now=65)
    invalid = episode(*args, result, replace(value, cost=7), permit=allow, now=65)
    assert invalid.status == "invalid" and invalid.reward is None


def test_more_useful_method_needs_approval_and_current_rights_then_monitoring_can_reverse_it(
    tmp_path,
):
    pins = {"objective": NEED.target.root, "grader": digest("paired-values-and-grants")}
    budget = Ledger(Budget(evaluations=120, compute_units=200))
    with ResearchMemory(tmp_path / "owner.db", profile="owner", clock=lambda: 1) as memory:
        for family, gain, pilot in [
            *((f"control-{i}", 6, False) for i in range(3)),
            *((f"trial-{i}", 24, True) for i in range(6)),
            ("bad-run", -2, True),
        ]:
            pair = episode(*observations(family, gain, pilot), now=65, permit=allow)
            memory.record(pair)
        memory.record(pair)
        assert len(memory.episodes()) == 10
        policy = ResearchPolicy.fit(
            memory.episodes(),
            scope="actions",
            dependencies=pins,
            price=1,
            setup_cost=2,
            ledger=budget,
        )
        binding = PolicyBinding(memory, "actions", pins, policy.root)
        baseline = choice(menu())
        assert baseline.choice == choice(menu(), binding).choice == "try"
        protected = [
            baseline.task(
                task_id=f"assessment-{i}", adaptive="lab", transfer="stop", lineage=(f"fresh-{i}",)
            )
            for i in range(12)
        ]
        scores = {"try": 4, "buy": 12, "lab": 1, "stop": 0}
        report = memory.qualify(
            policy,
            protected,
            evaluation_id="review",
            ledger=budget,
            evaluate=lambda task, action, account: scores[action],
            setup_cost=2,
            horizon=400,
        )
        assert report["qualified"] and report["total_cost"] >= 48 + 2 + 2
        with pytest.raises(ValueError, match="protected"):
            memory.record(episode(*observations("fresh-1", 14), permit=allow, now=65))
        assert choice(menu(), binding).choice == "try"
        memory.approve("review", approval_id="owner", expires_at=100)
        selected = choice(menu(), binding)
        assert (selected.default, selected.choice) == ("try", "buy")
        assert choice(menu(), binding, permit=lambda c: c.action != "use-evidence").choice == "try"
        other = replace(binding, dependencies={**pins, "grader": digest("revised")})
        assert choice(menu(), other).choice == "try"
        memory.monitor(
            scope="actions",
            dependencies=pins,
            expected=policy.root,
            task_id="later",
            gain=-2,
            cost=6,
        )
        assert choice(menu(), binding).choice == "try"
        selected.validate()


def test_followup_without_the_economic_comparison_cannot_train():
    need, routes, plan, window, observation, measured = observations("local-trial", 2)
    with pytest.raises(ValueError):
        replace(measured, elapsed=-1)
    with pytest.raises(TypeError, match="explicit matched comparison"):
        episode(need, routes, plan, window, observation, observation, now=61, permit=allow)
