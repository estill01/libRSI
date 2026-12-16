"""Publish the existing matched reuse decision. No new experiment or policy."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict, Unpack

from .contracts import Context, Costs, Document, canonical, evidence_map, label, require

if TYPE_CHECKING:
    from ..reuse import ReuseCeiling, ReuseDecision, ReuseOutcome

SCHEMA = "librsi.reuse-comparison/v1"
SOURCE = "librsi.reuse.assess_reuse"
_NAMES = {
    "recursive": "Learn a search policy",
    "original": "Original search",
    "reinvest": "Spend the same effort directly",
    "unchanged": "Leave unchanged",
}


class _Terms(TypedDict):
    panel: str
    unit: str
    valuation: str
    scope: str
    assignments: Mapping[str, Sequence[str]]
    price: float
    public_arms: NotRequired[Mapping[str, str]]
    controls: NotRequired[Sequence[str]]
    capped_controls: NotRequired[Sequence[str]]
    direct_controls: NotRequired[Sequence[str]]
    settings: NotRequired[int]
    alpha: NotRequired[float]
    minimum_net: NotRequired[float]
    ceiling: NotRequired[ReuseCeiling | None]


def _interval(estimate: Mapping[str, Any]) -> Document:
    # Never include individual deltas. Retain exact ratios as decimal
    # strings so a browser can display even very large numerators.
    result = {
        k: estimate[k]
        for k in ("n", "method", "alpha", "mean", "lower", "upper", "wins", "ties", "losses")
    }
    if "ratios" in estimate:
        ratios = estimate["ratios"]
        result["ratios"] = {
            k: [str(n) for n in ratios[k]] for k in ("mean", "lower", "upper") if k in ratios
        }
    return result


def _assess(
    outcomes: Sequence[ReuseOutcome],
    *,
    panel: str,
    unit: str,
    valuation: str,
    scope: str,
    assignments: Mapping[str, Sequence[str]],
    price: float,
    public_arms: Mapping[str, str] | None = None,
    controls: Sequence[str] = (),
    capped_controls: Sequence[str] = (),
    direct_controls: Sequence[str] = (),
    settings: int = 1,
    alpha: float = 0.05,
    minimum_net: float = 0.0,
    ceiling: ReuseCeiling | None = None,
) -> tuple[ReuseDecision, Document]:
    from ..reuse import assess_reuse

    label(panel, maximum=192, required=True)
    label(unit, maximum=80, required=True)
    label(valuation, maximum=1024, required=True)
    rows = tuple(outcomes)
    result = assess_reuse(
        rows,
        scope=scope,
        assignments=assignments,
        price=price,
        controls=controls,
        capped_controls=capped_controls,
        direct_controls=direct_controls,
        settings=settings,
        alpha=alpha,
        minimum_net=minimum_net,
        ceiling=ceiling,
        include_accounting=True,
    )
    assert result.accounting is not None
    account = result.accounting
    limit = account["zero_cost"]
    roles = {"recursive": "recursive", "original": "original", "reinvest": "reinvest"}
    roles.update(dict.fromkeys(controls, "equal"))
    roles.update(dict.fromkeys(result.capped_controls, "capped"))
    roles.update(dict.fromkeys(result.direct_controls, "direct"))
    roles["unchanged"] = "unchanged"
    approved = {} if public_arms is None else public_arms
    require(
        isinstance(approved, Mapping) and set(roles) - _NAMES.keys() <= set(approved) <= set(roles),
        "Approve every additional control and only measured alternatives",
    )
    names = {**_NAMES, **approved}
    normalized = {
        " ".join(label(v, maximum=160, required=True).split()).casefold() for v in names.values()
    }
    require(len(normalized) == len(roles), "Distinguish the public alternatives")

    violations: Counter[str] = Counter()
    skips: Counter[str] = Counter()
    for row in rows:
        violations[row.arm] += len(row.violations)
        if row.job_evaluations is not None:
            skips[row.arm] += sum(n == 0 for n in row.job_evaluations.values())

    # Array positions, never a private scope, job, stream or control ID.
    arms: list[Document] = []
    for key, role in roles.items():
        arm: Document = dict(name=names[key], role=role)
        if key != "unchanged":
            invoice = account["arms"][key]
            arm["bill"] = {
                field: invoice[field]
                for field in (
                    "evaluations",
                    "setup",
                    "gross",
                    "other_cost",
                    "cost",
                    "stress_cost",
                    "net",
                    "stress_net",
                )
            }
            arm["violations"] = violations[key]
            if role == "direct":
                arm["zero_call_jobs"] = skips[key]
        if key != "recursive":
            effect = result.effects[key]
            arm.update(
                estimate=_interval(effect),
                stress_mean=effect["stress"],
                upper_if_free=limit["upper"][key],
                price_blocker=key in limit["blockers"],
            )
            if "stress_effect" in effect:
                arm["stress_estimate"] = _interval(effect["stress_effect"])
        # A control ID can itself contain slashes. Never publish the suffix.
        arm["holds"] = [
            reason.partition("/")[0] for reason in result.reasons if reason.partition("/")[2] == key
        ]
        arms.append(arm)
    evidence = evidence_map(
        dict(
            schema=SCHEMA,
            panel=panel,
            unit=unit,
            valuation=valuation,
            price=price,
            settings=settings,
            alpha=alpha,
            minimum_net=minimum_net,
            streams=result.streams,
            jobs=result.jobs,
            comparisons=settings
            * len(roles.keys() - {"recursive"})
            * (2 if result.direct_controls else 1),
            stress_intervals=bool(result.direct_controls),
            total_jobs=account["total_jobs"],
            violations=result.violations,
            supported=result.supports(scope, jobs=result.jobs),
            arms=arms,
            evidence_root=result.evidence_root,
            price_root=limit["evidence_root"],
            ceiling_root=ceiling.evidence_root if ceiling is not None else None,
        )
    )
    return result, evidence


def record_reuse(
    context: Context,
    outcomes: Sequence[ReuseOutcome],
    *,
    usage: Costs | None = None,
    **terms: Unpack[_Terms],
) -> ReuseDecision:
    """Assess a matched pilot and emit one bounded, aggregate-only event.

    Hosts supply a safe panel label, utility unit and explanation of how
    benefits and costs were valued. Approve a public name for each additional
    control via public_arms. Standard names can also be overridden. Keep the
    returned decision private. The per-arm bills describe the supplied pilot.
    Only report cumulative work in this operation via usage. A positive
    decision applies to this scope and horizon and grants no permission.
    """
    result, data = _assess(outcomes, **terms)
    verdict = "Supported for this horizon" if data["supported"] else "Hold recursive improvement"
    context.emit(
        "experiment",
        f"{data['panel']} · {verdict}",
        f"{result.streams} histories with {result.jobs} jobs each. {data['valuation']}",
        actor="Matched reuse policy",
        source=SOURCE,
        evidence=data,
        usage=usage,
        disposition="Supported" if data["supported"] else "Held",
        limitation="Host observations and prices. A pilot cannot authorize spending or changing the application.",
    )
    return result


def verify_reuse(
    evidence: Mapping[str, Any], outcomes: Sequence[ReuseOutcome], **terms: Unpack[_Terms]
) -> None:
    """Recompute every published field from retained observations and terms.

    Raises on changed prices, roster, labels, costs, scope or estimates.
    This cannot authenticate the observations or certify a future benefit.
    """
    _, expected = _assess(outcomes, **terms)
    require(
        canonical(expected) == canonical(evidence_map(evidence)),
        "Reuse assessment differs from the supplied observations or terms",
    )
