"""Read a Sessions checkpoint without instantiating a host or running its callbacks."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..identity import digest
from ._native_records import _count, _meters, _Timeline
from .contracts import Document, require

_STAGES = {
    "preparation": "Prepare candidates",
    "acquisition": "Acquire information",
    "search": "Development trial",
    "confirmation": "Independent confirmation",
    "verification": "Independent verification",
    "audit": "Closing audit",
    "adoption": "Adoption check",
    "monitoring": "Follow-up check",
}
_PHASES = {
    "prepare",
    "rounds",
    "audit",
    "finish",
    "stopped",
    "application",
    "post_application",
    "withdrawal",
}
_KINDS = {
    "probe",
    "acquisition",
    "transfer",
    "invention",
    "search",
    "measurement",
    "information",
    "implementation",
    "reformulation",
    "composition",
    "architecture",
}
_REASONS = {
    "preparation_failed": "Candidate preparation failed",
    "target_reached": "Direct checks confirmed the target",
    "search_exhausted": "No candidate left in the authorized search",
    "insufficient_information": "Missing evidence for a priced decision",
    "inadequate_evidence": "Independent evidence is insufficient",
    "diminishing_returns": "Diminishing returns triggered review",
    "budget_exhausted": "No complete attempt fits the remaining limits",
    "exploration_exhausted": "Exploration limit reached",
    "approval_exhausted": "Additional work needs a new grant",
    "scope_review": "A scope decision is pending",
    "scope_declined": "The proposed scope change was declined",
    "tradeoff_review": "Objective trade-offs need review",
    "low_value": "Expected benefit fell short of the required return",
    "awaiting_renewal": "Waiting for allowance renewal",
    "exploratory": "Exploratory trials only",
    "unstable_baseline": "Unstable baseline",
    "infeasible": "Infeasible comparison",
    "user_pause": "Paused by the operator",
    "cancelled": "Cancelled",
    "expired": "Grant expired at the saved clock",
    "pending_receipt": "Awaiting a receipt",
}
_MENU = 6
_LEVELS = {"parameter", "implementation", "architecture", "reformulation"}


def _code(value: Any, known: set[str] | dict[str, str], default: str = "unknown") -> str:
    return value if type(value) is str and value in known else default


def _quantity(value: Any) -> float | None:
    if value is None:
        return None
    require(type(value) in (int, float) and abs(value) <= 1e300, "Invalid session quantity")
    return value


def _root(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def controller(account: Document) -> bool:
    """Legacy and arbitrary SessionStore accounts keep their receipt-only view."""
    state = account["state"]
    return (
        _root(account["binding"])
        and _root(state.get("head"))
        and isinstance(state.get("request"), dict)
        and _code(state.get("phase"), _PHASES) != "unknown"
        and {
            "baseline",
            "active",
            "rounds",
            "audits",
            "review",
            "best",
            "monitoring",
            "reason",
            "first_hit_round",
        }
        <= state.keys()
        and (
            not {"registration", "discovery_schema"}.intersection(state)
            or (state.get("discovery_schema") == 1 and _root(state.get("registration")))
        )
    )


def receipt_stage(receipt: Document) -> tuple[str, str]:
    code = _code(receipt.get("stage"), _STAGES)
    return code, _STAGES.get(code, "Action")


def _invoice(account: Document, receipts: list[Document]) -> Document:
    from ..discovery.journal import invoice, replay
    from ..discovery.lineage import development, projection_root

    state = account["state"]
    if "discovery_schema" in state:
        # Recompute the sealed choices, parallel joins and inclusive ledger.
        bill = replay(account, receipts)["invoice"]
        require(projection_root(state) == state["projection_root"], "Changed development panel")
        for row in state["rounds"]:
            development(row)
    else:
        bill = invoice(account, receipts)
    return dict(
        spent=_meters(bill["spent"]),
        by_stage={k: _meters(v) for k, v in bill["by_stage"].items() if k in _STAGES},
        pending=len(bill["unknown"]),
        complete=bill["complete"],
        failed=sum(r["status"] == "failed" for r in receipts),
    )


def _check_trials(state: Document, receipts: list[Document]) -> None:
    """Bind saved results to paid actions, including the independent closing audit."""
    actions = {r["action_id"]: r for r in receipts}

    def checked(key: str, stage: str, result: Document) -> None:
        receipt = actions[key]
        require(receipt["stage"] == stage, "Wrong trial stage")
        if receipt["status"] == "failed":
            require("error" in result and result.get("qualified") is False, "Invalid failure")
        else:
            body = receipt["result"]
            expected = digest(body.get("report", body))
            # An expired acquisition can legitimately invalidate an already
            # measured follow-up before its commit. The saved digest still binds it.
            observed = (
                result.get("measurement_root")
                if (
                    stage == "monitoring"
                    and result.get("error") == "information_unavailable"
                    and result.get("inconclusive") is True
                )
                else digest(result)
            )
            require(
                receipt["status"] == "settled" and expected == observed,
                "Saved trial differs from receipt",
            )

    rows = state["rounds"]
    history = [*rows, state["pending"]] if "pending" in state else rows
    for index, row in enumerate(history):
        require(_count(row["index"]) == index, "Missing round")
        for stage in ("search", "confirmation", "verification"):
            if stage not in row:
                continue
            if stage == "search" and row[stage].get("error") == "information_unavailable":
                # A refused inquiry can end a round without a development trial.
                continue
            checked(row[stage + "_action"], stage, row[stage])
        if index == len(rows):
            continue
        direct = [row.get(key, {}) for key in ("confirmation", "verification")]
        qualified = all(check.get("qualified") is True for check in direct)
        met = qualified and all(check.get("target_met") is True for check in direct)
        require(row["qualified"] is qualified and row["target_met"] is met, "Invalid milestone")
    for index, audit in enumerate(state["audits"]):
        checked(f"audit:{index}", "audit", audit["result"])
    for index, observation in enumerate(state["monitoring"]):
        checked(f"monitoring:{index}", "monitoring", observation["report"])
    first = next((i for i, row in enumerate(rows, 1) if row["target_met"]), None)
    require(state["first_hit_round"] == first, "Milestone differs from direct checks")


def _forecast(value: Document | None) -> Document | None:
    if not value:
        return None
    return dict(
        status=_code(value.get("status"), {"estimated", "unavailable", "current"}),
        reason=_code(
            value.get("reason"), {"sparse", "temporal_backtest", "matched_gaps", "no_spend"}
        ),
        **{key: _quantity(value.get(key)) for key in ("gain", "lower", "upper", "probability")},
    )


def _advice(row: Document) -> str | None:
    policy = (row.get("intent") or {}).get("policy")
    if not policy:
        return None
    source = policy.get("source")
    return "learned_policy" if _root(source) else _code(source, {"catalog", "exchange"})


def _research_policy(row: Document) -> Document | None:
    """Read only the latest sealed selection, never the operator's private research log."""
    intent = row.get("intent") or {}
    review = intent.get("policy_review")
    accepted = _advice(row) == "learned_policy"
    if "learning_withheld" in row or (review is None and not accepted):
        return None
    chosen = intent["chosen"]
    policy = intent["policy"]
    result: Document = dict(
        stage=None, changed=None, fallback_kind=None, fallback_quoted_dollars=None, estimate=None
    )
    if review is not None:
        index = _count(review["fallback_index"])
        require(index < len(intent["eligible"]), "Missing policy fallback")
        fallback = intent["eligible"][index]
        result.update(
            stage=_code(review["stage"], {"generation", "diagnosis", "experiment", "persistence"}),
            changed=chosen != fallback,
            fallback_kind=_code(intent["predictions"][fallback]["kind"], _KINDS, "registered"),
            fallback_quoted_dollars=_quantity(intent["costs"][fallback]),
        )
        if not accepted:
            reason = _code(
                review["reason"],
                {"insufficient_overlap", "no_positive_evidence", "revision_unavailable"},
            )
            require(
                policy is None and not result["changed"] and reason != "unknown",
                "Conflicting fallback evidence",
            )
            return dict(
                **result,
                reason=reason,
                status="unavailable" if reason == "revision_unavailable" else "abstained",
            )
        require(
            review["reason"] == policy["reason"]
            and fallback in policy["estimates"]
            and intent["costs"][chosen] <= intent["costs"][fallback],
            "Inconsistent policy menu",
        )
    # Older accepted recommendations contain the estimate but no recorded
    # default. A prediction or the position of an alternative cannot replace it.
    require(
        policy["choice"] == chosen
        and policy["abstained"] is False
        and policy["policy"] == policy["source"],
        "Inconsistent policy recommendation",
    )
    estimate = policy["estimates"][chosen]
    counts = {
        name: _count(estimate[name])
        for name in ("support", "attempts", "missing", "failures", "families")
    }
    require(
        counts["support"] + counts["missing"] <= counts["attempts"]
        and max(counts["families"], counts["failures"]) <= counts["attempts"],
        "Inconsistent policy support",
    )
    result.update(
        status="advised",
        reason=_code(policy["reason"], {"contextual", "exploration"}),
        estimate={
            **counts,
            **{
                name: _quantity(estimate[name])
                for name in ("estimate", "uncertainty", "score", "historical_cost")
            },
        },
    )
    return result


def _choice(row: Document, pending: bool) -> Document:
    """Show the eligible set as recorded at selection time, never as current consent."""
    intent = row.get("intent")
    selected: Document = dict(
        round=_count(row["index"]) + 1,
        pending=pending,
        diagnostic=row.get("diagnostic") is True,
        kind="search",
        origin=None,
        level=None,
        basis=None,
        advice=None,
        expected_gain=None,
        quoted_dollars=None,
    )
    if not intent:
        return dict(selected=selected, eligible_count=None, alternatives=None)

    chosen, eligible = intent["chosen"], intent["eligible"]
    require(chosen in eligible, "Choice outside the sealed menu")

    def quote(name: str) -> Document:
        prediction = intent["predictions"][name]
        return dict(
            kind=_code(prediction["kind"], _KINDS, "registered"),
            expected_gain=_quantity(prediction.get("gain")),
            quoted_dollars=_quantity(intent["costs"][name]),
        )

    selected.update(quote(chosen))
    if construction := intent.get("construction"):
        selected.update(
            origin=_code(
                construction.get("origin"), {"supplied", "preparation", "proposal", "search"}
            ),
            level=_code(construction.get("level"), _LEVELS),
            basis=_code(
                construction.get("basis"),
                {"assumed", "development", "matched_development", "information"},
            ),
        )
    selected["advice"] = _advice(row)
    others = [name for name in eligible if name != chosen][:_MENU]
    return dict(
        selected=selected,
        eligible_count=len(eligible),
        alternatives=[quote(name) for name in others],
    )


def _comparison(row: Document | None) -> Document | None:
    """Only show primary development aggregates. Never emit protected measurements."""
    if not row or "learning_withheld" in row:
        return None
    trial = row.get("search", {})
    if trial.get("source") != "development" or trial.get("look") is not None or "error" in trial:
        return None
    metric = trial.get("metrics", {}).get(trial.get("primary"), {})
    return dict(
        baseline=_quantity(trial.get("baseline")),
        candidate=_quantity(trial.get("candidate")),
        gain=_quantity(trial.get("gain")),
        direction=_code(metric.get("direction"), {"maximize", "minimize"}),
        feasible=trial.get("feasible") is True,
    )


def _gate(result: Document | None) -> str | None:
    if not result:
        return None
    if result.get("inconclusive"):
        return "inconclusive"
    if result.get("error"):
        return "failed"
    return "qualified" if result.get("qualified") else "rejected"


def _history(rows: list[Document], best: Document | None) -> list[Document]:
    """Keep the recommendation and recent rounds. Never attribute an effect to advice."""
    recent = rows[-_MENU:]
    if best is not None and recent and best["index"] < recent[0]["index"]:
        recent = [best, *recent[1:]]
    history = []
    for row in recent:
        choice = _choice(row, False)["selected"]
        comparison = _comparison(row)
        history.append(
            dict(
                round=choice["round"],
                kind=choice["kind"],
                level=choice["level"],
                advice=choice["advice"],
                diagnostic=choice["diagnostic"],
                development_gain=comparison["gain"] if comparison else None,
                development_feasible=comparison["feasible"] if comparison else None,
                confirmation=_gate(row.get("confirmation")),
                verification=_gate(row.get("verification")),
                qualified=row["qualified"],
                target_met=row["target_met"],
                learning_withheld="learning_withheld" in row,
            )
        )
    return history


def _scope(state: Document) -> Document | None:
    pending = state.get("scope_review")
    decisions = state.get("scope_decisions")
    if pending:
        return dict(
            level=_code(pending["space"]["level"], _LEVELS),
            status="pending",
            quoted=_meters(pending["cost"]),
            closing_reserve=_meters(pending["final_reserve"]),
        )
    if decisions:
        last = decisions[-1]
        return dict(
            level=_code(last["level"], _LEVELS),
            status="accepted" if last["accepted"] is True else "declined",
            quoted=_meters(last["cost"]),
        )
    return None


def _reason(account: Document) -> str:
    # Mirror Sessions._status at the saved checkpoint. Never advance its clock.
    state = account["state"]
    if account["status"] == "cancelled":
        return "cancelled"
    if account["status"] == "paused":
        return _code(state["reason"] or "user_pause", _REASONS)
    if account["expired"]:
        return "expired"
    if account["now"] < account.get("defer_until", 0):
        return "awaiting_renewal"
    if account["open"]:
        return "pending_receipt"
    return _code(state["reason"], _REASONS, account["status"])


def _decision(account: Document, receipts: list[Document]) -> Document:
    state = account["state"]
    rows, audits, checks = state["rounds"], state["audits"], state["monitoring"]
    require(len(rows) <= len(receipts) and len(audits) <= len(receipts), "Missing trial receipts")
    bill = _invoice(account, receipts)
    _check_trials(state, receipts)
    latest = state.get("pending") or (rows[-1] if rows else None)
    best = None if state["review"] or state["best"] is None else rows[_count(state["best"])]
    require(best is None or best["qualified"], "Unqualified recommendation")
    if approval := state.get("application"):
        from ..discovery.application import _binding

        require(
            best
            and approval["intent"] == _binding(state, account["binding"])
            and approval["artifact_root"] == digest(best["config"]),
            "Unbound application",
        )
        if "receipt" in approval:
            record = state["publication"]
            key = "adoption:" + record["pass_id"]
            receipt = next(r for r in receipts if r["action_id"] == key)
            require(
                receipt["status"] == "settled"
                and receipt["result"] == record
                and approval["receipt"] == digest([approval["intent"], receipt["invoice"], record]),
                "Unbound application receipt",
            )
    audit = audits[-1] if audits else None
    linked = bool(best and audit and audit["round"] == best["index"])
    choices: Document = (
        _choice(latest, "pending" in state)
        if latest
        else dict(selected=None, eligible_count=None, alternatives=None)
    )
    if latest and (policy := _research_policy(latest)):
        choices["research_policy"] = policy
    if latest and "discovery_schema" not in state:
        prepared = any(
            r["stage"] == "preparation"
            and r["status"] == "settled"
            and r["result"].get("candidates")
            for r in receipts
        )
        choices["selected"]["origin"] = (
            "preparation" if prepared else "supplied" if state.get("proposals") else "search"
        )
    # Use the service's read role on retained report fields. Rebuilding a full
    # report could run the host's proposal hook, inspect grants or open stores.
    retained = dict(
        reason=_reason(account),
        first_hit_round=state["first_hit_round"],
        first_hit_usage=state.get("first_hit_usage"),
        forecast=_forecast(state.get("decision", {}).get("forecast")),
        target_met=bool(best and best["target_met"]),
        audit_supported=bool(linked and audit and audit["result"].get("target_met")),
    )
    if "discovery_schema" in state:
        from ..discovery.reporting import public
        from ._native_diagnosis import diagnosis
        from ._native_inquiry import inquiry

        report = public(retained, "read")
        if matched := diagnosis(account, receipts, _MENU):
            choices["diagnosis"] = matched
        if question := inquiry(account, receipts):
            choices["inquiry"] = question
        workflow = "discovery"
    else:
        from ..service.sessions import _view

        report = _view(retained, "read")
        workflow = "session"
    if report["first_hit_usage"] is not None:
        report["first_hit_usage"] = _meters(report["first_hit_usage"])
    application = _code(
        state.get("application", {}).get("status"),
        {"approved", "applied", "verified", "rolled_back", "native_rejected"},
        "unrecorded",
    )
    publication = _code(
        state.get("publication", {}).get("status"), {"adopted", "native_rejected"}, "unrecorded"
    )
    active = digest(state["active"])
    estimates = state.get("decision", {}).get("estimates", [])
    return dict(
        workflow=workflow,
        phase=state["phase"],
        rounds=len(rows),
        history=_history(rows, best),
        advice_counts=dict(Counter(a for r in rows if (a := _advice(r)))),
        diagnostic_rounds=sum(r.get("diagnostic") is True for r in rows),
        qualified_rounds=sum(r["qualified"] for r in rows),
        recommendation_round=best["index"] + 1 if best else None,
        development=_comparison(latest),
        audit_for_recommendation=linked,
        monitoring_checks=len(checks),
        latest_monitor_met=checks[-1]["report"].get("target_met") is True
        if checks and "target_met" in checks[-1]["report"]
        else None,
        application=application,
        publication=publication,
        saved_active="baseline"
        if active == digest(state["baseline"])
        else "recommendation"
        if best and active == digest(best["config"])
        else "other",
        scope=_scope(state),
        estimated_options=len(estimates),
        estimates=[
            dict(
                funded=option.get("funded") is True,
                **{
                    field: _quantity(option.get(field))
                    for field in ("cost", "expected_gain", "net", "benefit", "probability")
                },
            )
            for option in estimates[:_MENU]
        ],
        invoice=bill,
        **choices,
        **report,
    )


def finish(
    timeline: _Timeline, account: Document, receipts: list[Document], evidence: Document
) -> Document:
    decision = _decision(account, receipts)
    reason, bill = decision["reason"], decision["invoice"]
    if account["status"] in ("paused", "cancelled") or account["expired"]:
        evidence["available"] = dict.fromkeys(evidence["available"], 0)
    selected, trial = decision["selected"], decision["development"]
    title = _REASONS.get(reason, account["status"].capitalize())
    rounds = decision["rounds"]
    lines = [
        f"{rounds} completed round{'s' if rounds != 1 else ''}, {decision['diagnostic_rounds']} diagnostic."
    ]
    if selected:
        verb = "Pending" if selected["pending"] else "Last"
        choices = decision["eligible_count"]
        line = f"{verb} selection was {selected['kind']}"
        if choices:
            line += f" from {choices} eligible option{'s' if choices != 1 else ''}"
        if selected["advice"]:
            line += " with " + selected["advice"].replace("_", " ") + " advice"
        lines.append(line + ".")
        origin = {
            "supplied": "a supplied candidate",
            "preparation": "a candidate from metered preparation",
            "proposal": "a new proposal from the registered hook",
            "search": "a native search candidate",
        }.get(selected["origin"])
        if origin:
            level = selected["level"]
            scope = f" at the {level} level" if level else ""
            lines.append(f"The controller selected {origin}{scope}.")
        if selected["basis"] == "matched_development":
            lines.append("Matched development probes informed the estimate.")
        if selected["expected_gain"] is not None:
            lines.append(f"Expected gain {selected['expected_gain']:+.6g}.")
    baseline = observed = ""
    if trial and trial["baseline"] is not None and trial["candidate"] is not None:
        baseline = f"Development {trial['baseline']:.6g}"
        observed = f"Round {selected['round']} measured {trial['candidate']:.6g}"
        lines.append(f"{baseline} → {trial['candidate']:.6g} on the primary measure.")
    if matched := decision.get("diagnosis"):
        if matched["status"] == "requires_distributional_contrast":
            lines.append("Comparing this quantile requires a distributional test.")
        elif matched["status"] == "confounded":
            lines.append("A negative control shifted the result. The probe effects are confounded.")
        else:
            probes, cases = matched["probe_count"], matched["cases"]
            lines.append(
                f"{probes} matched probe{'s' if probes != 1 else ''} covered "
                f"{cases} development case{'s' if cases != 1 else ''}. "
                "These comparisons cannot establish an optimal solution."
            )
    if question := decision.get("inquiry"):
        grant = "operational" if question["scope"] == "operational" else "development only"
        lines.append(
            f"Round {question['round']} information request was {question['status']}. "
            f"Original scope was {grant}."
        )
        if question["pending"]:
            lines.append("The invoice remains open.")
        elif question["window_elapsed"]:
            lines.append("The request or retention window had elapsed at the saved clock.")
        if question["status"] == "accepted":
            lines.append("The saved reply cannot establish current permission to use the source.")
    if decision["advice_counts"]:
        lines.append(
            "A selection recorded advice. Its separate contribution to the outcome is unknown."
        )
    if policy := decision.get("research_policy"):
        if policy["status"] == "unavailable":
            lines.append(
                "The pinned policy was unavailable at selection. The default stayed in place."
            )
        elif policy["status"] == "abstained":
            lines.append(
                "Too little matching history. The policy kept the default."
                if policy["reason"] == "insufficient_overlap"
                else "No positive evidence for a switch. The policy kept the default."
            )
        else:
            changed = policy["changed"]
            lines.append(
                "The policy changed the default selection."
                if changed
                else "The policy agreed with the default selection."
                if changed is False
                else "The default selection was not recorded."
            )
            info = policy["estimate"]
            lines.append(
                f"Historical support came from {info['support']} distinct evidence groups "
                f"across {info['attempts']} attempts. Past costs are separate from this bill."
            )
    recommended = decision["recommendation_round"]
    verified = "No qualified recommendation recorded"
    if recommended:
        verified = f"Round {recommended} passed confirmation and verification"
        if decision["audit_for_recommendation"]:
            verified += ". Closing audit " + (
                "supported the target"
                if decision["audit_supported"]
                else "did not support the target"
            )
    lines.append(verified + ".")
    if bill["pending"]:
        lines.append(f"{bill['pending']} unsettled. Cancellation cannot settle dispatched work.")
    elif "dollars" in bill["spent"]:
        count = len(receipts)
        lines.append(
            f"${bill['spent']['dollars']:.6g} recorded across {count} receipt{'s' if count != 1 else ''}."
        )
    application = decision["application"]
    approved = "No deployment approval recorded"
    if application != "unrecorded":
        approved = "Application " + application.replace("_", " ")
    elif decision["publication"] == "adopted":
        approved = "Adoption recorded"
    if decision["scope"] and decision["scope"]["status"] == "pending":
        lines.append("The host must authorize the scope change before dispatch.")
    if application == "rolled_back":
        title = "Application rolled back"
        lines.append("The application was rolled back.")
    if bill["pending"]:
        next_step = "Reconcile outstanding receipts with the host before any further work."
    elif account["status"] == "paused":
        next_step = "Review the saved stop reason and current grant with the host."
    elif account["status"] == "cancelled" or account["expired"]:
        next_step = "Review the final charges and current authorization with the host."
    elif application == "rolled_back":
        next_step = "Inspect the withdrawal and follow-up evidence with the host."
    elif recommended:
        next_step = "Inspect the recommendation and closing checks before any deployment decision."
    else:
        next_step = "Inspect the host report for eligible next steps and evidence needs."
    timeline.add(
        "checkpoint",
        f"{decision['workflow'].capitalize()} · {title}",
        " ".join(lines),
        account["status"],
        usage=_meters(account["spent"]),
        disposition=reason,
        evidence={**evidence, "decision": decision},
    )
    return timeline.finish(
        _meters(account["caps"]),
        "Saved receipts and aggregate decisions only. Eligible options and predictions describe "
        "the earlier choice. The host must recheck current authority, sources and live deployment.",
        next_step,
        baseline=baseline,
        observed=observed,
        verified=verified,
        approved=approved,
        active="Saved " + decision["saved_active"],
    )
