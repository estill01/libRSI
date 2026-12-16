"""Text explanations of already-disclosed decisions. Never read a second history."""

from __future__ import annotations

from typing import Any

from .comparisons import SCHEMA as PAIRED
from .comparisons import SOURCE as MEASUREMENT
from .composition import SCHEMA as COMPOSITION
from .composition import SOURCE as COMPOSITION_SOURCE
from .contracts import Document
from .intelligence import SCHEMA as INTELLIGENCE
from .intelligence import SOURCE as INTELLIGENCE_SOURCE
from .reuse import LEGACY as LEGACY_REUSE
from .reuse import SCHEMA as REUSE
from .reuse import SOURCE as PILOT


def _value(value: Any) -> str:
    if type(value) is bool:
        return "yes" if value else "no"
    if type(value) is float:
        short = f"{value:.12g}"
        return short if float(short) == value else repr(value)
    return str(value) if type(value) in (int, str) else "unknown"


def _row(lines: list[str], title: str, data: Document | None, fields: str) -> None:
    """Distinguish an unavailable measurement from a recorded zero."""
    if data:
        values = [
            f"{key.replace('_', ' ')} {_value(data[key])}" for key in fields.split() if key in data
        ]
        if values:
            lines.append(title + "  " + " · ".join(values))


def _roots(lines: list[str], data: Document, fields: str) -> None:
    for key in fields.split():
        if data.get(key):
            lines.append(f"{key.replace('_', ' ').capitalize()}  {_value(data[key])}")


def _meters(data: Document | None) -> str:
    if not data:
        return "unknown"
    return " · ".join(f"{k} {_value(v)}" for k, v in data.items())


def _learning(lines: list[str], data: Document) -> None:
    _row(lines, "Pass", data, "sequence reason pending historical_only")
    _row(
        lines,
        "Evidence",
        data,
        "hypotheses training_measurements training_failures adapter_failures",
    )
    _row(
        lines,
        "Reasoning",
        data,
        "reflected reasoning_calls model_receipts intelligence_receipts provider_attempts unknown_charges",
    )
    _row(
        lines,
        "Review",
        data,
        "independent_review activation_requested verification"
        + (
            " repeated_cases"
            if data.get("verification") and "planned_repeated_cases" in data
            else ""
        ),
    )
    if planned := data.get("planned_repeated_cases"):
        overlap = f"Planned panel overlap  {_value(planned)} cases. "
        if data.get("reason") == "activation-disabled":
            lines.append(overlap + "Evaluation only. Verification was not requested.")
        elif not data.get("verification") and not data.get("repeated_cases"):
            lines.append(overlap + "No verification result. Check for partial measurements.")
        else:
            lines.append(
                overlap + f"Matched in both panels  {_value(data['repeated_cases'])}. "
                "Each match needs successful baseline and candidate calls."
            )
    elif "planned_repeated_cases" not in data and data.get("repeated_cases"):
        lines.append(
            f"Planned panel overlap  {_value(data['repeated_cases'])} cases. Successful matches unknown."
        )
    _row(lines, "Strategy at this checkpoint", data, "rolled_back active_changed")
    _roots(lines, data, "input_root result_root baseline_root after_root")
    lines.append(
        "Child journals and provider debits describe parts of this pass. Do not add them again."
    )


def _learn_stage(lines: list[str], row: Document) -> None:
    stage = row.get("stage")
    if stage == "inputs":
        _row(
            lines,
            "Comparison design",
            row,
            "objectives guardrails training shadow verification verification_mode activation_requested measurement_binding",
        )
        if row.get("measurement_binding") == "legacy":
            lines.append(
                "Legacy measurements lack a stage in their identity. Separate calls cannot be established from matching scores."
            )
        _row(lines, "Context", row, "follow_up_depth history_count feedback_count")
        _roots(lines, row, "predecessor predecessor_input input_root baseline_root")
    elif stage in {"reflection", "hypothesis-generation"}:
        _row(
            lines,
            "Action",
            row,
            "action_status failure_class model_evidence uses_reflection reasoning_usage_scope",
        )
        _roots(lines, row, "request_root result_root")
        if row.get("intelligence_incomplete"):
            lines.append("Incomplete consultation. Check the local account before retrying.")
        if isinstance(c := row.get("intelligence"), dict):
            _row(lines, "Source selection", c, "kind reason count eligible")
            _consultation(lines, c)
            _roots(lines, c, "selection_root consultation_root receipt_root")
        for i, root in enumerate(row.get("candidate_roots", []), start=1):
            lines.append(f"Candidate {i} root  {root}")
    elif stage == "investigation":
        for item in row.get("hypotheses", []):
            _row(
                lines,
                "Hypothesis",
                item,
                "ordinal status retired_reason policy_score observations support counterexamples neutral",
            )
    elif stage == "selection":
        _row(lines, "Screen", row, "basis winner")
        if order := row.get("objective_order"):
            lines.append("Objective order  " + ", ".join(_value(v) for v in order))
        for entry in row.get("rankings", []):
            _row(lines, "Screened candidate", entry, "ordinal eligible rank")
        _roots(lines, row, "screen_root handoff_root")
        for root in row.get("selected", []):
            lines.append(f"Selected root  {root}")
    elif stage in {"training", "historical", "forward-shadow", "verification"}:
        _row(lines, "Criterion", row, "stage role metric_index direction method units")
        _row(
            lines,
            "Estimate",
            row,
            "baseline candidate effect_lower effect_upper threshold decision",
        )
        _row(lines, "Paired outcomes", row, "wins ties losses")
        _roots(lines, row, "candidate_root metric_root")
    elif stage == "incomplete-comparison":
        _row(
            lines,
            "Saved adapter calls without assessment",
            row,
            "phase successful failed expected reconciled",
        )
        lines.append("No pass assessment at this step. A saved call does not establish a result.")
    elif stage == "training-scores":
        _roots(lines, row, "strategy_root metric_root")
    elif stage == "governance":
        _row(lines, "Governance", row, "independent_review decision")
        _roots(lines, row, "review_root approval_root")
    elif stage == "application":
        _roots(lines, row, "application_root applied_root")
    elif stage == "effect":
        _row(lines, "Effect", row, "verification")
        _roots(lines, row, "rollback_root")
    if child := row.get("child"):
        _row(lines, "Related action", child, "journal status actions pending")
        _roots(lines, child, "run_root state_root")


def _portfolio(lines: list[str], data: Document) -> None:
    _row(
        lines,
        "Investigation",
        data,
        "portfolio_mode aggregation disposition reason terminal_status",
    )
    _row(
        lines,
        "Recorded work",
        data,
        "hypotheses experiments batches unavailable reused gathered missing_receipt",
    )
    _row(lines, "Disposition", data, "branches_known supported rejected retired findings")
    _roots(lines, data, "request_root result_root")
    for item in data.get("branches") or []:
        _row(
            lines,
            "Hypothesis",
            item,
            "ordinal confidence status retired_reason experiments gathered reused",
        )
        _roots(lines, item, "hypothesis_root belief_root")
    if data.get("truncated"):
        lines.append(
            "Only a subset of hypotheses is displayed. Totals cover the full investigation."
        )
    if not data.get("branches_known"):
        lines.append("Branch evidence cannot be reconstructed from this checkpoint.")
    lines.append(
        "Policy scores summarize evidence. This investigation grants no application approval."
    )


def _branch(lines: list[str], data: Document) -> None:
    _row(
        lines,
        "Action",
        data,
        "stage action_role action_status source ordinal iteration basis eligible failure_class",
    )
    _row(lines, "Policy", data, "mode aggregation supported_threshold rejected_threshold")
    _row(
        lines,
        "Weights",
        data,
        "support_scale counterexample_scale qualification_scale null_is_neutral",
    )
    _row(lines, "Limits", data, "hypothesis_limit experiment_limit redesign_limit")
    _row(lines, "Design", data, "method measurements")
    _row(
        lines,
        "Evidence",
        data,
        "collection gathered reused invalid_observations before after status retired_reason",
    )
    _roots(
        lines,
        data,
        "action_root frontier_root response_root hypothesis_root experiment_root prior_experiment_root belief_before_root belief_root batch_root",
    )
    for proposal in data.get("proposals", []):
        _row(lines, "Proposed", proposal, "ordinal proposal_score predictions hypothesis_root")
    for item in data.get("branches", []):
        if prior := item.get("prior"):
            _row(
                lines,
                "Prior hypothesis",
                item,
                "ordinal confidence status reused hypothesis_root belief_root",
            )
            _observations(lines, prior)
    _observations(lines, data)


def _observations(lines: list[str], data: Document) -> None:
    for key, count in data.get("relationships", {}).items():
        lines.append(f"{key}  count {_value(count)} · weight {_value(data['weights'][key])}")
    for item in data.get("evidence_items", []):
        _row(lines, "Observation", item, "relationship weight root")
    if data.get("truncated"):
        lines.append("Only a subset of individual records is shown.")


def _session(lines: list[str], data: Document, full: Document | None = None) -> None:
    _row(
        lines, "Controller", data, "workflow phase reason rounds diagnostic_rounds qualified_rounds"
    )
    if selected := data.get("selected"):
        _row(lines, "Last selection", selected, "round kind origin level diagnostic pending advice")
        _row(lines, "Expected at selection", selected, "basis expected_gain quoted_dollars")
        _row(lines, "Options", data, "eligible_count")
        for option in data.get("alternatives") or ():
            _row(lines, "Alternative", option, "kind expected_gain quoted_dollars")
        _row(
            lines,
            "Development",
            data.get("development"),
            "baseline candidate gain direction feasible",
        )
    if policy := data.get("research_policy"):
        _row(
            lines,
            "Learned policy",
            policy,
            "status reason stage changed fallback_kind fallback_quoted_dollars",
        )
        _row(
            lines,
            "Earlier evidence",
            policy.get("estimate"),
            "support families attempts failures missing estimate uncertainty score historical_cost",
        )
        lines.append(
            "Past development costs are separate. A changed choice alone cannot establish benefit."
        )
    if question := data.get("inquiry"):
        _row(
            lines,
            "Latest information request",
            question,
            "round count kind scope status trial pending disputes revocable window_elapsed",
        )
        lines.append(
            "Request ceiling  "
            + _meters(question["maximum"])
            + " · Actual  "
            + _meters(question["actual"])
        )
        lines.append(
            "The session account covers this request. Check current authority with the owner."
        )
    if diag := data.get("diagnosis"):
        _row(
            lines,
            "Diagnostic panel",
            diag,
            "status cases groups uncertainty failures distinct_fixes unknown_loss probe_count recommended_round",
        )
        for entry in diag.get("probes", []):
            _row(
                lines,
                "Development probe",
                entry,
                "round kind diagnostic gain lower upper fixed broken feasible cost_dollars",
            )
        lines.append("The suggested next probe is separate from any qualified recommendation.")
    history = full["rows"] if full else data.get("history", [])
    if history:
        lines.append(f"Saved comparisons  {len(history)} of {_value(data.get('rounds'))} rounds")
        for item in history:
            _row(
                lines,
                f"Round {item['round']}",
                item,
                "kind development_gain confirmation verification qualified learning_withheld",
            )
            if full:
                _row(
                    lines,
                    "Choice",
                    item,
                    "origin level basis expected_gain quoted_dollars advice eligible_count",
                )
                _row(
                    lines,
                    "Development",
                    item.get("development"),
                    "baseline candidate direction feasible",
                )
                _row(
                    lines,
                    "Receipts by step",
                    item["receipt_steps"],
                    "acquisition baseline challenger search confirmation verification",
                )
                lines.append("Linked charges  " + _meters(item.get("charges")))
        if full:
            for audit in full["audits"]:
                lines.append(f"Audit of round {audit['round']}  Receipt at step {audit['step']}")
            lines.append(
                "Linked charges are part of the account total. Closing audits and work outside completed rounds are separate."
            )
    _row(lines, "Milestone", data, "recommendation_round target_met first_hit_round")
    if data.get("audit_for_recommendation"):
        _row(lines, "Closing audit of the recommendation", data, "audit_supported")
    elif "audit_for_recommendation" in data:
        lines.append("No closing audit linked to a recommendation.")
    _row(
        lines,
        "Host record",
        data,
        "application publication saved_active monitoring_checks latest_monitor_met",
    )
    if scope := data.get("scope"):
        _row(lines, "Scope change", scope, "level status")
        lines.append("Scope quote  " + _meters(scope.get("quoted")))
        if "closing_reserve" in scope:
            lines.append("Closing reserve  " + _meters(scope["closing_reserve"]))
    _row(
        lines,
        "Forecast at checkpoint",
        data.get("forecast"),
        "status reason gain lower upper probability",
    )
    for item in data.get("estimates", []):
        _row(lines, "Next option estimate", item, "funded cost expected_gain benefit net")
    if "first_hit_usage" in data:
        lines.append("At first target hit  " + _meters(data["first_hit_usage"]))
    if invoice := data.get("invoice"):
        _row(lines, "Invoice", invoice, "complete pending failed")
        lines.append(
            "First-hit and stage charges are included in recorded spending. Quotes are estimates."
        )
        for key, amounts in invoice.get("by_stage", {}).items():
            lines.append(f"Included in spending · {key}  {_meters(amounts)}")


def _selector(lines: list[str], data: Document) -> None:
    _row(lines, "Selector", data, "requested source history_records depth stop_reason")
    _row(
        lines, "Local choice", data, "minimum_gain development_gain qualified selected_changed gain"
    )
    if data.get("requested"):
        lines.append("Selector charges within the investigation  " + _meters(data.get("usage")))
        if data.get("effort_cost") is not None:
            _row(lines, "At host rates", data, "effort_cost")
        _row(
            lines,
            "Forecast",
            data.get("forecast"),
            "source required_evaluations effort_cost expected_net",
        )
        _row(lines, "Projected recovery", data.get("repayment"), "gain_lower benefit effort net")
        if data.get("controls") is None:
            lines.append("Direct alternatives  unknown")
        for control in data.get("controls") or ():
            if control.get("development_gain") is None:
                _row(lines, "Comparison unavailable", control, "name development_gain")
        if data.get("controls_truncated"):
            lines.append(f"Showing eight of {data['control_count']} declared controls.")
        lines.append("Nested bills overlap. Only the outer result can establish a gain here.")
    _roots(lines, data, "history_source_root study_root initial_root selected_root")
    if data.get("selected_changed"):
        _roots(lines, data, "initial_policy_root selected_policy_root")


def _investigation_stage(lines: list[str], row: Document) -> None:
    stage = row.get("stage")
    if stage == "selector-preflight":
        _row(
            lines,
            "Before spending",
            row,
            "funded_searches forecast_searches credited_searches first_possible candidate_limit quote_evaluations",
        )
        for blocker in row.get("blockers", []):
            lines.append(f"Held by  {blocker}")
        for arm in row.get("alternatives", []):
            _row(lines, "Estimated alternative", arm, "name funded_net")
        if row.get("truncated"):
            lines.append("The preflight list is abbreviated.")
        _roots(lines, row, "root")
    elif stage == "selector-level":
        _row(
            lines,
            "Search within the selector",
            row,
            "training candidates nested_stop child_selected held_out gain lower upper",
        )
    elif stage == "selector-control":
        _row(
            lines,
            "Compared with finalist",
            row,
            "name development_gain qualification_lower confirmation_lower",
        )
        _roots(lines, row, "root")
    elif stage == "selector":
        _selector(lines, row)
    elif stage in {"selector-development", "selector-qualification", "selector-confirmation"}:
        _row(lines, "Selector effect", row.get("effect"), "mean lower upper")
        _row(lines, "Gate", row, "accepted")
        _roots(lines, row, "seal")
    else:
        _row(lines, "Search", row, "strategy reward automatic_if_qualified component")
        signal = row.get("forecast")
        if signal:
            _row(
                lines,
                "Before the proposal",
                signal,
                "source observations expected_gain success_probability uncertainty information_gain prior_weight index model_ready consolidated",
            )
            lines.append("Search forecasts concern development reward. Qualification is separate.")
        _row(lines, "Comparison", row, "groups wins losses ties mean_gain minimum_effect accepted")
        _row(lines, "Blocked by", row, "failed_metrics violated_metrics")
        _row(
            lines,
            "Request frequency check",
            row.get("request_mix"),
            "requests distinct accepted failed_metrics",
        )
        for criterion in row.get("criteria", []):
            _row(
                lines,
                "Primary" if criterion["priority"] == 1 else "Protected",
                criterion,
                "priority direction baseline candidate groups wins ties losses method alpha mean lower upper threshold passed",
            )
            if criterion.get("exact_lower"):
                lines.append(
                    "The decision used an exact lower bound. The displayed value is rounded."
                )
            _row(
                lines,
                "Per request",
                criterion.get("weighted"),
                "baseline candidate gain threshold passed",
            )
        if row.get("omitted"):
            lines.append(f"{row['omitted']} additional objectives counted but omitted.")
        _roots(lines, row, "baseline_root candidate_root")


def _candidates(lines: list[str], rows: list[Document]) -> None:
    for item in rows:
        _row(
            lines,
            f"Operation {item['ordinal']}",
            item,
            "decision permitted signal calls search future_uses next_cost ranking_net reference_net",
        )


def _comparison(lines: list[str], row: Document) -> None:
    _row(lines, "Observed", row, "baseline candidate mean lower upper threshold accepted")
    _row(lines, "Paired outcomes", row, "wins ties losses violations")


def _comparisons(lines: list[str], rows: list[Document]) -> None:
    for item in rows:
        label = "baseline" if item["control"] == 0 else f"control {item['control']}"
        lines.append(f"Panel {item['panel']} against {label}")
        _comparison(lines, item)
        _row(
            lines,
            "Projected net",
            item,
            "uses net net_lower net_upper clears_net first_passing_use",
        )
        if item.get("reasons"):
            lines.append("Held by  " + ", ".join(item["reasons"]))


def _opportunity(lines: list[str], data: Document, paged: bool) -> None:
    _row(
        lines,
        "Application trial",
        data,
        "mode selected state application_calls deployment_authorized",
    )
    _roots(lines, data, "decision_root")
    if data.get("root"):
        lines.append(f"Summary root  {data['root']}")
    if result := data.get("result"):
        _row(
            lines,
            "Recommendation",
            result,
            "recommended primary direction constraints realized_impact",
        )
        _roots(lines, result, "result_root")
        if qualification := result.get("qualification"):
            lines.append("Qualification against the baseline")
            _comparison(lines, qualification)
        if impact := result.get("impact"):
            _row(
                lines,
                "Impact at host rates",
                impact,
                "accepted setup_cost compute_unit_cost cost_per_second total_cost minimum_net",
            )
            if paged:
                lines.append("See the comparison pages in the evidence below.")
            else:
                _comparisons(lines, impact["comparisons"])


def _opportunity_stage(lines: list[str], row: Document) -> None:
    if data := row.get("decision"):
        _row(
            lines,
            "Opportunity selection",
            data,
            "mode target selected unit cost_source available paired_windows revision_guard",
        )
        _roots(lines, data, "decision_root")
        if pilot := data.get("pilot_usage"):
            lines.append("Earlier pilot usage outside this trial  " + _meters(pilot))
        if "page_counts" in row:
            lines.append(f"Registered operations  {row['page_counts']['candidates']}")
        else:
            _candidates(lines, data["candidates"])
    if page := row.get("opportunity_page"):
        if page["field"] == "candidates":
            _candidates(lines, page["rows"])
        elif page["field"] == "comparisons":
            _comparisons(lines, page["rows"])
    if progress := row.get("progress"):
        _row(lines, "Progress", progress, "phase application_calls native_usage_known usage_scope")
        _roots(lines, progress, "result_root")


def _later_panels(lines: list[str], rows: list[Document]) -> None:
    for pair in rows:
        _row(lines, "Later comparison", pair, "panel control kind original_control n alpha")
        _comparison(lines, pair)
        for key, title in (("projection", "Native net"), ("priced", "Net after host charges")):
            _row(lines, title, pair.get(key), "uses net lower upper first_passing_use clears_net")
        if pair.get("reasons"):
            lines.append("Held by  " + ", ".join(pair["reasons"]))


def _later(lines: list[str], data: Document) -> None:
    _row(lines, "Host record", data, "state reason freshness censored verification mode")
    _row(lines, "Scope", data, "realized_impact deployment_authorized")
    _roots(
        lines,
        data,
        "summary_root original_root source_plan plan_root report_root account_root root",
    )
    _row(
        lines,
        "Original forecast",
        data.get("forecast"),
        "ordinal unit next_cost marginal_gain_per_use future_uses expected_net ranking_net",
    )
    original = data["original"]
    _row(lines, "Original trial", original, "primary direction total_cost")
    if original.get("worst"):
        lines.append("Original limiting projection")
        _comparisons(lines, [original["worst"]])
    follow = data["followup"]
    lines.append("Original usage  " + _meters(original.get("usage")))
    lines.append("Later usage  " + _meters(follow.get("usage")))
    _row(
        lines,
        "Follow-up plan",
        follow,
        "requests groups maximum_calls evaluations uses minimum_net",
    )
    _row(lines, "Host observations", follow, "lookups advice_ns accepted")
    _row(lines, "Native account", follow, "prior_cost additional_cost total_cost per_use_cost")
    if account := data.get("account"):
        _row(
            lines,
            "Host account",
            account,
            "extra_cost extra_elapsed_cost extra_per_use_cost total_cost first_passing_use accepted",
        )
        _row(lines, "Lowest bound", account.get("worst"), "panel control lower")
    else:
        lines.append("No final host account. Check unresolved costs before use.")
    lines.append(
        "The host totals include earlier costs. This publication performed no new measurement."
    )
    if len(data["comparisons"]) == data["comparison_count"]:
        _later_panels(lines, data["comparisons"])
    else:
        _row(lines, "Read the complete comparison pages below", data, "comparison_count")


def decision(run: Document) -> list[str]:
    """Render the saved decision or last checkpoint, never a future or inferred one."""
    last = run["events"][-1]
    end = run.get("outcome")
    evidence = (end or last).get("evidence") or {}
    data = evidence.get("decision")
    if not isinstance(data, dict):
        return []
    lines: list[str] = []
    key = run["plan"]["key"]
    workflow = data.get("workflow")
    if (
        key == "application-opportunity"
        and workflow == "opportunity"
        and end
        and end["source"] == "librsi.tuning.TrialDecision"
    ):
        _opportunity(lines, data, "page_counts" in evidence)
    elif (
        key == "application-followup"
        and run["mode"] == "live"
        and workflow == "followup"
        and end
        and end["source"] == "librsi.tuning.FollowUp"
        and data.get("schema") == "librsi.tuning-followup/v1"
    ):
        _later(lines, data)
    elif run["mode"] == "native":
        if key == "native-learning" and workflow == "learning":
            _learning(lines, data)
        elif key == "native-runtime" and workflow == "branches":
            _portfolio(lines, data)
        elif key == "native-session" and workflow in {"session", "discovery"}:
            _session(lines, data, last.get("round_history"))
            if evidence.get("open_actions"):
                lines.append("Still reserved  " + _meters(evidence.get("reserved")))
                lines.append("The final charge for dispatched work remains unknown.")
        elif key == "native-investigation" and workflow == "investigation":
            _row(
                lines,
                "Target",
                data,
                "component experiments measurements search_stop qualification adopted repeated_cases rolled_back",
            )
            _roots(lines, data, "baseline_root candidate_root after_root native_root")
            if data.get("learning_journal"):
                lines.append(
                    f"AdaptiveLoop reference  {data['learning_journal']} · match the native root before use."
                )
                lines.append("Do not add pass calls to investigation usage.")
            if "recursion" in data and not any(
                e["evidence"].get("stage") == "selector" for e in run["events"]
            ):
                _selector(lines, data["recursion"])
    return lines


def _window(lines: list[str], data: Document) -> None:
    _row(
        lines,
        "Cumulative window",
        data,
        "window stage prepaid_evaluations cost_usd prepaid_scenario_usd entered returned failed outstanding suppressed observer_errors withdrawn stop_reason",
    )
    if data.get("stage") == "stopped":
        lines.append(
            "A prepaid call can be suppressed. Withdrawal, an in-flight return and stopping new work are separate events."
        )
    if data.get("entered") == 0:
        lines.append("Checkpoints share one charge per window. Never add the cumulative rows.")


def _exchange(lines: list[str], row: Document, item: Document, *, live: bool) -> None:
    if live:
        if item.get("source") not in {
            "Recipient.trial · MeasurementProgress",
            "Recipient.trial",
            "Recipient.review",
        }:
            return
        if item["kind"] == "experiment" and row.get("replayed") is True:
            lines.append("A saved trial was reused. No new measurement or charge.")
        if row.get("measurement") and item.get("source") != "Recipient.review":
            _window(lines, row["measurement"])
    elif item.get("source") == "MeasurementProgress":
        _window(lines, row)
    elif item.get("source") == "Sessions.replay · Discovery":
        _row(lines, "Local search", row, "phase method exchange_advice audit_supported")
        _row(lines, "Simulated charge", row.get("charges"), "evaluations dollars")
        _row(
            lines,
            "Chosen experiment",
            (row.get("decision") or {}).get("selected"),
            "kind basis level origin advice expected_gain quoted_dollars",
        )
    study = row.get("observed") or row.get("study")
    if isinstance(study, dict):
        _row(lines, "Local observations", study, "basis groups failures breaches")
        if study.get("groups"):
            _row(lines, "Gain in original units", study, "gain")
            _row(lines, "Bounds in original units", row, "lower upper")
        else:
            lines.append("No complete pair established a gain.")
        _roots(lines, study, "cohort")
    _row(
        lines,
        "Transfer decision",
        row,
        "phase comparator status forecast_gain forecast_net_scenario_usd conditional_net_usd advice_permitted deployed revoked renewal_denied external_reports internal_reports",
    )
    if row.get("reasons"):
        lines.append("Review reasons  " + " · ".join(map(str, row["reasons"])))


def _comparison_demo(lines: list[str], key: str, item: Document, row: Document) -> None:
    source = item.get("source")
    if key == "reuse" and source == "assess_reuse" and row.get("contrasts"):
        _row(
            lines, "Archived histories", row, "regime jobs independent_streams minimum_net_per_job"
        )
        lines.append(
            "Points per job, learned minus alternative. Paired observations are whole histories. Costs overlap across scenarios."
        )
        _roots(lines, row, "archive_root aggregate_root")
        for alternative, bill in row["arms"].items():
            _row(
                lines,
                f"Archived bill · {alternative}",
                bill,
                "calls setup switches restorations first_losses gross cost net stress_cost stress cpu_ns",
            )
        if limit := row.get("zero_cost"):
            lines.append(
                "Exploratory price check. Hold choices fixed, waive every recursive charge and pay stressed prices for alternatives. No confidence interval."
            )
            _roots(lines, limit, "evidence_root")
            for alternative, upper in limit["upper"].items():
                lines.append(
                    f"Free learning minus stressed {alternative}  {_value(upper)} · "
                    f"blocked at margin {_value(alternative in limit['blockers'])}"
                )
        for alternative, prices in row["contrasts"].items():
            for price, interval in prices.items():
                _row(
                    lines,
                    f"Net advantage · {alternative} · {price}",
                    interval,
                    "mean lower upper n wins ties losses",
                )
    elif key == "reuse" and source == "Archived qualification and confirmation":
        _row(
            lines,
            "Included declines",
            row,
            "streams adopted declined proposal_attempts setup_calls declined_setup_calls declined_setup_points",
        )
    elif key == "recursion" and source == "optimize_contextual":
        _row(
            lines,
            "Search study",
            row,
            "forecast_uses forecast_net checks max_checks illustrative_cost stop",
        )
        _row(
            lines,
            "Development comparisons",
            row.get("development_differences"),
            "first grid unchanged",
        )
        for name, detail in (row.get("opened") or {}).items():
            _row(lines, f"{name.capitalize()} panel", detail, "checks seal")
            _row(lines, "Paired gain", row.get(name), "mean lower upper n wins ties losses")
        _roots(lines, row, "revision study")
    elif key == "cartons" and source == "Discovery · settled session" and row.get("construction"):
        _row(lines, "Construction", row, "route audit_count")
        _row(
            lines,
            "Preparation",
            row["construction"],
            "attempts invalid duplicates measured selected_offset mandatory_checks undo_checked original_checks",
        )
        _row(lines, "Work including preparation", row.get("usage"), "evaluations compute_units")
        _row(lines, "Closing check", row.get("decision"), "audit_supported target_met application")
        for stage, charge in row["decision"]["invoice"]["by_stage"].items():
            _row(lines, f"Included · {stage}", charge, "evaluations compute_units")


def _paired(lines: list[str], row: Document) -> None:
    criteria = row.get("criteria")
    if (
        not isinstance(criteria, list)
        or not criteria
        or not all(isinstance(r, dict) for r in criteria)
    ):
        lines.append("Incomplete comparison. Inspect the event in the JSON snapshot.")
        return
    _row(lines, "Matched comparison", row, "stage panel cases census status")
    _row(
        lines,
        "Versions",
        row,
        "reference challenger active" if row.get("active") else "reference challenger",
    )
    _row(lines, "Measurement policy", row, "preference alpha feasible qualified target_met")
    lines.append(
        "Positive gain favors the challenger. The host declares the panel and supplies its observations."
    )
    for r in criteria:
        _row(lines, "Criterion", r, "definition role primary unit aggregation direction scope")
        _row(lines, "Rule", r, "kind target tolerance priority weight missing")
        _row(lines, "Evidence", r, "count n effective_n method alpha")
        if r.get("denominator") is not None:
            _row(lines, "Rate", r, "numerator denominator baseline_numerator")
        _row(lines, "Against reference", r, "baseline candidate gain lower upper")
        if row.get("active"):
            _row(lines, "Against active", r, "incumbent increment increment_lower increment_upper")
        if r.get("scope") == "case":
            _row(lines, "Individual checks", r, "failed_cases")
        else:
            _row(
                lines,
                "Target",
                r,
                "threshold contrast contrast_lower contrast_upper unstable_baseline",
            )
        _row(lines, "Assessment", r, "target_met target_failed feasible hard_failed")
        _roots(lines, r, "metric")
    _roots(lines, row, "contract assessment")


def _reuse_ratios(lines: list[str], source: Document, fields: str) -> None:
    """Disclose exact arithmetic for rounded aggregates only."""
    ratios = source.get("ratios")
    if not isinstance(ratios, dict):
        return
    for field in fields.split():
        pair = ratios.get(field)
        if (
            isinstance(pair, list)
            and len(pair) == 2
            and all(type(v) is str for v in pair)
            and pair[0].removeprefix("-").isdigit()
            and pair[1].isdigit()
            and not pair[1].startswith("0")
        ):
            lines.append(f"Rounded {field.replace('_', ' ')}  Exact ratio {pair[0]}/{pair[1]}")


def _reuse(lines: list[str], row: Document) -> None:
    arms = row.get("arms")
    if (
        (row.get("schema") == REUSE and type(row.get("stress_applied")) is not bool)
        or (row.get("schema") == LEGACY_REUSE and "stress_applied" in row)
        or not isinstance(arms, list)
        or not arms
        or not all(
            isinstance(a, dict)
            and isinstance(a.get("holds"), list)
            and all(isinstance(a.get(k, {}), dict) for k in ("bill", "estimate", "stress_estimate"))
            for a in arms
        )
    ):
        lines.append("Incomplete reuse assessment. Inspect the event in the JSON snapshot.")
        return
    _row(lines, "Recursive pilot", row, "panel supported streams jobs total_jobs violations")
    _row(lines, "Value per job", row, "unit valuation")
    _row(lines, "Terms", row, "price minimum_net alpha settings comparisons stress_intervals")
    lines.append(
        "Positive advantage favors learning. Setup is included in evaluations. Pilot bills are separate from this operation's usage."
    )
    if row.get("stress_applied") is False:
        lines.append(
            "No surcharges were supplied. The stress calculation repeats the original charges."
        )
    if row["schema"] == LEGACY_REUSE:
        lines.append("Older receipt. Bills and price limits may be rounded without exact ratios.")
    for arm in arms:
        _row(lines, "Option", arm, "name role violations zero_call_jobs")
        _row(
            lines,
            "Counts and per-job bill",
            arm.get("bill"),
            "evaluations setup gross other_cost cost net stress_cost stress_net",
        )
        _reuse_ratios(
            lines, arm.get("bill", {}), "gross other_cost cost net stress_cost stress_net"
        )
        if arm.get("same_charges") is True:
            lines.append(
                "No surcharges for this comparison. Both calculations use the same charges."
            )
        for entry, name in (
            ("estimate", "Advantage"),
            ("stress_estimate", "Advantage under stress"),
        ):
            _row(lines, name, arm.get(entry), "n method alpha mean lower upper wins ties losses")
            _reuse_ratios(lines, arm.get(entry, {}), "mean lower upper")
        if "stress_estimate" not in arm:
            _row(lines, "Stress price screen", arm, "stress_mean")
        _row(lines, "Fixed choices only", arm, "upper_if_free price_blocker")
        _reuse_ratios(lines, arm, "stress_mean upper_if_free")
        if arm["holds"]:
            lines.append("Held by  " + ", ".join(_value(reason) for reason in arm["holds"]))
    lines.append(
        "The price check gives learning all its costs back and applies each alternative's stress bill. No inference or permission follows."
    )
    _roots(lines, row, "evidence_root price_root ceiling_root")
    lines.append("Recompute with verify_reuse and the retained inputs, plan and public labels.")


def _composition(lines: list[str], row: Document) -> None:
    _row(lines, "Knowledge pack", row, "panel action state sources blocked")
    _row(lines, "Measured evidence", row, "groups support minimum overlaps contradictions")
    _row(lines, "Open questions", row, "missing omissions")
    if isinstance(reasons := row.get("reasons"), list) and reasons:
        lines.append("Limits  " + ", ".join(_value(v).replace("_", " ") for v in reasons))
    _roots(lines, row, "pack_root root target previous comparison_root")
    if isinstance(members := row.get("members"), list):
        for index, member in enumerate(members, 1):
            if not isinstance(member, dict):
                continue
            _row(lines, f"Member {index}", member, "kind access check measured basis group")
            if isinstance(parents := member.get("parents"), list) and parents:
                lines.append("Depends on members  " + ", ".join(_value(v) for v in parents))
            if member.get("outside"):
                _row(lines, "Parents outside pack", member, "outside")
            _roots(lines, member, "root")
    lines.append(
        "Group 0 has no measurements. Shared evidence or ancestry links measurements in the same group. Support counts distinct positive groups for the best-supported equivalent claim. Distinct groups alone cannot establish independent replication."
    )
    lines.append(
        "Scope applies only to the named use and output. Readiness for a test does not authorize one."
    )
    lines.append(
        "Verify this projection with verify_composition and the earlier review. Check current permissions and local measurements separately."
    )


def _consultation(lines: list[str], c: Document) -> None:
    _row(lines, "Consultation", c, "stage status dispatched used elapsed covered")
    for key in ("maximum", "actual"):
        fields = c.get(key)
        if isinstance(fields, dict):
            _row(
                lines,
                key.capitalize(),
                fields,
                "cost_usd model_calls tokens evaluations compute_units",
            )
        else:
            lines.append(key.capitalize() + "  unknown")
    if c.get("actual") is None:
        lines.append("Charge unknown. Recorded usage can include the full hold.")
    _roots(lines, c, "root operation grant_root question_root answer_root")


def _intelligence(lines: list[str], row: Document) -> None:
    options = row.get("options")
    if (
        not isinstance(options, list)
        or not all(isinstance(a, dict) and isinstance(a.get("reasons"), list) for a in options)
        or any(
            not isinstance(row.get(key, {}), dict)
            for key in ("policy", "exclusions", "consultation", "review", "assessment")
        )
    ):
        lines.append("Incomplete source selection. Check the original records.")
        return
    _row(lines, "Source selection", row, "panel reason count eligible")
    _row(lines, "Local limits", row, "available margin max_delay delay_price")
    _row(
        lines,
        "Reasons for exclusion (can overlap)",
        row.get("exclusions"),
        "cap:dollars cap:delay insufficient_information low_value restricted",
    )
    _row(lines, "Research policy", row.get("policy"), "status changed training_cost")
    lines.append("Selected rank  " + (_value(row["choice"]) if row.get("choice") else "No action"))
    lines.append("A rank applies only to eligible options. No action has zero expected net.")
    for a in options:
        _row(lines, "Option", a, "kind eligible" if a.get("rank") is None else "rank kind eligible")
        if a["reasons"]:
            lines.append("Excluded by  " + ", ".join(_value(r) for r in a["reasons"]))
        _row(lines, "Price forecast (USD)", a, "cost verification implementation total")
        _row(lines, "Benefit forecast (USD)", a, "gross risk uncertainty benefit delay_cost net")
        _reuse_ratios(lines, a, "total benefit delay_cost net")
        if isinstance(a.get("history"), dict):
            _row(
                lines, "Prior observations", a["history"], "support attempts failures missing score"
            )
    if row.get("count") != len(options):
        lines.append(f"Partial preview of {len(options)} options. Check the full selection.")
    _roots(lines, row, "selection_root")
    if c := row.get("consultation"):
        _consultation(lines, c)
        _roots(lines, c, "request_root")
    if r := row.get("review"):
        _row(lines, "Conditions", r, "kind verdict conclusions changed")
        _row(lines, "Limits", r, "missing counterexamples conflicts omissions")
        _roots(lines, r, "previous root")
    if a := row.get("assessment"):
        scope = "Measured" if a.get("measured") else "Projected"
        _row(lines, f"{scope} outcome (USD)", a, "disposition benefit cost net uncertainty")
        _roots(lines, a, "root comparison_root")
    lines.append(
        "Each checkpoint is cumulative. Repeated references can describe the same charge."
        " Check this projection with verify_intelligence and the owner records."
    )


def event(run: Document, item: Document, *, example: bool = False) -> list[str]:
    """Use explicit workflow fields. Free-form metadata stays outside the text view."""
    row = item.get("evidence") or {}
    lines: list[str] = []
    key = run["plan"]["key"]
    native = run["mode"] == "native"
    if (
        item.get("source") == MEASUREMENT
        and row.get("schema") == PAIRED
        and item["kind"] == "experiment"
    ):
        _paired(lines, row)
    elif (
        item.get("source") == COMPOSITION_SOURCE
        and row.get("schema") == COMPOSITION
        and item["kind"] == "decision"
    ):
        _composition(lines, row)
    elif (
        item.get("source") == INTELLIGENCE_SOURCE
        and row.get("schema") == INTELLIGENCE
        and item["kind"] == "decision"
    ):
        _intelligence(lines, row)
    elif (
        item.get("source") == PILOT
        and row.get("schema") in (REUSE, LEGACY_REUSE)
        and item["kind"] == "experiment"
    ):
        _reuse(lines, row)
    elif (key == "network" and example) or (
        key == "network-verification" and run["mode"] == "live"
    ):
        _exchange(lines, row, item, live=not example)
    elif example and key in {"reuse", "recursion", "cartons"}:
        _comparison_demo(lines, key, item, row)
    elif native and key == "native-learning":
        _learn_stage(lines, row)
    elif example and key == "adaptive" and "pass_number" in row:
        _learn_stage(lines, row)
        decision_row = row.get("decision")
        if isinstance(decision_row, dict) and decision_row.get("workflow") == "learning":
            _learning(lines, decision_row)
    elif (
        example
        and key == "matching"
        and item.get("source") == "Sessions.replay · Discovery · invoice recount"
        and "mix" in row
        and "decision" in row
    ):
        _row(
            lines,
            "Batch",
            row,
            "mix method cases baseline_correct evaluations probe_evaluations scenario_usd adopted",
        )
        lines.append(
            "All dollar amounts in this example are simulated. Stage charges are included."
        )
        for name, probe in row["probes"].items():
            _row(lines, "Development probe · " + name, probe, "correct gain")
        _row(lines, "Acquired index", row.get("acquisition"), "entries checked")
        _session(lines, row["decision"])
        _row(lines, "Closing recount", row.get("audit"), "baseline correct cases supported")
        _roots(lines, row["provenance"], "plan menu invoice development closing")
    elif native and key == "native-runtime":
        _row(
            lines,
            "Runtime",
            row,
            "actions pending failures retries action_limit retry_limit failure_limit failure_class unshown_meters",
        )
        if row.get("charges"):
            lines.append("Action charges, included in usage  " + _meters(row["charges"]))
        if action := row.get("branch"):
            _branch(lines, action)
    elif native and key == "native-investigation":
        _investigation_stage(lines, row)
    elif native and key == "native-session" and "maximum" in row:
        lines.append(f"Maximum  {_meters(row['maximum'])} · Actual  {_meters(row.get('actual'))}")
        if row.get("overrun"):
            lines.append("Reported usage exceeded the authorized maximum.")
    elif key == "application-opportunity" and item.get("source") == "librsi.tuning.TrialDecision":
        _opportunity_stage(lines, row)
    elif (
        key == "application-followup"
        and run["mode"] == "live"
        and item.get("source") == "librsi.tuning.FollowUp"
    ):
        if reference := row.get("followup_source"):
            _roots(lines, reference, "run revision decision_root result_root")
        if page := row.get("followup_page"):
            _row(lines, "Comparison page", page, "offset total")
            _roots(lines, page, "root")
            _later_panels(lines, page["rows"])
    if sample := item.get("sample"):
        _row(lines, "Measurement", sample, "label metric value unit direction")
    if native:
        for label, title in item.get("captions", {}).items():
            lines.append(f"{label.replace('_', ' ').capitalize()}  {title}")
    return lines
