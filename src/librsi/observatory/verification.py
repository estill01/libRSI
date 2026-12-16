"""Check a saved Observatory export and optionally compare with its owning journal.

This module never authorizes a job. The caller, not the document, chooses the source.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from .contracts import Document, amounts, canonical, digest, require
from .journal import MAX_EVENTS, MAX_HISTORY, SCHEMA, CorruptHistory, _Account, _check_link
from .reports import RECORDING, recording

if TYPE_CHECKING:
    from .native import Native
    from .service import Service
    from .supervisor import Observatory


MAX_EXPORT_BYTES = 64 * 1024 * 1024
_HASH = re.compile("[0-9a-f]{64}")


def _object(pairs: list[tuple[str, Any]]) -> Document:
    result = dict(pairs)
    require(len(result) == len(pairs), "Repeated JSON key")
    return result


def _number(token: str) -> float:
    n = float(token)
    # The writer uses Python's round-trippable JSON representation. Do not
    # silently round a substituted decimal into an earlier measurement.
    require(math.isfinite(n) and Decimal(token) == Decimal(repr(n)), "Changed precision")
    return n


def _chain(row: Document) -> int:
    """Recompute every public link. Only the owner can check the private first binding."""
    events = row["events"]
    previous = events[0]["previous"]
    require(_HASH.fullmatch(previous) and events[0]["state"] == "queued", "First event")
    require(row["started"] == events[0]["at"], "Start mismatch")
    state = "queued"
    account = _Account()
    for position, event in enumerate(events, 1):
        state = _check_link(event, position, previous, state)
        body = {k: v for k, v in event.items() if k != "revision"}
        previous = digest(body)
        require(previous == event["revision"], "Broken event hash")
        account.observe(event)
    require(previous == row["revision"], "Broken chain")
    fields = account.fields()
    require(canonical(fields["usage"]) == canonical(row["usage"]), "Different totals")
    require(row.get("unconfirmed_model_use") is fields.get("unconfirmed_model_use"), "Pending cost")
    return len(events)


def _check(content: bytes) -> tuple[Document, int]:
    row = json.loads(content.decode("utf-8"), object_pairs_hook=_object, parse_float=_number)
    require(type(row) is dict and row["schema"] == SCHEMA, "Expected an Observatory snapshot")
    mode = row["mode"]
    require(mode in ("native", "live", "demo", "example"), "Invalid source")
    base = {
        "schema",
        "id",
        "mode",
        "started",
        "updated",
        "revision",
        "state",
        "seq",
        "plan",
        "events",
        "usage",
        "outcome",
    }
    if mode == "native":
        base.update({"limitation", "next_step"})
    elif mode == "example":
        base.add("recorded_run")
    elif row.get("unconfirmed_model_use") is True:
        base.add("unconfirmed_model_use")
    require(set(row) == base and type(row["plan"]) is dict, "Unexpected envelope")
    require(
        row["id"] == RECORDING
        if mode == "example"
        else re.fullmatch(mode + "-[0-9a-f]{32}", row["id"]),
        "Invalid journal identity",
    )
    require(_HASH.fullmatch(row["revision"]), "Invalid revision")
    events = row["events"]
    n = row["seq"]
    maximum = MAX_HISTORY if mode in ("live", "demo") else MAX_EVENTS
    require(
        type(n) is int and type(events) is list and 1 <= n == len(events) <= maximum,
        "Invalid prefix",
    )
    for i, event in enumerate(events, 1):
        require(
            type(event) is dict and type(event["seq"]) is int and i == event["seq"], "Missing event"
        )
        require(i == n or "outcome" not in event, "Early outcome")
        amounts(event.get("usage"))
    last = events[-1]
    require(row["updated"] == last["at"] and row["state"] == last["state"], "Different checkpoint")
    require(
        (row["state"] == "completed") == isinstance(row["outcome"], dict), "Incomplete decision"
    )
    require(canonical(last.get("outcome")) == canonical(row["outcome"]), "Different decision")
    if mode == "native":
        # The revision is a handle for a consistent reading of the source.
        # A projected stage does not carry the private journal's hash chain.
        require(row["started"] is None and all(e["at"] is None for e in events), "Unexpected time")
        for k in ("usage", "limitation", "next_step"):
            require(canonical(row[k]) == canonical(last[k]), "Different native checkpoint")
        return row, 0
    return row, _chain(row)


def verify_export(
    content: bytes,
    *,
    expected_sha256: str | None = None,
    source: Service | Native | Observatory | None = None,
) -> Document:
    """Check exact file bytes, visible events and any explicitly selected original.

    Give the SHA-256 from a trusted export window or supply a local reader.
    Native views require one of these because their public events are projections.
    A journal match establishes agreement at one prefix, never scientific validity.
    No callbacks, model calls, controls or imports selected by file contents run.
    """
    require(
        type(content) is bytes and 0 < len(content) <= MAX_EXPORT_BYTES, "Invalid snapshot size"
    )
    actual = hashlib.sha256(content).hexdigest()
    require(expected_sha256 is None or actual == expected_sha256, "The file SHA-256 differs.")
    try:
        row, links = _check(content)
        normalized = canonical(row)
    except (
        TypeError,
        AttributeError,
        ValueError,
        KeyError,
        RecursionError,
        InvalidOperation,
        OverflowError,
        CorruptHistory,
    ) as exc:
        raise ValueError("The JSON snapshot is incomplete or inconsistent.") from exc

    mode = row["mode"]
    origin: str | None = None
    if source is not None:
        try:
            from .native import Native
            from .service import _projection

            # Compare all fields, including the revision, to a single read.
            original = source.read(row["id"], through=row["seq"])
            if isinstance(source, Native):
                original = _projection(original)
            require(canonical(original) == normalized, "Different source data")
        except (
            KeyError,
            ValueError,
            OSError,
            RuntimeError,
            TypeError,
            OverflowError,
            sqlite3.Error,
            RecursionError,
        ) as exc:
            raise ValueError(
                "The selected source cannot reproduce this exact prefix. Check the owner, revision and captions."
            ) from exc
        origin = (
            "packaged-example"
            if mode == "example"
            else "native"
            if mode == "native"
            else "workspace"
        )
    elif mode == "example":
        require(normalized == canonical(recording(row["seq"])), "Packaged example differs.")
        origin = "packaged-example"
    elif mode == "native" and expected_sha256 is None:
        raise ValueError(
            "A native view requires the original --watch directory or the trusted file SHA-256."
        )

    return dict(
        schema="librsi.observatory-check/v1",
        mode=mode,
        id=row["id"],
        through=row["seq"],
        revision=row["revision"],
        sha256=actual,
        matched_sha256=expected_sha256 is not None,
        matched_source=origin,
        event_hashes=links,
        scope=(
            "The selected source reproduced this prefix."
            if origin
            else "The file matches the supplied fingerprint. No journal comparison."
            if expected_sha256 is not None
            else "Internal event consistency only. No trusted file or journal comparison."
        ),
        limitation="No experiment was repeated. Source agreement cannot establish independence, effectiveness or deployment.",
    )
