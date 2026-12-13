"""Cold reopen, interruption, mixed encodings and integrity at the byte boundary."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from librsi import (
    Action,
    Goal,
    LocalArtifactStore,
    LocalConcurrentLearningStore,
    LocalLearningStore,
    Observation,
    Run,
    RuntimeEngine,
    SQLiteRuntimeStore,
    serialize_record,
)
from librsi import _storage as storage
from librsi.facade.learning_telemetry import clock, elapsed
from librsi.records import _DecodeCache
from tests.test_concurrent_learning_durability import fail_sync_for
from tests.test_learning_store import feedback, pass_input

STORES = [LocalLearningStore, LocalConcurrentLearningStore]


@pytest.mark.parametrize("factory", STORES)
@pytest.mark.parametrize("compress", [False, True])
def test_record_rename_retry_does_not_trust_orphan_bytes(tmp_path, monkeypatch, factory, compress):
    original = Path.replace
    abandoned = []

    def interrupted(source, target):
        if source.parent.name == "observation":
            source.write_bytes(b"interrupted")
            abandoned.append(source)
            raise KeyboardInterrupt
        return original(source, target)

    with factory(
        tmp_path, profile_id="durable", initial_configuration={"n": 1}, compress=compress
    ) as store:
        row = feedback(store, value="example" * 3000)
        with monkeypatch.context() as fault:
            fault.setattr(Path, "replace", interrupted)
            with pytest.raises(KeyboardInterrupt):
                store.record_feedback(row)
        assert not store.feedback() and abandoned[0].exists()
        other = abandoned[0].parent / ".another.json.tmp"
        other.write_bytes(b"unrelated")
    with factory(tmp_path, profile_id="durable", compress=compress) as store:
        assert store.record_feedback(row) == row
        assert not abandoned[0].exists()
        assert other.read_bytes() == b"unrelated"
        assert store.feedback() == (row,)
        assert bool(list(other.parent.glob("*.zlib"))) == compress


@pytest.mark.parametrize("factory", STORES)
@pytest.mark.parametrize("fault", ["artifact", "profile"])
def test_durability_fault_never_acknowledges_unsynced_feedback(
    tmp_path, monkeypatch, factory, fault
):
    with factory(tmp_path, profile_id="repair", initial_configuration={"n": 1}) as store:
        row = feedback(store)
        if fault == "profile":
            # Ensure the observation's directory is already durable.
            store.record_feedback(feedback(store, task_id="previous"))
            path = tmp_path
        else:
            path = tmp_path / "artifacts" / "records" / "observation" / f"{row.root}.json"
        original, calls = fail_sync_for(monkeypatch, path)
        with pytest.raises(OSError, match="durability failure"):
            store.record_feedback(row)
        assert calls
        if fault == "profile":
            with pytest.raises(OSError, match="durability failure"):
                store.feedback()
        else:
            assert not store.feedback()
        monkeypatch.setattr(os, "fsync", original)
        assert store.record_feedback(row) == row
    with factory(tmp_path, profile_id="repair") as store:
        assert store.feedback(row.value["task_id"]) == (row,)


@pytest.mark.parametrize("factory", STORES)
def test_committed_and_orphaned_telemetry_are_distinct(tmp_path, monkeypatch, factory):
    with factory(tmp_path, profile_id="timing", initial_configuration={"n": 1}) as store:
        store.begin_pass(pass_input(store))
        timing = elapsed(clock(), scope="adapter-call")
        first = Observation(
            kind="learning.measurement", value={"v": 1}, metadata={"operation": timing}
        )
        retry = replace(first, metadata={"operation": dict(timing, wall_seconds=9.0)})
        assert first.root == retry.root
        with monkeypatch.context() as fault:

            def crash(state):
                raise KeyboardInterrupt

            fault.setattr(store, "_write", crash)
            with pytest.raises(KeyboardInterrupt):
                store.remember("learn-1", "sample", first)
    with factory(tmp_path, profile_id="timing") as store:
        assert store.cached("learn-1", "sample") is None
        with pytest.raises(ValueError, match="different content"):
            store.remember("learn-1", "sample", replace(first, metadata={"other": 1}))
        store.remember("learn-1", "sample", retry)
        with pytest.raises(ValueError, match="cannot be replaced"):
            store.remember("learn-1", "sample", first)
        assert serialize_record(store.cached("learn-1", "sample")) == serialize_record(retry)
        orphan = tmp_path / "artifacts/records/observation" / f"{first.root}.json"
        assert orphan.read_text() == serialize_record(first)


@pytest.mark.parametrize("factory", STORES)
def test_profile_switches_compression_without_overwriting_bytes(tmp_path, factory, monkeypatch):
    with factory(tmp_path, profile_id="switch", initial_configuration={"n": 1}) as store:
        row = feedback(store, value="a" * 8192)
        store.record_feedback(row)
    with factory(tmp_path, profile_id="switch", compress=True) as store:
        assert store.record_feedback(row) == row
        new = feedback(store, task_id="new", value="b" * 8192)
        reads = []
        original = store._read_state

        def count_reads():
            reads.append(None)
            return original()

        monkeypatch.setattr(store, "_read_state", count_reads)
        store.record_feedback(new)
        assert len(reads) == 1
    with factory(tmp_path, profile_id="switch") as store:
        assert store.feedback() == (row, new)
        (compressed,) = tmp_path.rglob("*.zlib")
        encoded = compressed.read_bytes()
        assert len(encoded) < len(serialize_record(new)) // 2
        assert storage.decompress_bytes(encoded).decode() == serialize_record(new)
        assert store._load(store._save(new)) == new
        assert compressed.read_bytes() == encoded
        compressed.write_bytes(encoded[:-1])
        with pytest.raises(ValueError, match="digest"):
            store.feedback()


def test_codec_rejects_unknown_truncated_oversized_or_concatenated_frames(monkeypatch):
    text = "á" * 4000
    raw = text.encode()
    compressed = storage.compress_bytes(raw)
    assert storage.decode_text(storage.encode_text(text)) == text
    assert storage.encode_text("small") == "small"
    assert storage.compress_bytes(os.urandom(8192))[: len(storage._MAGIC)] != storage._MAGIC
    with pytest.raises(TypeError, match="boolean"):
        SQLiteRuntimeStore(compress=1)
    with pytest.raises(TypeError, match="boolean"):
        LocalLearningStore(".", profile_id="invalid", compress=None)
    with pytest.raises(ValueError, match="text"):
        storage.decode_text(None)
    with pytest.raises(ValueError, match="unsupported"):
        storage.decode_text("librsi:zlib:2:AA==")
    shortened = storage._MAGIC + (10).to_bytes(4) + compressed[len(storage._MAGIC) + 4 :]
    for invalid in (
        b"future",
        compressed[:-1],
        compressed + compressed,
        shortened,
        compressed[:-1] + bytes([compressed[-1] ^ 1]),
    ):
        with pytest.raises(ValueError, match="compressed record"):
            storage.decompress_bytes(invalid)
    monkeypatch.setattr(storage, "_MAX_SIZE", len(raw) - 1)
    assert storage.compress_bytes(raw) == raw
    with pytest.raises(ValueError, match="bounds"):
        storage.decompress_bytes(compressed)


def test_artifact_uri_decoded_once_and_occupied_temp_preserved(tmp_path):
    store = LocalArtifactStore(tmp_path / "runs %23")
    ref = store.put("record%2Fone", b"ok")
    assert store.get(ref) == b"ok"
    dangling = store.directory / ".two.tmp"
    dangling.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="occupied"):
        store.put("two", b"x")
    assert dangling.is_symlink() and not (tmp_path / "missing").exists()


@pytest.mark.parametrize("table", ["states", "transitions", "events"])
def test_runtime_mixed_formats_canonical_replay_and_no_cross_read_cache(
    tmp_path, table, monkeypatch
):
    path = tmp_path / "mixed.sqlite"
    run = Run(run_id="mixed", intent=Goal(statement="Replay test").ref)
    start = RuntimeEngine.start(run)
    request = RuntimeEngine.request(
        start.state,
        Action(action_id="test", run=run.ref, kind="test", payload={"large": "✤" * 20000}),
    )
    with SQLiteRuntimeStore(path) as store:
        store.append(start.transition)
    with SQLiteRuntimeStore(path, compress=True) as store:
        store.append(request.transition)
        assert store.append(start.transition) == request.state
    with SQLiteRuntimeStore(path) as store, closing(sqlite3.connect(path)) as db:
        assert store.append(request.transition) == request.state
        decoded = []
        original = _DecodeCache.deserialize

        def decode(codec, data):
            decoded.append(json.loads(data)["record_type"])
            return original(codec, data)

        monkeypatch.setattr(_DecodeCache, "deserialize", decode)
        assert store.resume("mixed") == request.state
        assert decoded == ["run", "event", "event"]
        payload = db.execute(
            f"SELECT serialized FROM runtime_{table} WHERE sequence = 1"
        ).fetchone()[0]
        assert payload.startswith("librsi:zlib:1:")
        # Alter only metadata without changing a single semantic identity.
        data = json.loads(storage.decode_text(payload))
        data["metadata"] = {"tampered": True}
        altered = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        with db:
            db.execute(
                f"UPDATE runtime_{table} SET serialized = ? WHERE sequence = 1",
                (storage.encode_text(altered),),
            )
        with pytest.raises(ValueError, match="diverge|not exact"):
            store.resume("mixed")
        with db:
            db.execute(
                f"UPDATE runtime_{table} SET serialized = ? WHERE sequence = 1", (payload[:-8],)
            )
        with pytest.raises(ValueError, match="compressed record"):
            store.resume("mixed")
