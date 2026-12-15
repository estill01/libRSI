"""Read one recorded selector decision. Never run a policy or reopen a panel."""

from __future__ import annotations

from typing import Any

from ..experimental import EvidenceLedger
from ..identity import digest
from ..objectives import _bound
from ..recursion import _clears
from ..resources import Ledger
from ..search import selector_defaults, selector_space
from ._native_records import _count, _meters, _Timeline
from .contracts import Document, require

# Free-form strategy, fixed-probe and workload names are private.
_METHODS = {
    "grid",
    "exhaustive",
    "random",
    "local",
    "evolution",
    "bayesian",
    "scipy",
    "constraint",
    "transfer",
    "ordered",
    "adaptive",
}
_STOPS = {
    "disabled",
    "qualified",
    "fixed-search",
    "unsupported-strategy",
    "insufficient-budget-or-independent-problems",
    "insufficient-budget",
    "depth-limit",
    "evidence-limit",
    "no-development-gain",
    "insufficient-downstream-gain",
    "interrupted-comparison",
    "preflight-hold",
    "fixed-probe-excluded",
    "insufficient-independent-tasks",
    "no-compatible-history",
    "insufficient-support",
    "fixed-probe-source-unverified",
    "insufficient-tasks",
    "stale-revision",
    "no-proposals",
    "missing-economics",
    "incompatible-context",
    "not-worthwhile",
    "evaluation-failed",
    "direct-control",
    "qualification-failed",
    "confirmation-failed",
    "unrecovered-cost",
}
_BLOCKERS = {
    "comparison-unavailable",
    "no-forecast-searches",
    "unfunded-forecast",
    "depth-mismatch",
    "workload-mismatch",
    "insufficient-utility-ceiling",
    "discount-roundoff",
}
_STUDY = (
    "schema",
    "selector",
    "qualified",
    "stop_reason",
    "cost",
    "effort_cost",
    "cumulative_gain",
    "plan",
    "forecast",
    "development",
    "qualification",
    "confirmation",
    "revision",
    "failure",
    "evidence",
)
_KNOBS = tuple(selector_space())
_EXPLANATIONS = {
    "direct-control": "A direct alternative prevented the selector from advancing past development.",
    "preflight-hold": "The checks before spending held the comparison. The target can still be searched.",
    "not-worthwhile": "Expected benefit did not justify the forecast cost.",
    "unrecovered-cost": "The conservative estimated benefit did not cover the paid comparison.",
    "qualified": "The selector passed its downstream checks for this investigation only.",
    "no-development-gain": "No selector revision cleared the development threshold.",
    "insufficient-downstream-gain": "The development winner did not clear the downstream threshold.",
    "interrupted-comparison": "The comparison was interrupted. Its exposed cases remain spent.",
    "evaluation-failed": "A selector measurement failed. Charges include the attempted work.",
    "confirmation-failed": "The finalist passed qualification but failed independent confirmation.",
    "qualification-failed": "The finalist failed qualification. Confirmation stayed closed.",
    "unsupported-strategy": "A strategy could not be compared on the same evaluation allowance.",
    "disabled": "No recursive comparison was requested.",
}


def strategy(name: str) -> str:
    if name in _METHODS:
        return name
    return "hybrid" if name.startswith("hybrid-") else "registered"


def _control(name: str) -> str:
    if name in {
        "unchanged",
        "original",
        "reinvest",
        "grid",
        "random",
        "local",
        "evolution",
        "ordered",
    }:
        return name
    return "fixed-probe"


def _quantity(value: Any) -> float | None:
    if value is not None:
        require(type(value) in (float, int) and abs(value) <= 1e300, "Invalid selector quantity")
    return value


def _numbers(data: Document | None, *fields: str) -> Document | None:
    if data is None:
        return None
    return {field: _quantity(data.get(field)) for field in fields}


def _knobs(selector: Document | None) -> str | None:
    if selector is None or not all(k in selector for k in _KNOBS):
        return None
    return digest({k: selector[k] for k in _KNOBS})


def _quote(raw: Document | None) -> Document | None:
    if raw is None:
        return None
    require(
        digest({k: v for k, v in raw.items() if k != "root"}) == raw["root"],
        "Changed selector quote",
    )
    blockers = []
    for reason in raw["blockers"][:10]:
        if reason.startswith("quote-not-repaid/"):
            blockers.append("quote-not-repaid/" + _control(reason.split("/", 1)[1]))
        else:
            blockers.append(reason if reason in _BLOCKERS else "other")
    return dict(
        root=raw["root"],
        ready=raw["ready"] is True,
        blockers=blockers,
        truncated=len(raw["blockers"]) > 10 or len(raw["controls"]) > 10,
        funded_searches=_count(raw["funded_searches"]),
        forecast_searches=_count(raw["forecast_searches"]),
        credited_searches=_count(raw["credited_searches"]),
        first_possible=_quantity(raw["first_possible"]),
        candidate_limit=_count(raw["candidate_limit"]),
        quote_evaluations=_count(raw["quote_evaluations"]),
        setup_cost=_quantity(raw["setup_cost"]),
        comparable=raw["current_search"]["comparable"] is True,
        alternatives=[
            dict(name=_control(key), funded_net=_quantity(raw["controls"][key]["funded_net"]))
            for key in sorted(raw["controls"])[:10]
        ],
    )


def _bills(checkpoint: Document, account: Ledger) -> list[Document]:
    # The host has replayed and verified inclusive ledger ancestry. Only
    # follow existing children. Elapsed time on a still-open account includes
    # later work and cannot be attributed to the study.
    owners = {0: account}
    bills = []
    for i, row in enumerate(checkpoint["body"]["nodes"]):
        parent = row["parent"]
        label = "recursion" if parent == 0 else "nested"
        if parent in owners and row["label"] == label:
            owners[i] = owners[parent].child(label)
            charge = _meters(owners[i].usage)
            charge.pop("seconds")
            bills.append(charge)
    return bills


def _levels(
    timeline: _Timeline, raw: Document, bills: list[Document], minimum: float
) -> list[Document]:
    levels = raw.get("levels", [])
    rows: list[Document] = []
    for index, level in enumerate(levels):
        depth = _count(level["depth"])
        require(depth == len(levels) - index and depth <= len(bills), "Unbound selector depth")
        charge = _meters(level["cost"])
        charge.pop("seconds", None)
        require(charge == bills[depth - 1], "Selector level usage mismatch")
        child = level["nested_stop"]
        if rows:
            require(child == rows[-1]["reason"], "Inconsistent child selection")
        effect = level.get("effect") or {}
        accepted = level["accepted"]
        require(
            accepted is (bool(effect) and _clears(effect, minimum)),
            "Inconsistent downstream acceptance",
        )
        if effect:
            require(
                len(level["tasks"]) == effect["n"] >= 2,
                "Missing downstream comparison",
            )
        reason = (
            "qualified"
            if accepted
            else "insufficient-downstream-gain"
            if effect
            else "no-development-gain"
        )
        row = dict(
            depth=depth,
            accepted=accepted,
            reason=reason,
            nested_stop=child if child in _STOPS else "unknown",
            child_selected=rows[-1]["accepted"] if rows else None,
            candidates=len(level["candidates"]),
            training=len(level["training"]),
            held_out=len(level["tasks"]) if "tasks" in level else None,
            evaluations=charge["evaluations"],
            gain=_quantity(effect.get("mean")),
            lower=_quantity(effect.get("lower")),
            upper=_quantity(effect.get("upper")),
        )
        rows.append(row)
        timeline.add(
            "finding",
            f"Selector depth {depth} · {reason.replace('-', ' ')}",
            f"{charge['evaluations']} evaluations including deeper work. "
            + (
                "Compared on separate downstream tasks."
                if effect
                else "No downstream comparison was reached."
            ),
            "selector",
            evidence=dict(**row, stage="selector-level", usage=charge, additive=False),
        )
    if rows:
        require(raw["stop_reason"] == rows[-1]["reason"], "Inconsistent outer selector outcome")
        if rows[-1]["accepted"]:
            require(_knobs(raw["selector"]) == _knobs(levels[-1]["proposed"]), "Changed selector")
    return rows


def _stage(ledger: EvidenceLedger, raw: Document, stage: str, row: Document) -> None:
    """Check recorded panel membership and decisions without recalculating a score."""
    plan = raw["plan"]
    key = digest(plan)
    reservation = f"{stage}:{key}"
    arms = raw["forecast"]["eligible"] if stage == "development" else [raw["revision"]["root"]]
    direct = row.get("direct", {})
    require(
        reservation in raw["evidence"]["seals"]
        and direct == raw["development"].get("direct", {})
        and set(direct) == set(plan.get("direct_controls", []))
        and ledger.seal(
            reservation,
            candidates=[digest(plan["initial"]), *arms, *direct.values()],
            scorer=key,
        )
        == row["seal"],
        "Unbound selector panel",
    )
    if "accepted" in row:
        effects = row.get("effects", {"incumbent": row["effect"]})
        require(
            effects["incumbent"] == row["effect"]
            and set(effects) == ({"incumbent", "unchanged", *direct} if direct else {"incumbent"})
            and all(effect["n"] == len(row["tasks"]) for effect in effects.values())
            and row["accepted"] is all(_clears(e, plan["minimum_gain"]) for e in effects.values()),
            "Inconsistent selector comparison",
        )


def _context(timeline: _Timeline, raw: Document) -> None:
    if "study_root" not in raw:
        return
    require(
        digest({key: raw[key] for key in _STUDY}) == raw["study_root"],
        "Contextual study digest mismatch",
    )
    ledger = EvidenceLedger.from_dict(raw["evidence"])
    stages = ("development", "qualification", "confirmation")
    paid = 0
    for stage in stages:
        row = raw.get(stage)
        if row is None:
            continue
        _stage(ledger, raw, stage, row)
        cost = _count(row["cost"])
        paid += cost
        tasks = len(row["tasks"])
        timeline.add(
            "experiment",
            f"Selector {stage}",
            f"{tasks} comparison tasks and {cost} evaluations. These are part of selector work.",
            "selector",
            evidence=dict(
                stage="selector-" + stage,
                seal=row["seal"],
                tasks=tasks,
                evaluations=cost,
                accepted=row["accepted"] is True if "accepted" in row else None,
                effect=_numbers(row.get("effect"), "mean", "lower", "upper"),
                additive=False,
            ),
        )
    require(paid == raw["cost"], "Contextual stage usage mismatch")
    if raw["qualified"]:
        require(
            raw["qualification"]["accepted"] is True
            and raw["confirmation"]["accepted"] is True
            and (
                not raw["plan"].get("direct_controls")
                or _bound(raw["confirmation"]["repayment"], "net") > 0
            )
            and raw["selector"] == raw["revision"]["selector"],
            "Missing selector qualification",
        )


def _controls(raw: Document, requested: list[str]) -> list[Document] | None:
    if not requested:
        return None
    measured = (raw.get("development") or {}).get("direct_means", {})
    first = (raw.get("qualification") or {}).get("effects", {})
    second = (raw.get("confirmation") or {}).get("effects", {})
    routes = (raw.get("development") or {}).get("direct", {})
    probes = raw.get("plan", {}).get("fixed_probes", {})
    for name, identity in routes.items():
        expected = digest(probes.get(name, ["direct-search/v1", name]))
        require(name in requested and identity == expected, "Unbound direct alternative")
    # A priced alternative is not evidence it actually ran. Never fill
    # an unopened comparison with the target's gain or a zero.
    return [
        dict(
            name=_control(name),
            root=routes.get(name),
            development_gain=_quantity(measured.get(name)),
            qualification_lower=_quantity(first.get(name, {}).get("lower")),
            confirmation_lower=_quantity(second.get(name, {}).get("lower")),
        )
        for name in (*requested[:8], "unchanged")
    ]


def selection(
    timeline: _Timeline, state: Document, checkpoint: Document, account: Ledger
) -> Document:
    """Describe method improvement separately from any change to the target."""
    request = state["request"]
    wanted = request["recursive"] is True
    context = request.get("contextual") or {}
    raw = state.get("recursion") or {}
    stop = raw.get("stop_reason")
    initial = state.get("starting_selector")
    selected = raw.get("selector")
    if "target_search" in raw:
        require(raw["target_search"]["initial"] == digest(initial), "Selector input mismatch")
    if selected and state.get("selector"):
        require(_knobs(selected) == _knobs(state["selector"]), "Search used a different selector")
    bills = _bills(checkpoint, account)
    usage = bills[0] if bills else None
    if "cost" in raw:
        amount = _count(raw["cost"])
        require(amount == (usage or {}).get("evaluations", 0), "Selector ledger mismatch")
        usage = usage or {"evaluations": amount}
    quote = _quote(raw.get("preflight"))
    if quote is not None:
        timeline.add(
            "plan",
            "Selector comparison eligible" if quote["ready"] else "Selector comparison held",
            "Estimated benefit depends on future comparable searches. Qualification needs measurements.",
            "selector",
            evidence=dict(stage="selector-preflight", **quote),
        )
    minimum = request["recursion_policy"]["minimum_gain"]
    rows = _levels(timeline, raw, bills, minimum)
    _context(timeline, raw)
    qualified = stop == "qualified"
    require(not qualified or rows or "study_root" in raw, "Unbound selector qualification")
    if "qualified" in raw:
        require(raw["qualified"] is qualified, "Selector qualification mismatch")
    if qualified:
        effect = rows[-1]["gain"] if rows else raw["confirmation"]["effect"]["mean"]
        require(raw["cumulative_gain"] == effect, "Selector gain must use the outer effect")
    defaults = selector_defaults()
    initial_policy = {**defaults, **initial} if initial is not None else None
    selected_policy = {**defaults, **selected} if selected is not None else None
    if initial_policy is not None and selected_policy is not None:
        changed = initial_policy != selected_policy
        require(not changed or qualified, "Unqualified selector changed")
    else:
        changed = None
    controls = context.get("direct_controls", [])
    if "plan" in raw:
        require(
            raw["plan"].get("direct_controls", []) == controls
            and raw["plan"]["initial"] == initial_policy
            and raw["plan"]["minimum_gain"] == minimum,
            "Changed selector comparison",
        )
    prior = raw.get("method_source")
    source = (
        "contextual-history"
        if wanted and context
        else "selector-search"
        if wanted and request["search"] == "adaptive"
        else "history"
        if prior
        else "registered-selector"
        if request["search"] == "adaptive"
        else "fixed-search"
    )
    forecast = _numbers(
        raw.get("forecast") or None, "required_evaluations", "effort_cost", "expected_net"
    )
    if forecast:
        origin = raw["forecast"].get("source")
        forecast["source"] = origin if origin in {"history", "explicit-prior"} else None
    payment = (raw.get("confirmation") or {}).get("repayment")
    development = raw.get("development") or {}
    finalist = raw.get("revision") or {}
    depth = len(rows) or int(bool(development))
    comparisons = _controls(raw, controls)
    for comparison in comparisons or ():
        gain = comparison["development_gain"]
        if gain is not None:
            timeline.add(
                "finding",
                "Selector versus " + comparison["name"].replace("-", " "),
                f"Mean gain on development was {gain:.6g}. Positive values favor the selector.",
                "selector",
                evidence=dict(stage="selector-control", **comparison),
            )
    summary: Document = dict(
        requested=wanted,
        source=source,
        history_source_root=digest(prior) if prior else None,
        history_records=_count(raw["sources"]) if "sources" in raw else None,
        depth=None if stop in {None, "interrupted-comparison", "unsupported-strategy"} else depth,
        stop_reason=stop if stop in _STOPS else "unknown",
        study_root=raw.get("study_root"),
        minimum_gain=_quantity(minimum),
        qualified=qualified if rows or development else None,
        selected_changed=changed,
        initial_root=_knobs(initial),
        selected_root=_knobs(selected),
        initial_policy_root=digest(initial_policy) if initial_policy else None,
        selected_policy_root=digest(selected_policy) if selected_policy else None,
        usage=usage,
        effort_cost=_quantity(raw.get("effort_cost")),
        gain=_quantity(raw["cumulative_gain"]) if qualified else None,
        additive=False,
        levels=rows[-12:],
        levels_truncated=len(rows) > 12,
        control_count=len(controls),
        controls=comparisons,
        controls_truncated=len(controls) > 8,
        development_gain=_quantity(development.get("means", {}).get(finalist.get("root"))),
        qualification=_numbers(
            (raw.get("qualification") or {}).get("effect"), "mean", "lower", "upper"
        ),
        confirmation=_numbers(
            (raw.get("confirmation") or {}).get("effect"), "mean", "lower", "upper"
        ),
        preflight=quote,
        forecast=forecast,
        repayment=_numbers(payment, "gain_lower", "benefit", "effort", "net"),
    )
    if wanted or prior or (initial and _knobs(initial) != _knobs(selector_defaults())):
        if stop is None:
            title = "Selector decision pending"
        elif qualified:
            title = "Selector qualified for this investigation"
        elif wanted:
            title = "Starting selector retained"
        else:
            title = "Starting selector loaded"
        reason: str = summary["stop_reason"]
        timeline.add(
            "finding" if stop is not None else "checkpoint",
            title,
            _EXPLANATIONS.get(reason, reason.replace("-", " ").capitalize() + ".")
            + " Selector charges are included in the investigation total.",
            "selector",
            evidence=dict(stage="selector", **summary),
        )
    return summary
