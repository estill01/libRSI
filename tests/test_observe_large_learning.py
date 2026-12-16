"""Independent selection limits for retained runtime and learning journals."""

import base64
import sqlite3
from contextlib import closing

import pytest

from librsi import SQLiteRuntimeStore
from librsi._storage import _PREFIX
from librsi.observatory import native
from librsi.observatory._native_bounds import runtime_scope
from tests.test_observe_native import _files, _one, _start


@pytest.mark.parametrize("filename", ["runtime.sqlite", "runtime.sqlite3"])
def test_only_owned_runtime_admits_a_larger_container(tmp_path, filename, monkeypatch):
    path = tmp_path / filename
    with SQLiteRuntimeStore(path) as writer:
        _start(writer, "retained")
    size = path.stat().st_size
    before = _files(tmp_path)
    watch = native.Native(tmp_path)
    item = _one(watch)
    expected = watch.read(item["id"])
    # Lower the test thresholds around one real writer instead of allocating a GiB.
    monkeypatch.setattr(native, "_MAX_BYTES", size - 1)
    monkeypatch.setattr(native, "_RUNTIME_FILE_BYTES", size)
    assert _one(watch) == item
    assert watch.read(item["id"]) == expected
    assert _files(tmp_path) == before
    monkeypatch.setattr(native, "_RUNTIME_FILE_BYTES", size - 1)
    assert not watch.view()["journals"] and watch.view()["issues"]
    with pytest.raises(ValueError):
        watch.read(item["id"])
    assert _files(tmp_path) == before
    monkeypatch.setattr(native, "_RUNTIME_FILE_BYTES", size)
    sidecar = path.with_name(filename + "-wal")
    sidecar.touch()
    with pytest.raises(ValueError):
        watch.read(item["id"])
    sidecar.unlink()
    for other in ("sessions.sqlite", "investigations.sqlite", "profile.json"):
        out = path.with_name(other)
        out.write_bytes(path.read_bytes())
        with pytest.raises(ValueError):
            native._signature(out)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE runtime_schema SET version=2")
    assert not watch.view()["journals"]
    with pytest.raises(ValueError):
        watch.read(item["id"])


@pytest.mark.parametrize("declared", [1, 1024])
def test_oversize_record_fails_before_reconstruction(declared, monkeypatch):
    import librsi._storage as storage

    decoded = []
    monkeypatch.setattr(storage, "decode_text", decoded.append)
    # A writer cannot reduce the charged length by changing a header. Check
    # the other direction too, when a small envelope declares a large output.
    payload = _PREFIX + base64.b64encode(declared.to_bytes(4) + b"x" * 96).decode()
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE runtime_runs(run_id TEXT, serialized TEXT)")
        db.execute("INSERT INTO runtime_runs VALUES (?,?)", ("retained", payload))
        with pytest.raises(ValueError, match="too large"):
            runtime_scope(db, "retained", max(declared, len(payload)) - 1)
    assert not decoded
