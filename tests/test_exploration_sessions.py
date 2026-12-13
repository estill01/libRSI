"""Bounded exploration in the controller, shared service, journal and scheduler."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.resources import BudgetExceeded
from librsi.search import Choice, Integer, Real, Space
from librsi.service.sessions import RegisteredSessions
from librsi.sessions import (
    Batch,
    Case,
    Cohort,
    Exploration,
    Host,
    Policy,
    Request,
    Route,
    Schedule,
    Scope,
    Sessions,
    UncertainCharge,
)
from librsi.sessions.opportunities import space_size
from librsi.sessions.store import SessionStore
from tests.test_session_routes import _host

type Data = dict[str, Any]


def _registered(
    *,
    scores: tuple[float, ...] = (0.80, 0.88, 0.90, 0.90, 0.90, 0.95),
    caps: int = 55,
    reserve: float = 35,
    probes: int = 1,
) -> Host:
    host = _host(scores)
    extra = Cohort("third-audit", (Case("fresh", {"workload": "t3"}),))
    return replace(
        host,
        caps={"dollars": caps},
        cohorts=replace(host.cohorts, audits=(*host.cohorts.audits, extra)),
        policy=Policy(
            increment=10,
            min_gain=0.002,
            bound=0.2,
            exploration=Exploration(reserve=reserve, max_probes=probes),
        ),
    )


def test_exploration_admission(tmp_path: Path) -> None:
    host = _registered()
    assert "exploration" not in Policy().to_dict()
    assert Request.from_dict(Request(policy=host.policy).to_dict()).policy == host.policy
    with Sessions(tmp_path, host) as session:
        default = session.plan(Request(policy=Policy()))
        assert "exploration" not in default["projected_cost"]
        preview = session.plan(Request())
        assert preview["ready"] and default["root"] != preview["root"]
        assert preview["projected_cost"]["exploration"] == {
            "reserve": 35,
            "max_probes": 1,
            "minimum_probe": 10,
            "space_size": 5,
            "requires_review": True,
        }
        assert preview["projected_cost"]["minimum"] == {"dollars": 36}
        for request, query in (
            (Request(caps={"dollars": 35}), "grant"),
            (Request(policy=replace(host.policy, exploration=Exploration(9, 1))), "one probe"),
        ):
            blocked = session.start("a", request)
            assert blocked["status"] == "needs-information"
            assert query in " ".join(blocked["questions"])
            with pytest.raises(KeyError):
                session.status("a")
    no_cash = replace(host, caps={"tokens": 100})
    with Sessions(tmp_path, no_cash) as session:
        assert session.plan(Request())["status"] == "needs-information"
    # Cheap routes that cannot meet another cap do not make a probe feasible.
    limited = replace(
        host,
        caps={"dollars": 55, "tokens": 2},
        routes=(
            Route("cheap", search_cost={"dollars": 1, "tokens": 3}),
            *(Route("other", search_cost={"dollars": 10}) for _ in range(4)),
        ),
    )
    with Sessions(tmp_path, limited) as session:
        forecast = session.plan(Request())["projected_cost"]
        assert forecast["exploration"]["minimum_probe"] == 12


def test_exploration_probe_receipts_and_replay(tmp_path: Path) -> None:
    """A late gain beyond the first low-return stop still needs direct checks."""
    scores = (0.80, 0.88, *([0.90] * 11), 0.95)
    host = _registered(scores=scores, caps=151, reserve=10)
    with Sessions(tmp_path, host) as session:
        r = session.start("late", Request())
        assert (r["status"], r["reason"]) == ("paused", "exploration_exhausted")
        assert r["spent"] == {"dollars": 101}
        assert r["remaining"] == {"dollars": 50}
        assert r["recommended"] == {"variant": 13} and r["active"] == {"variant": 0}
        assert r["audit_supported"] and r["audit"]["candidate"] == 0.95
        assert [row["config"]["variant"] for row in r["rounds"]] == [*range(1, 10), 13]
        probe = r["rounds"][-1]
        assert probe["strategy"] == "probe" and probe["probe_cost"] == 10
        assert probe["confirmation"]["qualified"] and probe["verification"]["qualified"]
        assert {"undercovered", "low_returns"} <= set(probe["exploration"]["reasons"])
        assert probe["exploration"]["selected"]["distance"] == pytest.approx(1 / 3)
        assert r["forecast"]["delayed"]["recoveries"] == 1
        assert r["forecast"]["delayed"]["probability"] is None
        assert r["exploration"]["coverage"]["fraction"] == pytest.approx(10 / 13)
        assert r["exploration"]["probes"] == 1 and r["exploration"]["spent"] == 10
        assert r["exploration"]["requires_approval"] and not r["exploration"]["authorized"]
        receipts = r["receipts"]
        assert len(receipts) == 31
        assert all(row["lifetime_hold"] == 10 for row in receipts[:27])
        assert [row["stage"] for row in receipts if row.get("probe_round") == 10] == [
            "search",
            "confirmation",
            "verification",
        ]
        assert receipts[-1]["stage"] == "audit" and "probe_round" not in receipts[-1]
        assert all(row["status"] == "settled" for row in receipts)
        assert all(not q["authorized"] for q in r["options"] if q["price"])
    with Sessions(tmp_path, host) as reopened:
        assert reopened.status("late")["exploration"] == r["exploration"]
        assert reopened.start("late", Request()) == reopened.report("late") == r
        with pytest.raises(BudgetExceeded, match="paused"):
            reopened.store.reserve("late", "new", {"dollars": 1}, stage="search")
        with pytest.raises(ValueError, match="monitoring"):
            reopened.monitor("late")


def test_exploration_resume_and_decline(tmp_path: Path) -> None:
    host = _registered()
    with Sessions(tmp_path, host) as session:
        initial = session.start("choice", Request())
        checkpoint = initial["checkpoint"]
        assert initial["spent"] == {"dollars": 21}
        quote = initial["options"][1]
        assert quote["funded"] and not quote["authorized"] and quote["total_to_authorize"] == 11
        with pytest.raises(ValueError, match="stale"):
            session.resume("choice", "wrong", "continue", 11)
        with pytest.raises(BudgetExceeded):
            session.resume("choice", checkpoint, "continue", 10)
        with pytest.raises(BudgetExceeded):
            session.resume("choice", checkpoint, "continue", 35)
        assert session.report("choice") == initial
        step = session.resume("choice", checkpoint, "continue", 11)
        assert step["status"] == "paused" and step["reason"] == "approval_exhausted"
        assert step["spent"] == {"dollars": 32} and len(step["audits"]) == 2
        assert step["rounds"][-1]["strategy"] == "continue"
        assert step["rounds"][-1]["exploration"]["status"] == "user_authorized"
        assert step["exploration"]["probes"] == 1 and step["exploration"]["spent"] == 10
        assert step["exploration"]["remaining"] == 25 and not step["exploration"]["authorized"]
    with Sessions(tmp_path, host) as restored:
        assert restored.resume("choice", checkpoint, "continue", 11) == step
        with pytest.raises(ValueError, match="already used"):
            restored.resume("choice", checkpoint, "continue", 12)
        with pytest.raises(ValueError, match="stale"):
            restored.resume("choice", checkpoint, "decline", 0)
        final = restored.resume("choice", step["checkpoint"], "decline", 0)
        assert final["status"] == "cancelled"
        assert final["receipts"] == step["receipts"]
        assert restored.start("choice", Request()) == final


def test_exploration_hard_meters_and_evidence(tmp_path: Path) -> None:
    host = _registered(caps=31, reserve=20, probes=2)
    costs = {**host.costs, "search": {"dollars": 8, "tokens": 10}}
    capped = replace(host, costs=costs, caps={"dollars": 31, "tokens": 30})
    with Sessions(tmp_path / "exact", capped) as session:
        r = session.start("a", Request())
        assert r["reason"] == "budget_exhausted"
        assert r["spent"] == dict(capped.caps)
        assert r["exploration"]["spent"] == 20 and r["audit_supported"]
        assert [p["strategy"] for p in r["rounds"]] == ["continue", "probe", "probe"]
        assert r["rounds"][1]["exploration"]["selected"]["distance"] == 1
        assert "reserve_reached" in r["rounds"][1]["exploration"]["reasons"]
    scarce = replace(capped, caps={"dollars": 31, "tokens": 19})
    with Sessions(tmp_path / "scarce", scarce) as session:
        r = session.start("a", Request())
        assert r["reason"] == "budget_exhausted"
        assert r["spent"] == {"dollars": 11, "tokens": 10}
        assert r["audit_supported"] and r["exploration"]["probes"] == 0
    incomplete = replace(
        host, cohorts=replace(host.cohorts, verifications=host.cohorts.verifications[:1])
    )
    with Sessions(tmp_path / "incomplete", incomplete) as session:
        r = session.start("a", Request())
        assert r["reason"] == "inadequate_evidence"
        assert r["exploration"]["probes"] == 0 and r["spent"] == {"dollars": 11}
    stop = replace(host, policy=replace(host.policy, on_target="stop"))
    with Sessions(tmp_path / "stop", stop) as session:
        r = session.start("a", Request())
        assert r["reason"] == "target_reached" and r["exploration"]["probes"] == 0


def test_exploration_each_approval_keeps_all_caps(tmp_path: Path) -> None:
    h = _registered()
    host = replace(
        h,
        costs={**h.costs, "search": {"dollars": 8, "tokens": 10}},
        caps={"dollars": 55, "tokens": 60},
    )
    with Sessions(tmp_path, host) as session:
        first = session.start("a", Request())
        with pytest.raises(ValueError, match="exactly"):
            session.resume("a", first["checkpoint"], "one", {"dollars": 11})
        second = session.resume("a", first["checkpoint"], "one", {"dollars": 11, "tokens": 10})
        assert second["reason"] == "approval_exhausted"
        assert second["spent"] == {"dollars": 32, "tokens": 30}
        assert not second["options"][1]["funded"]
        with pytest.raises(BudgetExceeded):
            session.resume("a", second["checkpoint"], "two", 11)
        assert session.report("a") == second
        final = session.resume("a", second["checkpoint"], "two", {"dollars": 11, "tokens": 10})
        assert final["spent"] == {"dollars": 43, "tokens": 40}
        assert final["exploration"]["probes"] == 1 and len(final["audits"]) == 3
        assert final["status"] == "completed"


def test_exploration_probe_reconciliation(tmp_path: Path) -> None:
    calls = []
    h = _registered()

    def unknown(config, cohort):
        calls.append((cohort.name, config["variant"]))
        if config["variant"] == 5:
            raise UncertainCharge()
        return h.evaluate(config, cohort)

    host = replace(h, evaluate=unknown)
    with Sessions(tmp_path, host) as session:
        pending = session.start("a", Request())
        assert pending["reason"] == "pending_receipt"
        assert pending["reserved"] == {"dollars": 8}
        assert pending["spent"] == {"dollars": 10}
        usage = pending["exploration"]
        assert usage["pending_probe"] and usage["probes"] == 1
        assert usage["reserved"] == 8 and usage["remaining"] == 27
        assert usage["spent"] == 0 and not usage["authorized"]
        attempts = list(calls)
    with Sessions(tmp_path, host) as restored:
        assert restored.start("a", Request()) == pending
        assert calls == attempts
        live = restored.reconcile("a", "search:1", {"dollars": 3})
        assert live["exploration"]["spent"] == 3 and not live["exploration"]["reserved"]
        failed = restored.start("a", Request())
        assert failed["reason"] == "exploration_exhausted"
        assert failed["rounds"][-1]["probe_cost"] == failed["exploration"]["spent"] == 3
        assert failed["spent"] == {"dollars": 14}
        coverage = failed["exploration"]["coverage"]
        assert coverage["tested"] == 1 and coverage["attempted"] == 2
        assert failed["recommended"] == {"variant": 1}
        assert calls == [*attempts, ("audit", 0), ("audit", 1)]
        assert restored.start("a", Request()) == failed


def test_exploration_metered_recovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An interrupted local checkpoint must not re-charge a committed invoice."""
    calls = []

    def meter(config, cohort):
        calls.append((cohort.name, config["variant"]))
        price = 3.25 if cohort.name == "development" else 0.25
        return Batch(
            [{"quality": 0.8 if not config["variant"] else 0.9}], actual={"dollars": price}
        )

    host = replace(_registered(caps=50, reserve=35), evaluate=meter)
    original = SessionStore.settle

    def interrupt(self, *args, **kwargs):
        receipt = original(self, *args, **kwargs)
        if receipt["action_id"] == "search:1":
            raise TimeoutError("lost after provider invoice")
        return receipt

    with Sessions(tmp_path, host) as session, monkeypatch.context() as patch:
        patch.setattr(SessionStore, "settle", interrupt)
        with pytest.raises(TimeoutError, match="invoice"):
            session.start("a", Request())
        pending = session.report("a")
        assert pending["exploration"]["pending_probe"]
        assert pending["exploration"]["spent"] == 6.5
        assert pending["spent"] == {"dollars": 14}
    with Sessions(tmp_path, host) as session:
        result = session.start("a", Request())
        assert result["status"] == "paused" and result["exploration"]["spent"] == 7.5
        assert result["exploration"]["remaining"] == 27.5
        assert result["spent"] == {"dollars": 15.5}
        assert result["rounds"][-1]["probe_cost"] == 7.5
        assert len(result["receipts"]) == 7 and len(calls) == 14
        assert session.start("a", Request()) == result
        assert len(calls) == 14


@pytest.mark.parametrize("search", ["grid", "adaptive"])
def test_exploration_implicit_search(tmp_path: Path, search: str) -> None:
    host = replace(_registered(), candidates=(), search=search)
    with Sessions(tmp_path, host) as session:
        r = session.start("a", Request())
        assert r["status"] == "paused" and r["reason"] == "exploration_exhausted"
        first, probe = r["rounds"]
        assert first["method"] == search
        assert probe["strategy"] == "probe"
        assert probe["exploration"]["selected"]["distance"] >= 0.5
        if search == "grid":
            assert probe["method"] == "boundary" and probe["config"] == {"variant": 5}
        assert r["exploration"]["coverage"]["fraction"] == 2 / 5
    with Sessions(tmp_path, host) as restored:
        step = restored.resume("a", r["checkpoint"], "next", 21)
        assert step["round_count"] == 4
        assert len({row["config"]["variant"] for row in step["rounds"]}) == 4
        assert step["exploration"]["probes"] == 1
        assert step["rounds"][-1]["method"] == search
        assert restored.start("a", Request()) == step


def test_exploration_scope_extent(tmp_path: Path) -> None:
    domain = Space(
        {"enabled": Choice([True, False]), "size": Integer(1, 4, when={"enabled": True})}
    )
    assert space_size(domain, {"enabled": False}, ()) == 4
    assert (
        space_size(Space({"x": Integer(1, 10000), "y": Choice(["a", "b"])}), {"x": 1, "y": "a"}, ())
        == 19999
    )
    large = Space({"on": Choice([True, False]), "x": Integer(1, 5000, when={"on": True})})
    assert space_size(large, {"on": False}, ()) is None

    def score(config, cohort):
        return [{"quality": 0.8 + config["variant"] * 0.15}]

    host = replace(
        _registered(), candidates=(), scope=Scope({"variant": Real(0, 1)}), evaluate=score
    )
    with Sessions(tmp_path, host) as session:
        preview = session.plan(Request())
        assert preview["projected_cost"]["exploration"]["space_size"] is None
        r = session.start("a", Request())
        assert r["exploration"]["coverage"]["fraction"] is None
        assert "unknown_extent" in r["rounds"][-1]["exploration"]["reasons"]
        assert r["recommended"] == {"variant": 1.0}


def test_exploration_schedule_and_expiry(tmp_path: Path) -> None:
    now = [0]
    policy = Schedule(cadence=5, period_seconds=10, period_caps={"dollars": 11}, expires_at=40)
    h = replace(_registered(caps=41, reserve=25), schedule=policy)
    with Sessions(tmp_path, h, clock=lambda: now[0]) as session:
        start = session.start("a", Request())
        assert start["round_count"] == 0 and start["exploration"]["held"] == 25
        first = session.run_due("a", worker="one", ttl=2)
        assert first["round_count"] == 1 and first["exploration"]["probes"] == 0
        assert first["spent"] == {"dollars": 10}
        now[0] = 5
        wait = session.run_due("a", worker="two", ttl=2)
        assert wait["reason"] == "awaiting_renewal" and wait["spent"] == first["spent"]
    with Sessions(tmp_path, h, clock=lambda: now[0]) as session:
        now[0] = 10
        paused = session.run_due("a", worker="new", ttl=2)
        assert paused["status"] == "paused" and paused["reason"] == "exploration_exhausted"
        assert paused["spent"] == {"dollars": 21} and paused["exploration"]["probes"] == 1
        assert paused["audit_supported"]
        for tick in (15, 20, 30, 40):
            now[0] = tick
            latest = session.run_due("a", worker="blocked", ttl=2)
            assert latest["receipts"] == paused["receipts"]
            assert not latest["exploration"]["authorized"]
        assert session.status("a")["expired"]
        with pytest.raises(BudgetExceeded, match="expired"):
            session.resume("a", paused["checkpoint"], "expired", 11)
        assert session.cancel("a")["spent"] == {"dollars": 21}


def test_exploration_manual_pause_before_setup(tmp_path: Path) -> None:
    h = _registered()
    visits = []

    def prepare():
        visits.append("setup")
        return {}

    host = replace(
        h,
        schedule=Schedule(
            cadence=5, period_seconds=20, period_caps={"dollars": 20}, expires_at=100
        ),
        prepare=prepare,
        costs={**h.costs, "preparation": {"dollars": 3}},
    )
    with Sessions(tmp_path, host, clock=lambda: 0) as session:
        session.start("a", Request())
        pause = session.pause("a")
        with pytest.raises(BudgetExceeded, match="reserve"):
            session.resume("a", pause["checkpoint"], "before", 14)
        assert session.status("a") == pause and visits == []
        session.resume("a", pause["checkpoint"], "before", 50)
        result = session.run_due("a", worker="w", ttl=2)
        assert visits == ["setup"] and result["spent"] == {"dollars": 13}
        assert result["receipts"][0]["lifetime_hold"] == 35
        assert result["exploration"]["spent"] == 0


def test_exploration_preflight_while_round_in_progress(tmp_path: Path) -> None:
    h = _registered()

    def stop(config, cohort):
        if cohort.name == "development" and config["variant"] == 1:
            session.pause("a")
        return h.evaluate(config, cohort)

    with Sessions(tmp_path, replace(h, evaluate=stop)) as session:
        paused = session.start("a", Request())
        assert paused["spent"] == {"dollars": 8} and paused["status"] == "paused"
        with pytest.raises(BudgetExceeded):
            session.resume("a", paused["checkpoint"], "more", 37)
        # Remaining obligations are $2 direct checks, $1 audit, $35 protected.
        approved = session.resume("a", paused["checkpoint"], "more", 38)
        assert approved["spent"] == {"dollars": 21} and approved["round_count"] == 2
        assert approved["exploration"]["probes"] == 1


def test_exploration_reports_in_registered_service(tmp_path: Path) -> None:
    host = _registered()
    service = RegisteredSessions(tmp_path, {"experiment": host})
    plan = service.request("plan", "experiment", {"request": {}})["data"]
    assert "$35" in plan["summary"] and "exploration probes" in plan["summary"]
    start = service.request(
        "start", "experiment", {"session_id": "a", "request": {}}, role="mutate"
    )["data"]
    assert "checkpoint" in start and "probe" in start["summary"]
    view = service.request("report", "experiment", {"session_id": "a"})["data"]
    assert "checkpoint" not in view
    assert "2 of 5 distinct alternatives" in view["summary"]
    assert "No reliable delayed-gain probability" in view["summary"]
    assert "Spending is paused" in view["summary"]
    assert "if approved" in view["summary"]
    assert "reserve_reached" in view["rounds"][-1]["exploration"]["reasons"]
    assert "evidence" not in view["rounds"][-1]["exploration"]
    changed = replace(host.policy, exploration=Exploration(10, 1))
    with pytest.raises(PermissionError):
        service.request(
            "start",
            "experiment",
            {"session_id": "a", "request": {"policy": changed.to_dict()}},
            role="mutate",
        )
    decline = service.request(
        "resume",
        "experiment",
        {
            "session_id": "a",
            "checkpoint": start["checkpoint"],
            "approval_id": "decline",
            "amount": 0,
        },
        role="mutate",
    )["data"]
    assert decline["status"] == "cancelled" and decline["spent"] == view["spent"]


def test_exploration_approval_can_wait_for_renewal(tmp_path: Path) -> None:
    now = [0]
    schedule = Schedule(cadence=5, period_seconds=10, period_caps={"dollars": 11}, expires_at=50)
    host = replace(_registered(caps=55, reserve=35), schedule=schedule)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sessions:
        sessions.start("a", Request())
        sessions.run_due("a", worker="x", ttl=2)
        now[0] = 10
        paused = sessions.run_due("a", worker="x", ttl=2)
        assert paused["available"] == {"dollars": 0}
        grant = sessions.resume("a", paused["checkpoint"], "once", 11)
        assert grant["reason"] == "awaiting_renewal" and grant["next_at"] == 20
        assert grant["spent"] == paused["spent"] and grant["status"] == "running"
        sessions.trigger("a", "no-early-dispatch")
        now[0] = 15
        assert sessions.run_due("a", worker="early", ttl=2)["receipts"] == grant["receipts"]
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sessions:
        now[0] = 20
        result = sessions.run_due("a", worker="due", ttl=2)
        assert result["status"] == "paused" and result["reason"] == "approval_exhausted"
        assert result["spent"] == {"dollars": 32}
        assert result["exploration"]["probes"] == 1
        assert sessions.resume("a", paused["checkpoint"], "once", 11) == result


def test_exploration_monitoring_stays_separate(tmp_path: Path) -> None:
    now = [0]
    schedule = Schedule(cadence=5, period_seconds=20, period_caps={"dollars": 20}, expires_at=60)
    h = _registered(caps=26, reserve=15)
    host = replace(
        h,
        schedule=schedule,
        policy=replace(h.policy, on_target="stop"),
        cohorts=replace(
            h.cohorts, monitoring=(Cohort("new", (Case("new", {"workload": "new"}),)),)
        ),
        costs={**h.costs, "monitoring": {"dollars": 2}},
    )
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sessions:
        sessions.start("a", Request())
        first = sessions.run_due("a", worker="first", ttl=2)
        assert first["status"] == "completed"
        paused = sessions.pause("a")
        with pytest.raises(BudgetExceeded, match="monitoring"):
            sessions.resume("a", paused["checkpoint"], "monitor", 1)
        allowed = sessions.resume("a", paused["checkpoint"], "monitor", 2)
        assert allowed["phase"] == "stopped" and allowed["status"] == "completed"
        now[0] = 5
        result = sessions.run_due("a", worker="second", ttl=2)
        assert result["rounds"] == first["rounds"]
        assert len(result["monitoring"]) == 1 and result["spent"] == {"dollars": 13}
        final = sessions.pause("a")
        with pytest.raises(ValueError, match="monitoring"):
            sessions.resume("a", final["checkpoint"], "extra", 2)


def test_exploration_rechecks_the_hold_at_dispatch(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "account.sqlite")
    store.create(
        "a",
        target="target",
        binding="frozen",
        state={},
        caps={"dollars": 40},
        mandatory={"dollars": 2},
    )
    with pytest.raises(BudgetExceeded, match="exploration"):
        store.reserve(
            "a", "try", {"dollars": 20}, stage="search", protect={"dollars": 1}, lifetime_hold=18
        )
    store.reserve(
        "a", "try", {"dollars": 20}, stage="search", protect={"dollars": 1}, lifetime_hold=17
    )
    paused = store.pause("a")
    store.resume("a", revision=paused["revision"], approval_id="limited", increment={"dollars": 19})
    with pytest.raises(BudgetExceeded, match="exploration"):
        store.dispatch("a", "try")
    assert store.load("a")["spent"] == {"dollars": 0}
    assert store.cancel("a")["reserved"] == {"dollars": 0}


def test_exploration_delayed_gain_summary(tmp_path: Path) -> None:
    # Three complete, comparable gaps and another open gap. The exact
    # simulator does not remove uncertainty about the next improvement.
    scores = (0.8, *[0.81 + 0.01 * (i // 3) for i in range(12)])
    host = _registered(scores=scores, caps=171, reserve=20)
    service = RegisteredSessions(tmp_path, {"experiment": host})
    report = service.request(
        "start", "experiment", {"session_id": "a", "request": {}}, role="mutate"
    )["data"]
    delayed = report["forecast"]["delayed"]
    assert delayed["status"] == "estimated" and delayed["matches"] == 3
    assert delayed["probability_interval"][0] < 0.5 < delayed["probability_interval"][1]
    assert "Across 3 comparable gaps" in report["summary"]
    assert not report["target_met"]


def test_exploration_schedule_funding_and_multiple_probes(tmp_path: Path) -> None:
    now = [0]
    schedule = Schedule(cadence=5, period_seconds=10, period_caps={"dollars": 10}, expires_at=60)
    h = _registered(caps=31, reserve=20, probes=2)
    with Sessions(tmp_path, replace(h, schedule=schedule), clock=lambda: now[0]) as sessions:
        blocked = sessions.plan(Request())
        assert "period cap" in " ".join(blocked["questions"])
    host = replace(h, schedule=replace(schedule, period_caps={"dollars": 11}))
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sessions:
        sessions.start("a", Request())
        sessions.run_due("a", worker="x", ttl=2)
        now[0] = 10
        first = sessions.run_due("a", worker="y", ttl=2)
        assert first["round_count"] == 2 and first["status"] == "running"
        assert first["exploration"]["probes"] == 1 and first["exploration"]["held"] == 10
        now[0] = 20
        second = sessions.run_due("a", worker="z", ttl=2)
        assert second["round_count"] == 3 and second["status"] == "completed"
        assert second["exploration"]["probes"] == 2 and second["spent"] == {"dollars": 31}


def test_exploration_pays_setup_once_across_periods(tmp_path: Path) -> None:
    now = [0]
    base = _registered(caps=44, reserve=25)
    host = replace(
        base,
        prepare=lambda: {},
        costs={**base.costs, "preparation": {"dollars": 3}},
        schedule=Schedule(cadence=5, period_seconds=10, period_caps={"dollars": 11}, expires_at=50),
    )
    with Sessions(tmp_path, host, clock=lambda: now[0]) as session:
        session.start("a", Request())
        paused = session.pause("a")
        session.resume("a", paused["checkpoint"], "plan", 44)
        first = session.run_due("a", worker="setup", ttl=2)
        assert first["spent"] == {"dollars": 3} and first["reason"] == "awaiting_renewal"
        now[0] = 10
        session.run_due("a", worker="one", ttl=2)
        now[0] = 20
        result = session.run_due("a", worker="two", ttl=2)
        assert result["reason"] == "exploration_exhausted"
        assert result["spent"] == {"dollars": 24} and result["exploration"]["spent"] == 10
        assert result["rounds"][0]["cost"] == 13
