"""Commit a local comparison only after its two metered calls are settled."""

from __future__ import annotations

import sqlite3
from decimal import Decimal

from ..identity import FrozenMap, digest
from ._account import Record, amounts, require
from ._schedule import check_worker
from ._session_db import put_receipt, receipt_row, remember
from .host import total
from .store import SessionStore, _revision

ARMS = ("baseline", "challenger")


def concurrent_peak(db: sqlite3.Connection, account: Record, receipt: Record) -> None:
    """Conservatively count the pair as concurrent, even if exact peaks differ.

    Each action reserves and releases only its own slice. The last invoice
    establishes the shared peak in the very same transaction, including when
    the owner reconciles a lost worker after cancellation or grant expiry.
    """
    request = receipt["request"]
    parent = request["parallel_trial"]
    arm = request["arm"]
    if arm not in ARMS or receipt["action_id"] != f"{parent}:{arm}":
        raise ValueError("invalid parallel trial identity")
    other = ARMS[1 - ARMS.index(arm)]
    previous = receipt_row(db, receipt["session_id"], f"{parent}:{other}")
    if not previous or previous["request"] != {**request, "arm": other}:
        raise ValueError("incompatible parallel trial reservation")
    if previous["status"] not in ("settled", "failed"):
        return
    if all("memory_mb" not in r["actual"] for r in (previous, receipt)):
        return
    peak = sum(
        (Decimal(str(r["actual"].get("memory_mb", 0))) for r in (previous, receipt)), Decimal(0)
    )
    receipt["peak_mb"] = amounts({"memory_mb": peak})["memory_mb"]
    for key in ("spent", "period_spent"):
        if key == "spent" or account["period"] in (receipt["period"], previous["period"]):
            account[key]["memory_mb"] = max(account[key].get("memory_mb", 0), peak)


def join(
    store: SessionStore,
    token: Record,
    *,
    action: str,
    request: Record,
    children: tuple[Record, ...],
    result: Record,
    failed: bool,
    lease: str | None,
) -> Record:
    """Attach a deterministic, zero-price outcome with no external dispatch window."""
    sid = token["session_id"]
    costs = total(*(r["actual"] for r in children))
    if "memory_mb" in costs:
        costs["memory_mb"] = max(r.get("peak_mb", 0) for r in children)
    payload = FrozenMap(
        {
            **result,
            "child_cost": costs,
            "children": [
                dict(action_id=r["action_id"], status=r["status"], invoice=r["invoice"])
                for r in children
            ],
        }
    ).to_dict()
    invoice = digest([{}, payload, failed])
    identity = digest(["development-comparison-v1", action, request])
    with store._change(sid) as (db, account):
        _revision(account, token["revision"])
        require(account, "search")
        check_worker(db, account, lease)
        pending = account["state"]["pending"]
        if (
            action != f"search:{pending['index']}"
            or request["plan"] != account["binding"]
            or request["decision"] != pending["intent"]["id"]
        ):
            raise ValueError("parallel trial does not match the frozen decision")
        for child, arm in zip(children, ARMS, strict=True):
            current = receipt_row(db, sid, f"{action}:{arm}")
            if (
                current != child
                or child["stage"] != "search"
                or child["status"] not in ("settled", "failed")
                or child["request"] != {**request, "parallel_trial": action, "arm": arm}
                or child["invoice"]
                != digest([child["actual"], child["result"], child["status"] == "failed"])
            ):
                raise ValueError("parallel child changed before comparison")
        if not remember(db, sid, "action", action, identity):
            previous = receipt_row(db, sid, action)
            if not previous or previous["invoice"] != invoice:
                raise ValueError("conflicting parallel comparison")
            return previous
        receipt = dict(
            session_id=sid,
            action_id=action,
            stage="search",
            request=request,
            identity=identity,
            invoice=invoice,
            status="failed" if failed else "settled",
            actual={},
            maximum={},
            result=payload,
            final=False,
            credit={},
            protect={},
            reserved_at=account["now"],
            settled_at=account["now"],
            run_id=(account["run"] or {}).get("run_id"),
        )
        put_receipt(db, receipt)
        return receipt
