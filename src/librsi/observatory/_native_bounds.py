"""Bound native replay before constructing records or projecting their contents."""

from __future__ import annotations

import base64
import json
import sqlite3
from typing import Any

from .contracts import require

MAX_EVENTS = 500
MAX_EXPANDED = 64 * 1024**2


def _host_types() -> set[str]:
    from ..records import _RECORD_TYPES

    return {
        name
        for name, cls in _RECORD_TYPES.copy().items()
        if not cls.__module__.startswith("librsi.")
    }


def builtin_records(data: Any, external: set[str] | None = None) -> None:
    """Native reads have no authority to invoke a host's record constructors."""
    from ..records import _RECORD_SCHEMA

    external = _host_types() if external is None else external
    if not external:
        return
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            if item.get("$schema") == _RECORD_SCHEMA:
                require(
                    item.get("record_type") not in external,
                    "Host record types require an explicit adapter",
                )
            stack.extend(item.values())


def runtime_scope(db: sqlite3.Connection, key: str, remaining: int = MAX_EXPANDED) -> int:
    """Bound both stored and expanded records across all children of one pass."""
    from .._storage import _PREFIX, decode_text

    external = _host_types()
    for table in ("runtime_runs", "runtime_events", "runtime_states", "runtime_transitions"):
        count = 0
        decoded = table in {"runtime_runs", "runtime_events"}
        # States and transitions are byte-compared to the replay. Only run
        # and event documents will be decoded into registered record classes.
        sql = f"SELECT serialized FROM {table} WHERE run_id=?"
        for (text,) in db.execute(sql, (key,)):
            count += 1
            require(count <= MAX_EVENTS, "Too many runtime records")
            if text.startswith(_PREFIX):
                header = base64.b64decode(text[len(_PREFIX) : len(_PREFIX) + 8], validate=True)
                require(text.isascii(), "Invalid runtime encoding")
                remaining -= max(len(text), int.from_bytes(header[:4]))
            else:
                remaining -= len(text.encode())
            require(remaining >= 0, "Expanded runtime history is too large")
            if external and decoded:
                builtin_records(json.loads(decode_text(text)), external)
        require(count, "Missing runtime records")
    return remaining
