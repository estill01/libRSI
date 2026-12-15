"""A committed local stop applies at the next callback boundary, including across handles."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.bridge import Observation, Recipient
from librsi.exchange.recipient import Agent
from librsi.resources import Cancelled
from librsi.sessions import Case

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
