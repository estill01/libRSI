"""Concurrent and interrupted appends at the last check before SQLite commit."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from librsi import (
    Action,
    ActionResult,
    Goal,
    Run,
    RunBudget,
    RunState,
    RuntimeEngine,
    SQLiteRuntimeStore,
    Transition,
)

PRICE = 2**53 + 1


def _reserved(store: SQLiteRuntimeStore) -> tuple[RunState, Transition, Transition]:
    run = Run(
        run_id="shared",
        intent=Goal(statement="check").ref,
        budget=RunBudget(resource_limits={"tokens": PRICE}),
    )
    initial = RuntimeEngine.start(run)
    assert initial.transition
    action = Action(
        run=run.ref, action_id="ask", kind="sample", budget_reservation={"tokens": PRICE}
    )
    request = RuntimeEngine.request(store.append(initial.transition), action)
    assert request.transition
    waiting = store.append(request.transition)

    def settle(amount: int) -> Transition:
        result = ActionResult(
            action=action, disposition="succeeded", resource_usage={"tokens": amount}
        )
        done = RuntimeEngine.submit(waiting, result)
        assert done.transition
        return done.transition

    return waiting, settle(PRICE), settle(PRICE - 1)


def _pause_before_commit(
    store: SQLiteRuntimeStore, patch: pytest.MonkeyPatch
) -> tuple[Event, Event]:
    verified, release = Event(), Event()
    inspect = store._history_locked

    def pause(*args: Any) -> Any:
        history = inspect(*args)
        if history is not None and history.state.sequence == 2 and not verified.is_set():
            verified.set()
            assert release.wait(timeout=5)
        return history

    patch.setattr(store, "_history_locked", pause)
    return verified, release


@pytest.mark.parametrize("operation", ["resume", "append", "close"])
def test_shared_connection_waits_for_the_complete_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    path = tmp_path / "runtime.sqlite"
    with SQLiteRuntimeStore(path) as store, ThreadPoolExecutor(max_workers=2) as workers:
        _, paid, _ = _reserved(store)
        verified, release = _pause_before_commit(store, monkeypatch)
        entered = Event()

        def concurrent() -> RunState | None:
            entered.set()
            if operation == "close":
                store.close()
                return None
            if operation == "append":
                return store.append(paid)
            return store.resume("shared")

        committing = workers.submit(store.append, paid)
        assert verified.wait(timeout=5)
        try:
            competing = workers.submit(concurrent)
            assert entered.wait(timeout=5)
            with pytest.raises(TimeoutError):
                competing.result(timeout=0.05)
        finally:
            release.set()
        assert committing.result(timeout=5) == paid.next_state
        assert competing.result(timeout=5) == (None if operation == "close" else paid.next_state)
    with SQLiteRuntimeStore(path) as reopened:
        assert reopened.resume("shared") == paid.next_state


@pytest.mark.parametrize("mode", ["wal", "delete"])
def test_independent_handles_recover_an_interrupted_writer_and_serialize_competitors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    path = tmp_path / "runtime.sqlite"
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(f"PRAGMA journal_mode={mode}").fetchone() == (mode,)
    with SQLiteRuntimeStore(path) as store:
        waiting, paid, alternative = _reserved(store)
    script = """
import os, sys
from librsi import ActionResult, RuntimeEngine, SQLiteRuntimeStore
with SQLiteRuntimeStore(sys.argv[1]) as store:
    state = store.resume("shared")
    result = ActionResult(action=state.pending_actions[0], disposition="succeeded",
                          resource_usage={"tokens": 2**53+1})
    read = store._history_locked
    def die(*args):
        history = read(*args)
        if history.state.sequence == 2:
            os._exit(79)
        return history
    store._history_locked = die
    store.append(RuntimeEngine.submit(state, result).transition)
"""
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, os.fspath(path)], timeout=15, check=False
    )
    assert child.returncode == 79
    with (
        SQLiteRuntimeStore(path, compress=True) as writer,
        SQLiteRuntimeStore(path) as duplicate,
        SQLiteRuntimeStore(path) as divergent,
        SQLiteRuntimeStore(path) as reader,
        ThreadPoolExecutor(max_workers=3) as workers,
    ):
        assert writer.resume("shared") == waiting
        verified, release = _pause_before_commit(writer, monkeypatch)
        committing = workers.submit(writer.append, paid)
        assert verified.wait(timeout=5)
        try:
            same = workers.submit(duplicate.append, paid)
            different = workers.submit(divergent.append, alternative)
            assert reader.resume("shared") == waiting
            assert len(reader.events("shared")) == 2
        finally:
            release.set()
        assert committing.result(timeout=5) == same.result(timeout=5) == paid.next_state
        with pytest.raises(ValueError, match="divergent"):
            different.result(timeout=5)
        final = reader.resume("shared")
        assert final and final.exact_resource_usage["tokens"] == PRICE
        assert len(final.results) == 1 and reader.transitions("shared")[-1] == paid
