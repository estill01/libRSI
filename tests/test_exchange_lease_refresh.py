"""An authenticated same-study refresh cannot leave older leases alive after a failure."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.recipient import Agent, workflow
from librsi.identity import digest
from librsi.resources import Cancelled

from .exchange_fixtures import NOW
from .test_exchange_bridge import meter, permission
from .test_exchange_recipient import Workflow, batch, measure


def _reopen(s: Workflow) -> None:
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)


@pytest.mark.parametrize(
    ("read", "stage", "error"),
    [
        ("get", 1, sqlite3.OperationalError),
        ("knowledge", 2, sqlite3.DatabaseError),
        ("get", 3, sqlite3.OperationalError),
        ("knowledge", 1, RuntimeError),
        ("get", 2, Cancelled),
    ],
)
def test_registry_failure_disables_older_leases_until_a_successful_new_bind(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    read: str,
    stage: int,
    error: type[Exception],
) -> None:
    s = Workflow(tmp_path, register=True)
    trial = s.paired()
    first = s.advise()
    second = s.advise()
    assert permission(first) and permission(second)
    _reopen(s)
    original = getattr(s.net.other, read)
    calls = 0

    def interrupt(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == stage:
            raise error("source interrupted")
        return original(*args, **kwargs)

    with monkeypatch.context() as offline:
        offline.setattr(s.net.other, read, interrupt)
        if stage == 3:
            # v1 keeps an inactive host to support replay when its final check fails.
            assert not permission(s.advise())
        else:
            expected = PermissionError if issubclass(error, sqlite3.Error) else error
            with pytest.raises(expected):
                s.advise()
    _reopen(s)
    assert calls == stage
    assert not permission(first) and not permission(second)
    audit = s.agent.audit("routing")
    assert len(audit["invalidations"]) == 1 and audit["revocation"] is None
    assert audit["impact"] == trial.to_dict() and s.ledger.usage["evaluations"] == 512
    assert permission(s.advise()) and not permission(first) and not permission(second)


@pytest.mark.parametrize("phase", ["facts", "candidate", "receipt", "clock"])
def test_local_refresh_failure_disables_the_lease_even_after_facts_recover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    s = Workflow(tmp_path, register=True)
    s.paired()
    old = s.advise()
    _reopen(s)

    def bad(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("cannot read local data")

    def failed_clock() -> Any:
        s.agent.clock = bad
        return s.c

    with monkeypatch.context() as patch:
        if phase == "receipt":
            patch.setattr(workflow, "evaluate", bad)
        current = {
            "facts": bad,
            "candidate": lambda: replace(s.c, facts={}),
            "receipt": lambda: s.c,
            "clock": failed_clock,
        }[phase]
        with pytest.raises(PermissionError if phase == "candidate" else RuntimeError):
            s.advise(current=current)
    _reopen(s)
    assert not permission(old)
    audit = s.agent.audit("routing")
    assert len(audit["invalidations"]) == 1
    if phase == "clock":
        assert audit["invalidations"][0]["at"] is None
    assert permission(s.advise()) and not permission(old)


def test_rejected_authority_cannot_read_context_or_invalidate_a_lease(tmp_path: Path) -> None:
    s = Workflow(tmp_path, register=True)
    s.paired()
    old = s.advise()
    grant = s.grant("advise")
    _reopen(s)
    for other in [
        s.grant("trial", batch("first")),
        replace(grant, decision=digest("other")),
        replace(grant, expires_at=NOW),
    ]:
        with pytest.raises(PermissionError):
            s.advise(grant=other, current=lambda: pytest.fail("no grant for context access"))
    assert permission(old) and not s.agent.audit("routing")["invalidations"]


def test_database_failure_at_final_monitor_read_preserves_the_charged_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path, register=True)
    s.paired()
    old = s.advise()
    _reopen(s)
    original = s.net.other.get
    calls = 0

    def failed(package: str) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise sqlite3.OperationalError("registry unavailable at final read")
        return original(package)

    monkeypatch.setattr(s.net.other, "get", failed)
    ledger = meter()
    result = s.monitor(batch("next"), measure, ledger)
    assert result.status == "withdraw" and result.reasons == ("binding_changed",)
    assert (
        not permission(old) and ledger.usage["evaluations"] == 512 and ledger.usage["cost_usd"] == 5
    )
    audit = s.agent.audit("routing")
    assert len(audit["invalidations"]) == 1 and audit["monitors"][0]["impact"] == result.to_dict()
