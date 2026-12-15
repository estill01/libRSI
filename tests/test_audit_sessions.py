"""Boundary regressions for session publication, recovery, and accounting."""

from dataclasses import replace
from decimal import ROUND_DOWN, getcontext, localcontext
from pathlib import Path

import pytest

from librsi.sessions import Batch, Exploration, Policy, Request, Route, Schedule, Sessions
from librsi.sessions.forecast import trajectory
from librsi.sessions.opportunities import approved_room, review_room
from librsi.sessions.publication import _Review
from librsi.sessions.store import SessionStore
from tests.test_session_publication import automatic
from tests.test_session_routes import _host


def test_invoice_and_reserve_do_not_inherit_provider_decimal_context(tmp_path: Path) -> None:
    observed = []

    def evaluate(config, cohort):
        observed.append(getcontext().prec)
        charge = 0.64 if config["variant"] == 0 else 0.23
        return Batch([{"quality": 0.8}], actual={"dollars": charge})

    host = replace(_host((0.8, 0.8)), evaluate=evaluate)
    with localcontext(prec=1, rounding=ROUND_DOWN), Sessions(tmp_path, host) as sessions:
        plan = sessions.plan(Request())
        assert plan["projected_cost"]["minimum"]["dollars"] == 11
        relative = sessions.plan(Request("Increase quality by 12.5% relative"))
        assert relative["goal"]["criteria"][0]["target"] == 0.125
        result = sessions.start("exact", Request())
        assert observed == [1, 1]
        assert result["spent"] == {"dollars": 0.87}
        assert result["receipts"][0]["actual"] == result["spent"]
        assert result["rounds"][0]["cost"] == 0.87
        assert getcontext().prec == 1
    with Sessions(tmp_path, host) as reopened:
        assert reopened.start("exact", Request()) == result


def test_low_precision_does_not_change_probe_or_approval_limits() -> None:
    exploration = Exploration(1, 3)
    policy = Policy(increment=1, min_gain=0.01, exploration=exploration)
    trials = [
        {"config": {"x": i}, "cost": value, "strategy": "probe", "gain": 0}
        for i, value in enumerate((0.64, 0.23))
    ]
    token = dict(
        allowance={"dollars": 1, "compute_units": 1},
        spent={"dollars": 0.64, "compute_units": 0.64},
        reserved={"dollars": 0.23, "compute_units": 0.23},
        mandatory={},
        remaining={"dollars": 1, "compute_units": 1},
        period_caps={},
    )
    with localcontext(prec=1, rounding=ROUND_DOWN):
        assert exploration.usage(trials)["remaining"] == 0.13
        assert trajectory(trials)["total_spend"] == 0.87
        assert approved_room(token) == 0.13
        assert review_room(token, dollars_only=True)["compute_units"] == 0.13
        decision = policy.decide(trials, [{"config": {"x": 2}, "cost": 0.14}], remaining=1)
        assert decision["choice"] is None and decision["reason"] == "exploration_exhausted"


@pytest.mark.parametrize("cap", [26, 36])
def test_ordinary_routes_preserve_unspent_probe_dollars(tmp_path: Path, cap: int) -> None:
    """The remaining quote can exceed the probe allowance even after a cheap first round."""
    adapter = _host(
        (0.8, 0.88, 0.90),
        (
            Route("ordinary", search_cost={"dollars": 8}),
            Route("expensive", search_cost={"dollars": 13}),
        ),
    )
    policy = Policy(increment=10, min_gain=0.002, exploration=Exploration(reserve=10, max_probes=1))
    host = replace(adapter, caps={"dollars": cap}, policy=policy)
    with Sessions(tmp_path, host) as session:
        result = session.start("budget", Request())
        assert result["exploration"]["probes"] == 0
        assert result["exploration"]["remaining"] == 10
        assert result["remaining"]["dollars"] >= 10
        assert result["audit_supported"]
        if cap == 26:
            assert result["reason"] == "exploration_exhausted"
            assert result["spent"]["dollars"] == 11
            assert result["round_count"] == 1
        else:
            assert result["spent"]["dollars"] == 26
            assert result["round_count"] == 2
        ordinary = [r for r in result["receipts"] if r["stage"] != "audit"]
        assert all(r["lifetime_hold"] == 10 for r in ordinary)
        assert session.start("budget", Request()) == result


def test_paid_setup_can_precede_a_probe_with_no_ordinary_budget(tmp_path: Path) -> None:
    adapter = _host((0.8, 0.88))
    policy = Policy(increment=10, min_gain=0.002, exploration=Exploration(reserve=10, max_probes=1))
    host = replace(
        adapter,
        caps={"dollars": 14},
        policy=policy,
        prepare=lambda: {},
        costs={**adapter.costs, "preparation": {"dollars": 3}},
    )
    with Sessions(tmp_path, host) as session:
        result = session.start("setup", Request())
        assert result["audit_supported"] and result["spent"]["dollars"] == 14
        assert result["exploration"]["spent"] == 10
        assert result["receipts"][0]["lifetime_hold"] == 10


@pytest.mark.parametrize("scheduled", [True, False])
@pytest.mark.parametrize("edge", ["reserved", "dispatched", "settled"])
def test_expired_publication_reconciles_without_new_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edge: str, scheduled: bool
) -> None:
    """A durable adoption bill cannot be reconciled through the provider API."""
    adapter = automatic()
    host = replace(adapter, expires_at=2, costs={**adapter.costs, "adoption": {"dollars": 3}})
    if scheduled:
        host = replace(
            host,
            expires_at=None,
            schedule=Schedule(
                cadence=0.1, period_seconds=5, period_caps={"dollars": 12}, expires_at=2
            ),
        )
    request = Request(mode="automatic_if_qualified")
    visits = []
    now = [1.0]

    def run(controller):
        if not scheduled:
            return controller.start("study", request)
        return controller.run_due("study", worker="scheduler")

    def review(*_):
        visits.append("review")
        if edge == "dispatched":
            raise KeyboardInterrupt

    def lose_reply(store, *args, **kwargs):
        receipt = settle(store, *args, **kwargs)
        if receipt["stage"] == "adoption":
            raise KeyboardInterrupt
        return receipt

    def interrupt_dispatch(store, sid, action, **kwargs):
        if edge == "reserved" and action.startswith("adoption:"):
            raise KeyboardInterrupt
        return dispatch(store, sid, action, **kwargs)

    dispatch = SessionStore.dispatch
    settle = SessionStore.settle
    monkeypatch.setattr(_Review, "govern", review)
    with (
        Sessions(tmp_path, host, clock=lambda: now[0]) as controller,
        monkeypatch.context() as crash,
    ):
        if scheduled:
            assert controller.start("study", request)["status"] == "running"
        crash.setattr(SessionStore, "dispatch", interrupt_dispatch)
        crash.setattr(SessionStore, "settle", lose_reply)
        with pytest.raises(KeyboardInterrupt):
            for tick in (1.0, 1.25, 1.5, 1.75):
                now[0] = tick
                run(controller)
        interrupted = controller.report("study")
        assert interrupted["receipts"][-1]["status"] == edge
        assert interrupted["phase"] == "finish"

    with Sessions(tmp_path, host, clock=lambda: 2) as reopened:
        result = run(reopened)
        assert result["reason"] == "expired" and result["phase"] == "stopped"
        assert result["reserved"]["dollars"] == 0
        assert result["spent"]["dollars"] == (5 if edge == "reserved" else 8)
        assert result["active"] == host.initial
        if edge == "reserved":
            assert result["publication"] is None
        else:
            assert result["publication"]["status"] == (
                "failed" if edge == "dispatched" else "native_rejected"
            )
        assert run(reopened) == result
    assert visits == ([] if edge == "reserved" else ["review"])
