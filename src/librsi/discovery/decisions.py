"""Pure development proposals and priced alternatives for Investigation._choose."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from ..identity import digest
from ..sessions.host import Config, Host, Route, total
from ..sessions.inputs import Cohort
from ..sessions.metrics import Goal, progress
from ..sessions.planning import Plan
from .contracts import Action, DiscoverySpec, Proposal
from .economics import Option, information, rank
from .lineage import development

type Data = dict[str, Any]


def trajectory(rows: Sequence[Data]) -> list[Data]:
    """Only the authorized stop gate may consult a prior milestone bit."""
    return [
        {
            **{
                k: r[k]
                for k in (
                    "cost",
                    "gain",
                    "method",
                    "config",
                    "distribution",
                    "objective",
                    "environment",
                    "uncertainty",
                    "strategy",
                    "probe_cost",
                    "proxy",
                    "operating_cost",
                    "target_met",
                )
                if k in r
            },
            "successful": bool(r["search"].get("feasible")),
            "confirmed": bool(r.get("target_met")),
        }
        for r in rows
    ]


def extend(
    host: Host, state: Data, points: Sequence[Config]
) -> tuple[Sequence[Config], list[Route]]:
    spec = host.discovery
    assert spec is not None
    if spec.propose is None or len(state["rounds"]) >= host.max_rounds:
        # Preserve the native search engine's method identities and probe diversity.
        return points, list(host.routes)
    routes = list(host.routes or (Route() for _ in points))
    view = spec.project(state, profile=spec.profile)
    batch = spec.propose(view)
    if not isinstance(batch, Sequence) or len(batch) > 4096:
        raise ValueError("a proposal batch may contain at most 4096 alternatives")
    expanded = list(points)
    # A configuration bound to a probe, grant or sampling plan cannot be
    # re-labelled by a generated route, even before the first observation.
    bindings = {digest(point): r.method for point, r in zip(points, routes, strict=True)}
    bindings.update({digest(r["config"]): r["method"] for r in state["rounds"]})
    # A generator can revise its forecasts, but cannot evade consent by
    # relabeling an unselected offer on a later visit or after a restart.
    prior = state.get("offer_methods", {})
    for proposal in batch:
        if not isinstance(proposal, Proposal) or proposal.route.method not in spec.actions:
            raise PermissionError("unregistered discovery proposal")
        route = proposal.route
        if route.development_groups or route.confirmation_groups:
            raise ValueError("bind sampling changes before discovery")
        if route.search_cost is not None or route.confirmation_cost is not None:
            raise ValueError("bind cost changes before discovery")
        config = host.scope.validate(proposal.config)
        root = digest(config)
        if root in bindings:
            if bindings[root] != route.method:
                raise PermissionError("discovery configuration already bound to another operation")
            continue
        bindings[root] = route.method
        expanded.append(config)
        routes.append(route)
    if any(root in prior and prior[root] != name for root, name in bindings.items()):
        raise PermissionError("discovery configuration already bound to another operation")
    state["offer_methods"] = {**prior, **bindings}
    return expanded, routes


def allowed(spec: DiscoverySpec, method: str, history: Sequence[Data]) -> bool:
    """Only successful development measurements may unlock a dependent step."""
    operation = spec.actions.get(method)
    if operation is None:
        if spec.actions:
            raise PermissionError("unregistered method")
        return True
    completed = {row["method"] for row in history if "scores" in row["search"]}
    return set(operation.requires) <= completed


def _effect(row: Data, action: Action, history: Sequence[Data]) -> tuple[float | None, str]:
    if action.impact:
        for trial in reversed(history):
            effects = trial["search"].get("evidence", {}).get("opportunities", {})
            if action.impact in effects:
                return effects[action.impact], "development"
    return row.get("expected_gain"), "assumed"


def decide(host: Host, plan: Plan, token: Data, options: list[Data], **context: Any) -> Data:
    spec = host.discovery
    assert spec is not None and plan.goal is not None
    state = token["state"]
    names = set()
    alternatives = []
    for opt in options:
        method = opt["method"]
        action = spec.actions.get(method, Action("search"))
        name = method if method not in names else f"{method}@{digest(opt['config'])}"
        if name in names:
            raise ValueError("duplicate discovery alternative")
        names.add(name)
        opt["name"] = name
        effect, quality = _effect(opt, action, state["rounds"])
        informed = state.get("diagnosis", {})
        probe = informed.get("probes", {}).get(action.impact)
        if probe and not informed.get("confounded") and probe["feasible"]:
            last = state["rounds"][-1]
            measured = probe["gain"]
            if state.get("weighted_progress"):
                # A primary-metric contrast cannot be subtracted from a
                # normalized utility. Revisit only the matched, sealed trial.
                key = state.get("probes", {}).get(action.impact)
                trial = next(
                    (
                        r
                        for r in reversed(state["rounds"])
                        if r["method"] == action.impact and r["search_action"] == key
                    ),
                    None,
                )
                measured = (
                    progress(plan.goal, development(trial)["search"])
                    if trial and trial["distribution"] == last["distribution"]
                    else None
                )
            if measured is not None:
                effect = max(0, measured - last["gain"])
                quality = "matched_development"
        if action.info:
            price = opt["cost"]
            if "path_quote" in opt:
                price = total(
                    opt["path_quote"],
                    token["mandatory"] if state["best"] is None else {},
                ).get("dollars", 0)
            info = information(action.info["prior"], action.info["posterior"], cost=price)
            opt["information"] = info
            if not info["buy"]:
                opt["funded"] = False
            uses = (plan.policy.uses_per_period or 1) * plan.policy.periods
            rate = spec.prices.get(plan.goal.primary.key, plan.policy.dollars_per_unit or 1)
            effect = info["gross"] / (uses * rate) if rate else None
        opt.update(kind=action.kind, expected_gain=effect)
        alternatives.append(
            Option(
                name,
                action.kind,
                opt["leg_quote"] if "leg_quote" in opt else opt["quote"],
                {plan.goal.primary.key: effect} if effect is not None else {},
                requires=opt.get("requires", ()),
                probability=opt.get("probability"),
                savings_per_use=opt.get("savings_per_use", 0),
                quality=quality,
                config=opt["config"],
                funded=opt["funded"],
            )
        )
    available = dict(token["available"])
    # Metered observations may include uncapped non-monetary instrumentation.
    for opt in options:
        quote = opt["path_quote"] if "path_quote" in opt else opt["quote"]
        for key, value in quote.items():
            if (key not in token["available"] and key != "dollars") or (
                state["phase"] == "prepare" and token.get("renews_at") is not None and opt["funded"]
            ):
                # A funded preparation can precede renewal. The parent
                # already checked the current slot, renewed slot and lifetime
                # separately. Actual dispatch still requires its own hold.
                available[key] = max(value, available.get(key, 0))
    # The first feasible candidate also needs funding for the closing audit.
    # Restore this single protected amount on both sides of the ranker ledger.
    closing = (
        {"dollars": token["mandatory"].get("dollars", 0)}
        if (state["best"] is None and (plan.policy.economic or plan.policy.least_cost))
        else {}
    )
    ranked = rank(
        alternatives,
        available=total(available, closing),
        mandatory=closing,
        preparation=host.costs["preparation"] if any("leg_quote" in r for r in options) else {},
        history=trajectory(state["rounds"]),
        policy=plan.policy,
        prices=spec.prices,
        methods={o["name"]: o["method"] for o in options},
        after_review=state["after_review"],
        **context,
    )
    decision = ranked.pop("decision")
    executable = {item["steps"][0] for item in ranked["estimates"].values() if item["eligible"]}
    for row in options:
        estimate = ranked["estimates"][row["name"]]
        estimate["attempt"] = row.get("path_quote", row["quote"])
        if "information" in row:
            estimate["information"] = row["information"]
            if not row["information"]["buy"]:
                estimate["reasons"] = [
                    reason for reason in estimate["reasons"] if not reason.startswith("unfunded:")
                ]
                estimate["reasons"].append("low_information_value")
        # The terminal gain may justify its low-return prerequisite, never
        # a jump over that prerequisite. Only first steps enter the journal.
        row["funded"] = row["name"] in executable
    if (
        ranked["reason"] == "budget_exhausted"
        and options
        and all(
            "low_information_value" in estimate["reasons"]
            for estimate in ranked["estimates"].values()
        )
    ):
        ranked["reason"] = "low_value"
        decision["rationale"] = (
            "The expected value of additional information does not cover its cost."
        )
    choice = ranked["choice"]
    if (
        choice
        and choice == ranked["route"]
        and decision["reason"] != "probe"
        and not (plan.policy.least_cost or plan.policy.economic)
    ):
        choice = _research(
            spec,
            token,
            options,
            choice,
            decision,
            metric=(
                plan.goal.primary.root
                if spec.advice
                and host.goal
                and host.goal.root == plan.goal.root
                and len(plan.goal.objectives) == 1
                else None
            ),
        )
        if choice != ranked["choice"]:
            ranked["unassisted"] = ranked["choice"]
            ranked["choice"] = ranked["route"] = choice
            ranked["ranking"] = [choice, *(k for k in ranked["ranking"] if k != choice)]
    decision.update(
        reason=ranked["reason"],
        discovery=ranked,
        choice=next((i for i, row in enumerate(options) if row["name"] == choice), None),
    )
    return decision


def _research(
    spec: DiscoverySpec,
    token: Data,
    options: list[Data],
    fallback: str,
    decision: Data,
    *,
    metric: str | None = None,
) -> str:
    """Limit learned advice to eligible actions with identical policy constraints."""
    if not spec.memory and not spec.catalog and not spec.advice:
        return fallback
    rows = {o["name"]: o for o in options if o["funded"]}
    stage = spec.actions.get(rows[fallback]["method"], Action("search")).stage
    menu = {
        k: r["cost"]
        for k, r in rows.items()
        if spec.actions.get(r["method"], Action("search")).stage == stage
        and r["cost"] <= rows[fallback]["cost"]
    }
    hint = spec.advice
    veto: frozenset[str] = frozenset()
    if spec.catalog and not spec.policy_root:
        comparison = None
        if hint and metric == hint.metric and stage == hint.stage and fallback == hint.baseline:
            comparison = hint.comparison(metric=metric, baseline=fallback, stage=stage)
        suggestions, veto = spec.catalog.screen(
            family=spec.family,
            features=spec.features,
            dependencies=spec.dependencies,
            alternatives=tuple(menu),
            comparison=comparison,
        )
        if suggestions and suggestions[0] in menu:
            fallback = suggestions[0]
            decision["research"] = {"source": "catalog", "choice": fallback}
    if (
        hint
        and not spec.policy_root
        and "research" not in decision
        and metric == hint.metric
        and stage == hint.stage
        and fallback == hint.baseline
        and hint.method in menu
        and all(sum(r["method"] == k for r in options) == 1 for k in (fallback, hint.method))
        and all(
            value <= rows[fallback]["quote"].get(unit, 0)
            for unit, value in rows[hint.method]["quote"].items()
        )
        and hint.method not in veto
        and hint.permitted()
    ):
        decision["research"] = {
            "source": "exchange",
            "package": hint.package,
            "approval": hint.root,
            "choice": hint.method,
        }
        return hint.method
    if spec.memory and spec.policy_root:
        policy = spec.memory.active(
            scope=spec.family, dependencies=spec.dependencies, expected=spec.policy_root
        )
        # The next ranking can replace state["decision"]. Retain this single
        # selection's fallback as an offset in the funded intent menu. No
        # second authority check or later lookup can reconstruct this choice.
        review = decision["policy_review"] = dict(
            stage=stage, fallback_index=list(rows).index(fallback), reason="revision_unavailable"
        )
        if policy:
            advice = policy.choose(
                stage=stage,
                features=spec.features,
                alternatives=menu,
                fallback=fallback,
                budget=token["available"].get("dollars", 0),
            )
            review["reason"] = advice.reason
            if not advice.abstained and advice.choice in menu:
                decision["research"] = {"source": policy.root, **advice.to_dict()}
                return advice.choice
    return fallback


def learn(
    spec: DiscoverySpec,
    token: Data,
    row: Data,
    *,
    cohort: Cohort,
    weighted_goal: Goal | None = None,
    usage: Mapping[str, float] | None = None,
) -> None:
    """Record only measured development reward. Replay writes the same episode."""
    if spec.memory is None:
        return
    from .learning import Episode

    intent = row["intent"]
    action = spec.actions.get(row["method"], Action("search"))
    search = development(row)["search"]
    if row["distribution"] != cohort.root:
        raise PermissionError("development cohort differs from the committed measurement")
    error = search.get("error")
    reward = search.get("gain") if search.get("feasible") and not error else None
    episode = Episode(
        digest(
            [spec.profile, spec.actor, spec.environment, token["session_id"], row["distribution"]]
        ),
        row["index"],
        spec.family,
        action.stage,
        spec.features,
        intent["costs"],
        intent["chosen"],
        reward,
        row["development_cost"],
        status="failed"
        if error
        else "observed"
        if reward is not None
        else "censored"
        if search.get("feasible")
        else "invalid",
        failure=error or (None if search.get("feasible") else "infeasible"),
        lineage=(row["distribution"],),
        uncertainty=row.get("uncertainty"),
        reason=intent["reason"],
    )
    # Learn the signed development outcome for this action, never the
    # cumulative best or a direct gate's score. Older writers stored only
    # the primary metric, which can even have the opposite sign.
    previous = episode
    if usage is not None:
        if usage.get("dollars", 0) != row["development_cost"]:
            raise ValueError("development bill differs from recorded charges")
        episode = replace(episode, usage=usage)
    if weighted_goal is not None and reward is not None:
        measured = progress(weighted_goal, search)
        episode = replace(
            episode, reward=measured, status="observed" if measured is not None else "censored"
        )
    recorded = spec.memory._record(
        episode,
        catalog=spec.catalog,
        dependencies=spec.dependencies,
        cohort=cohort,
        legacy=previous,
    )
    if recorded is None:
        row["learning_withheld"] = "protected_overlap"
