"""Observe an explicitly supplied tuning decision inside the existing live supervisor."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..tuning import TrialDecision
from .contracts import Context, Document, Investigation, Outcome, canonical, evidence_map, require
from .journal import Conflict
from .supervisor import Observatory

_SOURCE = "librsi.tuning.TrialDecision"
_PHASES = {
    "preparation": "Check the selected comparison",
    "development": "Compare settings on development cases",
    "qualification": "Qualify a finalist on separate cases",
    "verification": "Compare the finalist with registered controls on fresh cases",
}


def _decision(summary: Document) -> Document:
    """Keep the ordinary public summary intact when it fits a single event."""
    decision = dict(workflow="opportunity", **summary)
    body = {"decision": decision}
    impact = (summary["result"] or {}).get("impact")
    comparisons = impact["comparisons"] if impact else []
    candidates = summary["candidates"]
    if max(len(comparisons), len(candidates)) <= 512 and len(canonical(body)) <= 16_384:
        return evidence_map(body)
    # The root commits to the complete host summary. Full pages follow the
    # plan for candidates, or precede the result for verification comparisons.
    decision["candidates"] = [
        row for row in candidates if row["ordinal"] <= 3 or row["ordinal"] == summary["selected"]
    ]
    if impact:
        decision["result"] = dict(
            summary["result"], impact=dict(impact, comparisons=comparisons[:3])
        )
    return evidence_map(
        dict(
            decision=decision,
            page_counts=dict(candidates=len(candidates), comparisons=len(comparisons)),
        )
    )


def _pages(field: str, rows: list[Document], root: str) -> Iterator[Document]:
    start = 0
    while start < len(rows):
        end = start
        size = 0
        while end < len(rows) and end - start < 512:
            amount = len(canonical(rows[end])) + 1
            if size + amount > 15_500:
                break
            size += amount
            end += 1
        require(end > start, "An opportunity row exceeds the evidence limit")
        yield evidence_map(
            dict(
                opportunity_page=dict(
                    field=field,
                    decision_root=root,
                    offset=start,
                    total=len(rows),
                    rows=rows[start:end],
                )
            )
        )
        start = end


def _emit_pages(ctx: Context, field: str, rows: list[Document], root: str) -> None:
    for page in _pages(field, rows, root):
        group = page["opportunity_page"]
        lo = group["offset"]
        ctx.emit(
            "finding" if field == "comparisons" else "plan",
            f"Evidence for {field} {lo + 1}–{lo + len(group['rows'])} of {group['total']}",
            "In private register order. See the host receipt to resolve the numbered entries.",
            source=_SOURCE,
            evidence=page,
        )


@dataclass(slots=True)
class _Progress:
    context: Context
    phase: str = ""

    def checkpoint(self, phase: str, calls: int) -> None:
        self.context.checkpoint()
        if self.phase == phase:
            return
        self.phase = phase
        self.context.emit(
            "stage",
            _PHASES[phase],
            f"{calls} application callbacks started before this stage.",
            source=_SOURCE,
            evidence={
                "progress": dict(phase=phase, application_calls=calls, native_usage_known=False)
            },
        )


def _selection(summary: Document) -> str:
    rows = summary["candidates"]
    chosen = next((row for row in rows if row["ordinal"] == summary["selected"]), None)
    if chosen is None:
        causes = sorted({row["decision"].replace("-", " ") for row in rows})
        if causes == ["not permitted"]:
            return "No main trial selected. The host did not grant permission for any operation."
        return "No main trial selected. " + (
            "The screen recorded " + ", ".join(causes) + "."
            if causes
            else "No registered estimates."
        )
    kind = "explicit target" if summary["mode"] == "explicit" else "economic ranking"
    value = chosen["ranking_net"]
    assumption = " using the weaker of two forecasts" if summary["paired_windows"] else ""
    if summary["pilot_usage"] is not None:
        assumption = " after the prior pilot cost"
    return (
        f"Selected operation {chosen['ordinal']} by {kind}. "
        f"Estimated net {value:+.6g} in {summary['unit']} units{assumption}. "
        "A positive estimate only opens a comparison."
    )


def _prior_pilot(ctx: Context, summary: Document) -> None:
    """Show a pilot already run by the host outside the supervised main trial."""
    usage = summary["pilot_usage"]
    if usage is None:
        return
    units = usage["compute_units"]
    ctx.emit(
        "checkpoint",
        "Earlier pilot costs" if units else "Pilot held before sampling",
        (
            f"The earlier pilot used {units:g} compute units. Its charges are separate "
            "from this trial. The pilot can guide selection but cannot qualify a change."
            if units
            else "The host reported zero pilot compute units. No pilot comparison ran."
        ),
        source=_SOURCE,
        evidence=dict(
            pilot=dict(
                scope="previous-pilot",
                decision_root=summary["decision_root"],
                quote=summary["pilot_quote"],
                unit=summary["unit"],
                usage=usage,
            )
        ),
    )


def _outcome(evidence: Document, usage: Document) -> Outcome:
    summary = evidence["decision"]
    result = summary["result"]
    if result is None:
        return Outcome(
            title="No application experiment selected",
            summary=_selection(summary),
            decision="hold",
            limitation=(
                "An earlier pilot consumed resources. No main trial or deployment took place."
                if (summary["pilot_usage"] or {}).get("compute_units")
                else "No main trial or deployment took place."
            ),
            next_step="Review the excluded operations and revisit when the evidence or grant changes.",
            evidence=evidence,
            source=_SOURCE,
        )
    recommended = result["recommended"]
    qualification = result["qualification"]
    impact = result["impact"]
    verified = "No fresh impact comparison"
    if impact:
        verified = "Fresh comparison passed" if impact["accepted"] else "Fresh comparison held"
    baseline = observed = ""
    if qualification:
        metric = result["primary"]
        baseline = f"Qualification baseline {qualification['baseline']:.6g} {metric}"
        observed = f"Challenger {qualification['candidate']:.6g} {metric}"
    if recommended:
        finding = "The selected comparison met its registered gates."
    elif qualification and qualification["accepted"]:
        finding = "The finalist passed qualification. The host should keep the current setting."
    else:
        finding = "The comparison produced no qualified finalist."
    return Outcome(
        title="Recommendation ready for the host" if recommended else "Keep the current setting",
        summary=f"{finding} {verified}.",
        decision="recommend" if recommended else "hold",
        limitation="This is local evidence. Operating volume and realized impact remain unverified.",
        next_step=(
            "Check fresh authority and serving costs with the host before any application change."
            if recommended
            else "Inspect the qualification and control comparisons before any new study."
        ),
        baseline=baseline,
        observed=observed,
        verified=verified,
        approved="Measurement only",
        active="No application setting changed by libRSI",
        usage=usage,
        evidence=evidence,
        source=_SOURCE,
    )


def _investigate(ctx: Context, decision: TrialDecision) -> Outcome:
    preview = decision.summary().to_dict()
    if preview["state"] not in ("selected", "held"):
        raise Conflict("The local trial is no longer available")
    evidence = _decision(preview)
    ctx.emit(
        "plan",
        "Compare registered application opportunities",
        _selection(preview),
        source=_SOURCE,
        evidence=evidence,
        limitation="Demand and estimates belong to the host. Only local measurement is authorized.",
    )
    if "page_counts" in evidence:
        _emit_pages(ctx, "candidates", preview["candidates"], preview["decision_root"])
    _prior_pilot(ctx, preview)
    if not decision.investigation:
        return _outcome(evidence, {})

    progress = _Progress(ctx)
    try:
        decision.run(checkpoint=progress.checkpoint)
        if not progress.phase:
            # Another owner completed the same Trial after this job's preview.
            raise Conflict("This submission did not dispatch the trial")
    except BaseException:
        # Keep partial call counts independent from the native invoice. A
        # callback can raise after making an external charge. Never invent 0.
        calls = decision.summary()["application_calls"] if progress.phase else 0
        ctx.emit(
            "finding",
            "Application comparison stopped",
            "The native invoice is unconfirmed. Reconcile it with the host before retrying.",
            source=_SOURCE,
            disposition="hold",
            evidence=dict(
                progress=dict(
                    phase=progress.phase or "before-dispatch",
                    application_calls=calls,
                    native_usage_known=False,
                )
            ),
        )
        raise

    summary = decision.summary().to_dict()
    result = summary["result"]
    require(result is not None, "Missing native application receipt")
    calls = summary["application_calls"]
    # A durable native receipt may include earlier work under that run ID.
    # Keep the whole ledger in the decision, separate from this dispatch.
    usage = {k: v for k, v in result["usage"].items() if v is not None}
    scope = "native-run" if calls else "previous-native-run"
    ctx.emit(
        "checkpoint",
        "Reconcile the native trial",
        f"{calls} application callbacks started in this dispatch. Usage covers the native run.",
        source=_SOURCE,
        usage=usage,
        evidence=dict(
            progress=dict(
                phase="finished",
                application_calls=calls,
                native_usage_known=True,
                usage_scope=scope,
                result_root=result["result_root"],
            )
        ),
    )
    if summary["state"] != "completed":
        raise PermissionError("The comparison was withdrawn")
    qualification = result["qualification"]
    if qualification:
        for role, phase in (("baseline", "baseline"), ("candidate", "qualification")):
            ctx.emit(
                "experiment",
                f"Qualification {role}",
                f"The host compared {qualification['n']} sampling groups.",
                source=_SOURCE,
                sample=dict(
                    label=role.capitalize(),
                    metric=result["primary"],
                    value=qualification[role],
                    phase=phase,
                    unit="ns" if result["primary"] == "elapsed_ns" else result["primary"],
                    direction="min" if result["direction"] == "minimize" else "max",
                ),
            )
    final = _decision(summary)
    if "page_counts" in final and result["impact"]:
        _emit_pages(ctx, "comparisons", result["impact"]["comparisons"], summary["decision_root"])
    ctx.checkpoint()
    # A pause can outlive the host grant. Validate source, authority and
    # cancellation again at handoff. Never forward the private setting.
    decision.investigation.trial.choice()
    return _outcome(final, usage)


def submit_opportunity(
    observatory: Observatory,
    decision: TrialDecision,
    *,
    submission: str,
) -> str:
    """Authorize one prepared decision for local supervision, including aggregate disclosure.

    The submission identifies the immutable host decision, plans and grant. An
    exact retry reads its prior journal even after completion. The host must
    supply a new decision for changed terms. This grants no deployment rights.
    """
    if not isinstance(decision, TrialDecision):
        raise TypeError("supply a prepared TrialDecision")
    summary = decision.summary().to_dict()
    binding = dict(schema="librsi.opportunity-submission/v1", decision=summary["decision_root"])
    prior = observatory.submitted(mode="live", submission=submission, binding=binding)
    if prior is not None:
        return prior
    if summary["state"] not in ("selected", "held"):
        raise Conflict("Submit a fresh application decision")
    _decision(summary)
    limits: dict[str, Any] = {}
    if decision.investigation:
        limits = {
            ("cost_usd" if key == "max_cost_usd" else key): number
            for key, number in decision.investigation.trial.plan["budget"].items()
            if number is not None
        }
    job = Investigation(
        key="application-opportunity",
        title="Application opportunity",
        summary="Review the host's measured alternatives and any resulting comparison.",
        capability="Application tuning",
        objective="Investigate an eligible local change within the host's objective and limits.",
        method="Use measured traffic, estimated net value and the host's registered trial.",
        constraints=("Local recommendation only", "No deployment"),
        limits=limits,
        workload=f"{len(summary['candidates'])} registered operations",
        run=lambda ctx: _investigate(ctx, decision),
    )
    return observatory.submit(job, submission=submission, mode="live", binding=binding)
