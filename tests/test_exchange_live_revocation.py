"""A committed local stop applies at the next callback boundary, including across handles."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.bridge import Observation, Recipient
from librsi.exchange.contracts import Release
from librsi.exchange.recipient import Agent
from librsi.resources import Cancelled
from librsi.sessions import Case

from .exchange_fixtures import NOW
from .test_exchange_bridge import Study, meter, permission
from .test_exchange_recipient import Workflow, batch, measure


def test_revoke_before_trial_prevents_prepayment_and_readback(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    other = Agent(s.path, profile="west")
    other.revoke("routing", reason="consent withdrawn")
    other.revoke("routing", reason="consent withdrawn")
    with pytest.raises(PermissionError, match="withdrawn"):
        s.paired()
    entry = s.agent.audit("routing")
    assert entry["trial"] is entry["impact"] is entry["grant"] is None
    assert entry["revocation"] == {"reason": "consent withdrawn"}
    assert s.ledger.usage["evaluations"] == s.ledger.usage["cost_usd"] == 0


@pytest.mark.parametrize("monitor", [False, True])
def test_committed_revocation_stops_remaining_callbacks_across_handles(
    tmp_path: Path, monitor: bool
) -> None:
    s = Workflow(tmp_path)
    if monitor:
        assert s.paired().status == "eligible"
        bound = s.advise()
        assert permission(bound)
    ledger = meter()
    entered, release = threading.Event(), threading.Event()
    calls = []

    def observe(config: Mapping[str, Any], case: Case) -> Observation:
        calls.append(case)
        entered.set()
        if not release.wait(5):
            raise TimeoutError("writer was blocked by the active measurement")
        return measure(config, case)

    with ThreadPoolExecutor(max_workers=1) as pool:
        if monitor:
            future = pool.submit(s.monitor, batch("monitor"), observe, ledger)
        else:
            future = pool.submit(s.paired, measure=observe, ledger=ledger)
        try:
            assert entered.wait(5)
            # The second handle must be free to commit while the callback is running.
            if monitor:
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-c",
                        "from librsi.exchange.recipient import Agent; import sys; "
                        "Agent(sys.argv[1],profile='west').revoke('routing',reason='end of consent')",
                        str(s.path),
                    ],
                    check=True,
                    timeout=4,
                )
            else:
                with Agent(s.path, profile="west") as writer:
                    writer.revoke("routing", reason="end of consent")
            assert not future.done()
        finally:
            release.set()
        with pytest.raises(PermissionError, match="withdrawn"):
            future.result(timeout=5)

    assert len(calls) == 1
    assert ledger.usage["evaluations"] == 512
    assert ledger.usage["cost_usd"] == (5 if monitor else 20)
    reopened = Agent(s.path, profile="west")
    entry = reopened.audit("routing")
    assert entry["revocation"] == {"reason": "end of consent"}
    if monitor:
        assert not permission(bound)
        assert entry["impact"]["status"] == "eligible"  # original historical trial
        assert entry["monitors"][0]["impact"] is None
        with pytest.raises(PermissionError, match="withdrawn"):
            s.monitor(batch("another"), observe, meter())
    else:
        assert entry["impact"] is None
        assert s.journal.history()[entry["trial_id"]]["result"] is None
        with pytest.raises(PermissionError, match="withdrawn"):
            s.paired(ledger=meter(), measure=observe)
    assert len(calls) == 1


@pytest.mark.parametrize("cancel", [True, False])
def test_stop_in_second_arm_never_calls_reducer_or_commits_incomplete_data(
    tmp_path: Path, cancel: bool
) -> None:
    s = Study(tmp_path)
    calls, reduced = [], []

    def observe(config: Mapping[str, Any], case: Case) -> Observation:
        calls.append(case)
        if len(calls) == 2:
            if cancel:
                s.ledger.cancel()
            else:
                s.journal.revoke("paired", reason="stop before reduction")
        return measure(config, case)

    with pytest.raises(Cancelled if cancel else PermissionError):
        s.trial(measure=observe, on_pair=lambda *row: reduced.append(row))
    assert len(calls) == 2 and not reduced
    assert s.journal.history()["paired"]["result"] is None
    assert s.ledger.usage["evaluations"] == 512


def test_corrupt_revocation_log_during_trial_fails_closed(tmp_path: Path) -> None:
    s = Study(tmp_path)
    calls = []

    def observe(config: Mapping[str, Any], case: Case) -> Observation:
        calls.append(case)
        if len(calls) == 1:
            with Recipient(s.path, profile="west") as writer:
                writer.revoke("paired", reason="stop")
            with sqlite3.connect(s.path) as db:
                db.execute("DELETE FROM discovery_events WHERE stream='exchange_revocations'")
        return measure(config, case)

    with pytest.raises(ValueError, match="journal head"):
        s.trial(measure=observe)
    assert len(calls) == 1


def test_explicit_permission_failure_is_a_stop_not_a_missing_pair(tmp_path: Path) -> None:
    s = Study(tmp_path)
    calls = []

    def refuse(config: Mapping[str, Any], case: Case) -> Observation:
        calls.append(case)
        raise PermissionError("measurement grant expired")

    with pytest.raises(PermissionError, match="grant expired"):
        s.trial(measure=refuse)
    assert len(calls) == 1
    assert s.journal.history()["paired"]["result"] is None
    assert s.ledger.usage["cost_usd"] == 20


def _on_refresh(s: Study, patch: pytest.MonkeyPatch, before_return: Callable[[], None]) -> None:
    """A local owner changes state while a real registry lookup is in flight."""
    get = s.net.other.get

    def refresh(root: str) -> Release:
        release = get(root)
        before_return()
        return release

    patch.setattr(s.net.other, "get", refresh)


@pytest.mark.parametrize("monitor", [False, True])
def test_cancellation_during_final_refresh_cannot_authorize_advice(
    tmp_path: Path, monitor: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    if monitor:
        assert s.paired().status == "eligible"
        bound = s.advise()
    ledger = meter()
    calls = 0

    def observe(config: Mapping[str, Any], case: Case) -> Observation:
        nonlocal calls
        calls += 1
        return measure(config, case)

    def cancel() -> None:
        if calls == 512:
            ledger.cancel()

    _on_refresh(s, monkeypatch, cancel)
    follow = batch("follow")
    with pytest.raises(Cancelled):
        if monitor:
            s.monitor(follow, observe, ledger)
        else:
            s.paired(measure=observe, ledger=ledger)
    assert calls == ledger.usage["evaluations"] == 512
    assert ledger.usage["cost_usd"] == (5 if monitor else 20)
    audit = s.agent.audit("routing")
    assert audit["revocation"] is None
    if monitor:
        assert audit["monitors"][0]["impact"] is None and not permission(bound)
    else:
        assert audit["trial"] and audit["impact"] is None
    with pytest.raises(PermissionError, match="satisfactory"):
        s.advise()
    retry = meter()
    with pytest.raises(ValueError):
        if monitor:
            s.monitor(follow, observe, retry)
        else:
            s.paired(measure=observe, ledger=retry)
    assert calls == 512 and retry.usage["evaluations"] == 0


def test_monitor_cannot_outlive_earlier_advice_approval_at_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    s.paired()
    bound = s.advise(grant=replace(s.grant("advise"), expires_at=NOW + 3))
    assert permission(bound)
    ledger = meter()

    def expire() -> None:
        if ledger.usage["evaluations"]:
            s.net.now = NOW + 3

    _on_refresh(s, monkeypatch, expire)
    result = s.monitor(batch("follow"), measure, ledger)
    assert result.status == "withdraw" and result.reasons == ("inactive",)
    assert result.observed.groups == ledger.usage["evaluations"] // 2 == 256
    assert ledger.usage["cost_usd"] == 5
    assert not permission(bound)
    assert s.agent.audit("routing")["monitors"][0]["impact"] == result.to_dict()
    with pytest.raises(PermissionError, match="withdrawn"):
        s.advise()


def test_monitor_replay_checks_withdrawal_after_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    s.paired()
    bound = s.advise()
    follow = batch("follow")
    recorded = s.monitor(follow, measure, meter())
    assert recorded.status == "retain" and permission(bound)
    _on_refresh(s, monkeypatch, lambda: s.agent.revoke("routing", reason="stop"))
    retry = meter()
    with pytest.raises(PermissionError, match="withdrawn"):
        s.monitor(follow, measure, retry)
    assert not permission(bound) and not retry.usage["evaluations"]
    assert s.agent.audit("routing")["monitors"][0]["impact"] == recorded.to_dict()


def test_review_sees_local_revocation_committed_during_registry_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Study(tmp_path)
    s.trial()
    _on_refresh(s, monkeypatch, lambda: s.journal.revoke("paired", reason="stop"))
    result = s.journal.review(s.net.other, s.host, s.settings, trial_id="paired")
    assert result.decision == "hold" and result.reasons == ("revoked",)
    assert s.journal.history()["paired"]["revoked"]


def test_replay_does_not_recreate_missing_trial_authority(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    previous = s.paired()
    bound = s.advise()
    assert permission(bound)
    with sqlite3.connect(s.path) as db:
        for table in ("discovery_events", "discovery_heads"):
            db.execute(f"DELETE FROM {table} WHERE stream='exchange_trial_grants'")
    assert not permission(bound)
    retry = meter()
    with pytest.raises(PermissionError, match="missing recipient trial grant"):
        s.paired(ledger=retry)
    audit = s.agent.audit("routing")
    assert audit["grant"] is None and audit["impact"] == previous.to_dict()
    assert not permission(bound) and not retry.usage["evaluations"]


@pytest.mark.parametrize("phase", ["approve", "lease"])
def test_local_veto_arriving_during_registry_refresh_blocks_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    s = Study(tmp_path)
    s.trial()
    if phase == "lease":
        s.approve()

    def veto() -> None:
        s.catalog.capture(
            kind="algorithm",
            family="routing",
            method="reuse",
            run_id="conflict",
            operations=("reuse",),
            gain=-0.1,
            cost=1,
            features={"batch": True},
            dependencies={"ranker": "v1"},
        )

    _on_refresh(s, monkeypatch, veto)
    if phase == "approve":
        with pytest.raises(PermissionError, match="contradicts"):
            s.approve()
        assert s.journal.history()["paired"]["approval"] is None
    else:
        assert not permission(s.bind())


def test_pending_monitor_blocks_an_in_flight_advice_renewal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    s.paired()
    bound = s.advise()
    approvals = s.agent.audit("routing")["approvals"]
    ledger = meter()
    lookups = 0

    def cancel(config: Mapping[str, Any], case: Case) -> Observation:
        ledger.cancel()
        return measure(config, case)

    def interrupt() -> None:
        nonlocal lookups
        lookups += 1
        # The first read opens the study. The second verifies the approval.
        if lookups == 2:
            with pytest.raises(Cancelled):
                s.monitor(batch("interrupted"), cancel, ledger)

    _on_refresh(s, monkeypatch, interrupt)
    with pytest.raises(PermissionError, match="satisfactory"):
        s.advise(grant=replace(s.grant("advise"), expires_at=NOW + 30))
    assert not permission(bound)
    assert s.agent.audit("routing")["approvals"] == approvals
    assert ledger.usage["evaluations"] == 512 and ledger.usage["cost_usd"] == 5


def test_withdrawal_on_final_observation_retains_costs_and_vetoes_transfer(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path, register=True)
    calls = 0

    def withdraw(config: Mapping[str, Any], case: Case) -> Observation:
        nonlocal calls
        calls += 1
        if calls == 512:
            s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="end of review")
        return measure(config, case)

    result = s.paired(measure=withdraw)
    assert result.status == "hold" and result.reasons == ("binding_changed",)
    assert result.observed.groups == 256
    assert calls == s.ledger.usage["evaluations"] == 512 and s.ledger.usage["cost_usd"] == 20
    audit = s.agent.audit("routing")
    assert audit["invalidations"] and audit["impact"] == result.to_dict()
    with pytest.raises(PermissionError, match="withdrawn"):
        s.advise()
