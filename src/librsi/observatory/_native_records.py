"""Project checked native records onto a fixed vocabulary of public aggregates."""

from __future__ import annotations

import base64
import json
import sqlite3
from collections.abc import Mapping
from decimal import localcontext
from typing import Any

from .contracts import Document, _point, amounts, evidence_map, require

_METERS = frozenset(
    (
        "evaluations",
        "compute_units",
        "units",
        "tokens",
        "model_calls",
        "cost_usd",
        "memory_mb",
        "seconds",
        "dollars",
    )
)
_MAX_EVENTS = 500
_RUNTIME_TITLES = {
    "run_started": "Run started",
    "action_requested": "Action requested",
    "action_succeeded": "Action succeeded",
    "action_failed": "Action failed",
    "action_cancelled": "Action cancelled",
    "run_completed": "Run completed",
    "run_failed": "Run failed",
    "run_cancelled": "Run cancelled",
}
_SESSION_STATES = {"running", "completed", "cancelled", "paused"}
_RECEIPT_STATES = {"reserved", "dispatched", "settled", "failed", "released"}


def _meters(data: Mapping[str, Any]) -> Document:
    return amounts({k: v for k, v in data.items() if k in _METERS})


def _count(value: int) -> int:
    require(type(value) is int and value >= 0, "Invalid count")
    return value


class _Timeline:
    """All display text is generated here. Never copy native free text or labels."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.events: list[Document] = []

    def add(
        self,
        kind: str,
        title: str,
        detail: str,
        state: str,
        *,
        evidence: Document,
        usage: Document | None = None,
        sample: Document | None = None,
        disposition: str = "",
    ) -> None:
        require(len(self.events) < _MAX_EVENTS, "Too many events")
        self.events.append(
            dict(
                kind=kind,
                title=title,
                detail=detail,
                seq=len(self.events) + 1,
                state=state,
                at=None,
                source=self.source,
                actor="",
                evidence=evidence_map(evidence),
                usage=amounts(usage),
                sample=_point(sample),
                disposition=disposition,
                limitation="",
                next_step="",
            )
        )

    def finish(
        self,
        limits: Document,
        limitation: str,
        next_step: str,
        *,
        baseline: str = "",
        observed: str = "",
        verified: str = "",
        approved: str = "",
        active: str = "",
    ) -> Document:
        last = self.events[-1]
        last.update(limitation=limitation, next_step=next_step)
        return dict(
            steps=len(self.events),
            events=self.events,
            state=last["state"],
            limits=amounts(limits),
            usage=last["usage"],
            limitation=limitation,
            next_step=next_step,
            baseline=baseline,
            observed=observed,
            verified=verified,
            approved=approved,
            active=active,
        )


def _runtime_scope(db: sqlite3.Connection, key: str) -> None:
    """Bound expanded history and refuse host record constructors before replay."""
    from .._storage import _PREFIX, decode_text
    from ..records import _RECORD_SCHEMA, _RECORD_TYPES

    external = {
        name
        for name, cls in _RECORD_TYPES.copy().items()
        if not cls.__module__.startswith("librsi.")
    }
    remaining = 64 * 1024**2
    for table in ("runtime_runs", "runtime_events", "runtime_states", "runtime_transitions"):
        count = 0
        decoded = table in {"runtime_runs", "runtime_events"}
        # States and transitions are byte-compared to the replay. Only run
        # and event documents will be decoded into registered record classes.
        sql = f"SELECT serialized FROM {table} WHERE run_id=?"
        for (text,) in db.execute(sql, (key,)):
            count += 1
            require(count <= _MAX_EVENTS, "Too many runtime records")
            if text.startswith(_PREFIX):
                header = base64.b64decode(text[len(_PREFIX) : len(_PREFIX) + 8], validate=True)
                remaining -= int.from_bytes(header[:4])
            else:
                remaining -= len(text.encode())
            require(remaining >= 0, "Expanded runtime history is too large")
            if external and decoded:
                stack = [json.loads(decode_text(text))]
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
        require(count, "Missing runtime records")


def _runtime(db: sqlite3.Connection, key: str) -> Document:
    from ..runtime.sqlite import _RuntimeReader

    _runtime_scope(db, key)
    history = _RuntimeReader(db)._read_snapshot(key)
    if history is None:
        raise ValueError("Missing runtime history")
    timeline = _Timeline("SQLiteRuntimeStore · checked transition replay")
    budget = history.run.budget
    for step in history.transitions:
        state, event = step.next_state, step.event
        failure = event.failure or (event.result.failure if event.result else None)
        evidence = dict(
            sequence=event.sequence,
            actions=state.action_count,
            pending=len(state.pending_actions),
            retries=state.retry_count,
            failures=len(state.failures),
            action_limit=budget.max_actions,
            retry_limit=budget.max_retries,
            failure_limit=budget.max_failures,
            failure_class=failure.classification if failure else None,
            charges=_meters(event.result.resource_usage) if event.result else {},
        )
        terminal = state.status in {"completed", "cancelled", "failed"}
        timeline.add(
            "decision" if terminal else "plan" if event.kind == "run_started" else "stage",
            _RUNTIME_TITLES[event.kind],
            f"{state.action_count} action{'s' if state.action_count != 1 else ''} requested, {len(state.pending_actions)} pending, "
            f"{len(state.failures)} failures.",
            state.status,
            evidence=evidence,
            usage=_meters(state.resource_usage),
            disposition=state.status if terminal else "",
        )
    return timeline.finish(
        _meters(budget.resource_limits),
        "Run status reflects committed events. Completion alone establishes no measured improvement.",
        "Inspect the host outcome." if terminal else "Watch for another committed transition.",
    )


def _session(db: sqlite3.Connection, key: str) -> Document:
    from ..resources.ledger import _ACCOUNTING
    from ..sessions._account import decode, snapshot
    from ..sessions._session_db import _read_account
    from ..sessions.store import _receipts

    count = db.execute("SELECT count(*) FROM session_receipts WHERE session=?", (key,)).fetchone()[
        0
    ]
    require(count < _MAX_EVENTS, "Too many session receipts")
    keys = db.execute("SELECT count(*) FROM session_keys WHERE session=? AND kind='action'", (key,))
    require(keys.fetchone()[0] <= count, "Missing session receipts")
    # Use the same checkpoint and action identity checks as SessionStore.snapshot.
    # Stay at the persisted clock, even for expired grants or custom host clocks.
    with localcontext(_ACCOUNTING):
        account = snapshot(decode(_read_account(db, key, with_state=True)))
    status = account["status"]
    require(status in _SESSION_STATES, "Invalid session state")
    timeline = _Timeline("SessionStore · durable receipts")
    open_actions = 0
    for index, receipt in enumerate(_receipts(db, key), 1):
        action = receipt["status"]
        require(action in _RECEIPT_STATES, "Invalid receipt state")
        if action in {"reserved", "dispatched"}:
            open_actions += 1
        timeline.add(
            "stage",
            f"Action {index} · {action}",
            "Latest receipt in reservation order. Maximum and actual charges are separate.",
            action,
            disposition=action,
            evidence=dict(
                maximum=_meters(receipt["maximum"]),
                minimum=_meters(receipt.get("minimum") or {}),
                actual=_meters(receipt["actual"]) if receipt["actual"] is not None else None,
                overrun=receipt.get("overrun") is True,
            ),
        )
    require(_count(account["open"]) == open_actions, "Missing session reservation")
    timeline.add(
        "checkpoint",
        f"Session {status}",
        f"{count} retained receipts, {open_actions} unsettled. "
        "Cancellation alone cannot settle already dispatched work.",
        status,
        usage=_meters(account["spent"]),
        disposition=status,
        evidence=dict(
            open_actions=open_actions,
            reserved=_meters(account["reserved"]),
            available=_meters(account["available"]),
            revision=_count(account["revision"]),
            expired_at_checkpoint=account["expired"] is True,
        ),
    )
    return timeline.finish(
        _meters(account["caps"]),
        "Receipts show their latest state at the saved checkpoint. "
        "The host owns the clock and determines current authority and worker liveness.",
        "Reconcile outstanding actions with the host."
        if open_actions
        else "Inspect the host for the next authorized action.",
    )


def project(db: sqlite3.Connection, kind: str, key: str) -> Document:
    if kind == "runtime":
        return _runtime(db, key)
    if kind == "session":
        return _session(db, key)
    from ._native_investigation import investigation

    return investigation(db, key)
