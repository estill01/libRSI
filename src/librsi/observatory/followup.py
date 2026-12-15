"""Opt-in publication of prior, native application follow-up evidence."""

from __future__ import annotations

from collections.abc import Callable

from ..identity import digest
from ..tuning import FollowUp, PricedAdvice
from ..tuning._follow_summary import source, summarize
from .contracts import Context, Document, Investigation, Outcome, canonical, evidence_map, require
from .journal import MAX_EVENTS
from .opportunities import _pages
from .supervisor import Observatory

__all__ = ["publish_followup"]

_SOURCE = "librsi.tuning.FollowUp"
_LIMIT = "Historical host evidence. Production use and realized impact are unknown."


def _allow(disclose: Callable[[], bool]) -> None:
    try:
        allowed = disclose() is True
    except Exception:
        allowed = False
    if not allowed:
        raise PermissionError("The host withheld local follow-up disclosure")


def _original(run: Document, summary: Document) -> Document:
    """Reassemble a possibly paginated opportunity before trusting its forecast."""
    require(
        run["mode"] == "live"
        and run["plan"]["key"] == "application-opportunity"
        and run["state"] == "completed"
        and run["outcome"]["decision"] == "recommend",
        "Expected a completed, supervised recommendation",
    )
    evidence = run["outcome"]["evidence"]
    body = dict(evidence["decision"])
    require(
        body.pop("workflow") == "opportunity"
        and body["schema"] == "librsi.opportunity-summary/v1"
        and body["state"] == "completed"
        and body["decision_root"] == summary["decision_root"]
        and body["result"]["recommended"] is True
        and body["result"]["result_root"] == summary["source_root"],
        "Opportunity and recommendation differ",
    )
    if counts := evidence.get("page_counts"):
        fields: dict[str, list[Document]] = {"comparisons": [], "candidates": []}
        preview = None
        for event in run["events"]:
            data = event.get("evidence", {})
            if initial := data.get("decision"):
                require(initial["decision_root"] == body["decision_root"], "Different plan")
                preview = initial["candidates"]
            if page := data.get("opportunity_page"):
                key = page["field"]
                require(
                    page["decision_root"] == body["decision_root"]
                    and page["offset"] == len(fields[key])
                    and page["total"] == counts[key],
                    "Inconsistent opportunity pages",
                )
                fields[key].extend(page["rows"])
        # Candidate pages are emitted with the preview only. The original
        # preview may fit even when the completed result requires pagination.
        if not fields["candidates"] and preview:
            fields["candidates"] = preview
        require(all(len(rows) == counts[k] for k, rows in fields.items()), "Missing evidence")
        body["candidates"] = fields["candidates"]
        if impact := body["result"]["impact"]:
            impact["comparisons"] = fields["comparisons"]
    root = body.pop("root")
    require(
        root == digest(body) and digest(body["result"]) == summary["original_root"],
        "The opportunity forecast or comparison changed",
    )
    selected = [row for row in body["candidates"] if row["ordinal"] == body["selected"]]
    require(len(selected) == 1 and selected[0]["decision"] == "selected", "Missing selection")
    keys = (
        "ordinal",
        "next_cost",
        "marginal_gain_per_use",
        "future_uses",
        "expected_net",
        "ranking_net",
    )
    forecast = dict(unit=body["unit"], **{key: selected[0][key] for key in keys})
    return dict(
        source_run=run["id"], source_revision=run["revision"], summary_root=root, forecast=forecast
    )


def _prepare(body: Document) -> tuple[Document, list[Document]]:
    root = digest(body)
    decision = dict(body, root=root)
    rows = body["comparisons"]
    pages = []
    if len(rows) > 512 or len(canonical(dict(decision=decision))) > 16_384:
        # The decision root covers the entire table, including off-page rows.
        preview = rows[:3]
        if rows:
            # Keep a non-economic veto visible even if another control has
            # the lowest net. Honor the native tie-break and exact-cost math.
            veto = next((row for row in rows if row["reasons"]), None)
            if veto is not None and veto not in preview:
                preview[-1] = veto
            if body["account"]:
                key = body["account"]["worst"]
                worst = next(
                    row
                    for row in rows
                    if row["panel"] == key["panel"] and row["control"] == key["control"]
                )
            else:
                worst = min(rows, key=lambda row: row["projection"]["lower"])
            if worst not in preview:
                preview.append(worst)
        decision["comparisons"] = preview
        for part in _pages("comparisons", rows, root):
            group = part["opportunity_page"]
            pages.append(
                evidence_map(
                    dict(
                        followup_page=dict(
                            root=root, offset=group["offset"], total=len(rows), rows=group["rows"]
                        )
                    )
                )
            )
    require(len(pages) + 5 < MAX_EVENTS, "Too many follow-up pages")
    return evidence_map(dict(decision=decision)), pages


def _explain(decision: Document) -> str:
    """Describe a snapshot without promoting stored evidence to current approval."""
    reason = decision["reason"]
    if reason == "supported":
        return "Every fresh comparison cleared the host's gates after added charges."
    if reason == "hold":
        account = decision["account"]
        if account and not account["accepted"]:
            worst = account["worst"]
            if worst["lower"] <= decision["followup"]["minimum_net"]:
                label = f"control {worst['control']}" if worst["control"] else "the baseline"
                return (
                    f"Against {label} in panel {worst['panel']}, the lower net bound "
                    f"of {worst['lower']:+.6g} did not clear the host's minimum."
                )
        return "At least one fresh comparison missed a required check."
    return {
        "unpriced": "The comparison passed its initial checks. The broader host costs remain unconfirmed.",
        "pending": "The host captured an unfinished comparison. Its final charge is unknown.",
        "unconfirmed": "The host could not confirm that this advice still applies.",
        "stale": "The original operating conditions changed before the host published this record.",
        "denied": "The host denied use of this recommendation at capture.",
        "cancelled": "Cancellation prevents a new recommendation from this snapshot.",
        "budget": "The comparison stopped at a resource limit.",
        "interrupted": "The comparison stopped before a complete result was recorded.",
    }[reason]


def _publish(
    ctx: Context, evidence: Document, pages: list[Document], disclose: Callable[[], bool]
) -> Outcome:
    # Only prechecked aggregates cross into the worker. It has neither
    # application settings nor a callback for measurement or deployment.
    decision = evidence["decision"]
    _allow(disclose)
    ctx.emit(
        "plan",
        "Link the host's later comparison",
        "The host supplied an existing record. This publication runs no new experiment.",
        source=_SOURCE,
        evidence=dict(
            followup_source=dict(
                run=decision["source_run"],
                revision=decision["source_revision"],
                decision_root=decision["decision_root"],
                result_root=decision["source_root"],
            )
        ),
    )
    for page in pages:
        group = page["followup_page"]
        lo = group["offset"]
        _allow(disclose)
        ctx.emit(
            "finding",
            f"Fresh comparisons {lo + 1}–{lo + len(group['rows'])} of {group['total']}",
            "Panel and comparator numbers refer to the private host records.",
            source=_SOURCE,
            evidence=page,
        )
    reason = decision["reason"]
    supported = reason == "supported"
    _allow(disclose)
    return Outcome(
        title="Follow-up supported the trial" if supported else "Hold after follow-up",
        summary=_explain(decision),
        decision="supported" if supported else "hold",
        limitation=_LIMIT,
        next_step="Check the host's current authority and costs before using any recommendation.",
        verified=decision["verification"],
        approved="Local aggregate disclosure only",
        active="No application change authorized",
        evidence=evidence,
        source=_SOURCE,
    )


def publish_followup(
    observatory: Observatory,
    review: FollowUp | PricedAdvice,
    *,
    source_submission: str,
    submission: str,
    disclose: Callable[[], bool],
) -> str:
    """Publish a time-bound aggregate of a supervised application's later check.

    Pass the submission used by `submit_opportunity` and a new stable publication
    key. The trusted host must explicitly permit each local release, including
    from the supervisor worker. Reading the journal checks no host permissions
    and cannot retract an earlier publication. The record conveys no new
    measurement or deployment authority. Use a new key for changed evidence.
    """
    observatory._writable()
    _allow(disclose)
    decision, _ = source(review)
    run_id = observatory.submitted(
        mode="live",
        submission=source_submission,
        binding=dict(schema="librsi.opportunity-submission/v1", decision=decision),
    )
    if run_id is None:
        raise ValueError("Missing supervised source opportunity")
    run = observatory.read(run_id)
    aggregate = summarize(review)
    body = dict(
        schema="librsi.tuning-followup/v1",
        workflow="followup",
        **_original(run, aggregate),
        **aggregate,
    )
    evidence, pages = _prepare(body)
    job = Investigation(
        key="application-followup",
        title="Application follow-up",
        summary="Compare the original opportunity with later host evidence and charges.",
        capability="Application tuning",
        objective="Report a historical comparison within the host's disclosure grant.",
        method="Link the host's aggregate to its original supervised recommendation.",
        constraints=("Local aggregate only", "No new measurement", "No deployment"),
        limits={},
        workload="One existing host record",
        run=lambda ctx: _publish(ctx, evidence, pages, disclose),
    )
    _allow(disclose)
    return observatory.submit(
        job,
        submission=submission,
        mode="live",
        binding=dict(schema="librsi.followup-submission/v1", root=evidence["decision"]["root"]),
    )
