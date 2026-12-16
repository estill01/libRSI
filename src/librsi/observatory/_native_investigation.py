"""Observe an autonomous investigation without reconstructing its target or evaluator."""

from __future__ import annotations

import json
import re
import sqlite3

from ..autonomous.contracts import Result
from ..autonomous.journal import _account, _checked
from ..experimental import EvidenceLedger
from ..identity import digest
from ..recursion import COMPONENTS
from ..resources import Budget
from ..rsi.records import RSI_RESULT_DISPOSITIONS
from ._native_records import _count, _meters, _Timeline
from ._native_recursion import selection, strategy
from ._native_targets import comparisons, forecast, number
from .contracts import Document, require

_OUTCOMES = RSI_RESULT_DISPOSITIONS | {
    "qualified",
    "rejected",
    "validation-rejected",
    "no-eligible-proposal",
    "insufficient-competing-hypotheses",
    "impact-hold",
    "unvalidated-alternate",
    "pareto",
    "failed",
    "no-supported-revision",
    "no-useful-improvement",
}


def _measurements(db: sqlite3.Connection, key: str) -> int:
    count = 0
    for mark, raw, root in db.execute(
        "SELECT key,body,root FROM measurements WHERE id=? LIMIT 4097", (key,)
    ):
        count += 1
        require(count <= 4096, "Too many measurements")
        require(digest([key, mark, json.loads(raw)]) == root, "Measurement integrity failed")
    return count


def _comparison(
    timeline: _Timeline,
    objective: Document,
    phase: str,
    data: Document,
) -> tuple[str, str]:
    name = objective["priorities"][0]
    row = data["metrics"][name]
    direction = "min" if name in objective["minimize"] else "max"
    accepted = data["accepted"]
    require(type(accepted) is bool, "Invalid comparison")
    previous, current = number(row["baseline"]), number(row["candidate"])
    metric = f"{phase.title()} · primary objective"
    timeline.add(
        "experiment",
        f"{phase.title()} baseline",
        "Baseline mean on this comparison set.",
        phase,
        evidence={"groups": _count(row["n"])},
        sample=dict(
            label="Baseline",
            metric=metric,
            value=previous,
            unit="",
            direction=direction,
            phase="baseline",
        ),
    )
    timeline.add(
        "finding",
        f"{phase.title()} {'passed' if accepted else 'failed'}",
        "The host evaluated the primary gain, protected metrics and any additional rules.",
        phase,
        disposition="accepted" if accepted else "rejected",
        evidence=dict(
            groups=_count(row["n"]),
            wins=_count(row["wins"]),
            losses=_count(row["losses"]),
            ties=_count(row["ties"]),
            metrics=len(data["metrics"]),
            accepted=accepted,
            mean_gain=number(row["mean"]),
            minimum_effect=number(row["threshold"]),
            **comparisons(objective, data),
        ),
        sample=dict(
            label="Candidate",
            metric=metric,
            value=current,
            unit="",
            direction=direction,
            phase="qualification" if phase == "qualification" else "candidate",
        ),
    )
    return f"{metric} {previous:.6g}", f"{metric} {current:.6g}"


def investigation(db: sqlite3.Connection, key: str) -> Document:
    row = db.execute("SELECT body,root,name FROM runs WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("Missing investigation")
    state = _checked(*row[:2])
    component = next((c for c in COMPONENTS if row[2] == "librsi." + c), None)
    request = state["request"]
    require(
        state["run_id"] == key and digest(request) == state["identity"],
        "Investigation identity mismatch",
    )
    evidence = state["evidence"]
    compact = evidence.get("version") == 2
    if not compact:
        EvidenceLedger.from_dict(evidence)
    account, unresolved = _account(state)
    checkpoint = state["ledger"]
    if unresolved:
        checkpoint = checkpoint["checkpoint"]
    root = checkpoint["body"]["nodes"][0]
    budget = Budget(**request["budget"])
    require(Budget(**root["budget"]) == budget, "Budget mismatch")
    limits = _meters(budget.limits())
    if budget.seconds is not None:
        limits["seconds"] = budget.seconds
    # Do not bill the observer's parsing time as research.
    usage = _meters({**account.usage, "seconds": root["elapsed"]})
    measurements = _measurements(db, key)
    timeline = _Timeline("RSI.improve · investigation journal")
    timeline.add(
        "plan",
        "Investigation admitted",
        "Compare bounded proposals against the recorded baseline.",
        "admitted",
        evidence=dict(
            objective_count=len(request["objective"]["priorities"]),
            constraint_count=len(request["objective"]["constraints"]),
            recursive=request["recursive"] is True,
            automatic_if_qualified=request["adoption"] == "automatic_if_qualified",
            component=component,
            baseline_root=digest(state["baseline"]),
            limits=limits,
        ),
    )
    recursion = selection(timeline, state, checkpoint, account)
    trials = state.get("trials", [])
    for index, trial in enumerate(trials, 1):
        reward = number(trial["reward"])
        timeline.add(
            "experiment",
            f"Proposal {index}",
            "Recorded development reward before qualification.",
            "development",
            evidence=dict(
                reward=reward,
                strategy=strategy(trial["strategy"]),
                forecast=forecast(trial),
                candidate_root=digest(trial["config"]),
            ),
            sample=dict(
                label=f"Proposal {index}",
                metric="Development reward",
                value=reward,
                unit="",
                direction="max",
                phase="candidate",
            ),
        )

    if "result" not in state:
        pending_invoice = unresolved is not None or bool(state.get("learning", {}).get("pending"))
        timeline.add(
            "checkpoint",
            "Open measurement" if pending_invoice else "Investigation checkpoint",
            f"{measurements} saved measurements. The host has no terminal result on record.",
            "incomplete",
            usage=usage,
            evidence=dict(
                measurements=measurements,
                pending_invoice=pending_invoice,
                split_roster_checked=not compact,
                decision=dict(
                    workflow="investigation",
                    reason="incomplete",
                    component=component,
                    experiments=len(trials),
                    measurements=measurements,
                    qualification=None,
                    adopted=None,
                    recursion=recursion,
                ),
            ),
        )
        return timeline.finish(
            limits,
            "A checkpoint cannot establish whether the original worker is still running.",
            "Check the outstanding invoice with the host before any retry."
            if pending_invoice
            else "Await a committed update or check the original worker.",
        )

    result = Result.from_dict(state["result"])
    require(
        result.run_id == key
        and digest(result.experiments) == digest(trials)
        and digest(result.recursion) == digest(state["recursion"])
        and digest(result.evidence) == digest(evidence),
        "Investigation result mismatch",
    )
    # Every scored configuration consumes one development cohort. With
    # private optimizer inputs, the reserved roster may exceed that cohort.
    # Protected comparisons require both baseline and candidate observations.
    splits = evidence["splits"]
    development = 1 if request.get("gepa") else len(splits["development"]["ids"])
    configs = {digest(state["baseline"]), *(digest(t["config"]) for t in trials)}
    lower_bound = development * len(configs)
    for phase in ("validation", "qualification"):
        if phase in result.improvements:
            lower_bound += 2 * len(splits[phase]["ids"])
    require(measurements >= lower_bound, "Missing measurements")
    final_usage = _meters(result.resource_usage)
    require(
        all(final_usage.get(k) == v for k, v in usage.items() if k != "seconds")
        and final_usage["seconds"] <= usage["seconds"],
        "Investigation usage mismatch",
    )
    outcome = result.disposition if result.disposition in _OUTCOMES else "recorded"
    baseline, observed = "Original configuration", ""
    for phase in ("validation", "qualification"):
        if phase in result.improvements:
            baseline, observed = _comparison(
                timeline, request["objective"], phase, result.improvements[phase].to_dict()
            )
    verified, approved = "", ""
    if digest(result.active) == digest(state["baseline"]):
        active = "Baseline at completion"
    elif result.best_candidate is not None and digest(result.active) == digest(
        result.best_candidate
    ):
        active = "Candidate at completion"
    else:
        active = "Another configuration at completion"
    if result.adopted:
        require(
            request["adoption"] == "automatic_if_qualified"
            and active == "Candidate at completion"
            and result.verification["verification"] == "verified"
            and result.native_root,
            "Inconsistent adoption",
        )
        approved = "Approved by the automatic adoption policy"
        verified = (
            "Host verification reused the qualification cases"
            if request["cases"]["verification"] == digest([])
            else "Host verification passed"
        )
    if result.native_root is not None:
        require(re.fullmatch("[a-f0-9]{64}", result.native_root), "Invalid native receipt root")
    qualified = result.improvements.get("qualification")
    search_stop = state.get("stop")
    decision = dict(
        workflow="investigation",
        reason=outcome,
        component=component,
        measurements=measurements,
        experiments=len(trials),
        qualification=qualified["accepted"] if qualified else None,
        adopted=result.adopted,
        baseline_root=digest(state["baseline"]),
        candidate_root=digest(result.best_candidate) if result.best_candidate is not None else None,
        after_root=digest(result.active),
        native_root=result.native_root,
        repeated_cases=_count(result.verification["repeated_cases"])
        if "repeated_cases" in result.verification
        else None,
        rolled_back=result.verification.get("rolled_back")
        if type(result.verification.get("rolled_back")) is bool
        else None,
        strategies=list(dict.fromkeys(strategy(t["strategy"]) for t in trials)),
        search_stop=search_stop
        if search_stop in {"limit", "budget", "stagnation", "exhausted", "abstained", "paused"}
        else None,
        recursion=recursion,
    )
    timeline.add(
        "decision",
        f"Investigation · {outcome.replace('-', ' ')}",
        f"{len(trials)} experiments, {len(result.rejected_candidates)} rejected candidates.",
        "completed",
        usage=final_usage,
        disposition=outcome,
        evidence=dict(
            measurements=measurements,
            rejected=len(result.rejected_candidates),
            uncertainties=len(result.remaining_uncertainties),
            discoveries=len(result.discoveries),
            transfer_considered=bool(state.get("source")),
            adopted=result.adopted,
            recursive_levels=len(result.recursion.get("levels", ())),
            candidate_root=decision["candidate_root"],
            after_root=decision["after_root"],
            native_root=result.native_root,
            decision=decision,
        ),
    )
    return timeline.finish(
        limits,
        "Outcomes describe the recorded cases and serving state at completion. "
        "The observer does not repeat verification or check today's deployment.",
        "Review subsequent monitoring with the host."
        if result.adopted
        else "Review qualification and outstanding uncertainties before acting.",
        baseline=baseline,
        observed=observed,
        verified=verified,
        approved=approved,
        active=active,
    )
