"""A receiving host polls bounded pages without sharing its private policy."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from examples.portable_knowledge import screen
from librsi.exchange import Client, ExchangeError, Registry
from librsi.exchange.api import create_app
from librsi.exchange.contracts import Release
from librsi.exchange.portable import Publication
from librsi.exchange.registry import Batch, Identity
from librsi.exchange.watch import Poll, Watch

from .exchange_fixtures import DESTINATION, NOW, Network, evidence, profile, workload
from .test_exchange_http import _serve


class Source:
    """Expose and record just the operations a watch should request."""

    def __init__(self, net: Network) -> None:
        self.reader = net.db.connect(net.reader)
        self.pages: list[tuple[str, int | None, int]] = []
        self.graphs: list[str] = []
        self.lookups: list[str] = []
        self.blocked: int | None = None
        self.page: Batch | None = None

    def identity(self) -> Identity:
        return self.reader.identity()

    def evidence(self, family: str, *, before: int | None, limit: int) -> Batch:
        self.pages.append((family, before, limit))
        return self.page or self.reader.evidence(family, before=before, limit=limit)

    def get(self, root: str) -> Release:
        self.lookups.append(root)
        if self.blocked:
            raise ExchangeError(self.blocked, "private error message")
        return self.reader.get(root)

    def knowledge(self, package: str) -> Publication:
        self.graphs.append(package)
        return self.reader.knowledge(package)


def _watch(path: Path, net: Network) -> Watch:
    return Watch.create(
        path / "local.db",
        profile=profile(),
        destination=net.db.info.destination,
        clock=lambda: net.now,
    )


def test_private_subscription_reopens_deduplicates_and_prunes_only_acknowledged(
    tmp_path: Path,
) -> None:
    net = Network(tmp_path)
    private = profile(workload=workload(features={"batch": True, "extra": "private-label"}))
    other = net.publish(replace(net.item, name="excluded", method="excluded"))
    root = net.publish()
    source = Source(net)
    path = tmp_path / "private" / "local.db"
    watch = Watch.create(
        path, destination=net.db.info.destination, profile=private, clock=lambda: net.now
    )
    assert not source.pages
    assert watch.poll(source) == Poll("complete", None, 2, 1)
    assert source.pages == [("routing", None, 12)]
    assert source.graphs == [root, other]
    (event,) = watch.pending()
    assert event.causes == ("new",) and event.package == root
    assert event.before is None and event.after and event.after.decision == "trial"
    assert not (path.stat().st_mode & 0o077)
    assert (
        b"private-label" not in path.read_bytes() and net.reader.encode() not in path.read_bytes()
    )
    with pytest.raises(FileExistsError):
        Watch.create(path, destination=net.db.info.destination, profile=private)
    with pytest.raises(ValueError):
        Watch(path, destination=DESTINATION, profile=private)
    with pytest.raises(ValueError):
        Watch(path, destination=net.db.info.destination, profile=profile())
    current = Watch(
        path, destination=net.db.info.destination, profile=private, clock=lambda: net.now
    )
    assert current.poll(source).enqueued == 0
    assert current.prune(before=NOW + 10) == 0
    assert current.pending() == (event,)
    assert current.acknowledge(event.id)
    assert not watch.acknowledge(event.id) and not current.pending()
    assert current.prune(before=NOW) == 0
    assert current.prune(before=NOW + 1) == 1
    assert not watch.acknowledge(event.id)
    assert current.poll(source).enqueued == 0


def test_partial_pages_and_unavailable_lookups_never_imply_retirement(tmp_path: Path) -> None:
    net = Network(tmp_path)
    first = net.publish()
    second = net.publish(replace(net.item, name="another"))
    source = Source(net)
    watch = _watch(tmp_path, net)
    assert watch.poll(source, limit=1) == Poll("incomplete", "page", 1, 1)
    source.blocked = 503
    assert watch.poll(source, limit=1) == Poll("unavailable", "source")
    assert len(watch.pending()) == 1
    cursor = source.pages[-1][1]
    assert cursor is not None
    resumed = Watch(
        tmp_path / "local.db",
        destination=net.db.info.destination,
        profile=profile(),
        clock=lambda: net.now,
    )
    source.blocked = None
    assert resumed.poll(source, limit=1) == Poll("complete", None, 1, 1)
    assert source.pages[-1][1] == cursor
    assert [event.package for event in watch.pending()] == [second, first]
    assert watch.poll(source, limit=1) == Poll("incomplete", "page", 1, 0)
    assert watch.poll(source, limit=1) == Poll("complete", None, 1, 0)
    net.author.withdraw(first, reason="Invalidated")
    assert watch.poll(source, limit=1) == Poll("incomplete", "verify", 1, 0)
    source.blocked = 404
    assert resumed.poll(source, limit=1) == Poll("unavailable", "source")
    assert len(watch.pending()) == 2
    source.blocked = None
    assert resumed.poll(source, limit=1) == Poll("complete", None, 1, 1)
    retired = resumed.pending()[-1]
    assert retired.package == first and retired.before and retired.after is None
    assert retired.causes == ("withdrawn",)
    assert watch.poll(source).enqueued == 0


def test_version_expiry_and_local_policy_age_are_distinct(tmp_path: Path) -> None:
    net = Network(tmp_path)
    watch = Watch.create(
        tmp_path / "short.db",
        destination=net.db.info.destination,
        profile=profile(max_age_days=1),
        clock=lambda: net.now,
    )
    root = net.publish()
    watch.poll(net.other)
    new = net.publish(replace(net.item, version=2, expires_at=NOW + 90000))
    assert watch.poll(net.other) == Poll("incomplete", "verify", 1, 1)
    assert watch.pending()[-1].causes == ("updated",)
    updated = watch.pending()[-1]
    assert updated.package == new and updated.before and updated.before.package == root
    assert watch.poll(net.other).enqueued == 1
    retired = watch.pending()[-1]
    assert retired.package == root and retired.causes == ("superseded",)
    net.now = NOW + 86401
    assert watch.poll(net.other).enqueued == 1
    aged = watch.pending()[-1]
    assert aged.causes == ("eligibility",) and aged.after and "age" in aged.after.reasons
    net.now = NOW
    assert watch.poll(net.other) == Poll("unavailable", "clock")
    net.now = NOW + 90000
    assert watch.poll(net.other).reason == "verify"
    assert watch.poll(net.other).enqueued == 1
    assert watch.pending()[-1].causes == ("expired",)
    assert watch.poll(net.other).enqueued == 0


def test_report_changes_and_revocation_survive_restart(tmp_path: Path) -> None:
    net = Network(tmp_path)
    root = net.publish()
    watch = Watch.create(
        tmp_path / "strict.db",
        destination=net.db.info.destination,
        profile=profile(min_replications=1),
        clock=lambda: net.now,
    )
    assert watch.poll(net.other).enqueued == 0
    net.other.replicate(root, evidence("replica"), disclose=True)
    assert watch.poll(net.other).enqueued == 1
    (new,) = watch.pending()
    assert new.causes == ("new", "evidence", "eligibility")
    assert new.after and new.after.decision == "trial"
    net.other.retract(root, actor="south", reason="Bad groups")
    resumed = Watch(
        tmp_path / "strict.db",
        destination=net.db.info.destination,
        profile=profile(min_replications=1),
        clock=lambda: net.now,
    )
    assert resumed.poll(net.other).enqueued == 1
    revocation = resumed.pending()[-1]
    assert revocation.causes == ("evidence", "revoked", "eligibility")
    assert (
        revocation.after and revocation.after.retracted == 1 and revocation.after.decision == "hold"
    )
    assert revocation.before == new.after and revocation.id != new.id
    assert watch.poll(net.other).enqueued == 0


def test_loopback_client_follows_reviewed_graph_updates_without_facts(tmp_path: Path) -> None:
    net = Network(tmp_path)
    watch = _watch(tmp_path, net)
    root = net.publish()
    graph = screen(root)
    with _serve(create_app(net.db)) as origin:
        source = Client(origin, token=net.reader, destination=net.db.info.destination)
        assert watch.poll(source).enqueued == 1
        for version in (1, 2):
            graph = replace(graph, version=version)
            net.author.submit_knowledge(graph, disclose=True)
            assert watch.poll(source).enqueued == 0
            net.editor.review_knowledge(root, graph.root, approve=True, reason="Checked")
            assert watch.poll(source).enqueued == 1
            change = watch.pending()[-1]
            assert (
                change.causes == ("knowledge",)
                and change.after
                and change.after.knowledge == graph.root
            )
        net.author.withdraw_knowledge(root, graph.root, reason="Changed meaning")
        assert watch.poll(source).enqueued == 1
        removed = watch.pending()[-1]
        assert removed.before and removed.before.knowledge == graph.root
        assert removed.after and removed.after.knowledge is None
        net.db.revoke("reviewer")
        assert watch.poll(source) == Poll("unavailable", "membership")
        assert len(watch.pending()) == 4


def test_wrong_or_changing_registry_and_repeated_pages_do_not_advance(tmp_path: Path) -> None:
    net = Network(tmp_path)
    root = net.publish()
    watch = _watch(tmp_path, net)
    source = Source(net)
    wrong = Watch.create(
        tmp_path / "wrong.db", destination=DESTINATION, profile=profile(), clock=lambda: net.now
    )
    assert wrong.poll(source) == Poll("unavailable", "registry") and not source.pages
    sample = Registry.create(tmp_path / "sample.db", name="Demo", public_read=True, sample=True)
    disabled = Watch.create(
        tmp_path / "sample-watch.db", destination=sample.info.destination, profile=profile()
    )
    assert disabled.poll(sample.connect()) == Poll("unavailable", "registry")
    item = net.other.get(root)
    source.page = Batch((item,), before=10)
    assert watch.poll(source).enqueued == 1
    assert watch.poll(source) == Poll("unavailable", "page")
    source.page = Batch((item,), before=None)
    assert watch.poll(source) == Poll("unavailable", "page")
    source.page = Batch((), before=None)
    assert watch.poll(source).status == "complete"
    assert len(watch.pending()) == 1


def test_late_poll_cannot_overwrite_newer_state_or_resurrect_cancelled_queue(
    tmp_path: Path,
) -> None:
    net = Network(tmp_path)
    net.publish()
    watch = _watch(tmp_path, net)
    peer = Watch(
        tmp_path / "local.db",
        destination=net.db.info.destination,
        profile=profile(),
        clock=lambda: net.now,
    )

    class Racing(Source):
        def evidence(self, family: str, *, before: int | None, limit: int) -> Batch:
            assert peer.poll(net.other).enqueued == 1
            return super().evidence(family, before=before, limit=limit)

    assert watch.poll(Racing(net)) == Poll("incomplete", "concurrent")
    assert len(watch.pending()) == 1

    class Cancelling(Source):
        def evidence(self, family: str, *, before: int | None, limit: int) -> Batch:
            peer.cancel()
            return super().evidence(family, before=before, limit=limit)

    interrupt = Cancelling(net)
    assert watch.poll(interrupt) == Poll("cancelled")
    assert not interrupt.graphs and not interrupt.lookups
    net.db.revoke("reviewer")
    assert watch.poll(Source(net)) == Poll("cancelled")
    assert len(peer.pending()) == 1
    watch.cancel(purge=True)
    assert not peer.pending()
    with pytest.raises(ValueError):
        peer.cancel(purge=1)  # type: ignore[arg-type]


def test_changed_identity_and_racing_evidence_discard_the_whole_page(tmp_path: Path) -> None:
    net = Network(tmp_path)
    root = net.publish()
    graph = screen(root)
    net.author.submit_knowledge(graph, disclose=True)
    net.editor.review_knowledge(root, graph.root, approve=True, reason="Ready")
    watch = _watch(tmp_path, net)

    class Switched(Source):
        def identity(self) -> Identity:
            return net.author.identity() if self.pages else self.reader.identity()

    assert watch.poll(Switched(net)) == Poll("unavailable", "registry")
    assert not watch.pending()
    assert watch.poll(net.other).enqueued == 1
    published = net.other.knowledge(root)
    net.other.replicate(root, evidence("later", gain=-0.1), disclose=True)

    class Stale(Source):
        def knowledge(self, package: str) -> Publication:
            return published

    assert watch.poll(Stale(net)) == Poll("unavailable", "source")
    assert len(watch.pending()) == 1
    assert watch.poll(net.other).enqueued == 1
    event = watch.pending()[-1]
    assert event.causes == ("evidence", "eligibility")
    assert event.after and "nonpositive_gain" in event.after.reasons


def test_rescan_keeps_unverified_history_and_finds_new_items(tmp_path: Path) -> None:
    net = Network(tmp_path)
    old = net.publish()
    watch = _watch(tmp_path, net)
    watch.poll(net.other)
    net.author.withdraw(old, reason="Retire")

    class Hidden(Source):
        def get(self, root: str) -> Release:
            if root == old:
                raise ExchangeError(404, "Hidden")
            return super().get(root)

    uncertain = Hidden(net)
    assert watch.poll(uncertain).reason == "verify"
    assert watch.poll(uncertain).status == "unavailable"
    new = net.publish(replace(net.item, name="replacement"))
    assert watch.rescan()
    assert watch.poll(uncertain) == Poll("incomplete", "verify", 1, 1)
    assert [e.package for e in watch.pending()] == [old, new]
    assert watch.poll(net.other) == Poll("complete", None, 1, 1)
    assert watch.pending()[-1].causes == ("withdrawn",)
    watch.cancel()
    assert not watch.rescan() and watch.poll(net.other).status == "cancelled"
