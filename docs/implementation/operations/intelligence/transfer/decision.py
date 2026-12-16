"""The recipient supplies the quality floor, alternative, horizon and permission to act."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from experiment import check, meter

from librsi.identity import digest
from librsi.intelligence.composition import PackReview
from librsi.intelligence.production import Comparison
from librsi.intelligence.selection import Offer, Selection, choose
from librsi.observatory import (
    Context,
    record_comparison,
    record_composition,
    record_intelligence,
    verify_comparison,
    verify_composition,
    verify_intelligence,
)
from librsi.sessions import Criterion, Goal

USES = 1000
PANEL = "Local replication"


def alternatives(study: Comparison, readiness: PackReview) -> dict:
    """One measurement, three alternative host contracts. All amounts are microUSD."""
    if study.gain is None or not readiness.ready:
        raise ValueError("No applicable measurement")
    gain = round(study.gain)
    # A local volume contract costs 10 per full call, with the same answers.
    base = [p.baseline for p in study.pairs if p.baseline is not None]
    check(len(base) == len(study.pairs), "Missing direct-arm observation")
    bulk_gain = sum(base) / len(base) - 10 * 1000
    bulk = Offer(
        "bulk",
        "local",
        ("volume-v1",),
        benefit=bulk_gain * USES,
        cost=0,
        verification=round(study.cost * meter.MICRO),
    )
    overhead = round(study.extra_cost * meter.MICRO) * USES
    cascade = Offer(
        "cascade",
        "knowledge",
        ("meter-v1",),
        benefit=gain * USES,
        cost=100_000,
        verification=round(study.cost * meter.MICRO),
        implementation=50_000 + overhead,
    )
    binding = digest([study.root, readiness.root])
    results = {}
    events: list[dict[str, Any]] = []
    context = Context("choices", Path.cwd(), events.append, lambda: None)
    for label, offers in {
        "standard": [cascade],
        "expensive": [replace(cascade, implementation=1_600_000 + overhead)],
        "competitor": [cascade, bulk],
    }.items():
        plan = choose(
            offers,
            available=3_000_000,
            binding=binding,
            context={"batches": USES, "currency": "microUSD"},
        )
        Selection.verify(plan.to_dict(), expected=plan.root)
        record_intelligence(context, plan, panel=label)
        evidence = events[-1]["evidence"]
        verify_intelligence(evidence, plan, panel=label)
        results[label] = {
            "choice": plan.choice or "stop",
            "reason": plan.reason,
            "selection": evidence["selection_root"],
            "net": {name: row["net"] for name, row in plan.estimates.items()},
        }
    return results


def timeline(study: Comparison, before: PackReview, current: PackReview) -> dict:
    """Publish a redacted timeline from retained evidence only. No new trials or inquiries."""
    events: list[dict[str, Any]] = []
    ctx = Context("transfer", Path.cwd(), events.append, lambda: None)
    record_composition(ctx, before, panel=PANEL)
    base = [{"_id": p.case, "fees": p.baseline} for p in study.pairs]
    contender = [{"_id": p.case, "fees": p.candidate} for p in study.pairs]
    goal = Goal((Criterion(meter.METRIC, kind="absolute", target=11_000),))
    options: dict[str, Any] = dict(
        stage="replication",
        panel=PANEL,
        reference="Direct",
        challenger="Cascade",
        public_metrics={"fees": "Metered fees"},
        alpha=0.05,
        census=True,
    )
    result = record_comparison(ctx, goal, base, contender, **options)
    pin = digest(result)
    record_composition(ctx, current, panel=PANEL, comparison_root=pin)
    earlier, observed, later = [e["evidence"] for e in events]
    verify_composition(earlier, before, panel=PANEL)
    verify_comparison(observed, goal, base, contender, **options)
    verify_composition(later, current, panel=PANEL, comparison_root=pin)
    check(
        observed["criteria"][0]["gain"] == study.gain
        and observed["assessment"] == pin
        and later["previous"] == earlier["root"],
        "Unreconciled timeline",
    )
    return {
        "before": earlier["root"],
        "assessment": pin,
        "after": later["root"],
        "status": observed["status"],
        "state": later["state"],
    }
