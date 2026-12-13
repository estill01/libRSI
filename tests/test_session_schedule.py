"""A host scheduler drives the real controller across deadlines and restarts."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.sessions import Batch, Case, Cohort, Host, Policy, Request, Schedule, Sessions
from librsi.sessions.store import SessionStore
from tests.test_goal_contracts import session_host

GOAL = "Increase accuracy by at least 10% relative to the current system."
STOP = Request(GOAL, policy=Policy(on_target="stop"))


def _cohort(name: str) -> Cohort:
    return Cohort(name, tuple(Case(f"{name}-{i}", {"ticket": f"{name}-{i}"}) for i in range(10)))


def scheduled(visits: list[tuple[str, int]], period_limit: int = 20) -> Host:
    host = session_host(two_candidates=True)
    cohorts = host.cohorts

    def direct(point, split) -> Batch:
        visits.append((split.name, point["depth"]))
        # An independent later observation regresses, followed by recovery.
        hit = 6 if split.name == "drift" and point["depth"] else 8 + point["depth"]
        return Batch([{"accuracy": int(i < hit)} for i in range(len(split.cases))])

    return replace(
        host,
        evaluate=direct,
        caps={"dollars": 10, "model_calls": 0},
        schedule=Schedule(
            cadence=5, period_seconds=20, period_caps={"dollars": period_limit}, expires_at=60
        ),
        cohorts=replace(
            cohorts,
            confirmations=(*cohorts.confirmations, _cohort("confirm-2")),
            verifications=(*cohorts.verifications, _cohort("verify-2")),
            monitoring=(_cohort("drift"), _cohort("recovery")),
        ),
        costs={**host.costs, "monitoring": {"dollars": 1}},
    )


def test_ext_025_continuous(tmp_path: Path) -> None:
    now = [0]
    visits: list[tuple[str, int]] = []
    host = scheduled(visits, period_limit=4)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        first = controller.start("a", Request(GOAL))
        assert first["status"] == "running" and not visits
        first = controller.run_due("a", worker="initial", ttl=2)
        assert first["round_count"] == 1 and first["spent"]["dollars"] == 3
        assert first["recommended"] == {"depth": 1}
        assert first["available"]["dollars"] == 0
        prior = list(visits)

    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        for tick in (5, 10, 15):
            now[0] = tick
            waiting = controller.run_due("a", worker="advance", ttl=2)
            assert waiting["status"] == "running" and waiting["round_count"] == 1
            assert waiting["spent"] == first["spent"] and visits == prior
        now[0] = 20
        second = controller.run_due("a", worker="advance", ttl=2)
        assert second["recommended"] == {"depth": 2} and second["round_count"] == 2
        assert second["spent"]["dollars"] == 6
        assert ("confirm-2", 2) in visits and ("verify-2", 2) in visits
        now[0] = 25
        ended = controller.run_due("a", worker="advance", ttl=2)
        assert ended["status"] == "completed" and ended["audit"]["qualified"]
        assert ended["spent"]["dollars"] == 7 and ended["active"] == {"depth": 0}
        now[0] = 30
        waiting = controller.run_due("a", worker="advance", ttl=2)
        assert waiting["spent"] == ended["spent"] and waiting["monitoring"] == []
        now[0] = 40
        monitored = controller.run_due("a", worker="advance", ttl=2)
        assert monitored["spent"]["dollars"] == 8
        assert not monitored["monitoring"][0]["report"]["target_met"]
        now[0] = 60
        expired = controller.run_due("a", worker="advance", ttl=2)
        assert expired["reason"] == "expired" and expired["spent"] == monitored["spent"]


@pytest.mark.parametrize("monitoring", [False, True])
def test_reclaim_after_controller_save_before_finishing_slot(
    tmp_path: Path, monkeypatch, monitoring
):
    now = [0]
    visits: list[tuple[str, int]] = []
    host = scheduled(visits)

    def interrupted(*_args, **_kwargs):
        raise TimeoutError("transport lost after checkpoint")

    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        controller.start("a", STOP)
        if monitoring:
            first = controller.run_due("a", worker="one", ttl=2)
            assert first["status"] == "completed"
            now[0] = 5
        with monkeypatch.context() as patch:
            patch.setattr(SessionStore, "finish", interrupted)
            with pytest.raises(TimeoutError, match="checkpoint"):
                controller.run_due("a", worker="one", ttl=2)
        committed = controller.report("a")
        assert committed["status"] == "completed"
        assert committed["spent"]["dollars"] == 4 + monitoring
        prior = list(visits)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        now[0] += 2
        recovered = controller.run_due("a", worker="two", ttl=2)
        assert recovered["monitoring"] == committed["monitoring"]
        assert recovered["receipts"] == committed["receipts"]
        assert recovered["spent"] == committed["spent"] and visits == prior
        now[0] += 3
        next_slot = controller.run_due("a", worker="two", ttl=2)
        assert len(next_slot["monitoring"]) == 1 + monitoring
        assert next_slot["spent"]["dollars"] == 5 + monitoring
        measured = [row["report"]["target_met"] for row in next_slot["monitoring"]]
        assert measured == ([False, True] if monitoring else [False])


def test_trigger_waits_for_explicit_review_and_one_increment(tmp_path: Path) -> None:
    now = [0]
    visits: list[tuple[str, int]] = []
    host = scheduled(visits)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        controller.start("a", Request(GOAL))
        old = controller.run_due("a", worker="worker", ttl=2)
        controller.trigger("a", "drift-123")
        controller.trigger("a", "drift-123")
        paused = controller.pause("a")
        prior = list(visits)
        assert paused["status"] == "paused"
        now[0] = 2
        assert controller.run_due("a", worker="silent", ttl=1)["status"] == "paused"
        with pytest.raises(ValueError, match="stale"):
            controller.resume("a", old["checkpoint"], "allow", 4)
        approval = controller.resume("a", paused["checkpoint"], "allow", 4)
        replay = controller.resume("a", paused["checkpoint"], "allow", 4)
        assert replay["checkpoint"] == approval["checkpoint"]
        assert replay["spent"] == old["spent"] and visits == prior
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        second = controller.run_due("a", worker="new", ttl=1)
        assert second["round_count"] == 2 and second["spent"]["dollars"] == 6
        controller.trigger("a", "drift-123")
        assert controller.run_due("a", worker="new", ttl=1)["receipts"] == second["receipts"]
        now[0] = 5
        final = controller.run_due("a", worker="new", ttl=1)
        assert final["status"] == "completed" and final["spent"]["dollars"] == 7
        assert final["available"]["dollars"] == 0
        now[0] = 20
        assert controller.run_due("a", worker="new", ttl=1)["spent"] == final["spent"]


def test_user_can_decline_a_paused_slot_with_a_disputed_invoice(tmp_path: Path) -> None:
    visits: list[tuple[str, int]] = []

    def lost(point, split):
        visits.append((split.name, point["depth"]))
        raise TimeoutError("no provider response")

    host = replace(scheduled(visits), evaluate=lost)
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        controller.start("a", STOP)
        first = controller.run_due("a", worker="original", ttl=30)
        assert first["reason"] == "pending_receipt"
        assert first["reserved"]["dollars"] == 1
        paused = controller.pause("a")
        previous_slot = controller.store.load("a")["run"]
        assert previous_slot is not None
    with Sessions(tmp_path, host, clock=lambda: 1) as controller:
        decision = controller.resume("a", paused["checkpoint"], "stop", 0)
        assert decision["status"] == "cancelled" and decision["reserved"]["dollars"] == 1
        assert controller.resume("a", paused["checkpoint"], "stop", 0) == decision
        controller.reconcile("a", "search:0", {"dollars": 0.25})
    with Sessions(tmp_path, host, clock=lambda: 40) as controller:
        final = controller.run_due("a", worker="late", ttl=2)
        assert final["spent"]["dollars"] == 0.25 and final["reserved"]["dollars"] == 0
        assert final["status"] == "cancelled" and len(visits) == 1


def test_competing_controllers_execute_each_check_once(tmp_path: Path):
    visits: list[tuple[str, int]] = []
    host = scheduled(visits)
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        controller.start("a", STOP)
    gate = threading.Barrier(2)

    def worker(index: int) -> dict[str, Any]:
        with Sessions(tmp_path, host, clock=lambda: 0) as controller:
            gate.wait(timeout=5)
            return controller.run_due("a", worker=str(index), ttl=2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        reports = tuple(pool.map(worker, (1, 2)))
    assert any(row["status"] == "completed" for row in reports)
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        final = controller.report("a")
    assert final["spent"]["dollars"] == 4
    assert [r["stage"] for r in final["receipts"]] == [
        "search",
        "confirmation",
        "verification",
        "audit",
    ]
    assert len(visits) == len(set(visits)) == 8
