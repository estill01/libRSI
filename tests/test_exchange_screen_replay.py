"""A rejected replay may disable existing advice without replacing the historical decision."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.recipient import Agent
from librsi.exchange.registry import ExchangeError, Identity
from librsi.identity import digest
from librsi.sessions import Host

from .exchange_fixtures import NOW, evidence
from .test_exchange_bridge import permission
from .test_exchange_recipient import Workflow


def _live(s: Workflow) -> Host:
    assert s.paired().status == "eligible"
    original = s.advise()
    assert permission(original)
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    return original


def _replay(s: Workflow, **options: Any) -> None:
    with pytest.raises(ValueError, match="conflicting or retired screen"):
        s.screen("routing", **options)


@pytest.mark.parametrize(
    ("change", "reason", "status"),
    [
        ("retired", "release_retired", 410),
        ("superseded", "release_changed", None),
        ("adverse", "release_changed", None),
        ("missing", "publication_changed", 404),
        ("changed", "publication_changed", 409),
    ],
)
def test_a_rejected_exact_replay_records_one_correction_across_restarts(
    tmp_path: Path, change: str, reason: str, status: int | None
) -> None:
    s = Workflow(tmp_path, register=True, limit=1)
    original = _live(s)
    before = s.agent.audit("routing")
    if change == "retired":
        s.net.author.withdraw(s.root, reason="retired")
    elif change == "superseded":
        s.net.publish(replace(s.net.other.get(s.root).package, version=2))
    elif change == "adverse":
        s.net.other.replicate(s.root, evidence("lost", gain=-0.4), disclose=True)
    elif change == "missing":
        s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="removed")
    else:
        revision = replace(s.c.knowledge, version=2)
        s.net.author.submit_knowledge(revision, disclose=True)
        s.net.editor.review_knowledge(s.root, revision.root, approve=True, reason="correction")
    _replay(s)
    assert not permission(original)
    s.net.now += 1
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    _replay(s)
    after = s.agent.audit("routing")
    assert s.agent.history() == {"routing": s.d} and {**after, "invalidations": []} == before
    (event,) = after["invalidations"]
    assert event["reason"] == reason and event["trial"] == before["trial_id"] and event["at"] == NOW
    proof = event["replay"]
    assert proof["decision"] == s.d.root and proof["request"] == s.d.request
    assert proof["approval"] == digest(before["approvals"][0]) and proof["status"] == status
    assert proof["attempt"] != s.d.root and "requests-v1" not in str(proof)
    if change in {"missing", "changed"}:
        assert proof["rejected_pin"] == s.c.expected_root
    elif change == "retired":
        assert proof["release"] is None
    else:
        assert proof["release"] == digest(s.net.other.get(s.root).to_dict())
    assert s.ledger.usage["evaluations"] == 512


def test_conflicting_input_and_retired_request_have_no_refresh_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = Workflow(tmp_path, register=True)
    original = _live(s)
    s.net.author.withdraw(s.root, reason="retired")

    def unexpected(*args: Any, **kwargs: Any) -> None:
        pytest.fail("ineligible replay consulted the source")

    monkeypatch.setattr(s.net.other, "get", unexpected)
    monkeypatch.setattr(s.net.other, "identity", unexpected)
    _replay(s, candidates=[replace(s.c, access_usd=0)])
    _replay(s, candidates=[replace(s.c, registered=False)])
    _replay(s, policy=replace(s.policy, max_screens=10))
    assert permission(original)
    s.agent.revoke("routing", reason="owner stopped")
    _replay(s)
    assert not permission(original) and not s.agent.audit("routing")["invalidations"]


@pytest.mark.parametrize("case", ["unknown", "identity", "unconfirmed", "timeout"])
def test_unconfirmed_changes_cannot_use_replay_to_cancel_active_advice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    s = Workflow(tmp_path, register=True)
    original = _live(s)
    who = s.net.other.identity()
    checks = 0

    def identify() -> Identity:
        nonlocal checks
        checks += 1
        if case == "identity" and checks > 1:
            return replace(who, registry=replace(who.registry, id=digest("different")))
        return who

    get = s.net.other.get
    calls = 0

    def lookup(key: str) -> Any:
        nonlocal calls
        calls += 1
        if case == "unconfirmed" and calls == 1:
            return get(key)
        if case == "timeout":
            raise TimeoutError
        raise ExchangeError(410 if case == "identity" else 404, "unavailable")

    s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="retired")
    monkeypatch.setattr(s.net.other, "identity", identify)
    monkeypatch.setattr(s.net.other, "get", lookup)
    _replay(s)
    assert permission(original) and not s.agent.audit("routing")["invalidations"]


def test_replaying_another_screen_has_no_power_over_a_separate_study(tmp_path: Path) -> None:
    s = Workflow(tmp_path, register=True)
    original = _live(s)
    assert s.screen("other").action == "unchanged"
    s.net.author.withdraw(s.root, reason="retired")
    with pytest.raises(ValueError, match="conflicting or retired"):
        s.screen("other")
    assert permission(original) and not s.agent.audit("routing")["invalidations"]
    _replay(s)
    assert not permission(original)


def test_local_graph_remains_independent_on_exact_replay(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    original = _live(s)
    assert s.screen("routing") == s.d and permission(original)
    _replay(s, candidates=[replace(s.c, registered=True)])
    assert not s.agent.audit("routing")["invalidations"] and permission(original)
    s.net.author.withdraw(s.root, reason="retired")
    _replay(s)
    assert not permission(original)


def test_an_identical_failure_after_an_actual_rebind_stops_only_the_new_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path, register=True)
    first = _live(s)

    def gone(*args: Any, **kwargs: Any) -> None:
        raise ExchangeError(410, "offline snapshot says retired")

    with monkeypatch.context() as source:
        source.setattr(s.net.other, "get", gone)
        _replay(s)
        _replay(s)
    assert not permission(first)
    rebound = s.advise()
    assert permission(rebound) and not permission(first)
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    with monkeypatch.context() as source:
        source.setattr(s.net.other, "get", gone)
        _replay(s)
        _replay(s)
    assert not permission(rebound)
    audit = s.agent.audit("routing")
    assert len(audit["approvals"]) == 1 and not audit["revocation"]
    a, b = audit["invalidations"]
    assert a["replay"]["after"] is None and b["replay"]["after"] == a["replay"]["id"]
    assert permission(s.advise()) and not permission(first) and not permission(rebound)


@pytest.mark.parametrize("same_approval", [True, False])
def test_new_lease_during_read_cannot_be_cancelled_by_older_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, same_approval: bool
) -> None:
    s = Workflow(tmp_path, register=True)
    old = _live(s)
    get = s.net.other.get
    new = []
    started = False
    grant = s.grant("advise")
    if same_approval:
        # The original approval is still current, but its lease was stopped.
        with monkeypatch.context() as revoked:

            def retire(key: str) -> Any:
                raise ExchangeError(410, "retired")

            revoked.setattr(s.net.other, "get", retire)
            _replay(s)
        assert not permission(old)
    else:
        grant = replace(grant, expires_at=NOW + 90)
    before = s.agent.audit("routing")["invalidations"]

    def lookup(package: str) -> Any:
        nonlocal started
        if started:
            return get(package)
        started = True
        new.append(s.advise(grant=grant))
        # A distinct correction cannot be deduplicated against the earlier one.
        if same_approval:
            s.net.other.replicate(s.root, evidence("loss", gain=-0.4), disclose=True)
            return get(package)
        raise ExchangeError(410, "earlier reply")

    monkeypatch.setattr(s.net.other, "get", lookup)
    _replay(s)
    assert not permission(old) and permission(new[0])
    assert s.agent.audit("routing")["invalidations"] == before
    if same_approval:
        _replay(s)
        assert not permission(new[0])


@pytest.mark.parametrize("stop", ["revoke", "expire"])
def test_approval_must_remain_active_throughout_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: str
) -> None:
    s = Workflow(tmp_path, register=True)
    bound = _live(s)

    def retire(key: str) -> Any:
        if stop == "revoke":
            s.agent.revoke("routing", reason="owner stopped during lookup")
        else:
            s.net.now = s.grant("advise").expires_at
        raise ExchangeError(410, "retired")

    monkeypatch.setattr(s.net.other, "get", retire)
    _replay(s)
    assert not permission(bound)
    assert s.agent.history() == {"routing": s.d} and not s.agent.audit("routing")["invalidations"]
