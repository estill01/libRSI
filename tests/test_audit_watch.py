"""Local watch failures must never become queued facts or silent acknowledgements."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from librsi.exchange import watch as storage
from librsi.exchange.watch import Poll, Watch, WatchIntegrityError

from .exchange_fixtures import NOW, Network, evidence, profile
from .test_exchange_watch import Source


def _open(path, net, *, create=False, clock=None):
    constructor = Watch.create if create else Watch
    return constructor(
        path,
        destination=net.db.info.destination,
        profile=profile(),
        clock=clock or (lambda: net.now),
    )


def _state(path):
    with closing(sqlite3.connect(path)) as db:
        return tuple(
            db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
            for table in ("watch_v1", "active", "changes")
        )


class NoAccess(Source):
    def identity(self):
        pytest.fail("corrupt local state must stop the poll before registry access")


@pytest.mark.parametrize(
    "edit",
    (
        "DELETE FROM active",
        "UPDATE active SET announced=0",
        "UPDATE active SET seen=seen+1",
        "UPDATE active SET series=package",
        "UPDATE active SET document=replace(document,'trial','hold')",
        "DELETE FROM changes",
        "UPDATE changes SET acknowledged=1",
        "UPDATE changes SET document=replace(document,id,lower(hex(randomblob(32))))",
        "UPDATE watch_v1 SET generation=generation+1",
        "DROP TRIGGER watch_active_DELETE",
    ),
)
def test_untracked_edit_stops_delivery_and_poll_before_any_request(tmp_path, edit):
    net = Network(tmp_path)
    net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    assert watch.poll(net.other).enqueued == 1
    (event,) = watch.pending()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(edit)
    damaged = _state(path)
    with pytest.raises(WatchIntegrityError):
        watch.poll(NoAccess(net))
    with pytest.raises(WatchIntegrityError):
        watch.pending()
    with pytest.raises(WatchIntegrityError):
        watch.acknowledge(event.id)
    with pytest.raises(WatchIntegrityError):
        watch.prune(before=NOW + 1)
    with pytest.raises(WatchIntegrityError):
        _open(path, net)
    assert _state(path) == damaged


def _corrupt_payload(path, sql, args=()):
    # Model damage to just the stored row, with commit metadata still intact.
    with closing(sqlite3.connect(path)) as db, db:
        marker = db.execute("SELECT * FROM watch_guard").fetchone()
        assert db.execute(sql, args).rowcount == 1
        db.execute("INSERT INTO watch_guard VALUES (?,?)", marker)


def test_changed_event_id_and_document_cannot_be_delivered_or_acknowledged(tmp_path):
    net = Network(tmp_path)
    net.publish()
    net.publish(replace(net.item, name="newer"))
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    assert watch.poll(net.other).enqueued == 2
    first, old = watch.pending()
    substitute = "1" * 64
    _corrupt_payload(
        path,
        "UPDATE changes SET document=replace(document,id,?), id=? WHERE id=?",
        (substitute, substitute, old.id),
    )
    intact_prefix = watch.pending(limit=1)
    assert intact_prefix == (first,)
    damaged = _state(path)
    with pytest.raises(WatchIntegrityError, match="watch change"):
        watch.pending(limit=2)
    with pytest.raises(WatchIntegrityError, match="watch change"):
        watch.acknowledge(substitute)
    assert _state(path) == damaged


def test_prune_refuses_the_entire_batch_when_one_acknowledged_event_changed(tmp_path):
    net = Network(tmp_path)
    net.publish()
    net.publish(replace(net.item, name="other"))
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    watch.poll(net.other)
    first, last = watch.pending()
    assert watch.acknowledge(first.id) and watch.acknowledge(last.id)
    _corrupt_payload(path, "UPDATE changes SET document='{}' WHERE id=?", (last.id,))
    damaged = _state(path)
    with pytest.raises(WatchIntegrityError, match="watch change"):
        watch.prune(before=NOW + 1)
    assert _state(path) == damaged


def test_missing_release_cannot_be_retired_from_an_altered_snapshot(tmp_path):
    net = Network(tmp_path)
    root = net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    watch.poll(net.other)
    net.author.withdraw(root, reason="Withdrawn")
    assert watch.poll(net.other) == Poll("incomplete", "verify")
    _corrupt_payload(
        path,
        "UPDATE active SET document=replace(document,?,?)",
        (str(net.item.expires_at), str(NOW)),
    )
    damaged = _state(path)
    with pytest.raises(WatchIntegrityError, match="active watch record"):
        watch.poll(NoAccess(net))
    assert _state(path) == damaged
    assert [event.causes for event in watch.pending()] == [("new",)]


def test_corruption_during_network_io_cannot_commit_or_restart_a_page(tmp_path):
    net = Network(tmp_path)
    net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    watch.poll(net.other)
    original = _state(path)

    class DamagingSource(Source):
        def evidence(self, family, *, before, limit):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("DELETE FROM active")
            return super().evidence(family, before=before, limit=limit)

    source = DamagingSource(net)
    with pytest.raises(WatchIntegrityError):
        watch.poll(source)
    assert not source.graphs and not source.lookups
    meta, active, pending = _state(path)
    assert not active and meta == original[0] and pending == original[2]


def test_clock_disagreement_and_rollback_preserve_last_confirmed_observation(tmp_path):
    net = Network(tmp_path)
    net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    assert watch.poll(net.other).enqueued == 1
    (event,) = watch.pending()
    confirmed = _state(path)
    for value in (NOW - 1, True, float("inf"), float("nan")):
        bad = _open(path, net, clock=lambda n=value: n)
        assert bad.poll(NoAccess(net)) == Poll("unavailable", "clock")
        with pytest.raises(ValueError, match="clock"):
            bad.acknowledge(event.id)
        assert _state(path) == confirmed
    for samples in ((net.item.expires_at,), (NOW + 1, NOW), (NOW, net.item.expires_at)):
        changing = _open(path, net, clock=iter(samples).__next__)
        assert changing.poll(net.other) == Poll("unavailable", "clock")
        assert _state(path) == confirmed
    assert watch.poll(net.other).enqueued == 0
    assert watch.pending() == (event,)


def test_wait_for_clock_to_reach_new_evidence_before_assessing_it(tmp_path):
    net = Network(tmp_path)
    root = net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True, clock=lambda: NOW)
    watch.poll(net.other)
    net.now += 10
    net.other.replicate(root, evidence("late"), disclose=True)
    earlier = _state(path)
    assert watch.poll(net.other) == Poll("unavailable", "clock")
    assert _state(path) == earlier
    caught_up = _open(path, net)
    assert caught_up.poll(net.other).enqueued == 1
    assert caught_up.pending()[-1].causes == ("evidence",)


def test_acknowledgement_while_polling_preserves_the_newer_clock(tmp_path):
    net = Network(tmp_path)
    net.publish()
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    watch.poll(net.other)
    (event,) = watch.pending()
    peer = _open(path, net)

    class Acknowledging(Source):
        def evidence(self, family, *, before, limit):
            net.now += 1
            assert peer.acknowledge(event.id)
            return super().evidence(family, before=before, limit=limit)

    assert watch.poll(Acknowledging(net)) == Poll("incomplete", "concurrent")
    assert not watch.pending()
    outdated = _open(path, net, clock=lambda: NOW)
    assert outdated.poll(NoAccess(net)) == Poll("unavailable", "clock")
    assert watch.poll(net.other) == Poll("complete", None, 1, 0)


def _legacy_copy(source, path):
    # Reproduce the earlier on-disk columns, including the old poll-only clock.
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(storage._SCHEMA)
        db.execute("ATTACH DATABASE ? AS original", (str(source),))
        db.execute("INSERT INTO watch_v1 SELECT * FROM original.watch_v1")
        db.execute("UPDATE watch_v1 SET checked=?", (NOW,))
        db.execute(
            "INSERT INTO active SELECT package, series, seen, announced, document FROM original.active"
        )
        db.execute(
            "INSERT INTO changes SELECT seq, id, document, acknowledged FROM original.changes"
        )


def test_legacy_upgrade_resumes_original_cursor_and_preserves_retention(tmp_path):
    net = Network(tmp_path)
    oldest = net.publish()
    net.publish(replace(net.item, name="middle"))
    net.publish(replace(net.item, name="latest"))
    current = tmp_path / "current.db"
    seed = _open(current, net, create=True)
    assert seed.poll(net.other, limit=2) == Poll("incomplete", "page", 2, 2)
    first, second = seed.pending()
    net.now = NOW + 30
    assert seed.acknowledge(first.id)
    path = tmp_path / "legacy.db"
    _legacy_copy(current, path)
    with closing(sqlite3.connect(path)) as db:
        cursor = db.execute("SELECT cursor FROM watch_v1").fetchone()[0]
    assert cursor is not None
    resumed = _open(path, net)
    assert resumed.pending() == (second,)
    assert not resumed.acknowledge(first.id)
    net.now -= 1
    assert resumed.poll(NoAccess(net)) == Poll("unavailable", "clock")
    net.now += 1
    remote = Source(net)
    assert resumed.poll(remote, limit=2) == Poll("complete", None, 1, 1)
    assert remote.pages == [("routing", cursor, 2)]
    assert resumed.pending()[-1].package == oldest
    assert resumed.poll(remote).enqueued == 0
    assert resumed.prune(before=net.now) == 0
    assert resumed.prune(before=net.now + 1) == 1
    resumed.cancel()
    reopened = _open(path, net)
    assert reopened.poll(NoAccess(net)) == Poll("cancelled")
    assert reopened.acknowledge(second.id)
    assert reopened.prune(before=net.now + 1) == 1
    assert len(reopened.pending()) == 1
    reopened.cancel(purge=True)
    assert not reopened.pending()


def test_failed_migration_rolls_back_instead_of_sealing_an_inconsistent_identity(tmp_path):
    net = Network(tmp_path)
    net.publish()
    current = tmp_path / "current.db"
    watch = _open(current, net, create=True)
    watch.poll(net.other)
    path = tmp_path / "legacy.db"
    _legacy_copy(current, path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE changes SET document=replace(document,id,?)", ("9" * 64,))
    before = _state(path)
    with pytest.raises(WatchIntegrityError, match="watch change"):
        _open(path, net)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (0,)
        assert "seal" not in {r[1] for r in db.execute("PRAGMA table_info(active)")}
    assert _state(path) == before


def test_normal_reads_and_pruning_validate_only_requested_rows(tmp_path, monkeypatch):
    net = Network(tmp_path)
    for i in range(6):
        net.publish(replace(net.item, name=f"variant-{i}"))
    path = tmp_path / "local.db"
    watch = _open(path, net, create=True)
    assert watch.poll(net.other).enqueued == 6
    calls = []
    decode = storage.decode

    def tracked(raw):
        calls.append(raw)
        return decode(raw)

    monkeypatch.setattr(storage, "decode", tracked)
    resumed = _open(path, net)
    assert not calls
    (event,) = resumed.pending(limit=1)
    assert len(calls) == 1
    assert resumed.acknowledge(event.id) and len(calls) == 2
    assert resumed.prune(before=NOW + 1, limit=1) == 1 and len(calls) == 3
    assert resumed.poll(net.other, limit=1) == Poll("incomplete", "page", 1, 0)
    assert len(calls) == 4
