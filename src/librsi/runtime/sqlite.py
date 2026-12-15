"""Transactional SQLite reference backend for replayable semantic runtimes."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from threading import RLock
from typing import TypeVar

from .._storage import decode_text, encode_text
from ..errors import RSITransitionError
from ..identity import canonical_json
from ..records import SemanticRecord, _DecodeCache, _record_document, _RecordEncoder
from .engine import RuntimeEngine
from .records import Event, Run, RunState, Transition
from .sqlite_schema import (
    RUNTIME_SCHEMA_COMPONENT,
    RUNTIME_SCHEMA_VERSION,
    migrate_runtime_schema,
    validate_runtime_schema,
)
from .store import _transitions

_RecordT = TypeVar("_RecordT", bound=SemanticRecord)


@dataclass(frozen=True)
class _RuntimeHistory:
    run: Run
    events: tuple[Event, ...]
    states: tuple[RunState, ...]
    transitions: tuple[Transition, ...]

    @property
    def state(self) -> RunState:
        return self.states[-1]


def _require_run_id(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("runtime run id must be text")
    normalized = value.strip()
    if not normalized:
        raise ValueError("runtime run id is required")
    return normalized


class _RecordCodec:
    """Reuse immutable record work only within one store operation.

    Decoding is keyed by exact bytes, never a claimed root. Encoding retains its
    object alongside the identity key so garbage collection cannot recycle it.
    Row/chain/schema validation still runs on every read. Within an append,
    replay reuses only prefixes whose complete run/event bytes are unchanged.
    No cache survives the store operation.
    """

    def __init__(self) -> None:
        self._decoded: dict[str, SemanticRecord] = {}
        self._record_cache = _DecodeCache()
        self._record_encoder = _RecordEncoder()
        self._encoded: dict[int, tuple[SemanticRecord, str]] = {}
        self._keys: dict[str, str] = {}
        self._last_state: tuple[RunState, str] | None = None

    def decode(
        self,
        serialized: str,
        expected_class: type[_RecordT],
        *,
        expected_root: str,
    ) -> _RecordT:
        serialized = decode_text(serialized)
        record = self._decoded.get(serialized)
        if record is None:
            record = self._record_cache.deserialize(serialized)
            if self.serialize(record) != serialized:
                raise ValueError("stored runtime record is not canonical")
            self._decoded[serialized] = record
        if not isinstance(record, expected_class) or record.root != expected_root:
            raise ValueError("stored runtime type/root does not match canonical bytes")
        return record

    def _join_fields(self, fields: dict[str, str]) -> str:
        """Join internally encoded JSON values in canonical object order."""
        pairs = []
        for key in sorted(fields):
            if key not in self._keys:
                self._keys[key] = canonical_json(key) + ":"
            pairs.append(self._keys[key] + fields[key])
        return "{" + ",".join(pairs) + "}"

    def _field(self, value: object) -> str:
        # Action and result tuples grow by one element at a time. Reuse the
        # exact canonical documents of their immutable members across rows.
        if isinstance(value, SemanticRecord):
            return self.serialize(value)
        if isinstance(value, tuple) and all(isinstance(item, SemanticRecord) for item in value):
            return "[" + ",".join(self.serialize(item) for item in value) + "]"
        return canonical_json(self._record_encoder.value(value))

    def _projection(self, record: RunState | Transition) -> str:
        # A transition embeds the state just checked. Hold one state and no
        # transition strings instead of the uncompressed cumulative history.
        # The shared document builder still decides fields, defaults and
        # metadata. No raw fragments from the database enter this encoder.
        if self._last_state is not None and self._last_state[0] is record:
            return self._last_state[1]
        document = _record_document(record, self._field)
        data = self._join_fields(document.pop("data"))
        fields = {key: canonical_json(value) for key, value in document.items()}
        fields["data"] = data
        text = self._join_fields(fields)
        if isinstance(record, RunState):
            self._last_state = (record, text)
        return text

    def serialize(self, record: SemanticRecord) -> str:
        if type(record) is RunState or type(record) is Transition:
            return self._projection(record)
        cached = self._encoded.get(id(record))
        if cached is None:
            cached = (record, self._record_encoder.serialize(record))
            self._encoded[id(record)] = cached
        return cached[1]


class _RuntimeReader:
    """Read one existing transaction without opening a writer or running migrations."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def _read_snapshot(self, run_id: str) -> _RuntimeHistory | None:
        if not self._connection.in_transaction or self._connection.row_factory is not sqlite3.Row:
            raise RuntimeError("runtime reads require a SQLite row snapshot")
        validate_runtime_schema(self._connection)
        return self._history_locked(run_id)

    def _run_locked(self, run_id: str, codec: _RecordCodec) -> Run | None:
        row = self._connection.execute(
            "SELECT run_id, run_root, serialized FROM runtime_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        run = codec.decode(row["serialized"], Run, expected_root=row["run_root"])
        if run.run_id != row["run_id"] or run.run_id != run_id:
            raise ValueError("stored runtime run identity diverges from canonical bytes")
        return run

    def _events_locked(self, run: Run, codec: _RecordCodec) -> tuple[Event, ...]:
        rows = self._connection.execute(
            """
            SELECT run_id, sequence, event_root, serialized
            FROM runtime_events WHERE run_id = ? ORDER BY sequence
            """,
            (run.run_id,),
        )
        events: list[Event] = []
        for expected_sequence, row in enumerate(rows):
            event = codec.decode(row["serialized"], Event, expected_root=row["event_root"])
            if (
                row["run_id"] != run.run_id
                or row["sequence"] != expected_sequence
                or event.sequence != expected_sequence
                or event.run != run.ref
            ):
                raise ValueError("stored runtime event history has a gap or identity drift")
            events.append(event)
        return tuple(events)

    def _check_projections(
        self, run: Run, transitions: tuple[Transition, ...], codec: _RecordCodec, *, original: bool
    ) -> tuple[Transition, ...]:
        """Compare each materialized copy to the canonical bytes derived by replay.

        The run and its events have already been decoded and validated. Decoding
        the nested trees again would duplicate that work and allow noncanonical
        encodings to pass through normalization unnoticed.
        """
        states = self._connection.execute(
            """
            SELECT state_root, run_id, sequence, serialized
            FROM runtime_states WHERE run_id = ? ORDER BY sequence
            """,
            (run.run_id,),
        )
        rows = self._connection.execute(
            """
            SELECT transition_root, run_id, sequence, event_root,
                   prior_state_root, next_state_root, serialized
            FROM runtime_transitions WHERE run_id = ? ORDER BY sequence
            """,
            (run.run_id,),
        )
        checked: list[Transition] = []
        for sequence, transition in enumerate(transitions):
            state_row, row = states.fetchone(), rows.fetchone()
            if state_row is None or row is None:
                raise ValueError("stored runtime history is incomplete")
            state = transition.next_state
            prior = checked[-1].next_state.ref if checked else None
            # Old and new writers can have identical events but a float versus
            # integer aggregate. Recompute both candidates from paid invoices,
            # then require every persisted byte and predecessor to match.
            if (
                original
                and state_row["state_root"] != state.root
                and any(amount >= 2**53 for amount in state.exact_resource_usage.values())
            ):
                usage = state._original_usage()
                if usage is not None:
                    state = replace(state, resource_usage=usage)
            if state is not transition.next_state or prior != transition.prior_state:
                transition = replace(transition, prior_state=prior, next_state=state)
            if original and any(type(value) is int for value in state.resource_usage.values()):
                original = False
            if (
                state_row["run_id"] != run.run_id
                or state_row["sequence"] != sequence
                or state_row["state_root"] != state.root
                or decode_text(state_row["serialized"]) != codec.serialize(state)
            ):
                raise ValueError("stored runtime state type/root or bytes diverge from replay")
            if (
                row["run_id"] != run.run_id
                or row["sequence"] != sequence
                or row["transition_root"] != transition.root
                or row["event_root"] != transition.event.root
                or row["prior_state_root"] != (None if prior is None else prior.root)
                or row["next_state_root"] != state.root
                or decode_text(row["serialized"]) != codec.serialize(transition)
            ):
                raise ValueError("stored runtime transition type/root or bytes diverge from replay")
            checked.append(transition)
        if states.fetchone() is not None or rows.fetchone() is not None:
            raise ValueError("stored runtime projections exceed event history")
        return tuple(checked)

    def _history_locked(
        self,
        run_id: str,
        codec: _RecordCodec | None = None,
        expected: tuple[Transition, ...] | None = None,
    ) -> _RuntimeHistory | None:
        codec = _RecordCodec() if codec is None else codec
        run = self._run_locked(run_id, codec)
        if run is None:
            return None
        events = self._events_locked(run, codec)
        if not events:
            raise ValueError("stored runtime history is incomplete")
        if expected is None:
            transitions = RuntimeEngine.replay_trace(run, events)
        else:
            # Each new event has already passed strict replay. Compare the
            # actual stored chain with exactly that trace before committing.
            if len(events) != len(expected) or codec.serialize(run) != codec.serialize(
                expected[-1].next_state.run
            ):
                raise ValueError("stored runtime run or history length changed during append")
            transitions = expected
        # Equality of SemanticRecord excludes metadata. Check the event bytes too.
        if any(
            codec.serialize(event) != codec.serialize(transition.event)
            for event, transition in zip(events, transitions, strict=True)
        ):
            raise ValueError("stored runtime transition chain is not exact")
        transitions = self._check_projections(run, transitions, codec, original=expected is None)
        states = tuple(transition.next_state for transition in transitions)

        current = self._connection.execute(
            """
            SELECT run_id, state_root, sequence, transition_root
            FROM runtime_current WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
        if current is None or (
            current["run_id"] != run_id
            or current["state_root"] != states[-1].root
            or current["sequence"] != states[-1].sequence
            or current["transition_root"] != transitions[-1].root
        ):
            raise ValueError("stored runtime current-state projection is incomplete")

        return _RuntimeHistory(run, events, states, transitions)


class SQLiteRuntimeStore(_RuntimeReader):
    """Replay-checked runtime storage with one transaction at a time per handle.

    Threads may share a handle. Independent handles use SQLite's transaction
    isolation, so a reader sees one committed prefix throughout its replay.
    """

    SCHEMA_VERSION = RUNTIME_SCHEMA_VERSION

    def __init__(self, path: str | Path = ":memory:", *, compress: bool = False) -> None:
        if type(compress) is not bool:
            raise TypeError("compress must be a boolean")
        self._compress = compress
        if not isinstance(path, (str, Path)):
            raise TypeError("SQLite runtime path must be text or a Path")
        self._lock = RLock()
        super().__init__(sqlite3.connect(str(path), check_same_thread=False))
        self._connection.row_factory = sqlite3.Row
        self._closed = False
        self._connection.execute("PRAGMA foreign_keys = ON")
        try:
            migrate_runtime_schema(self._connection)
        except Exception:
            self._connection.close()
            self._closed = True
            raise

    @property
    def schema_version(self) -> int:
        with self._lock:
            self._ensure_open()
            row = self._connection.execute(
                "SELECT version FROM runtime_schema WHERE component = ?",
                (RUNTIME_SCHEMA_COMPONENT,),
            ).fetchone()
            if row is None:
                raise ValueError("SQLite runtime schema metadata is missing")
            return int(row[0])

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("SQLite runtime store is closed")

    def _encode(self, serialized: str) -> str:
        return encode_text(serialized) if self._compress else serialized

    @property
    def supports_atomic_updates(self) -> bool:
        # Do not route around a subclass or instance that gates single writes.
        return getattr(self.append, "__func__", None) is SQLiteRuntimeStore.append

    def append(self, transition: Transition) -> RunState:
        if not isinstance(transition, Transition):
            raise TypeError("runtime append requires a Transition")
        with self._lock:
            return self._commit_locked((transition,))

    def append_batch(self, transitions: Sequence[Transition]) -> RunState | None:
        """Commit an ordered update across one or more runs in one transaction."""
        if not self.supports_atomic_updates:
            raise TypeError("an append override must explicitly support atomic updates")
        batch = _transitions(transitions)
        with self._lock:
            self._ensure_open()
            return self._commit_locked(batch) if batch else None

    def _commit_locked(self, batch: tuple[Transition, ...]) -> RunState:
        self._ensure_open()
        codec = _RecordCodec()
        traces: dict[str, list[Transition]] = {}
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            validate_runtime_schema(self._connection)
            for run_id in dict.fromkeys(item.next_state.run.run_id for item in batch):
                history = self._history_locked(run_id, codec)
                traces[run_id] = [] if history is None else list(history.transitions)
            for transition in batch:
                self._append_locked(transition, traces[transition.next_state.run.run_id], codec)

            # A later write (including a trigger) can affect an earlier run.
            # Recheck every touched run after the final insert and before commit.
            for run_id, trace in traces.items():
                if self._history_locked(run_id, codec, tuple(trace)) is None:
                    raise ValueError("runtime history disappeared during append")
            result = traces[batch[-1].next_state.run.run_id][-1].next_state
            self._connection.commit()
            return result
        except BaseException as error:
            self._connection.rollback()
            if not isinstance(error, Exception) or isinstance(
                error, (TypeError, ValueError, RSITransitionError)
            ):
                raise
            raise ValueError("SQLite runtime transition append failed") from error

    def _append_locked(
        self, transition: Transition, trace: list[Transition], codec: _RecordCodec
    ) -> None:
        run = transition.next_state.run
        run_id = run.run_id
        transition_bytes = codec.serialize(transition)
        sequence = transition.event.sequence
        if 0 <= sequence < len(trace):
            if codec.serialize(trace[sequence]) == transition_bytes:
                return
            raise ValueError("duplicate runtime transition has divergent bytes or position")

        prior = trace[-1].next_state if trace else None
        run_bytes = codec.serialize(run)
        if prior is None:
            if sequence != 0 or transition.prior_state is not None:
                raise RSITransitionError("new runtime history must begin at transition zero")
        else:
            if codec.serialize(prior.run) != run_bytes:
                raise ValueError("runtime transition run diverges from stored run bytes")
            if sequence != prior.sequence + 1:
                raise RSITransitionError("runtime transition sequence is not append-only")
            if transition.prior_state != prior.ref:
                raise RSITransitionError("runtime transition does not cite current state")
            if transition.event.previous_event != prior.last_event:
                raise RSITransitionError("runtime event does not cite current event")

        # The historical rounding exception in replay_trace must never apply
        # to a newly appended event, even when supplied alongside the prefix.
        expected = RuntimeEngine._replay_event(run, prior, transition.event)
        if codec.serialize(expected) != transition_bytes:
            raise RSITransitionError(
                "runtime transition is not the deterministic result of its event history"
            )
        event_bytes = codec.serialize(transition.event)
        state_bytes = codec.serialize(transition.next_state)
        if prior is None:
            self._connection.execute(
                "INSERT INTO runtime_runs(run_id, run_root, serialized) VALUES (?, ?, ?)",
                (run_id, run.root, self._encode(run_bytes)),
            )
        self._connection.execute(
            """
            INSERT INTO runtime_events(run_id, sequence, event_root, serialized)
            VALUES (?, ?, ?, ?)
            """,
            (
                run_id,
                transition.event.sequence,
                transition.event.root,
                self._encode(event_bytes),
            ),
        )
        self._connection.execute(
            """
            INSERT INTO runtime_states(state_root, run_id, sequence, serialized)
            VALUES (?, ?, ?, ?)
            """,
            (
                transition.next_state.root,
                run_id,
                transition.event.sequence,
                self._encode(state_bytes),
            ),
        )
        self._connection.execute(
            """
            INSERT INTO runtime_transitions(
                transition_root, run_id, sequence, event_root,
                prior_state_root, next_state_root, serialized
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transition.root,
                run_id,
                transition.event.sequence,
                transition.event.root,
                None if transition.prior_state is None else transition.prior_state.root,
                transition.next_state.root,
                self._encode(transition_bytes),
            ),
        )
        if prior is None:
            self._connection.execute(
                """
                INSERT INTO runtime_current(run_id, state_root, sequence, transition_root)
                VALUES (?, ?, ?, ?)
                """,
                (
                    run_id,
                    transition.next_state.root,
                    transition.event.sequence,
                    transition.root,
                ),
            )
        else:
            updated = self._connection.execute(
                """
                UPDATE runtime_current
                SET state_root = ?, sequence = ?, transition_root = ?
                WHERE run_id = ? AND state_root = ? AND sequence = ?
                """,
                (
                    transition.next_state.root,
                    transition.event.sequence,
                    transition.root,
                    run_id,
                    prior.root,
                    prior.sequence,
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("runtime current state changed during append")

        trace.append(expected)

    def _read_history(self, run_id: str) -> _RuntimeHistory | None:
        with self._lock:
            self._ensure_open()
            run_id = _require_run_id(run_id)
            self._connection.execute("BEGIN")
            try:
                history = self._read_snapshot(run_id)
                self._connection.commit()
                return history
            except BaseException:
                self._connection.rollback()
                raise

    def load(self, run_id: str) -> RunState | None:
        """Load current state only after validating and replaying its entire history."""

        history = self._read_history(run_id)
        return None if history is None else history.state

    def events(self, run_id: str) -> tuple[Event, ...]:
        history = self._read_history(run_id)
        return () if history is None else history.events

    def transitions(self, run_id: str) -> tuple[Transition, ...]:
        history = self._read_history(run_id)
        return () if history is None else history.transitions

    def resume(self, run_id: str) -> RunState | None:
        """Replay and return the exact durable continuation point for a run."""

        return self.load(run_id)

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._connection.close()
                self._closed = True

    def __enter__(self) -> SQLiteRuntimeStore:
        with self._lock:
            self._ensure_open()
            return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
