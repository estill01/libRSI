"""A page-size experiment with two reuse horizons and an independent direct control."""

from typing import Literal

from .contracts import Context, Demo, Outcome


def run(ctx: Context) -> Outcome:
    from librsi.autonomous import Budget, ImpactPolicy
    from librsi.resources import AllocationPolicy, Opportunity, Return
    from librsi.tuning import Case, prepare, verify_followup

    reads = calls = 0

    def fetch(first: int, *, page: Literal[1, 4] = 1) -> list[int]:
        nonlocal reads, calls
        ctx.checkpoint()
        calls += 1
        records: list[int] = []
        reads = 0
        for start in range(first, first + 8, page):
            reads += 1
            records.extend(range(start, start + page))
        return records

    def sample(start: int) -> list[Case]:
        return [Case(i, list(range(i, i + 8))) for i in range(start, start + 80, 10)]

    def projection(label: str, value: float, phase: str) -> dict[str, str | float]:
        return dict(
            label=label,
            metric="Projected net",
            value=value,
            unit="units",
            phase=phase,
            direction="max",
        )

    ctx.checkpoint()
    policy = ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.5)
    trial = prepare(
        fetch,
        sample(0),
        qualification=sample(100),
        verification=sample(200),
        objective="minimize reads",
        measure=lambda value, case: {"reads": reads},
        impact=policy,
        budget=Budget(evaluations=6, compute_units=48, model_calls=0, tokens=0, max_cost_usd=0),
    )
    ctx.emit(
        "experiment",
        "Can a larger page fetch the same eight records?",
        "Check every answer. Value each saved read at one unit and charge half a unit per call.",
        source="tuning.prepare",
        evidence={
            "maximum_calls": trial.plan["maximum_calls"],
            "workload": trial.plan["workload_root"],
            "illustrative_rates": policy.to_dict(),
        },
    )
    answer = trial.run()
    review = answer.impact
    if answer.config is None or review is None:
        raise RuntimeError("The page-size trial did not qualify a setting for follow-up.")
    usage = {k: answer.result.resource_usage[k] for k in DEMO.limits}
    if usage["compute_units"] != calls:
        raise RuntimeError("Trial accounting differs from the measured page calls.")
    comparison = review["panels"]["all"]["baseline"]
    measured = comparison["comparison"]["metrics"]["reads"]
    long = comparison["projection"]
    baseline, candidate = measured["baseline"], measured["candidate"]
    ctx.emit(
        "finding",
        f"Reads fell from {baseline:g} to {candidate:g} per request",
        f"At {policy.uses} uses the projected net is {long['lower']:+g} units. "
        f"The first positive return comes at use {long['first_passing_use']}.",
        source="ImpactPolicy",
        disposition="qualified",
        usage=usage,
        evidence={
            "receipt": review["root"],
            "page": answer.config["page"],
            "verified_cases": measured["n"],
            "mean_reads_saved": measured["mean"],
            "investigation_units": review["total_cost"],
            "projection": long.to_dict(),
        },
        sample=projection("100 uses", long["lower"], "candidate"),
        limitation="Assumes unchanged demand and a one-record incumbent.",
        next_step="Check whether a short-lived job could repay the same trial.",
    )
    short = answer.reprice_impact(uses=1)
    if short is None or short["accepted"]:
        raise RuntimeError("The one-use ledger did not confirm the expected loss.")
    net = short["worst"]["lower"]
    ctx.emit(
        "finding",
        "A one-off job cannot cover the trial",
        f"Reusing the same observations gives {net:+g} units for one use. No extra calls.",
        source="Recommendation.reprice_impact",
        usage=usage,
        disposition="hold",
        evidence={
            "receipt": short["root"],
            "accepted": short["accepted"],
            "uses": short["uses"],
            "lower": net,
            "investigation_units": short["total_cost"],
        },
        sample=projection("One use", net, "candidate"),
        next_step="Compare advice with a fixed four-record setting on fresh requests.",
    )
    check = trial.prepare_followup(
        sample(300),
        controls={"fixed": {"page": 4}},
        budget=Budget(evaluations=3, compute_units=24, model_calls=0, tokens=0, max_cost_usd=0),
        retain_measurements=True,
    )
    ctx.emit(
        "experiment",
        "What if the application already knows a simpler solution?",
        "Compare the original, the advised and the fixed settings on eight new requests.",
        source="Trial.prepare_followup",
        usage=usage,
        evidence={"maximum_calls": check.plan["maximum_calls"]},
    )
    report = check.run()
    verify_followup(answer.result, check.plan, report)
    total = {k: v + report["resource_usage"][k] for k, v in usage.items()}
    if total["compute_units"] != calls:
        raise RuntimeError("Follow-up accounting differs from the measured page calls.")
    panels = report["panels"]["all"]
    fixed = panels["fixed"]
    metrics = fixed["comparison"]["metrics"]["reads"]
    direct_net = fixed["projection"]["lower"]
    costs = report["costs"]
    choice = check.choice_for(410)
    if report["accepted"] or metrics["ties"] != metrics["n"]:
        raise RuntimeError("The direct comparison did not reproduce the expected tie.")
    ctx.emit(
        "finding",
        "The fixed setting matches the advice",
        f"All {metrics['ties']} requests tied. Including verification, advice projects "
        f"{direct_net:+g} units against the fixed setting at {policy.uses} uses.",
        source="tuning.verify_followup",
        usage=total,
        disposition="hold",
        evidence={
            "receipt": report["root"],
            "accepted": report["accepted"],
            "units": costs.to_dict(),
            "ties": metrics["ties"],
            "fixed_reads": metrics["baseline"],
            "advised_reads": metrics["candidate"],
            "vs_original": panels["baseline"]["projection"].to_dict(),
            "vs_fixed": fixed["projection"].to_dict(),
            "fallback": choice.to_dict(),
        },
        sample=projection("Vs fixed", direct_net, "qualification"),
        next_step="Price one more search before authorizing it.",
    )
    # Four records per page is the allowed maximum. The fixed control reaches
    # the two-read floor, leaving no headroom for this same search to buy.
    opportunity = Opportunity(
        target="page",
        strategy="retry",
        recent_uses=(metrics["n"],),
        returns=(Return(0, metrics["mean"], costs["total"], report["accepted"]),),
        next_cost=costs["prior"],
        remaining_gain_per_use=metrics["baseline"] - 2,
    )
    allocation = AllocationPolicy()
    forecast = allocation.forecast(opportunity)
    selected = allocation.choose([opportunity], available=opportunity.next_cost)
    if selected is not None or choice != answer.fallback:
        raise RuntimeError("Unexpected authorization to spend or change the fallback.")
    ctx.emit(
        "decision",
        "Stop before paying for another search",
        f"Two reads is the minimum here. A repeat would cost {opportunity.next_cost:g} more units.",
        source="AllocationPolicy.choose",
        usage=total,
        disposition="hold",
        evidence={
            "reason": forecast.decision,
            "remaining_gain": opportunity.remaining_gain_per_use,
            "repeat_cost": opportunity.next_cost,
            "expected_net": forecast.expected_net,
            "historical_cost": forecast.historical_cost,
            "selected": False,
        },
    )
    return Outcome(
        title="The larger page works. Further research would lose value.",
        summary=f"Advice projects {long['lower']:+g} units over {policy.uses} uses against the "
        f"original, {net:+g} for one use and {direct_net:+g} against a known fixed setting "
        "after the follow-up.",
        decision="hold",
        limitation="Illustrative rates and demand. The objective excludes elapsed time.",
        next_step="Consider the fixed setting under separate host review. Stop this search.",
        baseline=f"{baseline:g} reads per request",
        observed=f"{candidate:g} reads with page size {answer.config['page']}",
        verified=f"Exact answers and {metrics['ties']} fresh ties with the fixed setting",
        approved="No deployment or further search",
        active=f"Original page size {choice['page']}",
        usage=total,
        source="tuning.verify_followup",
        evidence={
            "trial": review["root"],
            "short": short["root"],
            "followup": report["root"],
            "calls": calls,
            "investigation_units": costs["total"],
            "net_100": long["lower"],
            "net_1": net,
            "net_vs_fixed": direct_net,
            "retry": forecast.decision,
        },
    )


DEMO = Demo(
    key="economics",
    title="Is the research worth it?",
    capability="Research economics",
    summary="Fetching records in fewer reads can still be a poor investment.",
    objective="Reduce reads without changing the answer and recover the cost of investigation.",
    method="Measure two page sizes, vary the expected use count and test a direct alternative.",
    constraints=("Every record must match", "Illustrative prices", "No deployment"),
    limits={"evaluations": 9, "compute_units": 72, "model_calls": 0, "tokens": 0, "cost_usd": 0},
    workload="Synthetic record requests with measured page reads",
    run=run,
)
