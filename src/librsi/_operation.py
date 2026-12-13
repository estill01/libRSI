"""Reuse decoded immutable action payloads only within one synchronous operation."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from .identity import FrozenMap, thaw

if TYPE_CHECKING:
    from .records import SemanticRecord

_cache: ContextVar[dict[int, tuple[FrozenMap, SemanticRecord]] | None] = ContextVar(
    "operation_payloads", default=None
)


@contextmanager
def decoding_scope() -> Iterator[None]:
    """Do not keep references between requests, after errors or in copied contexts."""
    local: dict[int, tuple[FrozenMap, SemanticRecord]] = {}
    token = _cache.set(local)
    try:
        yield
    finally:
        local.clear()
        _cache.reset(token)


def action_record(payload: Mapping[str, Any]) -> SemanticRecord:
    """Reuse only the very same frozen envelope. Never key on an asserted root."""
    from .records import record_from_dict

    cache = _cache.get()
    if cache is not None and type(payload) is FrozenMap:
        found = cache.get(id(payload))
        if found is not None and found[0] is payload:
            return found[1]
    result = record_from_dict(thaw(payload))
    if cache is not None and type(payload) is FrozenMap and len(cache) < 64:
        cache[id(payload)] = payload, result
    return result
