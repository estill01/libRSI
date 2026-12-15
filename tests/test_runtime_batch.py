"""Exercise the transactional persistence boundary through a replaceable public port."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest

from librsi import (
    Action,
    ActionResult,
    AtomicRuntimeStore,
    Goal,
    Outcome,
    RSITransitionError,
    Run,
    RunBudget,
    RunState,
    RuntimeEngine,
    RuntimeFailure,
    SQLiteRuntimeStore,
    Transition,
    persist_transitions,
    serialize_record,
)


def steps(name: str = "sensor", *, value: int = 3, samples: int = 1) -> tuple[Transition, ...]:
    run = Run(
        run_id=name,
        intent=Goal(statement="calibrate").ref,
        budget=RunBudget(resource_limits={"tokens": 5 * samples}),
    )
    update = RuntimeEngine.start(run)
    assert update.transition
    result = [update.transition]
    for i in range(samples):
        action = Action(
            run=run.ref, action_id=str(i), kind="measure", budget_reservation={"tokens": 5}
        )
        sent = RuntimeEngine.request(update.state, action)
        update = RuntimeEngine.submit(
            sent.state,
            ActionResult(
                action=action,
                disposition="succeeded",
                payload={"offset": value},
                resource_usage={"tokens": 5},
            ),
        )
        assert sent.transition and update.transition
        result.extend([sent.transition, update.transition])
    done = RuntimeEngine.complete(update.state, Outcome(intent=run.intent, status="validated"))
    assert done.transition
    return (*result, done.transition)


def test_one_update_replays_each_event_once_and_requires_a_fresh_read_afterwards(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    trace = steps(samples=6)
    replayed = []
    queries: list[str] = []
    original = RuntimeEngine._replay_event

    def count(cls: Any, run: Run, prior: RunState | None, event: Any) -> Transition:
        replayed.append(event.sequence)
        return original(run, prior, event)

    with SQLiteRuntimeStore(tmp_path / "plain.db") as store:
        store.append(trace[0])
        monkeypatch.setattr(RuntimeEngine, "_replay_event", classmethod(count))
        store._connection.set_trace_callback(queries.append)
        assert persist_transitions(store, (*trace, trace[-2])) == trace[-1].next_state
        assert replayed == list(range(len(trace)))
        assert queries.count("BEGIN IMMEDIATE") == queries.count("COMMIT") == 1
        assert sum("FROM runtime_events WHERE" in q for q in queries) == 2
        replayed.clear()
        assert store.transitions("sensor") == trace
        assert replayed == list(range(len(trace)))


def test_interleaved_update_rolls_back_all_runs_on_a_late_conflict(tmp_path: Path) -> None:
    a, b = steps("a"), steps("b")
    path = tmp_path / "multi.db"
    with SQLiteRuntimeStore(path, compress=True) as store:
        store.append(a[0])
        batch = (a[1], b[0], b[1], a[2], b[2], b[3], a[3])
        with pytest.raises(ValueError, match="divergent"):
            persist_transitions(store, (*batch, steps("b", value=4)[2]))
        assert store.transitions("a") == a[:1] and store.resume("b") is None
        assert persist_transitions(store, batch) == a[-1].next_state
        assert persist_transitions(store, (a[1], b[0])) == b[-1].next_state
    with SQLiteRuntimeStore(path) as reopened:
        assert reopened.transitions("a") == a and reopened.transitions("b") == b
        assert reopened.load("a") == a[-1].next_state
        assert a[-1].next_state.exact_resource_usage == {"tokens": 5}


def test_storage_error_before_the_last_projection_leaves_only_the_prior_update(
    tmp_path: Path,
) -> None:
    path = tmp_path / "abort.db"
    trace = steps()
    with SQLiteRuntimeStore(path) as store:
        store.append(trace[0])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TRIGGER late_error BEFORE INSERT ON runtime_current
                         WHEN NEW.run_id = 'second' BEGIN SELECT RAISE(ABORT, 'full'); END""")
        with pytest.raises(ValueError, match="append failed"):
            persist_transitions(store, (*trace, *steps("second")))
    with SQLiteRuntimeStore(path) as reopened:
        assert reopened.transitions("sensor") == trace[:1]
        assert reopened.events("second") == ()


def test_recheck_detects_earlier_run_damage_from_later_writes(tmp_path: Path) -> None:
    path = tmp_path / "check.db"
    with SQLiteRuntimeStore(path) as store:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TRIGGER damage AFTER INSERT ON runtime_transitions
                          WHEN NEW.run_id = 'b' AND NEW.sequence = 2 BEGIN
                          UPDATE runtime_states SET serialized = '{}' WHERE run_id = 'a'; END""")
        with pytest.raises(ValueError, match="diverge"):
            persist_transitions(store, (*steps("a"), *steps("b")))
        assert store.resume("a") is store.resume("b") is None


def test_rejects_drift_outside_the_semantic_root_and_a_missing_prefix(tmp_path: Path) -> None:
    trace = steps()
    altered = replace(trace[-1], next_state=replace(trace[-1].next_state, metadata={"extra": 1}))
    assert altered == trace[-1] and serialize_record(altered) != serialize_record(trace[-1])
    with SQLiteRuntimeStore(tmp_path / "invalid.db") as store:
        with pytest.raises(RSITransitionError, match="deterministic"):
            persist_transitions(store, (*trace[:-1], altered))
        assert store.resume("sensor") is None
        with pytest.raises(RSITransitionError, match="append-only"):
            persist_transitions(store, (trace[0], trace[2]))
        assert store.resume("sensor") is None
        persist_transitions(store, trace)
        with pytest.raises(ValueError, match="divergent"):
            persist_transitions(store, (trace[0], altered))
        assert serialize_record(store.transitions("sensor")[-1]) == serialize_record(trace[-1])


def test_competing_handles_settle_one_result_and_converge_on_exact_retries(tmp_path: Path) -> None:
    path = tmp_path / "parallel.db"
    a, b = steps(), steps(value=4)
    start = Barrier(3)

    def write(store: SQLiteRuntimeStore, batch: tuple[Transition, ...]) -> RunState | None:
        start.wait(timeout=5)
        try:
            return persist_transitions(store, batch)
        except ValueError as exc:
            assert "divergent" in str(exc)
            return None

    with (
        SQLiteRuntimeStore(path) as first,
        SQLiteRuntimeStore(path) as second,
        SQLiteRuntimeStore(path, compress=True) as third,
        ThreadPoolExecutor(3) as pool,
    ):
        first.append(a[0])
        futures = [pool.submit(write, *pair) for pair in ((first, a), (second, b), (third, a))]
        states = [f.result(timeout=10) for f in futures]
        assert states in (
            [None, b[-1].next_state, None],
            [a[-1].next_state, None, a[-1].next_state],
        )
        assert first.transitions("sensor") == (a if states[0] else b)
        final = second.resume("sensor")
        assert final and len(final.results) == 1 and final.exact_resource_usage == {"tokens": 5}


def test_interrupt_while_closing_a_run_leaves_the_original_reservation_live(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "interrupt.db"
    trace = steps()
    original = RuntimeEngine._replay_event

    def interrupt(cls: Any, run: Run, prior: RunState | None, event: Any) -> Transition:
        if event.sequence == 3:
            raise KeyboardInterrupt
        return original(run, prior, event)

    with SQLiteRuntimeStore(path) as store, monkeypatch.context() as patch:
        persist_transitions(store, trace[:2])
        patch.setattr(RuntimeEngine, "_replay_event", classmethod(interrupt))
        with pytest.raises(KeyboardInterrupt):
            persist_transitions(store, trace[2:])
    with SQLiteRuntimeStore(path) as store:
        assert store.resume("sensor") == trace[1].next_state
        assert persist_transitions(store, trace[2:]) == trace[-1].next_state


def test_automatic_batching_does_not_bypass_an_append_override() -> None:
    class Guarded(SQLiteRuntimeStore):
        def append(self, transition: Transition) -> RunState:
            raise PermissionError("authority withdrawn")

    with Guarded() as store:
        assert not store.supports_atomic_updates
        with pytest.raises(TypeError, match="override"):
            store.append_batch(steps())
        assert persist_transitions(store, ()) is None
        with pytest.raises(PermissionError, match="withdrawn"):
            persist_transitions(store, steps())
        assert store.resume("sensor") is None


def test_cancellation_closes_the_batch_without_spending_pending_capacity(tmp_path: Path) -> None:
    path = tmp_path / "cancel.db"
    trace = steps(samples=2)
    waiting = trace[3].next_state
    assert len(waiting.results) == len(waiting.pending_actions) == 1
    stopped = RuntimeEngine.cancel(
        waiting, RuntimeFailure(classification="cancelled", message="Operator withdrew permission")
    )
    assert stopped.transition
    with SQLiteRuntimeStore(path) as store:
        assert isinstance(store, AtomicRuntimeStore) and store.supports_atomic_updates
        assert store.append_batch([]) is None
        assert store.append_batch([*trace[:4], stopped.transition]) == stopped.state
    with SQLiteRuntimeStore(path) as store:
        with pytest.raises(ValueError, match="divergent"):
            persist_transitions(store, [steps("other")[0], trace[4]])
        assert store.load("other") is None
        state = store.resume("sensor")
        assert state and state.status == "cancelled" and state.pending_actions == ()
        assert state.exact_resource_usage == {"tokens": 5}
        assert state.results == waiting.results


def test_batch_cannot_import_a_legacy_rounding_exception_as_a_new_event(tmp_path: Path) -> None:
    from tests.test_runtime_recovery import _install, _refusal

    old, new = tmp_path / "prior.db", tmp_path / "current.db"
    refusal = _refusal()
    _install(old, refusal)
    with SQLiteRuntimeStore(old) as reader, SQLiteRuntimeStore(new) as writer:
        assert reader.append_batch(refusal) == refusal[-1].next_state
        with pytest.raises(RSITransitionError):
            writer.append_batch(refusal)
        assert writer.resume("cap") is None
        pending = writer.append_batch(refusal[:2])
        assert pending == refusal[1].next_state
        invoice = refusal[-1].event.result
        assert invoice
        retry = RuntimeEngine.submit(pending, invoice)
        assert retry.transition and writer.append_batch([retry.transition]) == retry.state
        assert retry.state.pending_actions[0].attempt == 2
