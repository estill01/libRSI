"""Host-simulated field accounting and live authority at family boundaries."""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.conditions import Local, Outcome
from librsi.exchange.field import Clearance, Ledger, Observation, Registration, Report, Screen
from librsi.identity import digest

from .exchange_fixtures import NOW
from .test_exchange_field import DESIGN, _approve, _observe, _roster, _unexpected
from .test_exchange_field import source as source


class Host:
    """Each family has one unit of administration and two more on attempted access."""

    def __init__(self, path: Path, inputs: dict[str, Any]) -> None:
        self.path = path
        self.now = NOW + 10
        self.ledger = Ledger.create(path, clock=lambda: self.now)
        self.study = self.ledger.register(DESIGN, _roster(), **inputs)
        self.pin = self.study.root
        self.plan = self.study.plan.root
        self.approval = _approve(self.study)
        self.rows = {row.outcome.family: row for row in _observe(self.study)}
        self.calls: list[str] = []
        self.accounts: list[tuple[str, str]] = []
        self.checks = 0

    def authorize(self, study: Registration) -> Clearance:
        self.checks += 1
        return self.approval

    def observe(self, study: Registration, screen: Screen) -> Observation:
        key = screen.family.family
        self.calls.append(key)
        return self.rows[key]

    def settle(self, study: Registration, screen: Screen, reason: str) -> Observation:
        family = screen.family
        self.accounts.append((family.family, reason))
        return Observation(
            registration=self.pin,
            panel=family.panel,
            receipt=digest(["account", family.panel]),
            basis="recorded",
            study_cost=1,
            censor=reason,
            outcome=Outcome(
                plan=self.plan,
                family=family.family,
                lineage=family.lineage,
                facts=family.facts,
                started_at=self.now,
                measured_at=self.now,
                benefit=None,
                cost=0 if reason == "not_dispatched" else 2,
                failures=int(reason == "measurement_failed"),
                alternatives=tuple(
                    Local(method=m, feasible=m not in family.infeasible, net=None)
                    for m in study.design.alternatives
                ),
            ),
        )

    def collect(self, **options: Any) -> Report:
        hooks = dict(authorize=self.authorize, observe=self.observe, settle=self.settle)
        return self.ledger.run_each(self.pin, **(hooks | options))

    def check_spent(self, report: Report | None = None) -> None:
        reopened = Ledger(self.path, clock=_unexpected)
        if report is not None:
            assert reopened.replay(self.pin, expected_report=report.root) == report
        with pytest.raises(PermissionError, match="already opened"):
            reopened.run_each(
                self.pin, authorize=_unexpected, observe=_unexpected, settle=_unexpected
            )
        with pytest.raises(PermissionError, match="already opened"):
            reopened.run(self.pin, authorize=_unexpected, observe=_unexpected)


@pytest.fixture
def host(tmp_path: Path, source: dict[str, Any]) -> Host:
    return Host(tmp_path / "dispatch.db", source)


def test_each_uses_the_batch_report_and_checks_each_held_or_selected_family(
    host: Host, source: dict[str, Any], tmp_path: Path
) -> None:
    def observe(study: Registration, screen: Screen) -> Observation:
        if not host.calls:
            # A second handle can acquire the write lock, but cannot reopen the panel.
            host.check_spent()
        return host.observe(study, screen)

    report = host.collect(observe=observe)
    assert host.calls == [s.family.family for s in host.study.screens]
    assert host.checks == 401 and not host.accounts
    assert report.scope == ("pilot",) and report.charge == 800
    batch = Host(tmp_path / "batch.db", source)
    legacy = batch.ledger.run(batch.pin, authorize=batch.authorize, observe=_observe)
    assert batch.checks == 2 and legacy == report and legacy.root == report.root
    host.check_spent(report)


def test_denial_before_opening_and_before_first_dispatch_are_distinct(host: Host) -> None:
    with pytest.raises(PermissionError, match="cancelled"):
        host.collect(authorize=_unexpected, cancelled=lambda: True)
    with pytest.raises(PermissionError, match="exact study"):
        host.collect(authorize=lambda _: replace(host.approval, registration=digest("other")))
    assert not host.calls and not host.accounts

    def authorize(study: Registration) -> Clearance:
        approval = host.authorize(study)
        if host.checks == 2:
            return replace(approval, authorization=digest("substitute"))
        return approval

    def settle(study: Registration, screen: Screen, reason: str) -> Observation:
        if not host.accounts:
            assert Ledger(host.path).read(host.pin) == study
        return host.settle(study, screen, reason)

    report = host.collect(authorize=authorize, settle=settle)
    assert host.checks == 2 and not host.calls
    assert host.accounts == [(key, "not_dispatched") for key in host.rows]
    assert report.charge == 400 and report.groups[0].censored == 200
    assert report.reasons == ("authorization_lost",) and report.decision == "hold"
    host.check_spent(report)


@pytest.mark.parametrize("stop", ["revocation", "changed", "cancelled", "expired", "late"])
def test_first_loss_and_every_remaining_assignment_survive_a_stop(host: Host, stop: str) -> None:
    event = threading.Event()

    def observe(study: Registration, screen: Screen) -> Observation:
        row = host.observe(study, screen)
        if stop == "cancelled":
            event.set()
        elif stop == "late":
            host.now = DESIGN.cutoff + 1
        elif stop == "expired":
            host.now = host.approval.expires_at
        return replace(row, outcome=replace(row.outcome, benefit=-50, measured_at=host.now))

    def authorize(study: Registration) -> Clearance:
        approval = host.authorize(study)
        if host.checks == 3:
            if stop == "revocation":
                raise PermissionError("permission withdrawn")
            if stop == "changed":
                return replace(approval, reviewer="substitute")
        return approval

    report = host.collect(observe=observe, authorize=authorize, cancelled=event.is_set)
    assert len(host.calls) == 1 and host.accounts == [
        (key, "not_dispatched") for key in list(host.rows)[1:]
    ]
    assert report.charge == 402 and not report.scope and report.decision == "hold"
    assert report.cases[0].loss and report.cases[0].observation.outcome.benefit == -50
    assert all(c.observation.censor == "not_dispatched" for c in report.cases[1:])
    assert "authorization_lost" in report.reasons
    assert ("expired" in report.reasons) == (stop == "expired")
    assert ("late" in report.cases[0].issues) == (stop in {"late", "expired"})
    assert host.checks == (3 if stop in {"revocation", "changed"} else 2)
    event.clear()
    host.check_spent(report)


def test_last_family_cancellation_holds_even_a_complete_favorable_panel(host: Host) -> None:
    report = host.collect(cancelled=lambda: len(host.calls) == len(host.rows))
    assert len(host.calls) == 200 and not host.accounts
    assert all(g.decision == "clears_thresholds" for g in report.groups)
    assert report.reasons == ("authorization_lost",) and not report.scope
    assert report.decision == "hold" and report.charge == 800
    host.check_spent(report)


@pytest.mark.parametrize("stop", ["cancelled", "cutoff", "unavailable"])
def test_permission_lookup_can_outlast_access_to_the_next_family(host: Host, stop: str) -> None:
    event = threading.Event()

    def authorize(study: Registration) -> Clearance:
        clearance = host.authorize(study)
        if host.checks == 4:
            # The first measurement and its postcheck have both succeeded.
            assert Ledger(host.path).read(host.pin) == study
            if stop == "cutoff":
                host.now = DESIGN.cutoff
            else:
                event.set()
        return clearance

    def cancelled() -> bool:
        if stop == "unavailable" and event.is_set():
            raise OSError("cannot verify the stop signal")
        return event.is_set()

    report = host.collect(authorize=authorize, cancelled=cancelled)
    assert len(host.calls) == 1 and host.checks == 4 and len(host.accounts) == 199
    assert not report.scope and report.reasons == ("authorization_lost",)
    assert report.charge == 402


def test_overrun_never_substitutes_a_cheaper_settlement_for_an_actual_result(host: Host) -> None:
    first = next(iter(host.rows.values()))
    overrun = replace(first, study_cost=7)
    host.rows[first.outcome.family] = overrun
    report = host.collect()
    assert host.calls == [first.outcome.family] and len(host.accounts) == 199
    assert report.cases[0].observation == overrun and report.cases[0].charge == 10
    assert report.charge == 408 and report.reasons == ("cost_overrun", "authorization_lost")
    assert not report.scope and report.groups[0].vs_local is None
    host.check_spent(report)


@pytest.mark.parametrize(
    "reason", ["permission_refused", "measurement_failed", "missing_observation"]
)
def test_missing_result_requires_host_accounting_for_that_attempt_and_the_rest(
    host: Host, reason: str
) -> None:
    def observe(study: Registration, screen: Screen) -> None:
        host.calls.append(screen.family.family)
        if reason == "permission_refused":
            raise PermissionError("private refusal detail")
        if reason == "measurement_failed":
            raise RuntimeError("private failure detail")

    report = host.collect(observe=observe)
    assert len(host.calls) == 1 and len(host.accounts) == 200
    assert host.accounts[0] == (host.calls[0], reason)
    assert {r for _, r in host.accounts[1:]} == {"not_dispatched"}
    assert report.charge == 402 and report.groups[0].censored == 200
    assert report.groups[0].failures == int(reason == "measurement_failed")
    assert report.decision == "hold" and report.reasons == ("authorization_lost",)
    assert "private" not in str(report.to_dict())
    host.check_spent(report)


def test_ordinary_adverse_and_censored_results_are_kept_without_replacement(host: Host) -> None:
    row = next(iter(host.rows.values()))
    row = replace(row, censor="incomplete followup", outcome=replace(row.outcome, benefit=-60))
    host.rows[row.outcome.family] = row
    report = host.collect()
    assert len(host.calls) == 200 and not host.accounts
    assert report.cases[0].observation == row and report.cases[0].loss
    assert report.cases[0].increment is None and report.groups[0].censored == 1
    assert report.charge == 800


@pytest.mark.parametrize("problem", ["fabricated", "duplicate", "swapped", "unavailable"])
def test_invalid_evidence_or_settlement_stops_access_and_keeps_the_reservation(
    host: Host, problem: str
) -> None:
    def observe(study: Registration, screen: Screen) -> Observation | None:
        row = host.observe(study, screen)
        if problem == "swapped":
            return replace(row, panel=study.screens[1].family.panel)
        if problem == "duplicate":
            return replace(row, receipt=host.approval.authorization)
        return None

    def settle(study: Registration, screen: Screen, reason: str) -> Observation:
        if problem == "unavailable":
            raise ValueError("account unavailable")
        row = host.settle(study, screen, reason)
        return replace(row, outcome=replace(row.outcome, benefit=1))

    with pytest.raises(ValueError):
        host.collect(observe=observe, settle=settle)
    assert len(host.calls) == 1
    assert len(host.accounts) == int(problem == "fabricated")
    host.check_spent()


@pytest.mark.parametrize("problem", ["reused_receipt", "clock_rollback"])
def test_ambiguous_second_measurement_never_opens_a_third_family(host: Host, problem: str) -> None:
    def observe(study: Registration, screen: Screen) -> Observation:
        row = host.observe(study, screen)
        if len(host.calls) == 2:
            if problem == "clock_rollback":
                host.now -= 1
            else:
                row = replace(row, receipt=host.rows[host.calls[0]].receipt)
        return row

    with pytest.raises(ValueError, match="reused field receipt|clock moved backwards"):
        host.collect(observe=observe)
    assert len(host.calls) == 2 and not host.accounts
    host.check_spent()


@pytest.mark.parametrize("each", [True, False])
def test_opening_wait_cannot_bypass_the_frozen_cutoff(host: Host, monkeypatch, each: bool) -> None:
    from contextlib import contextmanager

    transaction = host.ledger._transaction

    @contextmanager
    def delayed():
        with transaction() as db:
            if host.checks:
                host.now = DESIGN.cutoff
            yield db

    monkeypatch.setattr(host.ledger, "_transaction", delayed)
    with pytest.raises(PermissionError, match="through cutoff"):
        if each:
            host.collect()
        else:
            host.ledger.run(host.pin, authorize=host.authorize, observe=_unexpected)
    assert host.checks == 1 and not host.calls and not host.accounts


def test_attempted_settlement_cannot_predate_dispatch(host: Host) -> None:
    def authorize(study: Registration) -> Clearance:
        approval = host.authorize(study)
        if host.checks == 2:
            host.now += 1
        return approval

    def failed(study: Registration, screen: Screen) -> None:
        host.calls.append(screen.family.family)
        raise PermissionError("stopped after dispatch")

    def settle(study: Registration, screen: Screen, reason: str) -> Observation:
        row = host.settle(study, screen, reason)
        return replace(row, outcome=replace(row.outcome, started_at=host.now - 1))

    with pytest.raises(ValueError, match="observation time"):
        host.collect(authorize=authorize, observe=failed, settle=settle)
    assert len(host.calls) == 1 and host.accounts == [(host.calls[0], "permission_refused")]
    host.check_spent()
