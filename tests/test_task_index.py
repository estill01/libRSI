"""Indexed and JSON task histories obey identical learning-store contracts."""

from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from librsi import LocalConcurrentLearningStore, LocalLearningStore, TaskMeasurement
from librsi.local.task_index import TaskIndex
from tests.test_adaptive_loop import case
from tests.test_concurrent_learning_store import admission
from tests.test_learning_followup import failed
from tests.test_learning_store import feedback, pass_input

STORES = (LocalLearningStore, LocalConcurrentLearningStore)
OPEN = {"profile_id": "measure", "initial_configuration": {"offsets": [1]}}


@pytest.mark.parametrize("factory", STORES)
def test_pending_pass_and_admitted_tasks_survive_migration_and_restart(tmp_path, factory):
    with factory(tmp_path, **OPEN) as store:
        previous = store.record_feedback(feedback(store))
        base = store.active
        if factory is LocalConcurrentLearningStore:
            pending = admission(store, "in-flight")
            completed = store.complete_task(admission(store, "before"), TaskMeasurement({}, 3))
        inputs = pass_input(store)
        store.begin_pass(inputs)
        revision = store.snapshot({"offsets": [2]})
        store.apply_snapshot(expected=base, replacement=revision, effect_root="a" * 64)
    with factory(tmp_path, indexed=True, **OPEN) as store:
        assert store.indexed and store.pending_pass == "learn-1"
        assert store.active == revision and store.pass_input("learn-1") == inputs
        assert store.record_feedback(previous) == previous
        with pytest.raises(RuntimeError, match="pending"):
            store.record_feedback(feedback(store, "new"))
        if factory is LocalConcurrentLearningStore:
            assert store.serving_snapshot == base
            assert admission(store, "in-flight") == pending
            assert store.feedback("before") == (completed,)
            done = store.complete_task(pending, TaskMeasurement({}, 0))
            assert done.target_snapshot == base
            assert store.record_feedback(done) == done
        ordered = store.feedback()
    with factory(tmp_path, **OPEN) as store:
        assert store.indexed and store.feedback() == ordered
        assert store.unused_feedback({previous.root}) == ordered[1:]
        assert not store.unused_feedback({row.root for row in ordered})
        assert store.active == revision
        if factory is LocalConcurrentLearningStore:
            assert store.complete_task(pending, TaskMeasurement({}, 0)) == done
        store.apply_snapshot(expected=revision, replacement=base, effect_root="b" * 64)
        assert store.active == base


@pytest.mark.parametrize("factory", STORES)
def test_migration_can_retry_after_profile_publication_interruption(tmp_path, factory, monkeypatch):
    with factory(tmp_path, **OPEN) as store:
        row = store.record_feedback(feedback(store))
    profile = tmp_path / "profile.json"
    before = profile.read_bytes()
    original = Path.replace

    def interrupt(source, destination):
        if destination == profile:
            raise KeyboardInterrupt
        return original(source, destination)

    with monkeypatch.context() as fault:
        fault.setattr(Path, "replace", interrupt)
        with pytest.raises(KeyboardInterrupt):
            factory(tmp_path, indexed=True, **OPEN)
    assert before == profile.read_bytes()
    with factory(tmp_path, **OPEN) as store:
        assert not store.indexed and store.feedback() == (row,)
    with factory(tmp_path, indexed=True, **OPEN) as store:
        assert store.indexed and store.feedback() == (row,)
        assert json.loads(profile.read_text())["feedback"] == []
        assert len(list(tmp_path.glob("tasks-*.sqlite"))) == 1


@pytest.mark.parametrize("factory", STORES)
def test_index_append_failure_rolls_back_and_retries(tmp_path, factory, monkeypatch):
    with factory(tmp_path, indexed=True, **OPEN) as store:
        profile = tmp_path / "profile.json"
        before = profile.read_bytes()
        first = store.record_feedback(feedback(store, "first"))
        second = feedback(store, "second")
        original = TaskIndex._insert

        def fail(index, binding):
            original(index, binding)
            raise KeyboardInterrupt

        with monkeypatch.context() as fault:
            fault.setattr(TaskIndex, "_insert", fail)
            with pytest.raises(KeyboardInterrupt):
                store.record_feedback(second)
        assert store.feedback() == (first,)
        assert store.record_feedback(second) == second
        assert store.feedback() == (first, second)
        assert profile.read_bytes() == before
    with factory(tmp_path, **OPEN) as store:
        assert store.feedback("second") == (second,)
        with pytest.raises(ValueError, match="different feedback"):
            store.record_feedback(feedback(store, "second", 3))


@pytest.mark.parametrize("factory", STORES)
def test_preflight_filters_consumed_roots_before_artifact_loading(tmp_path, factory, monkeypatch):
    with factory(tmp_path, indexed=True, **OPEN) as store:
        engine = failed(store)
        a = engine.run_task(case("extra-a", 34, 39))
        b = engine.run_task(case("extra-b", 45, 48))
        original = store._load
        observations = []

        def load(item):
            row = original(item)
            if getattr(row, "kind", None) == "learning.feedback":
                observations.append(row)
            return row

        monkeypatch.setattr(store, "_load", load)
        plan = engine.preflight()
        assert plan.due and plan.unused == 2 and observations == [a, b]


def test_indexed_concurrent_admissions_are_serialized_and_exact(tmp_path):
    with LocalConcurrentLearningStore(tmp_path, indexed=True, **OPEN) as store:

        def serve(i):
            task = admission(store, str(i % 10))
            return store.complete_task(task, TaskMeasurement({"answer": i % 10}, i % 10))

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(serve, range(20)))
        assert results[:10] == results[10:]
        recorded = store.feedback()
        assert len(recorded) == 10
    with LocalConcurrentLearningStore(tmp_path, **OPEN) as store:
        assert store.feedback() == recorded
        assert len(store.unused_feedback({row.root for row in results[2:7]})) == 5


@pytest.mark.parametrize(
    "mutation,match",
    [
        ("DELETE FROM task_bindings", "incomplete"),
        ("UPDATE task_bindings SET task_id='other'", "binding has changed"),
        ("UPDATE task_scope SET profile_id='other'", "another profile"),
        ("DROP TABLE task_scope", "schema is incomplete"),
    ],
)
def test_index_integrity_errors_fail_closed(tmp_path, mutation, match):
    with LocalLearningStore(tmp_path, indexed=True, **OPEN) as store:
        store.record_feedback(feedback(store))
        (path,) = tmp_path.glob("tasks-*.sqlite")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(mutation)
        with pytest.raises(ValueError, match="outside"):
            store.feedback()
    with pytest.raises(ValueError, match=match):
        LocalLearningStore(tmp_path, **OPEN)


def test_index_binding_required_and_no_duplicate_authority(tmp_path):
    with pytest.raises(TypeError, match="indexed"):
        LocalLearningStore(tmp_path, indexed=1, **OPEN)
    with LocalLearningStore(tmp_path, indexed=True, **OPEN) as store:
        store.record_feedback(feedback(store))
        profile = tmp_path / "profile.json"
        binding = json.loads(profile.read_text())
        profile.write_text(json.dumps(dict(binding, feedback=[{}])))
        with pytest.raises(ValueError, match="mix"):
            store.feedback()
        profile.write_text(json.dumps(binding))
    (path,) = tmp_path.glob("tasks-*.sqlite")
    path.rename(tmp_path / "lost.sqlite")
    with pytest.raises(ValueError, match="missing"):
        LocalLearningStore(tmp_path, **OPEN)


def test_indexed_migration_checks_interrupted_sidecar_against_source(tmp_path, monkeypatch):
    with LocalLearningStore(tmp_path, **OPEN) as store:
        store.record_feedback(feedback(store))
    with monkeypatch.context() as fault:

        def failed_publish(store, state):
            raise OSError("interrupted")

        fault.setattr(LocalLearningStore, "_write", failed_publish)
        with pytest.raises(OSError, match="interrupted"):
            LocalLearningStore(tmp_path, indexed=True, **OPEN)
    (path,) = tmp_path.glob("tasks-*.sqlite")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM task_bindings")
        db.execute("UPDATE task_scope SET total=0")
    with pytest.raises(ValueError, match="migration input"):
        LocalLearningStore(tmp_path, indexed=True, **OPEN)
    with LocalLearningStore(tmp_path, **OPEN) as store:
        assert store.feedback()[0].value["task_id"] == "task-1"
