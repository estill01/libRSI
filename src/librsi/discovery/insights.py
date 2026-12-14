"""Compute controlled development contrasts and explain remaining opportunities."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from ..identity import digest
from ..sessions.host import Rows, final_reserve, total
from ..sessions.metrics import Goal
from ..sessions.opportunities import review_room
from .acquisition import outstanding
from .calibration import backtest
from .ceilings import Contrast, analyze
from .decisions import trajectory
from .diagnosis import Observation, diagnose
from .economics import Option

if TYPE_CHECKING:
    from ..sessions.rounds import Investigation

type Data = dict[str, Any]


def panel(goal: Goal, rows: Rows, *, failed: bool = False) -> list[Data]:
    """Collect matched signed observations, excluding non-additive quantiles.

    A rejected aggregate protection disqualifies the entire alternative. Stage
    categories are allowed, case payloads are not copied into the diagnosis.
    """
    primary = goal.primary
    result = []
    for row in rows:
        scores = {
            metric.key: metric.sign * metric.measure([row])["value"]
            for metric in goal.objectives
            if metric.aggregation != "p95"
        }
        ok = None
        if primary.aggregation == "rate":
            ok = scores[primary.key] == (1 if primary.sign == 1 else 0)
        observed = Observation(
            digest(row["_id"]),
            digest(row["_cluster"]),
            scores,
            features={"stratum": row["_group"]},
            stages=row.get("_stages", {}),
            protected=failed,
            failure=None if ok is None else not ok,
        )
        result.append(observed.to_dict())
    return result


def compare(run: Investigation, state: Data, row: Data) -> None:
    """Only compare probes measured on identical reference conditions."""
    spec = run.host.discovery
    if not spec or row["method"] not in spec.probes or "error" in row["search"]:
        return
    if run.goal.primary.aggregation == "p95":
        state["diagnosis"] = {"status": "requires_distributional_contrast"}
        return
    receipt = run.store.receipt(run.session_id, row["search_action"])
    if receipt is None or receipt["stage"] != "search" or receipt["status"] != "settled":
        raise ValueError("missing metered development probe")
    base = receipt["result"]["panel"]["reference"]
    identity = digest([row["distribution"], base])
    if identity != state.get("panel_root"):
        state.update(panel_root=identity, probes={})
    state["probes"][row["method"]] = row["search_action"]
    probes = []
    results = {}
    for name, key in state["probes"].items():
        value = run.store.receipt(run.session_id, key)
        if not value or value["stage"] != "search" or value["status"] != "settled":
            raise ValueError("missing probe receipt")
        report = value["result"]["report"]
        if (
            report["source"] != "development"
            or report["look"] is not None
            or digest([report["cohort"], value["result"]["panel"]["reference"]]) != identity
        ):
            raise PermissionError("incompatible development conditions")
        results[name] = [Observation.from_dict(item) for item in value["result"]["panel"]["trial"]]
        cost = value["result"].get("child_cost", value["actual"])
        probes.append(replace(spec.probes[name], cost=cost.get("dollars", 0)))
    state["diagnosis"] = diagnose(
        [Observation.from_dict(v) for v in base],
        probes=probes,
        results=results,
        census=run.host.census,
        primary=run.goal.primary.key,
    )


def _diagnosis(report: Data) -> Data:
    summary: Data = {
        key: report[key]
        for key in (
            "status",
            "cases",
            "groups",
            "failures",
            "prevalence",
            "unknown_loss",
            "recommended",
            "distinct_fixes",
            "confounded",
            "interactions",
            "uncertainty",
        )
        if key in report
    }
    summary["probes"] = {
        name: {
            key: item[key]
            for key in (
                "gain",
                "fixed",
                "broken",
                "feasible",
                "cost",
                "kind",
                "intervals",
                "stages",
                "diagnostic_only",
            )
        }
        for name, item in report.get("probes", {}).items()
    }
    return summary


def describe(run: Investigation, token: Data, receipts: Sequence[Data]) -> Data:
    """Explain the last committed decision without generating new proposals."""
    host, plan = run.host, run.plan
    spec = host.discovery
    assert spec and plan.goal
    state = token["state"]
    ranked = state.get("decision", {}).get("discovery", {})
    rows = state["rounds"]
    resolved = state.get("diagnosis", {})
    opportunities = []
    menu: list[Option] = []
    room = review_room(token)
    stopped = state["phase"] == "stopped"
    review = state.get("scope_review") if token["status"] == "paused" else None
    pending = state.get("pending", {})
    estimates = ranked.get("estimates", {})
    for name in [*ranked.get("ranking", []), *sorted(estimates)]:
        if name not in estimates or any(item.name == name for item in menu):
            continue
        option = estimates[name]
        # Scope consent preserves the current allowance. A regular continuation
        # can ask for another increment, but only the exact pending proposal
        # can be approved while a scope decision is outstanding.
        offer = review if pending.get("intent", {}).get("chosen") == name else None
        reasons = option["reasons"]
        if offer:
            cost = total(offer["cost"], offer["final_reserve"])
            route = estimates.get(ranked.get("route"), option)
            if route.get("steps", [])[:1] == [name] and route["eligible"]:
                # Scope review covers the priced next step only. Eligibility
                # can come from a funded path instead of standalone return.
                reasons = route["reasons"]
            from .consent import fresh_scope

            if not fresh_scope(run, token):
                reasons = [*reasons, "fresh_evidence_unavailable"]
            eligible = (
                not token["open"]
                and not reasons
                and offer["candidate_root"] == digest(option["config"])
                and offer["method"] == pending["method"]
                and offer["cost"] == option["attempt"]
                and offer["final_reserve"] == token["mandatory"]
                # Available already excludes the mandatory closing checks.
                and all(offer["cost"].get(k, 0) <= v for k, v in token["available"].items())
            )
        else:
            cost = total(option["attempt"], final_reserve(host, plan.mode))
            eligible = stopped and not review
        feasible = all(reason.startswith(("unfunded:", "cap:")) for reason in reasons)
        supported = feasible and all(cost.get(k, 0) <= limit for k, limit in room.items())
        if not host.exploratory and not (offer and pending.get("diagnostic")):
            supported = supported and (
                state["confirmation"] < len(host.cohorts.confirmations)
                and state["verification"] < len(host.cohorts.verifications)
                and state["audit_index"] < len(host.cohorts.audits)
            )
        opportunities.append(
            dict(
                name=name,
                kind=option["kind"],
                cost=cost,
                expected_gain=option["gains"].get(plan.goal.primary.key),
                basis=option["quality"],
                reasons=reasons,
                **({"steps": option["steps"]} if len(option["steps"]) > 1 else {}),
                **({"information": option["information"]} if "information" in option else {}),
                **({"scope_plan": offer["plan"]} if offer else {}),
                funded=bool(
                    supported
                    and eligible
                    and token["status"] == "paused"
                    and not token["expired"]
                    and not state["review"]
                ),
                requires_approval=True,
                authorized=False,
            )
        )
        menu.append(
            Option(
                name,
                option["kind"],
                cost,
                option["gains"],
                quality=option["quality"],
                savings_per_use=option["savings_per_use"],
                probability=option["probability"],
                feasible=feasible,
            )
        )
    contrasts = []
    for name, probe in resolved.get("probes", {}).items():
        operation = spec.actions[name]
        kind = (
            probe["kind"]
            if probe["kind"] in {"information", "measurement"}
            else ("search" if operation.level == "parameter" else "implementation")
        )
        peers = {k for k in spec.probes if spec.actions[k].level == operation.level}
        coverage = len(peers.intersection(resolved["probes"])) / len(peers)
        contrasts.append(Contrast.from_diagnosis(resolved, name, kind=kind, coverage=coverage))
    champion = state["best"]
    qualified = rows[champion]["confirmed_gain"] if champion is not None else None
    limits = analyze(
        trajectory(rows),
        policy=plan.policy,
        available=room,
        prices=spec.prices,
        evidence=contrasts,
        qualified_best=qualified,
        options=menu,
    )
    return dict(
        schema=1,
        diagnosis=_diagnosis(resolved),
        ceilings=limits,
        calibration=backtest(rows, family=spec.family),
        ranking=ranked.get("ranking", []),
        next=opportunities,
        questions=outstanding(receipts, token["now"]),
        application=state.get("application"),
        scope_review=review,
        scope_decisions=state.get("scope_decisions", []),
    )
