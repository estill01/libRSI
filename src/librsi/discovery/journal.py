"""Read-only, versioned decision and invoice projections of the session journal."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from decimal import Decimal, localcontext
from typing import Any

from ..identity import canonical_json, digest
from ..resources.ledger import _ACCOUNTING
from ..sessions._account import amounts, meters
from ..sessions._trials import ARMS
from ..sessions.host import total

type Record = dict[str, Any]


def charge(receipt: Record) -> Record:
    """Include a conservative shared peak without summing sequential memory."""
    bill = dict(receipt["actual"])
    if "peak_mb" in receipt:
        bill["memory_mb"] = receipt["peak_mb"]
    return bill


def _verify_settlement(token: Record, receipt: Record) -> None:
    failed = receipt["status"] == "failed"
    actual, maximum = meters(receipt["actual"]), meters(receipt["maximum"])
    overrun = any(
        actual.get(key, 0) > maximum.get(key, 0)
        for key in {"dollars", *token["caps"], *token["period_caps"]}
    )
    if receipt.get("overrun", False) is not overrun or (overrun and not failed):
        raise ValueError("inconsistent settlement overrun")
    # The original bill records the provider's success flag. Exceeding
    # authority also fails the action, even if the provider succeeded.
    flags = (False, True) if overrun else (failed,)
    if not any(
        receipt.get("invoice") == digest([receipt["actual"], receipt["result"], flag])
        for flag in flags
    ):
        raise ValueError("altered settlement receipt")


def invoice(token: Record, receipts: Sequence[Record]) -> Record:
    """Reconcile inclusive charges without inheriting the caller’s decimal precision."""
    with localcontext(_ACCOUNTING):
        return _invoice(token, receipts)


def _invoice(token: Record, receipts: Sequence[Record]) -> Record:
    unique: dict[str, Record] = {}
    charges: dict[str, list[Record]] = {}
    unresolved = []
    held: dict[str, Decimal] = {}
    for receipt in receipts:
        key = receipt["action_id"]
        if receipt["session_id"] != token["session_id"]:
            raise ValueError("receipt belongs to another session")
        if key in unique:
            if receipt != unique[key]:
                raise ValueError("conflicting duplicate receipt")
            continue
        unique[key] = receipt
        if receipt["status"] in ("dispatched", "reserved"):
            unresolved.append(key)
            # All live holds share the cap, including concurrent memory.
            for meter, value in meters(receipt["maximum"]).items():
                held[meter] = held.get(meter, Decimal(0)) + value
        elif receipt["status"] in ("settled", "failed"):
            _verify_settlement(token, receipt)
            charges.setdefault(receipt["stage"], []).append(charge(receipt))
        elif receipt["status"] != "released":
            raise ValueError("unknown receipt status")
    reserved = amounts(held)
    if len(unresolved) != token["open"] or any(
        reserved.get(k, 0) != token["reserved"].get(k, 0)
        for k in reserved.keys() | token["reserved"].keys()
    ):
        raise ValueError("session reservations and receipts disagree")
    by_stage = {k: total(*rows) for k, rows in charges.items()}
    # Aggregate original invoices once to avoid rounding intermediate stage totals.
    spent = total(*(bill for bills in charges.values() for bill in bills))
    if any(
        spent.get(k, 0) != token["spent"].get(k, 0) for k in spent.keys() | token["spent"].keys()
    ):
        raise ValueError("session bill and receipt totals disagree")
    return {
        "spent": spent,
        "by_stage": by_stage,
        "reserved": token["reserved"],
        "protected": token["mandatory"],
        "unknown": sorted(unresolved),
        "complete": not unresolved,
        "root": digest({k: r.get("invoice", r["identity"]) for k, r in unique.items()}),
    }


def intent(
    token: Record, options: list[Record], index: int, point: Any, decision: Record
) -> Record:
    """This decision becomes durable in the same transaction as the pending row."""
    parent = digest([token["binding"], token["session_id"], token["revision"], token["spent"]])
    body = dict(
        schema=1,
        parent=parent,
        candidate=digest(point),
        evidence=digest([r["search"] for r in token["state"]["rounds"]]),
        eligible=[o["name"] for o in options if o["funded"]],
        chosen=options[index]["name"],
        costs={o["name"]: o["cost"] for o in options if o["funded"]},
        predictions={
            o["name"]: {"kind": o["kind"], "gain": o.get("expected_gain")}
            for o in options
            if o["funded"]
        },
        uncertainty=decision.get("forecast"),
        reason=decision["reason"],
        policy=decision.get("research"),
    )
    ranking = decision["discovery"]
    selected = options[index]
    if "policy_review" in decision:
        # Additive v1 evidence. An absent review cannot establish a fallback.
        body["policy_review"] = decision["policy_review"]
    if "origin" in selected:
        # Optional within v1. Historical intent IDs cover exactly their
        # original fields. No backfill, host callbacks or inferred lineage.
        estimate = ranking["estimates"][selected["name"]]
        body["construction"] = dict(
            origin=selected["origin"],
            level=selected["level"],
            basis="information" if "information" in estimate else estimate["quality"],
        )
    if ranking["choice"] != ranking["route"]:
        # Preserve the reason to fund a prerequisite without representing
        # a terminal forecast as that first step's measured reward.
        route = ranking["estimates"][ranking["route"]]
        body["path"] = {
            k: route[k] for k in ("steps", "gains", "probability", "net", "cost_per_success")
        }
        body["path"]["cost"] = total(route["attempt"], token["mandatory"])
    return {**body, "id": digest(body)}


def _same_result(receipt: Record, stage: str, result: Record) -> None:
    # The action receipt, not the round summary, owns the result.
    from ..sessions.rounds import _outcome

    if receipt["stage"] != stage or receipt["status"] not in ("failed", "settled"):
        raise ValueError("missing settled trial")
    expected = digest(_outcome(receipt))
    # An expired acquisition can invalidate a measured follow-up before
    # commit. The host retains the original measurement digest in this case.
    if (
        stage == "monitoring"
        and receipt["status"] == "settled"
        and result.get("error") == "information_unavailable"
        and result.get("inconclusive") is True
    ):
        observed = result.get("measurement_root")
    else:
        observed = digest(result)
    if observed != expected:
        raise ValueError("saved trial differs from its receipt")


def _links(token: Record, actions: dict[str, Record]) -> list[dict[str, int]]:
    """Bind each saved measurement to its position in reservation order.

    Confirmation and verification use independent sequences. A rejected
    confirmation consumes no verification index. Positions are one-based
    and refer to this snapshot only. Uncommitted receipts still contribute
    to the account, even if there is no round outcome to attach them to.
    """
    state = token["state"]
    positions = {key: i for i, key in enumerate(actions, 1)}
    counts = {"confirmation": 0, "verification": 0}
    result: list[dict[str, int]] = []
    rows = state["rounds"]
    history = [*rows, state["pending"]] if "pending" in state else rows

    def match(key: str, stage: str, row: Record) -> Record:
        receipt = actions.get(key)
        if not receipt or receipt["stage"] != stage or receipt["session_id"] != token["session_id"]:
            raise ValueError("trial belongs to a different stage or session")
        request = receipt["request"]
        if request["plan"] != token["binding"]:
            raise ValueError("trial belongs to a different plan")
        if stage != "acquisition":
            if digest(request["configuration"]) != digest(row["config"]) or digest(
                request["baseline"]
            ) != digest(state["baseline"]):
                raise ValueError("trial uses a different configuration")
            if "decision" in request and request["decision"] != row["intent"]["id"]:
                raise ValueError("trial uses a different decision")
        return receipt

    for index, row in enumerate(history):
        if type(row["index"]) is not int or row["index"] != index:
            raise ValueError("missing round")
        links: dict[str, int] = {}
        question = row.get("question_id")
        if question is not None:
            if question != "question:" + digest([token["session_id"], row["intent"]["id"]]):
                raise ValueError("altered question identity")
            if question in actions:
                q = match(question, "acquisition", row)
                if q["request"]["method"] != row["method"]:
                    raise ValueError("different inquiry method")
                links["acquisition"] = positions[question]
        for stage in ("search", "confirmation", "verification"):
            if stage not in row:
                if stage + "_action" in row or (stage == "search" and index < len(rows)):
                    raise ValueError("missing trial result")
                continue
            ref = row[stage + "_action"]
            if stage == "search" and question is not None and ref == question:
                # Refusal can predate reservation. Never infer a search or a
                # second charge for a denied request.
                if (
                    row[stage] != {"error": "information_unavailable", "qualified": False}
                    or f"search:{index}" in actions
                ):
                    raise ValueError("invalid refused inquiry")
                continue
            ordinal = index if stage == "search" else counts[stage]
            if ref != f"{stage}:{ordinal}":
                raise ValueError("trial receipt does not belong to this round")
            if stage != "search":
                counts[stage] += 1
            receipt = match(ref, stage, row)
            _same_result(receipt, stage, row[stage])
            if stage == "search" and "children" in (receipt.get("result") or {}):
                for arm in ARMS:
                    child = ref + ":" + arm
                    part = match(child, stage, row)
                    if part["request"] != {**receipt["request"], "arm": arm, "parallel_trial": ref}:
                        raise ValueError("parallel request mismatch")
                    links[arm] = positions[child]
            links[stage] = positions[ref]
        result.append(links)
        if index == len(rows):
            continue
        direct = [row.get(k, {}) for k in counts]
        qualified = all(check.get("qualified") is True for check in direct)
        met = qualified and all(check.get("target_met") is True for check in direct)
        if row["qualified"] is not qualified or row["target_met"] is not met:
            raise ValueError("invalid qualification milestone")
    for stage, count in counts.items():
        if type(state[stage]) is not int or count != state[stage]:
            raise ValueError("inconsistent qualification counter")
    for index, audit in enumerate(state["audits"]):
        chosen = audit["round"]
        if type(chosen) is not int or not 0 <= chosen < len(rows) or not rows[chosen]["qualified"]:
            raise ValueError("invalid audit round")
        _same_result(match(f"audit:{index}", "audit", rows[chosen]), "audit", audit["result"])
    for index, observation in enumerate(state["monitoring"]):
        _same_result(actions[f"monitoring:{index}"], "monitoring", observation["report"])
    first = next((i for i, r in enumerate(rows, 1) if r["target_met"]), None)
    if state["first_hit_round"] != first:
        raise ValueError("milestone differs from direct checks")
    return result


def replay(token: Record, receipts: Sequence[Record]) -> Record:
    """Upcast historical sessions without rewriting their stored bytes or keys."""
    return _linked_replay(token, receipts)[0]


def _linked_replay(
    token: Record, receipts: Sequence[Record]
) -> tuple[Record, list[dict[str, int]]]:
    """Share a checked read with local consumers without changing replay v1."""
    state = token["state"]
    version = state.get("discovery_schema", 0)
    if version not in (0, 1):
        raise ValueError("unsupported discovery journal")
    events = []
    actions = {r["action_id"]: r for r in receipts}
    rows = state["rounds"] + ([state["pending"]] if "pending" in state else [])
    # Each v1 intent binds all previous search results. Extend the
    # canonical array once per result instead of re-hashing every prefix.
    previous = hashlib.sha256(b"[")
    for index, row in enumerate(rows):
        if version == 0:
            event = {
                "schema": 0,
                "id": digest([token["binding"], row["index"]]),
                "candidate": digest(row["config"]),
                "chosen": row["method"],
                "parent": None,
                "eligible": None,
                "uncertainty": row.get("uncertainty"),
            }
        else:
            event = dict(row["intent"])
            history = previous.copy()
            history.update(b"]")
            if (
                event["id"] != digest({k: v for k, v in event.items() if k != "id"})
                or digest(row["config"]) != event["candidate"]
                or event.get("evidence") != history.hexdigest()
                or event["chosen"] not in event["eligible"]
            ):
                raise ValueError("altered decision")
            if "search" in row:
                if index:
                    previous.update(b",")
                previous.update(canonical_json(row["search"]).encode())
        search = f"search:{row['index']}"
        receipt = actions.get(search, {})
        branches = [actions[key] for arm in ARMS if (key := f"{search}:{arm}") in actions]
        if branches or "children" in (receipt.get("result") or {}):
            event["children"] = [
                dict(action_id=r["action_id"], status=r["status"], invoice=r.get("invoice"))
                for r in branches
            ]
            if receipt and (receipt.get("result") or {}).get("children") != event["children"]:
                raise ValueError("parallel invoices disagree with their joined outcome")
        if "question_id" in row:
            answer = actions.get(row["question_id"], {})
            event.update(question_id=row["question_id"], acquisition_invoice=answer.get("invoice"))
            if not receipt:
                receipt = answer
        event.update(
            outcome=receipt.get("status", "pending"),
            result=digest(row["search"]) if "search" in row else None,
            invoice=receipt.get("invoice"),
        )
        events.append(event)
    record = dict(
        schema=1,
        source_schema=version,
        binding=token["binding"],
        decisions=events,
        status=token["status"],
        reason=state["reason"],
        invoice=invoice(token, receipts),
    )
    try:
        return record, _links(token, actions)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("invalid trial reference") from exc
