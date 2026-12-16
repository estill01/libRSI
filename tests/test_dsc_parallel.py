"""Funded concurrency, independent gates and recovery of exact child invoices."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from threading import Barrier, current_thread, main_thread
from typing import Any

import pytest

from librsi.discovery import parallel
from librsi.discovery.contracts import Action, DiscoverySpec
from librsi.discovery.diagnosis import Probe
from librsi.discovery.journal import invoice, replay
from librsi.discovery.reporting import decision_card
from librsi.resources import BudgetExceeded
from librsi.sessions import Batch, Host, Request, Route, Schedule, Sessions
from librsi.sessions.store import SessionStore
from tests.test_goal_contracts import session_host

BASE = "search:0:baseline"
TRIAL = "search:0:challenger"


def _host(**changes: Any) -> Host:
    return replace(
        session_host(), discovery=DiscoverySpec("local", "owner", parallelism=2), **changes
    )


def test_parallel_registration_and_legacy_path(tmp_path: Path) -> None:
    old = DiscoverySpec("local", "owner")
    assert "parallelism" not in old.to_dict()
    assert replace(old, parallelism=1).to_dict() == old.to_dict()
    for invalid in (0, True, 3):
        with pytest.raises(ValueError, match="parallelism"):
            replace(old, parallelism=invalid)
    with Sessions(tmp_path, replace(session_host(), discovery=old)) as sess:
        root = sess.plan(Request())["root"]
        assert not sess.directory.exists() or not list(sess.directory.iterdir())
        report = sess.start("job", Request())
        assert [r["action_id"] for r in report["receipts"]] == [
            "search:0",
            "confirmation:0",
            "verification:0",
            "audit:0",
        ]
        assert "children" not in sess.replay("job")["decisions"][0]
    with Sessions(tmp_path, _host()) as sess:
        assert root != sess.plan(Request())["root"]
        with pytest.raises(ValueError, match="binding"):
            sess.start("job", Request())


def test_parallel_development_accounts_for_real_overlap(tmp_path: Path) -> None:
    both = Barrier(2, timeout=10)
    names = set()
    direct = []
    base = session_host()

    def development(point, cohort, *, ledger, operation_id):
        assert current_thread() != main_thread()
        assert cohort.root == base.cohorts.development.root
        names.add(operation_id)
        both.wait()
        snapshot, rows = sess.store.snapshot("job")
        assert [r["status"] for r in rows] == ["dispatched", "dispatched"]
        assert snapshot["reserved"] == quote
        assert snapshot["mandatory"] == {"dollars": 1}
        assert snapshot["available"]["dollars"] == 2
        with pytest.raises(BudgetExceeded):
            ledger.charge(memory_mb=5)
        with pytest.raises(BudgetExceeded):
            ledger.charge(cost_usd=3.1)
        ledger.charge(evaluations=1, tokens=2, memory_mb=3 + point["depth"], cost_usd=0.5)
        both.wait()
        return Batch(
            [{"accuracy": point["depth"], "private": "never-store-me"} for _ in cohort.cases],
            actual={"dollars": 1 + point["depth"]},
        )

    def measure(point, cohort):
        assert current_thread() == main_thread()
        direct.append(cohort.name)
        return base.evaluate(point, cohort)

    quote = dict(dollars=6, tokens=5, evaluations=3, memory_mb=8)
    host = _host(
        costs={**base.costs, "search": quote, "confirmation": {"dollars": 1, "memory_mb": 6}},
        caps={**quote, "dollars": 9},
        development=development,
        evaluate=measure,
        allow_adoption=True,
    )
    with Sessions(tmp_path, host) as sess:
        report = sess.start("job", Request())
        assert report["recommended"] == {"depth": 1}
        assert len(names) == 2 and report["audit_supported"]
        assert direct == ["confirm", "confirm", "verify", "verify", "audit", "audit"]
        assert report["spent"] == dict(dollars=6, tokens=4, memory_mb=7, evaluations=2)
        assert report["rounds"][0]["development_cost"] == 3
        assert report["receipts"][0]["maximum"]["tokens"] == 2
        assert report["receipts"][1]["maximum"]["tokens"] == 3
        assert report["receipts"][2]["actual"] == {}
        assert "never-store-me" not in json.dumps(sess.store.receipts("job"))
        assert all("rows" not in item for item in report["receipts"])
        comparison = sess.store.receipt("job", "search:0")
        assert comparison and len(comparison["result"]["observations"]) == 2
        card = decision_card(report)
        assert card["by_stage"]["search"] == dict(dollars=3, tokens=4, evaluations=2, memory_mb=7)
        assert sess.replay("job")["invoice"]["spent"] == card["spent"] == report["spent"]
        assert [c["action_id"] for c in sess.replay("job")["decisions"][0]["children"]] == [
            BASE,
            TRIAL,
        ]
        assert sess.start("job", Request()) == report
        from librsi.observatory.native import Native

        watcher = Native(tmp_path)
        [journal] = watcher.view()["journals"]
        view = watcher.read(journal["id"])
        [row] = view["events"][-1]["round_history"]["rows"]
        assert row["receipt_steps"] == {
            "baseline": 1,
            "challenger": 2,
            "search": 3,
            "confirmation": 4,
            "verification": 5,
        }
        assert row["charges"] == dict(dollars=5, tokens=4, evaluations=2, memory_mb=7)
        assert view["usage"] == report["spent"]
        assert "never-store-me" not in json.dumps(view)
        token, receipts = sess.store.snapshot("job")
        receipts[0]["invoice"] = "altered"
        with pytest.raises(ValueError, match="parallel invoices"):
            replay(token, receipts)


@pytest.mark.parametrize("boundary", ["first_hold", "before_dispatch", "before_join", "after_join"])
def test_interrupted_pair_resumes_without_repeating_calls(
    tmp_path: Path, monkeypatch, boundary: str
) -> None:
    calls = []

    def evaluate(config, split):
        if split.name == "dev":
            calls.append(config["depth"])
        return session_host().evaluate(config, split)

    host = _host(evaluate=evaluate)
    with Sessions(tmp_path, host) as sess:
        reserve, dispatch, join = sess.store.reserve, sess.store.dispatch, parallel.join

        def interrupt_reserve(sid, key, *a, **kw):
            hold = reserve(sid, key, *a, **kw)
            if key == BASE:
                raise KeyboardInterrupt
            return hold

        def interrupt_dispatch(sid, key, *a, **kw):
            if key == TRIAL:
                raise KeyboardInterrupt
            return dispatch(sid, key, *a, **kw)

        def interrupt_join(*a, **kw):
            if boundary == "after_join":
                join(*a, **kw)
            raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            if boundary == "first_hold":
                patch.setattr(sess.store, "reserve", interrupt_reserve)
            elif boundary == "before_dispatch":
                patch.setattr(sess.store, "dispatch", interrupt_dispatch)
            else:
                patch.setattr(parallel, "join", interrupt_join)
            with pytest.raises(KeyboardInterrupt):
                sess.start("job", Request())
        assert sorted(calls) == (
            [] if boundary == "first_hold" else [0] if boundary == "before_dispatch" else [0, 1]
        )
        assert sess.store.load("job")["open"] == int(boundary in ("first_hold", "before_dispatch"))
    with Sessions(tmp_path, host) as sess:
        report = sess.start("job", Request())
        assert report["audit_supported"]
        assert report["spent"]["dollars"] == 4
        assert sess.replay("job")["invoice"]["complete"]
    assert sorted(calls) == [0, 1]


@pytest.mark.parametrize("fault", ["timeout", "malformed", "interrupted"])
def test_dispatch_without_valid_bill_requires_reconciliation(tmp_path: Path, fault: str) -> None:
    calls = []

    def develop(config, cohort, *, ledger):
        calls.append(config["depth"])
        used = 2 + config["depth"]
        ledger.charge(cost_usd=0.2, memory_mb=used)
        if config["depth"]:
            if fault == "timeout":
                raise TimeoutError
            if fault == "interrupted":
                raise KeyboardInterrupt
            return Batch([{}], actual={"dollars": 0.2, "bad": float("nan")})
        return Batch([{"accuracy": 0} for _ in cohort.cases], actual={"dollars": 0.25})

    host = _host(
        development=develop,
        caps={"dollars": 10, "memory_mb": 6},
        costs={**session_host().costs, "search": {"dollars": 1, "memory_mb": 6}},
    )
    with Sessions(tmp_path, host) as sess:
        if fault == "interrupted":
            with pytest.raises(KeyboardInterrupt):
                sess.start("job", Request())
        else:
            sess.start("job", Request())
        first = sess.report("job")
        assert first["reason"] == "pending_receipt"
        assert first["spent"] == {"dollars": 0.25, "memory_mb": 2}
        assert first["reserved"] == {"dollars": 0.5, "memory_mb": 3}
        assert first["receipts"][1]["minimum"] == {"dollars": 0.2, "memory_mb": 3}
        assert sess.replay("job")["invoice"]["unknown"] == [TRIAL]
        assert decision_card(first)["pending"] == [TRIAL]
    with Sessions(tmp_path, host) as sess:
        assert sess.start("job", Request()) == first
        with pytest.raises(ValueError, match="below"):
            sess.reconcile("job", TRIAL, {"dollars": 0.1})
        actual = {"dollars": 0.4}
        assert sess.reconcile("job", TRIAL, actual) == sess.reconcile("job", TRIAL, actual)
        with pytest.raises(ValueError, match="conflicting"):
            sess.reconcile("job", TRIAL, {"dollars": 0.3})
        report = sess.start("job", Request())
        assert report["recommended"] is None
        assert report["rounds"][0]["search"]["error"] == "reconciled_without_result"
        assert report["spent"] == {"dollars": 0.65, "memory_mb": 5}
        assert report["rounds"][0]["development_cost"] == 0.65
        assert decision_card(report)["spent"] == report["spent"]
        assert sess.replay("job")["invoice"]["complete"]
        assert sorted(calls) == [0, 1]


@pytest.mark.parametrize("when, needed", [("after_first_hold", 3.5), ("after_calls", 3.0)])
def test_pause_prices_only_unreserved_work(tmp_path: Path, monkeypatch, when, needed) -> None:
    host = _host()
    with Sessions(tmp_path, host) as sess:
        old = sess.store.reserve

        def first(sid, key, *a, **kw):
            hold = old(sid, key, *a, **kw)
            if key == BASE:
                raise KeyboardInterrupt
            return hold

        def stop(*a, **kw):
            raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            if when == "after_first_hold":
                patch.setattr(sess.store, "reserve", first)
            else:
                patch.setattr(parallel, "join", stop)
            with pytest.raises(KeyboardInterrupt):
                sess.start("job", Request())
        checkpoint = sess.pause("job")["checkpoint"]
        with pytest.raises(BudgetExceeded):
            sess.resume("job", checkpoint, "restart", needed - 0.1)
        report = sess.resume("job", checkpoint, "restart", needed)
        assert report["spent"]["dollars"] == 4
        assert sess.resume("job", checkpoint, "restart", needed) == report
        assert report["audit_supported"]


def test_exact_total_includes_tiny_charges_across_stages() -> None:
    with SessionStore(":memory:") as store:
        store.create("s", target="target", binding="root", caps={"dollars": 2}, state={})
        for i, amount in enumerate([1, 1.2e-16, 1.2e-16]):
            store.reserve("s", str(i), {"dollars": amount}, stage="search" if i < 2 else "audit")
            assert store.dispatch("s", str(i))
            store.settle("s", str(i), {"dollars": amount})
        token, receipts = store.snapshot("s")
        assert invoice(token, receipts)["spent"]["dollars"] == 1.0000000000000002


def test_stale_lease_keeps_charges_but_cannot_commit(tmp_path: Path) -> None:
    now = [0]
    started = Barrier(2, timeout=10)
    calls = []

    def develop(point, cohort):
        calls.append(point["depth"])
        started.wait()
        now[0] = 3
        return [{"accuracy": point["depth"]} for _ in cohort.cases]

    host = _host(
        development=develop,
        schedule=Schedule(cadence=5, period_caps={"dollars": 5}, period_seconds=10, expires_at=60),
    )
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sess:
        sess.start("job", Request())
        with pytest.raises(ValueError, match="lease"):
            sess.run_due("job", worker="lost", ttl=2)
        assert sess.store.receipt("job", "search:0") is None
        assert sess.store.load("job")["spent"]["dollars"] == 1
        assert not sess.report("job")["rounds"]
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sess:
        report = sess.run_due("job", worker="recovered")
        assert report["recommended"] == {"depth": 1}
        assert report["spent"]["dollars"] == 3
        assert sorted(calls) == [0, 1]


@pytest.mark.parametrize("overrun", [True, False])
def test_failed_or_overcharged_child_prevents_progress(tmp_path: Path, overrun: bool) -> None:
    started = Barrier(2, timeout=10)

    def develop(point, cohort):
        started.wait()
        if point["depth"]:
            return Batch([], actual={"dollars": 0.7 if overrun else 0.3})
        return Batch([{"accuracy": 0} for _ in cohort.cases], actual={"dollars": 0.25})

    with Sessions(tmp_path, _host(development=develop)) as sess:
        report = sess.start("job", Request())
        assert report["spent"]["dollars"] == (0.95 if overrun else 0.55)
        assert report["status"] == ("cancelled" if overrun else "completed")
        assert sess.replay("job")["invoice"]["complete"]
        assert report["recommended"] is None
        assert report["receipts"][1]["status"] == "failed"
        assert not any(r["stage"] != "search" for r in report["receipts"])
        assert sess.start("job", Request()) == report


def test_aborted_second_reservation_releases_first_before_any_effect(
    tmp_path: Path, monkeypatch
) -> None:
    called = []
    with Sessions(tmp_path, _host(development=lambda *_: called.append(True))) as sess:
        old = sess.store.reserve

        def denied(sid, key, *a, **kw):
            if key == TRIAL:
                raise BudgetExceeded("second reservation denied")
            return old(sid, key, *a, **kw)

        monkeypatch.setattr(sess.store, "reserve", denied)
        report = sess.start("job", Request())
        assert report["reason"] == "budget_exhausted" and not called
        assert not sess.store.load("job")["open"] and not report["reserved"]["dollars"]
        assert report["receipts"][0]["status"] == "released"


def test_unresolved_cancellation_keeps_only_real_bills(tmp_path: Path) -> None:
    calls = []

    def develop(point, cohort):
        calls.append(point["depth"])
        if point["depth"]:
            raise TimeoutError
        return [{"accuracy": 0} for _ in cohort.cases]

    with Sessions(tmp_path, _host(development=develop)) as sess:
        sess.start("job", Request())
        assert sess.cancel("job")["reserved"]["dollars"] == 0.5
        sess.reconcile("job", TRIAL, {"dollars": 0.1})
        report = sess.start("job", Request())
        assert report["status"] == "cancelled"
        assert report["spent"]["dollars"] == 0.6
        assert sess.replay("job")["invoice"]["complete"]
        assert sess.store.receipt("job", "search:0") is None
        assert sorted(calls) == [0, 1]


def test_diagnostic_probe_uses_child_bills(tmp_path: Path) -> None:
    spec = DiscoverySpec(
        "env",
        "alice",
        parallelism=2,
        actions={"ideal": Action("probe", diagnostic=True)},
        probes={"ideal": Probe("ideal", ("reason",), "ideal", label_assisted=True)},
    )
    host = replace(session_host(), discovery=spec, routes=(Route("ideal"),))
    with Sessions(tmp_path, host) as sess:
        report = sess.start("job", Request())
        assert report["spent"]["dollars"] == 1
        assert report["recommended"] is None
        assert sess.store.load("job")["state"]["diagnosis"]["probes"]["ideal"]["cost"] == 1
        assert report["rounds"][0]["development_cost"] == 1


def test_existing_exploration_reserve_counts_pair_once(tmp_path: Path) -> None:
    from tests.test_exploration_sessions import _registered

    host = replace(_registered(), discovery=DiscoverySpec("env", "alice", parallelism=2))
    with Sessions(tmp_path, host) as sess:
        report = sess.start("job", Request())
        assert report["reason"] == "exploration_exhausted"
        assert report["rounds"][-1]["strategy"] == "probe"
        assert report["rounds"][-1]["probe_cost"] == report["exploration"]["spent"] == 10
        assert report["exploration"]["probes"] == 1
        assert report["spent"] == {"dollars": 21}


def test_disputed_information_delays_both_branches(tmp_path: Path) -> None:
    from tests.test_dsc_information import _adapter, _inquiry

    observed: list[Any] = []
    original = _adapter(_inquiry(handler=lambda _: None), observed)
    host = replace(original, discovery=replace(original.discovery, parallelism=2))
    with Sessions(tmp_path, host, clock=lambda: 1) as sess:
        report = sess.start("job", Request())
        key = report["receipts"][0]["action_id"]
        assert len(report["receipts"]) == 1
        args: dict[str, Any] = dict(
            source="catalog", version="v1", respondent="owner", actual={"dollars": 2}
        )
        pending = sess.answer("job", key, reference=None, disposition="disputed", **args)
        assert len(pending["receipts"]) == 1
        report = sess.answer("job", key, reference="doc-ref", **args)
        assert len(observed) == 1
        assert report["rounds"][0]["development_cost"] == 3
        assert report["spent"]["dollars"] == 3
        assert sess.answer("job", key, reference="doc-ref", **args) == report
        assert len(observed) == 1


def test_unrepresentable_quote_is_rejected_before_setup(tmp_path: Path) -> None:
    calls = []
    host = _host(
        prepare=lambda: calls.append("paid"),
        costs={**session_host().costs, "preparation": {"dollars": 1}},
        routes=(Route(search_cost={"dollars": 3.141592653589793}),),
    )
    with Sessions(tmp_path, host) as sess:
        with pytest.raises(ValueError, match="divisible"):
            sess.plan(Request())
        assert not calls and not list(tmp_path.iterdir())


def test_owner_cannot_mix_children_or_replace_join_after_crash(tmp_path: Path, monkeypatch) -> None:
    join = parallel.join

    def inspect(*a, **kw):
        for changed, expected in (
            ({"request": {**kw["request"], "decision": "altered"}}, "decision"),
            ({"children": kw["children"][::-1]}, "child"),
        ):
            with pytest.raises(ValueError, match=expected):
                join(*a, **{**kw, **changed})
        assert not sess.store.receipt("job", "search:0")
        receipt = join(*a, **kw)
        with pytest.raises(ValueError, match="conflicting"):
            join(*a, **{**kw, "result": {"error": "replacement"}})
        return receipt

    monkeypatch.setattr(parallel, "join", inspect)
    with Sessions(tmp_path, _host()) as sess:
        assert sess.start("job", Request())["audit_supported"]


def test_failed_local_scoring_records_invoice_without_control_data(
    tmp_path: Path, monkeypatch
) -> None:
    def invalid(*args, **kw):
        raise ValueError("local-private-result")

    monkeypatch.setattr("librsi.sessions.execution.assess", invalid)
    with Sessions(tmp_path, _host()) as sess:
        report = sess.start("job", Request())
        assert report["recommended"] is None
        assert report["rounds"][0]["search"]["error"] == "ValueError"
        assert report["spent"]["dollars"] == 1
        assert "local-private-result" not in json.dumps(report)


def test_late_failed_branch_needs_no_new_gate_authority(tmp_path: Path) -> None:
    def develop(point, cohort):
        if point["depth"]:
            raise TimeoutError
        return [{"accuracy": 0} for _ in cohort.cases]

    with Sessions(tmp_path, _host(development=develop)) as sess:
        sess.start("job", Request())
        sess.reconcile("job", TRIAL, {"dollars": 0.3})
        checkpoint = sess.pause("job")["checkpoint"]
        report = sess.resume("job", checkpoint, "review", 1)
        assert report["status"] == "completed" and report["spent"]["dollars"] == 0.8
        assert report["receipts"][-1]["status"] == "failed"
