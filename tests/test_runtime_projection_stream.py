"""Cumulative projections retain the exact public envelope through recovery."""

from __future__ import annotations

import gc
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from weakref import ref

import pytest

from librsi import (
    Action,
    ActionResult,
    Goal,
    RecordRef,
    Run,
    RunBudget,
    RuntimeEngine,
    RuntimeFailure,
    SQLiteRuntimeStore,
    Transition,
    serialize_record,
)
from librsi._storage import decode_text, encode_text
from librsi.runtime.sqlite import _RecordCodec


def _trace() -> tuple[Transition, ...]:
    run = Run(
        run_id="instrument",
        intent=Goal(statement="Compare samples").ref,
        budget=RunBudget(max_actions=3, max_retries=1, resource_limits={"units": 8}),
        metadata={"owner": "測試"},
    )
    first = Action(
        run=run.ref,
        action_id="a",
        kind="measure",
        budget_reservation={"units": 2},
        payload={"$schema": [False, 1.0, -0.0, None, {"name": '"},\n{"data":'}]},
        metadata={"tag": "🙂" * 512},
    )
    second = replace(first, action_id="b", metadata={"tag": "two"})
    start = RuntimeEngine.start(run)
    one = RuntimeEngine.request(start.state, first)
    two = RuntimeEngine.request(one.state, second)
    failed = RuntimeEngine.submit(
        two.state,
        ActionResult(
            action=first,
            disposition="failed",
            resource_usage={"units": 2},
            failure=RuntimeFailure(
                classification="transient", message="sensor offline", retryable=True
            ),
        ),
    )
    paid = RuntimeEngine.submit(
        failed.state,
        ActionResult(
            # Same semantic action, distinct serialized metadata.
            action=replace(second, metadata={"tag": "second result"}),
            disposition="succeeded",
            payload={"reading": [2.75, {"unit": "µm"}]},
            output_refs=(run.intent,),
            resource_usage={"units": 3},
        ),
    )
    stop = RuntimeEngine.cancel(
        paid.state,
        RuntimeFailure(classification="cancelled", message="withdrawn", retryable=False),
    )
    steps = (start, one, two, failed, paid, stop)
    trace = tuple(step.transition for step in steps if step.transition is not None)
    assert len(trace) == len(steps)
    return trace


def test_root_check_preserves_case_and_requires_exact_ascii_hex() -> None:
    upper = "ABCDEF0123456789" * 4
    assert RecordRef("event", upper).root == upper.lower()
    for malformed in (upper + "\n", upper[:-1], upper + "0", " " + upper):
        with pytest.raises(ValueError, match="SHA-256"):
            RecordRef("event", malformed)
    for character in ("g", "G", "０", "𝟎", "²", " ", "\n", "\x00", "-"):
        with pytest.raises(ValueError, match="SHA-256"):
            RecordRef("event", upper[:-1] + character)
    with pytest.raises(TypeError, match="string"):
        RecordRef("event", upper.encode())  # type: ignore[arg-type]


def test_state_validation_still_requires_exact_disjoint_and_complete_sets() -> None:
    state = _trace()[-2].next_state
    pending, first = state.pending_actions[0], state.results[0]
    other = replace(pending, action_id="other")
    with pytest.raises(ValueError, match="actions must be unique"):
        replace(state, actions=(*state.actions, state.actions[0]))
    with pytest.raises(ValueError, match="pending actions must be unique"):
        replace(state, pending_actions=(pending, pending))
    with pytest.raises(ValueError, match="issued runtime actions"):
        replace(state, pending_actions=(other,))
    with pytest.raises(ValueError, match="exact run"):
        replace(state, pending_actions=(replace(pending, run=replace(state.run, run_id="x").ref),))
    with pytest.raises(ValueError, match="results must be unique"):
        replace(state, results=(*state.results, first))
    with pytest.raises(ValueError, match="correlate once"):
        replace(state, results=(*state.results, replace(first, payload={"drift": True})))
    with pytest.raises(ValueError, match="correlate to issued"):
        replace(state, results=(replace(first, action=other), *state.results[1:]))
    with pytest.raises(ValueError, match="both pending and completed"):
        replace(state, pending_actions=(pending, first.action))
    with pytest.raises(ValueError, match="account for every issued action"):
        replace(state, pending_actions=())


def test_projection_encoder_releases_previous_states_and_transitions() -> None:
    codec = _RecordCodec()
    trace = _trace()
    seen: list[ref[object]] = []
    for item in trace:
        assert codec.serialize(item.next_state) == serialize_record(item.next_state)
        assert codec.serialize(item) == serialize_record(item)
        seen.extend((ref(item.next_state), ref(item)))
    del trace, item
    gc.collect()
    assert all(weak() is None for weak in seen[:-2])
    assert seen[-1]() is None


@pytest.mark.parametrize("compress", [False, True])
def test_persisted_projection_bytes_match_public_encoder(tmp_path: Path, compress: bool) -> None:
    path = tmp_path / "runtime.sqlite"
    trace = _trace()
    with SQLiteRuntimeStore(path, compress=compress) as writer:
        assert writer.append_batch(trace) == trace[-1].next_state
    with closing(sqlite3.connect(path)) as db:
        for table in ("runtime_states", "runtime_transitions"):
            rows = db.execute(f"SELECT serialized FROM {table} ORDER BY sequence")
            for (stored,), step in zip(rows, trace, strict=True):
                expected = step.next_state if table == "runtime_states" else step
                assert decode_text(stored) == serialize_record(expected)
    with SQLiteRuntimeStore(path, compress=not compress) as reopened:
        assert reopened.transitions("instrument") == trace
        assert reopened.append(trace[-2]) == trace[-1].next_state


@pytest.mark.parametrize("table", ["runtime_states", "runtime_transitions"])
def test_same_root_prefix_change_aborts_close_and_is_detected_on_reopen(
    tmp_path: Path, table: str
) -> None:
    path = tmp_path / "runtime.sqlite"
    trace = _trace()
    prefix, stop = trace[-2:]
    original = trace[2].next_state if table == "runtime_states" else trace[2]
    changed = replace(original, metadata={"observer": "replaced"})
    assert original.root == changed.root and serialize_record(original) != serialize_record(changed)
    with (
        SQLiteRuntimeStore(path, compress=True) as writer,
        SQLiteRuntimeStore(path) as reader,
        closing(sqlite3.connect(path)) as db,
    ):
        writer.append_batch(trace[:-1])
        assert reader.resume("instrument") == prefix.next_state
        with db:
            db.execute("CREATE TABLE replacement (payload TEXT)")
            db.execute(
                "INSERT INTO replacement VALUES (?)", (encode_text(serialize_record(changed)),)
            )
            db.execute(f"""CREATE TRIGGER damage AFTER UPDATE ON runtime_current BEGIN
                        UPDATE {table} SET serialized = (SELECT payload FROM replacement)
                        WHERE sequence=2;
                        END""")
        with pytest.raises(ValueError, match="bytes diverge"):
            writer.append(stop)
        recovered = reader.resume("instrument")
        assert recovered == prefix.next_state
        assert recovered.exact_resource_usage == {"units": 5}
        assert recovered.pending_actions[0].attempt == 2
        with db:
            db.execute("DROP TRIGGER damage")
    with SQLiteRuntimeStore(path) as reopened, closing(sqlite3.connect(path)) as db:
        assert reopened.append(prefix) == prefix.next_state
        assert reopened.append(stop) == reopened.append(stop) == stop.next_state
        assert stop.next_state.status == "cancelled" and not stop.next_state.pending_actions
        assert stop.next_state.exact_resource_usage == {"units": 5}
        with db:
            db.execute(
                f"UPDATE {table} SET serialized = (SELECT payload FROM replacement) WHERE sequence=2"
            )
        with pytest.raises(ValueError, match="bytes diverge"):
            reopened.resume("instrument")
    with SQLiteRuntimeStore(path) as fresh, pytest.raises(ValueError, match="bytes diverge"):
        fresh.append(stop)
