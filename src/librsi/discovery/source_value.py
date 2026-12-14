"""Fresh incremental checks for adding an information source to a system."""

from __future__ import annotations

from decimal import Decimal
from math import floor
from typing import Any

from ..identity import digest
from ..sessions.curation import _previous, exposure_manifest
from ..sessions.host import Rows
from ..sessions.inputs import Cohort, Cohorts
from ..sessions.metrics import Goal, assess, look_alpha
from .acquisition import Inquiry
from .lineage import exclusions, identifiers
from .records import labels, number

type Data = dict[str, Any]


def evaluate_source(
    goal: Goal,
    source: Inquiry,
    *,
    receipt: Data,
    now: float,
    previous: Cohorts,
    fresh: Cohort,
    control: Rows,
    assisted: Rows,
    direct: Rows,
    direct_cost: float,
    assisted_cost: float,
    retrieval_per_use: float,
    uses: int,
    calibrated: bool,
    look: int,
    census: bool = False,
    answer_identities: tuple[str, ...] = (),
    fallback: Rows | None = None,
) -> Data:
    """Compare addition, deletion and a matched direct search on the same fresh units.

    Quotes include acquisition, preparation and measurement. Recurring cost
    is shown separately and must also be measured in any operating cost gate.
    The consuming host must supply an authoritative local acquisition receipt,
    pin actual content versions, issue one-use cohorts and attest that the
    source is independent of reference answers. Case and outcome times must
    use the same clock as now.
    """
    for value in (now, direct_cost, assisted_cost, retrieval_per_use):
        number(value, positive=True)
    if type(uses) is not int or uses < 0 or type(calibrated) is not bool:
        raise ValueError("specify a use horizon and proxy recheck")
    if not source.matches(receipt) or receipt["settled_at"] > now:
        raise ValueError("a settled acquisition receipt matching the source is required")
    if direct_cost != assisted_cost or assisted_cost < receipt["actual"].get("dollars", 0):
        raise ValueError("supply cost-matched routes including acquisition")
    blocked, groups = exclusions(*_previous((exposure_manifest(previous),)))
    if any(
        c.synthetic
        or c._marks() & blocked
        or digest(c.group) in groups
        or previous.as_of is None
        or c.time < previous.as_of
        for c in fresh.cases
    ):
        raise ValueError("use fresh, independent cases after the development cutoff")
    # A standalone Cohort does not check shared ancestry across entities.
    # Apply the full split checks at the time these outcomes became available.
    Cohorts(fresh, (), (), as_of=floor(now))
    identifiers(fresh)
    public = dict(
        source=source.source,
        version=source.version,
        cohort=fresh.root,
        uses=uses,
        price=assisted_cost,
        recurring=float(Decimal(str(retrieval_per_use)) * uses),
        calibration=calibrated,
        provenance=digest(receipt),
        accepted=False,
    )
    aliases = {key for c in fresh.cases for key in (c.case_id, c.group, *c.ancestors)}
    if source.contains_answers or aliases.intersection(labels(answer_identities)):
        return {**public, "reason": "answer_leakage"}
    if not calibrated:
        return {**public, "reason": "recalibrate"}
    available = source.usable(receipt, now, operational=True)
    if not available and fallback is None:
        return {**public, "reason": "source_unavailable"}
    rows = assisted if available else fallback
    assert rows is not None
    chosen = fresh.rows(rows)
    baseline = fresh.rows(control)
    alternative = fresh.rows(direct)
    alpha = look_alpha(goal.alpha, look) / 2
    report = assess(goal, baseline, chosen, incumbent=alternative, alpha=alpha, census=census)
    comparison = assess(goal, baseline, alternative, alpha=alpha, census=census)
    accepted = bool(report["target_met"])
    return {
        **public,
        "accepted": accepted,
        "route": "assisted" if available else "fallback",
        "reason": "supported" if accepted else report["status"],
        "comparison": report,
        "search": comparison,
        "look": look,
        "recurring": public["recurring"] if available else 0,
    }
