"""Offline verification of a completed follow-up with retained metric rows."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict
from fractions import Fraction
from typing import Any

from ..autonomous import Budget, ImpactPolicy, Objective, Result
from ..autonomous.impact import _amount, _comparisons, _pilot_charge, _prior_seconds
from ..autonomous.scenario import original_cost
from ..experimental import EvidenceLedger
from ..experimental.evidence import _name
from ..identity import FrozenMap, digest
from ..objectives import _bound, _reported, _units
from ._follow_journal import _inputs, _Source, _terminal
from .followup import _receipt

__all__ = ["verify_followup"]


def _require(ok: object, issue: str) -> None:
    if not ok:
        raise ValueError(f"invalid follow-up {issue}")


def _groups(source: Result, plan: FrozenMap, report: FrozenMap) -> tuple[str, ...]:
    """Reconstruct the pre-access seal from the single recorded exposure."""
    _terminal(plan, report, "completed")
    origin = _Source(_name(plan["component"]), source.run_id, digest(source.to_dict()))
    initial = report["evidence"].to_dict()
    initial.pop("root")
    initial["exposures"] = []
    initial["root"] = digest(initial)
    roster = _inputs(origin, plan, initial)
    family = {**plan["controls"], "candidate": plan["candidate"]}
    roster.seal(
        "followup",
        candidates=[digest([k, v]) for k, v in family.items()],
        scorer=digest({k: v for k, v in plan.items() if k not in {"root", "evidence_root"}}),
    )
    roster.expose("followup", "host-advice", purpose="assessment")
    _require(digest(roster.to_dict()) == digest(report["evidence"]), "evidence exposure")

    precursor = EvidenceLedger.from_dict(source.evidence)
    original = [digest(source.active), digest(source.best_candidate)]
    scorer = source.evidence["seals"]["qualification"][0]
    precursor.seal("qualification", candidates=original, scorer=scorer)
    if source.verification:
        fixed = map(digest, source.verification["policy"]["controls"].values())
        precursor.seal("verification", candidates=tuple({*original, *fixed}), scorer=scorer)
    _require(precursor.to_dict()["root"] == source.evidence["root"], "source seals")
    split = initial["splits"]["followup"]
    for earlier in source.evidence["splits"].values():
        for kind in ("ids", "payloads", "families"):
            _require(set(earlier[kind]).isdisjoint(split[kind]), "source evidence overlap")
    groups = tuple(split["families"])
    _require(
        len(groups) == len(split["ids"]) == plan["requests"]
        and split["ids"] == split["payloads"]
        and 2 <= len(groups) <= 4096
        and len(set(groups)) == plan["groups"],
        "group counts",
    )
    return groups


def _policy(
    source: Result, plan: FrozenMap, groups: tuple[str, ...]
) -> tuple[ImpactPolicy, Fraction]:
    terms = dict(plan["policy"])
    terms.pop("schema")
    policy = ImpactPolicy(**terms)
    _require(digest(policy.to_dict()) == digest(plan["policy"]), "price policy")
    offset = 0
    seen: set[str] = set()
    for _, n in policy.panels:
        part = set(groups[offset : offset + n])
        _require(len(part) >= 2 and not seen.intersection(part), "dependent panels")
        seen.update(part)
        offset += n
    _require(offset == len(groups), "panel sizes")

    pilot = source.pilot
    _require(
        ("pilot_plan" in plan) == ("pilot_decision" in plan) == (pilot is not None)
        and (
            pilot is None
            or (
                plan["pilot_plan"] == pilot["plan_root"]
                and plan["pilot_decision"] == pilot["decision_root"]
            )
        ),
        "different pilot invoice",
    )
    if source.reprice_impact() is not None:
        original = source.verification
        expected = dict(original["policy"], panels=policy.panels, setup_cost=0)
        _require(
            plan["price_source"] == "impact" and digest(expected) == digest(plan["policy"]),
            "changed source prices or controls",
        )
        paid = original_cost(original)
        seconds = original["charged_through_measurement"]["seconds"]
    else:
        _require(
            not source.verification and plan["price_source"] == "reported-usage", "cost origin"
        )
        usage = source.resource_usage
        seconds = usage["seconds"]
        paid = (
            _amount(usage["cost_usd"])
            + _amount(policy.compute_unit_cost) * _amount(usage["compute_units"])
            + _amount(policy.cost_per_second) * _amount(seconds)
            + _pilot_charge(pilot, policy)
        )
    if plan["host_seconds"] is not None:
        extra = _amount(plan["host_seconds"]) - _prior_seconds(seconds, pilot)
        _require(extra >= 0 and policy.cost_per_second > 0, "inclusive host time")
        paid += extra * _amount(policy.cost_per_second)
    paid += _amount(plan["extra_cost"])
    ratio = (paid.numerator, paid.denominator) if _units(_reported(paid)) != paid else None
    _require(
        digest(plan["prior_cost"]) == digest(_reported(paid))
        and ("prior_ratio" in plan) == (ratio is not None)
        and digest(plan.get("prior_ratio")) == digest(ratio),
        "prior invoice",
    )
    return policy, paid


def _controls(plan: FrozenMap, policy: ImpactPolicy) -> None:
    controls = plan["controls"]
    original = {"baseline": plan["baseline"], **policy.controls}
    _require(original.keys() <= controls.keys() and len(controls) <= 33, "control family")
    for name, row in controls.items():
        _require(_name(name) != "candidate", "reserved control label")
        if name in original:
            _require(
                digest(row) == digest(dict(kind="original", setting=original[name])),
                "source control",
            )
        elif row["kind"] == "function":
            _require(
                set(row) == {"kind", "revision"} and re.fullmatch("[0-9a-f]{64}", row["revision"]),
                "direct method",
            )
        else:
            _require(
                row["kind"] == "setting"
                and set(row) == {"kind", "setting"}
                and isinstance(row["setting"], FrozenMap),
                "direct setting",
            )
    _require(
        len({digest(row.get("setting", row)) for row in controls.values()}) == len(controls),
        "duplicate control",
    )


def _usage(plan: FrozenMap, report: FrozenMap) -> None:
    budget = Budget(**plan["budget"])
    usage = report["resource_usage"]
    repeats = plan["repeats"]
    arms = len(plan["controls"]) + 1
    _require(
        all(type(plan[k]) is int for k in ("repeats", "groups", "requests", "regression_cases"))
        and 1 <= repeats <= 101
        and plan["regression_cases"] >= 0,
        "measurement counts",
    )
    requests = plan["requests"] * repeats
    calls = arms * (requests + plan["regression_cases"])
    expected = dict(
        seconds=usage["seconds"],
        evaluations=arms,
        compute_units=float(calls),
        tokens=0,
        model_calls=0,
        cost_usd=0.0,
        memory_mb=0.0,
    )
    _require(
        calls == plan["maximum_calls"]
        and arms == plan["evaluations"]
        and digest(usage) == digest(expected)
        and budget.compute_units is not None
        and digest(asdict(budget)) == digest(plan["budget"])
        and all(usage[key] <= limit for key, limit in budget.limits().items())
        and (budget.seconds is None or usage["seconds"] < budget.seconds)
        and _amount(usage["seconds"]) >= 0,
        "resource accounting",
    )
    lookups = plan["groups"] * repeats if plan["mode"] == "batch" else requests
    settings = report["settings"]
    allowed = [plan["baseline"], plan["candidate"]]
    _require(type(plan["routed"]) is bool, "routing mode")
    fixed = plan["mode"] == "fixed"
    if fixed:
        lookups = 0
        _require(
            not plan["routed"]
            and report["advice_ns"] == 0
            and settings == {digest(plan["candidate"]): requests}
            and all(
                digest(c.get("setting")) != digest(plan["candidate"])
                for c in plan["controls"].values()
            ),
            "fixed dispatch or duplicate control",
        )
    if plan["routed"]:
        _require(
            all(
                set(row) == {"route"}
                and isinstance(row["route"], FrozenMap)
                and set(row["route"]) == {"setting", "minimum"}
                for row in allowed
            )
            and allowed[0]["route"]["minimum"] is None
            and type(allowed[1]["route"]["minimum"]) is int,
            "route selection",
        )
        allowed = [row["route"]["setting"] for row in allowed]
    _require(
        plan["mode"] in ("batch", "each", "fixed")
        and type(report["lookups"]) is int
        and report["lookups"] == lookups
        and type(report["advice_ns"]) is int
        and report["advice_ns"] >= 0
        and settings.keys() <= set(map(digest, allowed))
        and all(type(n) is int and n > 0 for n in settings.values())
        and sum(settings.values()) == requests,
        "advice counts or settings",
    )


def _measurements(plan: FrozenMap, report: FrozenMap, goal: Objective) -> FrozenMap:
    samples = report["measurements"]
    passed = report["regressions"]
    _require(
        samples.keys() == passed.keys() == {"candidate", *plan["controls"]}
        and digest([plan["root"], samples]) == report["observed_root"],
        "measurement commitment",
    )
    for label, rows in samples.items():
        _require(
            type(passed[label]) is bool
            and (passed[label] or plan["regression_cases"] > 0)
            and len(rows) == plan["requests"],
            "regression checks or measurement count",
        )
        for row in rows:
            validated = goal.measure(row)
            _require(
                row.keys() == validated.keys()
                and all(type(row[k]) is type(v) for k, v in validated.items())
                and row["matches_reference"] in (0, 1)
                and (passed[label] or not row["matches_reference"])
                and row.get("elapsed_ns", 0) >= 0,
                "measurement or protected reference",
            )
    if plan["repeats"] == 1 and "elapsed_ns" in samples["candidate"][0]:
        _require(
            report["advice_ns"] <= sum(row["elapsed_ns"] for row in samples["candidate"]),
            "advice time exceeds inclusive observations",
        )
    return samples


def _objective(source: Result, plan: FrozenMap) -> Objective:
    goal = Objective(**plan["objective"])
    qualification = source.improvements["qualification"]
    prior = qualification["metrics"]
    earlier = source.evidence["splits"]["qualification"]
    n = len(set(earlier["families"] or earlier["ids"]))
    _require(
        goal.root == digest(plan["objective"])
        and ("matches_reference", "==", 1) in goal.rules
        and not qualification["violations"]
        and qualification.get("request_mix", {}).get("accepted", True) is True
        and set(goal.priorities) == prior.keys(),
        "objective or reference constraint",
    )
    if source.verification:
        primary = goal.priorities[0]
        _require(
            source.verification["metric"] == primary
            and source.verification["direction"] == goal.direction(primary),
            "original metric direction",
        )
    for i, name in enumerate(goal.priorities):
        row = prior[name]
        _require(
            row["threshold"] == (goal.minimum_effect if i == 0 else 0)
            and row["alpha"] == goal.alpha / len(prior)
            and row["n"] == n
            and _bound(row, "lower") >= _units(row["threshold"]),
            "source qualification",
        )
        # A large integer mean can be exact while its fractional neighbor
        # rounds to a coarser float. The signed bound above retains its ratio.
        old, new = row["baseline"], row["candidate"]
        if max(abs(old), abs(new)) < 2**53:
            _require(goal.direction(name) * (new - old) >= 0, "qualification direction")
    return goal


def _verify(source: Result, plan: FrozenMap, report: FrozenMap) -> None:
    _require(
        plan.get("retain_measurements") is True and "measurements" in report,
        "record, verification requires explicitly retained measurements",
    )
    _require(
        plan["schema"]
        == ("librsi.followup-plan/v2" if plan["mode"] == "fixed" else "librsi.followup-plan/v1")
        and plan["deployment_authorized"] is False
        and plan["run_id"] == source.run_id
        and source.disposition == "qualified"
        and source.improvements["qualification"]["accepted"] is True
        and source.best_candidate
        and digest(plan["candidate"]) == digest(source.best_candidate)
        and digest(plan["baseline"]) == digest(source.active)
        and all(re.fullmatch("[0-9a-f]{64}", plan[k]) for k in ("source_plan", "workload_root")),
        "plan or source recommendation",
    )
    groups = _groups(source, plan, report)
    policy, paid = _policy(source, plan, groups)
    _controls(plan, policy)
    _usage(plan, report)
    goal = _objective(source, plan)
    samples = _measurements(plan, report, goal)
    usage = report["resource_usage"]
    bill = dict(
        reported=Fraction(),
        compute=plan["maximum_calls"] * _amount(policy.compute_unit_cost),
        elapsed=_amount(policy.cost_per_second) * _amount(usage["seconds"]),
        other=_amount(policy.setup_cost),
    )
    extra = sum(bill.values(), Fraction())
    costs = {**bill, "prior": paid, "additional": extra, "total": paid + extra}
    panels, reasons = _comparisons(
        goal,
        policy,
        costs["total"],
        samples["candidate"],
        {k: samples[k] for k in plan["controls"]},
        groups,
        [1] * len(groups),
    )
    reconstructed = _receipt(
        plan,
        "completed",
        accepted=not reasons,
        reasons=reasons,
        panels=panels,
        metric=goal.priorities[0],
        observed_root=report["observed_root"],
        measurements=samples,
        evidence=report["evidence"],
        resource_usage=usage,
        advice_ns=report["advice_ns"],
        lookups=report["lookups"],
        settings=report["settings"],
        regressions=report["regressions"],
        costs={k: _reported(v) for k, v in costs.items()},
        cost_ratios={
            k: [v.numerator, v.denominator] for k, v in costs.items() if _units(_reported(v)) != v
        },
    )
    _require(reconstructed["root"] == report["root"], "replayed bill, comparisons or decision")


def verify_followup(
    source: Result,
    plan: Mapping[str, Any],
    report: Mapping[str, Any],
    *,
    expected_root: str | None = None,
) -> None:
    """Reconcile retained measurements without invoking the host or changing its profile.

    Keep the report root independently and pass it as expected_root to detect
    replacement. The original trial plan and raw workload remain commitments.
    Internal consistency alone cannot attest to host timings, external answers
    or the identity of the process producing the observations.
    A verified report can describe a hold and grants no deployment permission.
    """
    try:
        _require(isinstance(source, Result), "source result")
        frozen = FrozenMap(report)
        if expected_root is not None:
            _require(expected_root == frozen["root"], "trusted report root")
        _verify(source, FrozenMap(plan), frozen)
    except (
        AttributeError,
        IndexError,
        KeyError,
        ArithmeticError,
        TypeError,
        RecursionError,
    ) as exc:
        raise ValueError("malformed follow-up evidence") from exc
