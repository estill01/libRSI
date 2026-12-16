"""Publish a recipient's scoped assessment of a pack on an existing run."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from .contracts import Context, Costs, Document, canonical, evidence_map, label, require

if TYPE_CHECKING:
    from ..intelligence.composition import PackReview

SCHEMA = "librsi.composition-review/v1"
SOURCE = "librsi.intelligence.composition"
_COUNTS = "sources groups support minimum overlaps contradictions missing omissions blocked"
_ACTIONS = "inspect evaluate compose adapt derive disclose deliver contribute enrich train"
_STATES = "ready_to_test permitted incomplete conflict refuted denied stale"
_ACCESS = "permitted no_permission expired corrected withdrawn superseded not_current"
_REASONS = (
    "no_permission expired corrected withdrawn superseded not_current missing_dependency "
    "missing_review missing_premise lossy opaque counterexample conflict overlap "
    "insufficient_support negative forecast unmeasured out_of_scope excluded_basis"
)
_KINDS = "portable scoped attached published external observation"
_EVIDENCE = "none positive negative mixed inconclusive failed"
_CHECKS = "missing matched supported refuted out_of_scope unresolved conflict stale forecast"


def _term(value: str, vocabulary: str) -> str:
    require(type(value) is str and value in vocabulary.split(), "Unsupported pack review term")
    return value


def _count(value: int) -> int:
    require(type(value) is int and 0 <= value <= 2**53 - 1, "Invalid pack review count")
    return value


def _project(
    assessment: PackReview,
    *,
    panel: str,
    comparison_root: str | None,
) -> Document:
    from ..intelligence.composition import PackReview
    from ..intelligence.contracts import _pin

    require(type(assessment) is PackReview, "Supply a local pack review")
    data = assessment.summary()
    require(
        data["schema"] == "librsi.intelligence.pack-review/v1" and data["root"] == assessment.root,
        "Unbound pack review",
    )
    counts = {name: _count(data[name]) for name in _COUNTS.split()}
    rows = data["members"]
    require(
        0 < counts["sources"] <= len(rows) <= 32
        and counts["blocked"] <= len(rows)
        and counts["support"] <= counts["groups"] <= len(rows),
        "Inconsistent pack review counts",
    )
    # Local numbers preserve all edges without repeating long pins. Keep
    # every source, even on a dense graph, within one observation's budget.
    positions = {_pin(row["root"]): i for i, row in enumerate(rows, 1)}
    require(len(positions) == len(rows), "Duplicate pack member")
    members = []
    for row in rows:
        parents = [positions.get(_pin(key), 0) for key in row["parents"]]
        require(_count(row["group"]) <= counts["groups"], "Unknown evidence group")
        members.append(
            dict(
                root=row["root"],
                kind=_term(row["kind"], _KINDS),
                measured=_term(row["measured"], _EVIDENCE),
                basis=_term(row["basis"], "none recorded generated simulated"),
                check=_term(row["check"], _CHECKS),
                access=_term(row["access"], _ACCESS),
                group=row["group"],
                parents=[i for i in parents if i],
                outside=parents.count(0),
            )
        )
    return evidence_map(
        dict(
            schema=SCHEMA,
            panel=label(panel, maximum=192, required=True),
            root=_pin(data["root"]),
            pack_root=_pin(data["pack_root"]),
            previous=_pin(data["previous"]) if data["previous"] is not None else None,
            target=_pin(data["target"]) if data.get("target") is not None else None,
            comparison_root=_pin(comparison_root) if comparison_root is not None else None,
            action=_term(data["action"], _ACTIONS),
            state=_term(data["state"], _STATES),
            reasons=[_term(reason, _REASONS) for reason in data["reasons"]],
            members=members,
            **counts,
        )
    )


def record_composition(
    context: Context,
    assessment: PackReview,
    *,
    panel: str,
    usage: Costs | None = None,
    comparison_root: str | None = None,
) -> None:
    """Publish one completed review, including optional links and cumulative usage.

    The host retains its private evidence and approves the caption. The
    comparison root is a reference supplied by the host, checked separately.
    Nothing here contacts a source, reads current rights or runs a test.
    """
    data = _project(assessment, panel=panel, comparison_root=comparison_root)
    state = data["state"]
    context.emit(
        "decision",
        f"{data['panel']} · {data['action'].capitalize()}",
        f"{state.replace('_', ' ').capitalize()}. Pack members · {len(data['members'])}. "
        f"Measured groups · {data['groups']}. Blocked members · {data['blocked']}.",
        actor="Application",
        source=SOURCE,
        evidence=data,
        usage=usage,
        disposition=state,
        limitation="This review applies to the requested use at the time of the check. Test costs, local results and deployment require separate checks.",
    )


def verify_composition(
    evidence: Mapping[str, Any],
    assessment: PackReview,
    *,
    panel: str,
    comparison_root: str | None = None,
) -> None:
    """Rebuild a checkpoint from a trusted earlier review and its owner-approved labels.

    This checks the projection only. Use the recipient library to check
    current permissions and assess changed premises before any new action.
    """
    expected = _project(assessment, panel=panel, comparison_root=comparison_root)
    require(
        canonical(expected) == canonical(evidence_map(evidence)),
        "Composition differs from the supplied review or comparison link",
    )
