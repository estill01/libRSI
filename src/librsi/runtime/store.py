"""Backend-neutral persistence contract for authoritative runtime history."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .records import Event, RunState, Transition


@runtime_checkable
class RuntimeStore(Protocol):
    """Replaceable append-only storage for replayable semantic runs."""

    def append(self, transition: Transition) -> RunState: ...

    def load(self, run_id: str) -> RunState | None: ...

    def events(self, run_id: str) -> tuple[Event, ...]: ...

    def transitions(self, run_id: str) -> tuple[Transition, ...]: ...

    def resume(self, run_id: str) -> RunState | None: ...

    def close(self) -> None: ...


@runtime_checkable
class AtomicRuntimeStore(RuntimeStore, Protocol):
    """Optional extension for stores that can commit a whole update or none of it."""

    @property
    def supports_atomic_updates(self) -> bool: ...

    def append_batch(self, transitions: Sequence[Transition]) -> RunState | None:
        """Append in order. Return the last run's current state, or None for an empty update."""
        ...


def _transitions(transitions: Sequence[Transition]) -> tuple[Transition, ...]:
    if isinstance(transitions, (str, bytes, bytearray)) or not isinstance(transitions, Sequence):
        raise TypeError("runtime transitions must be a sequence")
    batch = tuple(transitions)
    if any(not isinstance(item, Transition) for item in batch):
        raise TypeError("runtime transitions must contain Transition values")
    return batch


def persist_transitions(
    store: RuntimeStore,
    transitions: Sequence[Transition],
) -> RunState | None:
    """Persist one bounded workflow update, atomically when supported.

    The base RuntimeStore contract still allows a committed prefix on failure.
    Callers that require atomicity can check the extension and call append_batch.
    """
    if not isinstance(store, RuntimeStore):
        raise TypeError("runtime persistence requires a RuntimeStore")
    batch = _transitions(transitions)
    if (
        len(batch) > 1
        and isinstance(store, AtomicRuntimeStore)
        and store.supports_atomic_updates is True
    ):
        return store.append_batch(batch)
    state: RunState | None = None
    for transition in batch:
        state = store.append(transition)
    return state
