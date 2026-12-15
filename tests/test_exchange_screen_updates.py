"""Invalidate earlier advice on confirmed changes without trusting an unrelated lookup."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange.recipient import Agent
from librsi.exchange.registry import ExchangeError, Identity
from librsi.identity import digest
from librsi.sessions import Host

from .exchange_fixtures import NOW, evidence
from .test_exchange_bridge import permission
from .test_exchange_recipient import Workflow, proposal


def _live(s: Workflow) -> Host:
    assert s.paired().status == "eligible"
    bound = s.advise()
    assert permission(bound)
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    return bound


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("withdraw", "release_retired"),
        ("supersede", "release_changed"),
        ("report", "release_changed"),
        ("missing", "publication_changed"),
        ("revised", "publication_changed"),
        ("new_pin", "publication_changed"),
    ],
)
def test_confirmed_change_stops_older_leases_without_rewriting_the_trial(
    tmp_path: Path,
    change: str,
    reason: str,
) -> None:
    s = Workflow(tmp_path, register=True)
    old = _live(s)
    before = s.agent.audit("routing")
    incoming = replace(s.c, success_probability=0.5)
    if change == "withdraw":
        s.net.author.withdraw(s.root, reason="retired")
    elif change == "supersede":
        s.net.publish(replace(s.net.other.get(s.root).package, version=2))
    elif change == "report":
        s.net.other.replicate(s.root, evidence("loss", gain=-0.9), disclose=True)
    elif change == "missing":
        s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="retired")
    else:
        revision = replace(s.c.knowledge, version=2)
        s.net.author.submit_knowledge(revision, disclose=True)
        s.net.editor.review_knowledge(s.root, revision.root, approve=True, reason="correction")
        if change == "new_pin":
            incoming = replace(incoming, knowledge=revision, expected_root=revision.root)
    assert permission(old)
    update = s.screen("later", candidates=[incoming])
    assert update.action == "unchanged" and not permission(old)
    assert s.screen("later", candidates=[incoming]) == update
    after = s.agent.audit("routing")
    assert after["requires_publication"] is True
    assert "requests-v1" not in str(after) and "south" not in str(after)
    assert after["invalidations"] == [
        {"trial": before["trial_id"], "at": NOW, "reason": reason, "screen": update.root}
    ]
    assert {**after, "invalidations": []} == before
    assert s.ledger.usage["evaluations"] == 512 and not after["revocation"]


def test_a_missing_registered_graph_does_not_end_an_independent_local_graph_lease(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path)
    bound = _live(s)
    current = replace(s.c, registered=True)
    assert (
        "publication_unverified" in s.screen("registered", candidates=[current]).options[-1].reasons
    )
    assert permission(bound) and s.agent.audit("routing")["requires_publication"] is False
    s.net.author.withdraw(s.root, reason="retired")
    s.screen("withdrawn")
    assert not permission(bound)


@pytest.mark.parametrize(
    "state",
    [
        "unknown",
        "timeout",
        "graph_timeout",
        "changed_parent",
        "wrong",
        "sample",
        "membership",
        "no_identity",
    ],
)
def test_an_ambiguous_read_does_not_cancel_separate_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    s = Workflow(tmp_path, register=True)
    bound = _live(s)
    identity = s.net.other.identity()
    lookups = 0

    def identify() -> Identity:
        nonlocal lookups
        lookups += 1
        if state == "no_identity":
            raise NotImplementedError
        if state == "wrong":
            return replace(identity, registry=replace(identity.registry, id=digest("other")))
        if state == "sample":
            return replace(identity, registry=replace(identity.registry, sample=True))
        if state == "membership" and lookups > 1:
            assert identity.member
            return replace(identity, member=replace(identity.member, actor="another"))
        return identity

    original = s.net.other.get
    reads = 0

    def read(package: str) -> Any:
        nonlocal reads
        reads += 1
        if state == "unknown" or state == "changed_parent" and reads > 1:
            raise ExchangeError(404, "unknown")
        if state == "timeout":
            raise TimeoutError
        if state in ("graph_timeout", "changed_parent"):
            return original(package)
        raise ExchangeError(410, "retired")

    def graph(*args: Any, **kwargs: Any) -> Any:
        raise ExchangeError(503 if state == "graph_timeout" else 404, "missing")

    monkeypatch.setattr(s.net.other, "identity", identify)
    monkeypatch.setattr(s.net.other, "get", read)
    monkeypatch.setattr(s.net.other, "knowledge", graph)
    assert s.screen("ambiguous").action == "unchanged"
    if state == "changed_parent":
        assert reads == 2
    assert permission(bound) and not s.agent.audit("routing")["invalidations"]


def test_correction_is_scoped_to_exact_package_and_owner(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path, register=True)
    bound = _live(s)
    other = s.net.publish(
        replace(s.net.item, name="other", method="different", workload=s.settings.workload)
    )
    s.net.author.withdraw(other, reason="retired")
    s.screen("unrelated", candidates=[proposal(other)])
    assert permission(bound)
    spec = s.host.discovery
    assert spec
    east = Agent(s.path, profile="east", clock=lambda: s.net.now)
    host = replace(
        s.host, discovery=replace(spec, profile="east", catalog=Catalog(s.path, profile="east"))
    )
    s.net.author.withdraw(s.root, reason="retired")
    east.screen(
        s.net.other, host, s.settings, study_id="withdrawn", candidates=[s.c], policy=s.policy
    )
    assert permission(bound) and not s.agent.audit("routing")["invalidations"]
    s.screen("withdrawn")
    assert not permission(bound)


@pytest.mark.parametrize("earlier", [True, False])
def test_reply_cannot_retroactively_cancel_a_new_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, earlier: bool
) -> None:
    s = Workflow(tmp_path, register=True)
    s.paired()
    if earlier:
        s.advise()
    fresh = []
    get = s.net.other.get
    active = False

    def interleave(key: str) -> Any:
        nonlocal active
        if active:
            return get(key)
        active = True
        fresh.append(s.advise(grant=replace(s.grant("advise"), expires_at=NOW + 100)))
        raise ExchangeError(410, "earlier observation")

    monkeypatch.setattr(s.net.other, "get", interleave)
    s.screen("other")
    assert permission(fresh[0]) and not s.agent.audit("routing")["invalidations"]


def test_older_screen_requires_exact_candidate_to_establish_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append = Agent._append

    def earlier(owner: Agent, db: Any, stream: str, key: str, row: Any) -> None:
        old = dict(row)
        if stream == "exchange_screens":
            old.pop("requires_publication", None)
        append(owner, db, stream, key, old)

    with monkeypatch.context() as previous:
        previous.setattr(Agent, "_append", earlier)
        s = Workflow(tmp_path, register=True)
    bound = _live(s)
    assert "requires_publication" not in s.agent.audit("routing")
    s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="retired")
    s.screen("different", candidates=[replace(s.c, success_probability=0.5)])
    assert permission(bound)
    s.screen("same")
    assert not permission(bound)


def test_identity_and_public_lookups_do_not_reveal_earlier_local_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path, register=True, limit=6)
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    source = s.net.other
    for operation in ("identity", "get", "knowledge"):
        original = getattr(source, operation)

        def spy(*args: Any, fn: Any = original, name: str = operation, **kwargs: Any) -> Any:
            calls.append((name, args, kwargs))
            return fn(*args, **kwargs)

        monkeypatch.setattr(source, operation, spy)
    s.screen("before")
    first = list(calls)
    assert [call[0] for call in first] == ["identity", "get", "knowledge", "identity"]
    bound = _live(s)
    calls.clear()
    s.screen("after")
    assert permission(bound) and calls == first and "requests-v1" not in str(calls)
    calls.clear()
    s.screen("independent", candidates=[replace(s.c, registered=False)])
    assert [call[0] for call in calls] == ["identity", "get", "identity"]
    assert permission(bound)


def test_screen_and_invalidation_commit_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path, register=True)
    bound = _live(s)
    s.net.author.withdraw(s.root, reason="retired")
    append = s.agent._append
    events = []

    def fail(db: Any, stream: str, key: str, row: Any) -> None:
        events.append(stream)
        if stream == "exchange_screens":
            raise OSError("storage interrupted")
        append(db, stream, key, row)

    with monkeypatch.context() as unavailable:
        unavailable.setattr(s.agent, "_append", fail)
        with pytest.raises(OSError, match="storage interrupted"):
            s.screen("replacement")
    assert events == ["exchange_invalidations", "exchange_screens"]
    assert not s.agent.audit("routing")["invalidations"] and "replacement" not in s.agent.history()
    assert permission(bound)
    s.screen("replacement")
    assert not permission(bound)
