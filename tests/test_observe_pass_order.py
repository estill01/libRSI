"""Lists reflect frozen pass order. Only selection can publish a decision."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from librsi import LocalLearningStore
from librsi.observatory import native
from tests.test_learning_followup import FRESH, failed
from tests.test_observe_native import _files


def _owner(path):
    return LocalLearningStore(
        path, profile_id="private-index", initial_configuration={"offsets": [1]}, compress=True
    )


def _passes(view):
    assert "private-" not in json.dumps(view)
    return [row["id"] for row in view["journals"] if row["kind"] == "learning"]


def _id(path, key):
    return native._public_id(path / "profile.json", key)


def test_pending_precedes_completed_then_latest_sequence_wins_without_sibling_replay(
    tmp_path, monkeypatch
):
    source = native.Native(tmp_path)
    with _owner(tmp_path) as owner:
        engine = failed(owner, reflect_on_failure=True)
        original = owner.begin_pass

        def pause(inputs):
            original(inputs)
            raise KeyboardInterrupt

        with monkeypatch.context() as changes:
            changes.setattr(owner, "begin_pass", pause)
            with pytest.raises(KeyboardInterrupt):
                engine.learn("z-private-last", follow_up_to="first", shadow_cases=FRESH)
        assert owner.pending_pass == "z-private-last"
    ids = [_id(tmp_path, k) for k in ("z-private-last", "first")]
    assert _passes(source.view()) == ids
    with _owner(tmp_path) as owner:
        from tests.test_adaptive_loop import loop
        from tests.test_learning_followup import FailedProvider

        resumed = loop(owner, proposer=FailedProvider(), reflect_on_failure=True)
        assert (
            resumed.learn("z-private-last", follow_up_to="first", shadow_cases=FRESH).disposition
            == "failed"
        )
    before = _files(tmp_path)
    counts = []
    read = native._content

    def observe(path, limit):
        counts.append((path.name, limit))
        return read(path, limit)

    monkeypatch.setattr(native, "_content", observe)
    for attempt in range(2):
        counts.clear()
        index = source.view()
        assert not index["issues"] and not index["limited"]
        assert _passes(index) == ids
        assert [n for name, n in counts if name != "profile.json"] == (
            [native._ORDER_BYTES] * 2 if attempt == 0 else []
        )
    counts.clear()
    latest = source.read(ids[0])
    assert latest["state"] == "completed" and latest["events"][-1]["disposition"] == "failed"
    assert latest["events"][-1]["evidence"]["decision"]["sequence"] == 2
    assert native._ORDER_BYTES not in [n for _, n in counts]
    assert _files(tmp_path) == before


def _catalog_fixture(path, entries):
    """One real completed pass plus index-only inputs, with no invented outcomes."""
    with _owner(path) as owner:
        failed(owner)
        first = owner.pass_input("first")
        state = owner._read()
        for key, sequence in entries.items():
            value = first.value.to_dict()
            value.update(pass_id=key, sequence=sequence)
            ref = owner._save(replace(first, value=value))
            state["passes"][key] = dict(input=ref, records={})
        owner._write(state)
    return state


def test_top_hundred_is_selected_after_ordering_and_a_saved_handle_still_opens(tmp_path):
    keys = [f"private-{n:03d}" for n in range(102)]
    _catalog_fixture(tmp_path, {key: i + 2 for i, key in enumerate(keys)})
    watcher = native.Native(tmp_path)
    first = _id(tmp_path, "first")
    view = watcher.view()
    assert view["limited"] and native._LIMIT in view["issues"]
    assert _passes(view) == [_id(tmp_path, k) for k in reversed(keys[-100:])]
    assert first not in _passes(view)
    prefix = watcher.read(first, through=1)
    assert len(prefix["events"]) == 1 and prefix["seq"] == 1
    assert watcher.read(first)["events"][-1]["evidence"]["decision"]["sequence"] == 1


def test_bad_or_tied_input_isolated_on_a_warm_inventory_and_resolution_is_bounded(
    tmp_path, monkeypatch
):
    state = _catalog_fixture(
        tmp_path, {"private-a": 10, "private-b": 3, "private-c": 3, "private-d": 8}
    )
    watcher = native.Native(tmp_path)
    view = watcher.view()
    assert native._UNORDERED in view["issues"]
    good = _id(tmp_path, "first")
    assert _passes(view)[:3] == [_id(tmp_path, "private-a"), _id(tmp_path, "private-d"), good]
    ref = state["passes"]["private-a"]["input"]["data"]
    path = tmp_path / "artifacts" / ref["artifact_id"]
    prior = path.read_bytes()
    path.write_bytes(b"unreadable")
    view = watcher.view()
    assert _passes(view)[:2] == [_id(tmp_path, "private-d"), good]
    assert watcher.read(good)["events"][-1]["disposition"] == "failed"
    path.write_bytes(prior)
    assert _passes(watcher.view())[0] == _id(tmp_path, "private-a")
    monkeypatch.setattr(native, "_ORDER_BYTES", 128)
    tiny = native.Native(tmp_path)
    assert native._UNORDERED in tiny.view()["issues"]
    assert _passes(tiny.view()) == [_id(tmp_path, k) for k in sorted(state["passes"])]
    assert tiny.read(good)["events"][-1]["disposition"] == "failed"
    monkeypatch.setattr(native, "_ORDER_FILES", 1)
    short = native.Native(tmp_path).view()
    assert short["limited"] and native._UNORDERED in short["issues"]
    assert len(_passes(short)) == 5
