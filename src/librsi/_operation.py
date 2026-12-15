"""Reuse decoded immutable action payloads only within one synchronous operation."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from os import getpid
from threading import get_ident
from typing import TYPE_CHECKING, Any

from .identity import FrozenMap, thaw

if TYPE_CHECKING:
    from .records import SemanticRecord


class _Scope:
    """A copied context can outlive its owner or run on a different worker."""

    def __init__(self) -> None:
        self.owner = (getpid(), get_ident())
        self.entries: dict[int, tuple[FrozenMap, SemanticRecord]] | None = {}


_scope: ContextVar[_Scope | None] = ContextVar("operation_payloads", default=None)


@contextmanager
def decoding_scope() -> Iterator[None]:
    """Discard all entries on exit and disable reuse even in a saved context."""
    local = _Scope()
    token = _scope.set(local)
    try:
        yield
    finally:
        local.entries = None
        _scope.reset(token)


def action_record(payload: Mapping[str, Any]) -> SemanticRecord:
    """Reuse only the very same frozen envelope. Never key on an asserted root."""
    from .records import record_from_dict

    scope = _scope.get()
    if type(payload) is not FrozenMap or scope is None or scope.owner != (getpid(), get_ident()):
        return record_from_dict(thaw(payload))
    entries = scope.entries
    if entries is None:
        return record_from_dict(thaw(payload))
    found = entries.get(id(payload))
    if found is not None and found[0] is payload:
        return found[1]
    result = record_from_dict(thaw(payload))
    if len(entries) < 64:
        entries[id(payload)] = payload, result
    return result
