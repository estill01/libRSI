"""Optional publication of one Sessions comparison through a host's existing stream.

There is deliberately no search, evaluation callback, adoption or budget owner
here. Hosts supply observations, approve the aggregate fields and keep the
underlying evidence. Reading a journal never calls an evaluator.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict, Unpack

from .contracts import Context, Costs, Document, canonical, evidence_map, label, require

if TYPE_CHECKING:
    from ..sessions.metrics import Goal, Rows

SCHEMA = "librsi.paired-comparison/v1"
SOURCE = "librsi.sessions.metrics.assess"

# Explicit projection. A new member of a native assessment must never become
# public by accident. In particular, omit the metric key and subgroup name.
_FIELDS = [
    "metric",
    "unit",
    "direction",
    "role",
    "aggregation",
    "scope",
    "kind",
    "target",
    "tolerance",
    "threshold",
    "method",
    "count",
    "n",
    "effective_n",
    "alpha",
    "baseline",
    "candidate",
    "incumbent",
    "gain",
    "lower",
    "upper",
    "increment",
    "increment_lower",
    "increment_upper",
    "contrast",
    "contrast_lower",
    "contrast_upper",
    "unstable_baseline",
    "feasible",
    "hard_failed",
    "failed_cases",
    "target_met",
    "target_failed",
    "numerator",
    "baseline_numerator",
    "denominator",
]


class _Panel(TypedDict):
    panel: str
    stage: str
    reference: str
    challenger: str
    public_metrics: Mapping[str, str]
    alpha: float
    census: NotRequired[bool]
    incumbent: NotRequired[Rows | None]
    active: NotRequired[str | None]


def _compare(
    goal: Goal,
    baseline: Rows,
    candidate: Rows,
    *,
    panel: str,
    stage: str,
    reference: str,
    challenger: str,
    public_metrics: Mapping[str, str],
    alpha: float,
    census: bool = False,
    incumbent: Rows | None = None,
    active: str | None = None,
) -> tuple[Document, Document]:
    from ..identity import digest
    from ..sessions.metrics import assess

    require(
        stage in {"development", "qualification", "monitoring", "replication"},
        "Unknown comparison stage",
    )
    require(
        (incumbent is None) == (active is None), "Name and supply the active comparator together"
    )
    versions = [reference, challenger] if active is None else [reference, challenger, active]
    for name in [panel, *versions]:
        label(name, maximum=192, required=True)
    require(
        len({name.strip() for name in versions}) == len(versions),
        "Distinguish the compared versions",
    )
    require(
        isinstance(public_metrics, Mapping)
        and set(public_metrics) == {m.key for m in goal.metrics},
        "Approve every metric and its unit",
    )
    names = [label(name, maximum=320, required=True).strip() for name in public_metrics.values()]
    require(len(set(names)) == len(names), "Distinguish the approved metric descriptions")
    # The native evaluator accepts positional alignment too. Publish matched
    # evidence only when it can actually check every case identity.
    require(
        all(row.get("_id") is not None for row in baseline),
        "Paired observations need case identities",
    )
    result = assess(goal, baseline, candidate, incumbent=incumbent, alpha=alpha, census=census)
    items = []
    for metric in goal.metrics:
        key = metric.key
        row = result["metrics"][key]
        items.append(
            dict(
                definition=public_metrics[key],
                missing=metric.missing,
                bounds=metric.bounds,
                primary=key == result["primary"],
                priority=goal.priorities.index(key) + 1 if key in goal.priorities else None,
                weight=goal.weights.get(key),
                **{field: row[field] for field in _FIELDS},
            )
        )
    preference = (
        "weighted"
        if goal.weights
        else "priority"
        if goal.priorities
        else "single"
        if goal.optimize or len(goal.objectives) == 1
        else "pareto"
    )
    evidence = evidence_map(
        dict(
            schema=SCHEMA,
            contract=result["contract"],
            assessment=digest(result),
            stage=stage,
            panel=panel,
            reference=reference,
            challenger=challenger,
            active=active,
            preference=preference,
            criteria=items,
            cases=len(baseline),
            **{
                k: result[k]
                for k in (
                    "alpha",
                    "census",
                    "status",
                    "feasible",
                    "qualified",
                    "target_met",
                    "inconclusive",
                )
            },
        )
    )
    return result, evidence


def record_comparison(
    context: Context,
    goal: Goal,
    baseline: Rows,
    candidate: Rows,
    *,
    usage: Costs | None = None,
    **options: Unpack[_Panel],
) -> Document:
    """Assess one matched panel and return the native result for local use.

    Supply panel, stage, reference, challenger, public_metrics and alpha.
    Each public_metrics entry explicitly discloses a description, registered
    unit, bounds, decision rule and aggregate for that metric. Case identities
    are required for pairing and stay private. Only set census=True for an
    entire finite population. For a distinct incumbent also supply active,
    its public label. Hosts allocate fresh alpha and record cumulative usage.

    A single bounded event includes every criterion or fails before publication.
    Keep the returned assessment private. It carries internal names.
    """
    result, data = _compare(goal, baseline, candidate, **options)
    scope = "finite panel" if data["census"] else "sample"
    context.emit(
        "experiment",
        f"{data['challenger']} against {data['reference']}",
        f"{data['panel']} · {data['stage']} · {data['cases']} matched cases · {scope}.",
        actor="Sessions measurement policy",
        source=SOURCE,
        evidence=data,
        usage=usage,
        disposition=data["status"],
        limitation="The host supplies the observations and panel declaration. This comparison has no deployment authority.",
    )
    return result


def verify_comparison(
    evidence: Mapping[str, Any],
    goal: Goal,
    baseline: Rows,
    candidate: Rows,
    **options: Unpack[_Panel],
) -> None:
    """Recompute a public projection from independently retained inputs.

    Raise on any difference. This checks the calculation and public labels.
    It cannot establish trial freshness, signer identity or real-world impact.
    """
    _, expected = _compare(goal, baseline, candidate, **options)
    require(
        canonical(expected) == canonical(evidence_map(evidence)),
        "Comparison differs from the supplied observations or terms",
    )
