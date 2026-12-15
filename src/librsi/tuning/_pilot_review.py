"""Price paired observations from a sealed pilot without invoking the application."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction
from typing import Any

from ..autonomous import Result
from ..autonomous.impact import _pilot_usage
from ..identity import FrozenMap, digest
from ..objectives import Objective, _bound
from ..resources.allocation import _discount, _display, _price
from ._pilot_plan import _SCHEMA, Row, ratio

_DECISIONS = {
    "librsi.pilot-plan/v1": "librsi.pilot-decision/v1",
    _SCHEMA: "librsi.pilot-decision/v2",
}


def _effect(
    offer: Mapping[str, Any], samples: Mapping[str, Any], comparisons: int, *, per_request: bool
) -> Row:
    goal = Objective(**offer["objective"])
    groups = tuple(samples["groups"])
    if (
        len(groups) != offer["requests"]
        or any(type(i) is not int for i in groups)
        or tuple(dict.fromkeys(groups)) != tuple(range(offer["groups"]))
    ):
        raise ValueError("invalid pilot sampling groups")
    before = tuple(goal.measure(v) for v in samples["baseline"])
    after = tuple(goal.measure(v) for v in samples["challenger"])
    if digest(dict(groups=groups, baseline=before, challenger=after)) != digest(samples):
        raise ValueError("unexpected pilot measurements")
    effect = goal.compare(
        before,
        after,
        groups=groups,
        comparisons=comparisons,
        frequencies=(1,) * len(groups) if per_request else None,
    )
    effect["baseline_violations"] = sorted({v for row in before for v in goal.violations(row)})
    return effect


def assess(
    plan: FrozenMap, observed: Mapping[str, Any], usage: Mapping[str, Any]
) -> tuple[FrozenMap, tuple[str, ...]]:
    """Rebuild every paired comparison and threshold from the full registered family."""
    if plan["schema"] not in _DECISIONS:
        raise ValueError("unknown pilot pricing rule")
    # An earlier receipt must reproduce its original group-only calculation.
    # New decisions also veto any loss on the observed mix of requests.
    per_request = plan["schema"] == _SCHEMA
    names = plan["order"]
    ready = plan["ready"]
    if (
        set(observed) != (set(names) if ready else set())
        or usage["compute_units"] != (plan["pilot_calls"] if ready else 0)
        or usage["evaluations"] != (2 * len(names) if ready else 0)
    ):
        raise ValueError("missing pilot observation or charge")
    policy = plan["policy"]
    fee = Fraction(*plan["pilot_ratio"]) if ready else Fraction()
    ranked: list[tuple[Fraction, Fraction, str]] = []
    rows: dict[str, Row] = {}
    for name in names:
        offer = plan["trials"][name]
        row = rows[name] = dict(plan=offer["plan"], decision="held", next_cost=offer["next_cost"])
        if not ready:
            continue
        effect = _effect(offer, observed[name], len(names), per_request=per_request)
        lower = _bound(effect["metrics"][offer["primary"]], "lower")
        if per_request:
            # Traffic counts calls. A large correlated group still has one
            # vote in the interval but can dominate the work actually paid.
            mix = effect["request_mix"]["metrics"][offer["primary"]]
            lower = min(lower, Fraction(*mix["ratio"]))
        discount = _discount(Decimal(str(policy["depth_discount"])), offer["depth"])
        capped = min(Fraction(*offer["ceiling_ratio"]), lower * _price(offer["value_per_unit"]))
        price = _price(offer["next_cost"])
        future = capped * (discount if capped > 0 else 1) * offer["future_uses"]
        net = min(Fraction(*offer["upper_ratio"]), future - price) - fee
        row.update(comparison=effect, screened_net=_display(net), net_ratio=ratio(net))
        if effect["baseline_violations"]:
            row["decision"] = "invalid-baseline"
        elif not effect["accepted"]:
            row["decision"] = "pilot-failed"
        elif net <= _price(policy["minimum_net"]) or _display(net) <= 0:
            row["decision"] = "low-value"
        else:
            row["decision"] = "alternative"
            ranked.append((-net, price, name))
    ranked.sort(key=lambda c: c[:2])
    order = tuple(r[2] for r in ranked)
    if order:
        rows[order[0]]["decision"] = "selected"
    body = dict(
        schema=_DECISIONS[plan["schema"]],
        plan_root=plan["root"],
        evidence_root=plan["evidence_root"],
        selected=order[0] if order else None,
        state="completed" if ready else "held",
        reasons=plan["reasons"],
        unit=plan["unit"],
        trials=rows,
        observations=observed,
        resource_usage=usage,
        pilot_quote=_display(fee),
        pilot_ratio=ratio(fee),
        deployment_authorized=False,
    )
    return FrozenMap({**body, "root": digest(body)}), order


def charged(report: FrozenMap) -> FrozenMap:
    """The entire comparison is setup work, including the arms that lost."""
    if report["state"] not in ("completed", "aborted"):
        raise ValueError("the pilot has no final charge")
    work = FrozenMap(
        dict(
            plan_root=report["plan_root"],
            decision_root=report["root"],
            state=report["state"],
            resource_usage=report["resource_usage"],
        )
    )
    _pilot_usage(work)
    return work


def verify_pilot(
    plan: Mapping[str, Any],
    report: Mapping[str, Any],
    *,
    expected_root: str,
    result: Result | None = None,
) -> FrozenMap:
    """Verify a saved decision against its independently retained digest and original plan.

    This covers completed and preflight-held pilots under their original
    rules. A verified v1 receipt retains its historical group-only price.
    Supply a main result to compare the usage it carried forward with
    the entire pilot receipt. Verification cannot attest to host
    measurements or authorize a new call.
    """
    try:
        sealed = FrozenMap(plan)
        fields = sealed.to_dict()
        root = fields.pop("root")
        if root != digest(fields) or sealed["schema"] not in _DECISIONS:
            raise ValueError("changed pilot plan")
        rebuilt, _ = assess(sealed, report["observations"], report["resource_usage"])
        if rebuilt["root"] != expected_root or digest(rebuilt) != digest(report):
            raise ValueError("pilot decision or evidence differs")
        if sealed["schema"] == _SCHEMA and sealed["ready"]:
            charged(rebuilt)
        if result is not None and digest(result.pilot) != digest(charged(rebuilt)):
            raise ValueError("main result carries a different pilot invoice")
        return rebuilt
    except (KeyError, TypeError, AttributeError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("invalid pilot record") from exc
