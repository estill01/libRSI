"""Bounded alternatives and known coverage for a registered search scope."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from itertools import islice
from random import Random
from typing import Any

from ..identity import FrozenMap, digest
from ..search import Choice, Integer, Real, Space
from ._account import accounting
from .exploration import Exploration
from .host import Config, total

type Data = dict[str, Any]


@accounting
def approved_room(token: Data) -> float:
    """Lifetime approval less incurred bills, open holds and required final checks.

    A scheduled period may be smaller than the reserve. The controller still
    tests the whole proposed round separately against the current period.
    """
    available = Decimal(str(token["allowance"].get("dollars", 0)))
    for meter in ("spent", "reserved", "mandatory"):
        available -= Decimal(str(token[meter].get("dollars", 0)))
    return max(0.0, float(available))


@accounting
def review_room(
    token: Data, *, dollars_only: bool = False, include_period: bool = True
) -> dict[str, float]:
    """Maximum an explicit continuation can use, including any period caps."""
    result = dict(token["remaining"])
    # A scalar approval changes only dollars. An earlier per-meter approval
    # can have narrowed the other meters below the original grant.
    if dollars_only:
        for meter, limit in token["allowance"].items():
            if meter != "dollars":
                room = Decimal(str(limit)) - Decimal(str(token["reserved"].get(meter, 0)))
                if meter != "memory_mb":
                    room -= Decimal(str(token["spent"].get(meter, 0)))
                result[meter] = min(result[meter], max(0.0, float(room)))
    if not include_period:
        return result
    for meter, cap in token["period_caps"].items():
        if token["renews_at"] is None and meter != "memory_mb":
            cap = max(
                Decimal(0),
                Decimal(str(cap))
                - Decimal(str(token["period_spent"].get(meter, 0)))
                - Decimal(str(token["reserved"].get(meter, 0))),
            )
        result[meter] = min(float(cap), result.get(meter, float(cap)))
    return result


def space_size(domain: Space, baseline: Config, proposals: Sequence[Config]) -> int | None:
    """Count distinct non-baseline points. Avoid enumerating an unbounded product."""
    if proposals:
        root = digest(baseline)
        return len({digest(point) for point in proposals} - {root})
    if any(isinstance(dim, Real) for dim in domain.values()):
        return None
    if any(dim.when for dim in domain.values()):
        # Conditional children can be absent. A Cartesian product would
        # exaggerate how many legal assignments remain to be tried.
        count = sum(1 for _ in islice(domain.grid(), 4097))
        return count - 1 if count < 4097 else None
    size = 1
    for dim in domain.values():
        if isinstance(dim, Integer):
            size *= dim.high - dim.low + 1
        elif isinstance(dim, Choice):
            size *= len(dim.values)
        else:
            return None
        if size.bit_length() > 1023:
            return None
    return size - 1


def alternatives(
    domain: Space, seen: set[str], *, seed: int, grid: bool
) -> list[tuple[FrozenMap, str]]:
    """Offer endpoints and deterministic random proposals without any evaluator call.

    The policy ranks novelty against completed configurations. Sampling does
    not supply an estimate of domain size or require opening independent data.
    """
    rng = Random(seed)
    taken = seen.copy()
    result: list[tuple[FrozenMap, str]] = []
    levels = {key: dim.grid() for key, dim in domain.items() if grid and isinstance(dim, Real)}
    for index in range(34):
        point: Data = {}
        for key, dim in domain.items():
            if not dim.active(point):
                continue
            if index < 2:
                if isinstance(dim, Integer | Real):
                    point[key] = dim.low if index == 0 else dim.high
                else:
                    point[key] = dim.grid()[0 if index == 0 else -1]
            elif key in levels:
                point[key] = rng.choice(levels[key])
            else:
                point[key] = dim.draw(rng)
        candidate = domain.validate(point)
        root = digest(candidate)
        if root not in taken:
            taken.add(root)
            result.append((candidate, "boundary" if index < 2 else "random"))
    return result


@accounting
def report(token: Data, receipts: Sequence[Data], domain: Space, exploration: Exploration) -> Data:
    """Reconcile historical rows and in-flight probe receipts at one snapshot."""
    state = token["state"]
    rounds = state["rounds"]
    usage = exploration.usage(rounds)
    selection = state.get("decision", {}).get("exploration", {})
    pending = state.get("pending") or {}
    # The receipt may have committed immediately before a process died. Only
    # completed rounds have made it into usage(), so add later invoices once.
    pending_bills = [
        r
        for r in receipts
        if isinstance(r.get("request"), Mapping)
        and r["request"].get("probe_round", 0) > len(rounds)
        and r["status"] != "released"
    ]
    spent = total({"dollars": usage["spent"]}, *(r["actual"] or {} for r in pending_bills))[
        "dollars"
    ]
    disputed = total(*(r["maximum"] for r in pending_bills if r["actual"] is None)).get(
        "dollars", 0
    )
    probes = usage["probes"] + int(bool(pending_bills))
    remaining = max(
        Decimal(0), Decimal(str(exploration.reserve)) - Decimal(str(spent)) - Decimal(str(disputed))
    )
    eligible = (
        None
        if state["phase"] == "prepare"
        else space_size(
            domain, state["baseline"], () if state.get("open_proposals") else state["proposals"]
        )
    )
    running = token["status"] == "running" and not token["expired"]
    active = running and state["phase"] in ("prepare", "rounds")
    authorized = (
        min(float(remaining), approved_room(token))
        if active and not state["after_review"] and probes < exploration.max_probes
        else 0
    )
    status = selection.get("status", "planned")
    if running and state["after_review"]:
        status = "user_authorized"
    held = selection.get("held", 0)
    if not pending and status in ("planned", "blocked", "probing"):
        held = authorized
    return {
        **usage,
        "spent": spent,
        "reserved": disputed,
        "probes": probes,
        "remaining": float(remaining),
        "remaining_probes": max(0, exploration.max_probes - probes),
        "pending_probe": pending.get("strategy") == "probe" and (running or bool(disputed)),
        "held": min(held, authorized),
        "authorized": authorized,
        "coverage": exploration.coverage(rounds, space_size=eligible),
        "coverage_goal": exploration.coverage_goal,
        "status": status,
        "patience": selection.get("patience"),
        "reasons": selection.get("evidence", []),
        "requires_approval": token["status"] == "paused",
        "after_review": state["after_review"],
    }
