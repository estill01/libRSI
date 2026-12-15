"""A screened trial's v1 aggregate and approval are evidence for its Agent only."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange import Observation, Recipient
from librsi.identity import digest
from librsi.resources import Cancelled
from librsi.sessions import Case, Request, Sessions

from .test_exchange_bridge import Study, meter, permission
from .test_exchange_recipient import Workflow, batch, measure


def test_raw_trial_cannot_claim_a_screened_id_before_its_grant_or_upgrade_its_result(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path)
    key = s.agent.audit("routing")["trial_id"]
    calls = []

    def observe(config: Mapping[str, Any], case: Case) -> Observation:
        calls.append(case)
        return measure(config, case)

    with pytest.raises(PermissionError, match="Agent"):
        s.trial(trial_id=key, panel=batch("first"), measure=observe)
    assert not calls and not s.journal.history()
    assert s.ledger.usage["evaluations"] == s.ledger.usage["cost_usd"] == 0
    impact = s.paired()
    assert impact.status == "eligible"
    with pytest.raises(PermissionError, match="Agent"):
        s.approve(trial_id=key)
    assert not s.agent.audit("routing")["approvals"]
    # Retain readback and idempotent replay without new calls or authorization.
    assert s.journal.history()[key]["result"] == impact.observed.to_dict()
    assert s.trial(trial_id=key, panel=batch("first"), measure=observe) == impact.observed
    assert not calls
    assert permission(s.advise())


@pytest.mark.parametrize("cause", ["pending_monitor", "withdrawn_knowledge", "expired_grant"])
def test_direct_rebinding_cannot_restore_a_suspended_agent_route(
    tmp_path: Path, cause: str
) -> None:
    s = Workflow(tmp_path, register=True)
    assert s.paired().status == "eligible"
    bound = s.advise()
    assert permission(bound)
    assert bound.discovery and bound.discovery.advice
    approval = bound.discovery.advice.root
    if cause == "pending_monitor":
        ledger = meter()

        def cancel(config: Mapping[str, Any], case: Case) -> Observation:
            ledger.cancel()
            return measure(config, case)

        with pytest.raises(Cancelled):
            s.monitor(batch("watch"), cancel, ledger)
        assert ledger.usage["evaluations"] == 512
        assert s.agent.audit("routing")["monitors"][0]["impact"] is None
    elif cause == "withdrawn_knowledge":
        s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="No further use")
    else:
        s.net.now += 121
    with pytest.raises(PermissionError):
        s.advise()
    assert not permission(bound)
    key = s.agent.audit("routing")["trial_id"]
    with Recipient(s.path, profile="west", clock=lambda: s.net.now) as direct:
        assert direct.history()[key]["approval"] is not None
        with pytest.raises(PermissionError, match="Agent"):
            direct.approve(*s.args, trial_id=key, expires_at=s.net.now + 60)
        for pin in (None, approval):
            with pytest.raises(PermissionError, match="Agent"):
                direct.bind(*s.args, trial_id=key, approval_id=pin)
    assert len(s.agent.audit("routing")["approvals"]) == 1
    with Sessions(tmp_path / "fallback", bound) as sessions:
        assert sessions.start("check", Request())["rounds"][0]["method"] == "current"


def test_missing_original_grant_blocks_both_lease_paths(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    assert s.paired().status == "eligible"
    bound = s.advise()
    key = s.agent.audit("routing")["trial_id"]
    with sqlite3.connect(s.path) as db:
        for table in ("discovery_events", "discovery_heads"):
            db.execute(f"DELETE FROM {table} WHERE stream='exchange_trial_grants'")
    assert not permission(bound)
    ledger = meter()
    with pytest.raises(PermissionError, match="missing recipient trial grant"):
        s.monitor(batch("never"), measure, ledger)
    assert ledger.usage["evaluations"] == 0
    with pytest.raises(PermissionError, match="missing recipient trial grant"):
        s.advise()
    with pytest.raises(PermissionError, match="Agent"):
        s.journal.bind(*s.args, trial_id=key)


def test_standalone_recipient_still_supports_digest_ids_and_revocation(tmp_path: Path) -> None:
    s = Study(tmp_path)
    key = digest("standalone")
    result = s.trial(trial_id=key)
    approval = s.approve(trial_id=key)
    args = s.net.other, s.host, s.settings
    bound = s.journal.bind(*args, trial_id=key, approval_id=approval)
    assert permission(bound)
    s.journal.revoke(key, reason="Stopped")
    assert not permission(bound)
    assert s.trial(trial_id=key) == result
    assert s.journal.history()[key]["revoked"]
