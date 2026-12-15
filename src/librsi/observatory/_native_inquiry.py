"""Read the last saved acquisition without contacting its source or checking live rights."""

from __future__ import annotations

from ..discovery.acquisition import outstanding
from ..identity import digest
from ..sessions._account import meters, number
from ..sessions._trials import ARMS
from ._native_records import _meters
from .contracts import Document, require

_KINDS = {"expert", "adjudication", "dataset", "document", "external", "preference"}
_DECLINED = {"denied", "revoked", "expired", "cancelled", "overrun"}


def _request(account: Document, row: Document, receipt: Document) -> Document:
    """Check the saved reservation against the plan, choice and grant."""
    request = receipt["request"]
    grant = request["inquiry"]
    require(
        receipt["action_id"] == "question:" + digest([account["session_id"], row["intent"]["id"]])
        and request["plan"] == account["binding"]
        and request["method"] == row["method"]
        and grant["content_root"] == digest(request["fields"])
        and set(request["fields"]) == set(grant["allow"])
        and grant["permitted"] is True
        and grant["contains_answers"] is False
        and type(grant["operational"]) is bool
        and type(grant["revocable"]) is bool,
        "Inconsistent inquiry binding",
    )
    maximum = receipt["maximum"]
    parts = ["acquisition", maximum, False, request, receipt["protect"], (), ()]
    if hold := receipt.get("lifetime_hold"):
        parts.append(hold)
    require(
        receipt["final"] is False
        and digest(parts) == receipt["identity"]
        and meters(maximum) == meters(row["acquisition"]) == meters(grant["maximum"]),
        "Inconsistent request reservation",
    )
    deadline = number(grant["expires_at"], positive=True)
    if account["expires_at"] is not None:
        deadline = min(deadline, account["expires_at"])
    require(
        number(request["valid_before"], positive=True) == deadline,
        "Inconsistent request expiry",
    )
    return grant


def _settled(receipt: Document, grant: Document, now: float) -> str:
    """A late or invalid answer can incur a real debit while losing its reference."""
    result = receipt["result"]
    if (
        receipt["status"] == "failed"
        and result == {"error": "reconciled_without_result"}
        and "answer_root" not in receipt
        and "submission" not in receipt
    ):
        return "reconciled"
    require(
        receipt["answer_root"] == digest({k: v for k, v in receipt.items() if k != "answer_root"})
        and result["respondent"] == grant["respondent"]
        and number(receipt["dispatched_at"]) <= number(receipt["settled_at"]) <= now,
        "Inconsistent inquiry answer",
    )
    disposition = result["disposition"]
    if receipt["status"] == "settled":
        require(
            disposition == "accepted"
            and receipt["invoice"] == receipt["submission"]
            and not receipt["overrun"]
            and result["reference"]
            and receipt["settled_at"] < receipt["request"]["valid_before"],
            "Invalid accepted answer",
        )
    else:
        require(
            disposition in _DECLINED and result["reference"] is None,
            "Invalid declined answer",
        )
    return disposition


def inquiry(account: Document, receipts: list[Document]) -> Document | None:
    """The latest linked request only. An inquiry by itself grants no authority."""
    state = account["state"]
    if state.get("discovery_schema") != 1:
        return None
    rows = state["rounds"] + ([state["pending"]] if "pending" in state else [])
    questions = {row["question_id"]: row for row in rows if "question_id" in row}
    linked = [r for r in receipts if r["stage"] == "acquisition" and r["action_id"] in questions]
    if not linked:
        return None
    receipt = linked[-1]
    row = questions[receipt["action_id"]]
    if "learning_withheld" in row:
        return None
    grant = _request(account, row, receipt)
    now = number(account["now"])
    expired = now >= receipt["request"]["valid_before"]
    status = receipt["status"]
    pending = status in ("dispatched", "reserved")
    if pending:
        [question] = outstanding([receipt], now)
        status = question["status"]
    elif status in ("settled", "failed"):
        status = _settled(receipt, grant, now)
        if status == "accepted":
            expired |= now >= receipt["settled_at"] + number(grant["retention"], positive=True)
    if "acquisition_cost" in row:
        require(
            row["acquisition_cost"] == (receipt["actual"] or {}).get("dollars", 0),
            "Inconsistent acquisition cost",
        )
    # A refused answer can itself be the search_action. Only a separate
    # search receipt establishes that the comparison reached its own stage.
    action = f"search:{row['index']}"
    keys = {action, *(f"{action}:{arm}" for arm in ARMS)}
    trials = {r["action_id"]: r for r in receipts if r["action_id"] in keys}
    for trial in trials.values():
        require(
            status == "accepted"
            and trial["stage"] == "search"
            and trial["request"]["plan"] == account["binding"]
            and digest(trial["request"]["configuration"]) == row["intent"]["candidate"],
            "Inconsistent acquisition trial",
        )
    return dict(
        count=len(linked),
        round=row["index"] + 1,
        kind=grant["kind"] if grant["kind"] in _KINDS else "unknown",
        scope="operational" if grant["operational"] else "development_only",
        status=status,
        pending=pending,
        disputes=len(receipt.get("disputes", ())),
        window_elapsed=expired,
        revocable=grant["revocable"],
        trial=trials[action]["status"] if action in trials else "unjoined" if trials else "none",
        maximum=_meters(receipt["maximum"]),
        actual=None if receipt["actual"] is None else _meters(receipt["actual"]),
    )
