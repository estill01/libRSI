"""Read-only sensitivity analysis on a paid, sealed impact comparison."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from ..experimental import EvidenceLedger
from ..identity import FrozenMap, digest
from ..objectives import _bound, _reported, _units
from .impact import ImpactPolicy, _amount, _pilot_charge, _prior_seconds

if TYPE_CHECKING:
    from .contracts import Result

type Record = Mapping[str, Any]
type Row = dict[str, Any]
_SCHEMA = "librsi.impact-result/v1"
_WITH_PILOT = "librsi.impact-result/v2"


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(f"invalid impact receipt: {message}")


def _exact(value: float, ratios: Record, name: str) -> Fraction:
    display = _units(value)
    if name not in ratios:
        return display
    pair = ratios[name]
    _require(
        isinstance(pair, (list, tuple))
        and len(pair) == 2
        and all(type(part) is int for part in pair)
        and pair[1] > 0,
        "malformed exact ratio",
    )
    amount = Fraction(*pair)
    _require(
        tuple(pair) == (amount.numerator, amount.denominator)
        and _reported(amount) == value
        and amount != display,
        "inconsistent exact ratio",
    )
    return amount


def _invoice(review: Record) -> tuple[ImpactPolicy, Fraction]:
    body = dict(review)
    root = body.pop("root", None)
    _require(
        body.get("schema") == (_WITH_PILOT if "pilot" in body else _SCHEMA)
        and root == digest(body),
        "schema or root",
    )
    terms = dict(review["policy"])
    _require(terms.pop("schema") == "librsi.impact/v1", "policy schema")
    policy = ImpactPolicy(**terms)
    _require(policy.panels and digest(policy.to_dict()) == digest(review["policy"]), "policy")

    costs = review["costs"]
    ratios = review.get("cost_ratios", {})
    components = {"reported", "compute", "elapsed", "other"}
    if "pilot" in review:
        components.add("pilot")
        _require(isinstance(review["pilot"], Mapping), "missing pilot invoice")
    _require(set(costs) == components, "cost components")
    _require(isinstance(ratios, Mapping) and set(ratios) <= {*costs, "total"}, "cost ratios")
    bill = {key: _exact(value, ratios, key) for key, value in costs.items()}
    total = _exact(review["total_cost"], ratios, "total")
    _require(all(n >= 0 for n in bill.values()) and total == sum(bill.values()), "total cost")

    # The public usage counters round the ledger's Decimal charges to floats.
    # Check the displays in that direction, never reconstruct charges from them.
    usage = review["charged_through_measurement"]
    _require(
        {"cost_usd", "compute_units", "seconds"} <= usage.keys(),
        "incomplete measurement charges",
    )
    for value in usage.values():
        _amount(value)
    rate = _amount(policy.compute_unit_cost)
    _require(
        float(bill["reported"]) == usage["cost_usd"]
        and (
            float(bill["compute"] / rate) == usage["compute_units"] if rate else not bill["compute"]
        )
        and bill["elapsed"] == _amount(policy.cost_per_second) * _amount(usage["seconds"])
        and bill["other"] == _amount(policy.setup_cost)
        and bill.get("pilot", Fraction()) == _pilot_charge(review.get("pilot"), policy),
        "invoice differs from the policy or usage",
    )
    return policy, total


def original_cost(review: Record) -> Fraction:
    """Recover the exact original bill, including sub-ULP ledger charges."""
    try:
        return _invoice(review)[1]
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid impact receipt or invoice") from exc


def _check_result(result: Result, policy: ImpactPolicy) -> None:
    review = result.verification
    accepted = review["accepted"]
    _require(
        isinstance(review["reasons"], (tuple, list))
        and digest(review.get("pilot")) == digest(result.pilot)
        and accepted is (not review["reasons"])
        and result.disposition == ("qualified" if accepted else "impact-hold")
        and result.improvements["qualification"]["accepted"] is True
        and digest(result.best_candidate) == digest(review["candidate"])
        and digest(result.active) == digest(review["baseline"])
        and review["metric"] in result.improvements["qualification"]["metrics"]
        and all(
            _amount(value) <= _amount(result.resource_usage[key])
            for key, value in review["charged_through_measurement"].items()
        )
        and type(review["direction"]) is int
        and review["direction"] in (-1, 1)
        and re.fullmatch("[0-9a-f]{64}", review["observed_root"]),
        "result and comparison disagree",
    )
    EvidenceLedger.from_dict(result.evidence)
    arms = {digest(c) for c in (result.active, result.best_candidate, *policy.controls.values())}
    _require(
        len({digest(c) for c in policy.controls.values()}) == len(policy.controls)
        and len(arms) == review["configurations"]
        and tuple(sorted(arms)) == result.evidence["seals"]["verification"][1:]
        and sum(n for _, n in policy.panels)
        == len(result.evidence["splits"]["verification"]["ids"])
        and set(review["panels"]) == dict(policy.panels).keys(),
        "unmatched comparison family",
    )


def _effect(pair: Record, metric: str, original: ImpactPolicy, cost: Fraction) -> Row:
    effect: Row = pair["comparison"]["metrics"][metric]
    ratios = effect.get("ratios", {})
    _require(isinstance(ratios, Mapping) and set(ratios) <= {"mean", "lower", "upper"}, "bounds")
    lower, mean, upper = (_exact(effect[k], ratios, k) for k in ("lower", "mean", "upper"))
    _require(lower <= mean <= upper, "unordered bounds")
    _require(
        digest(original._project(cost, effect)) == digest(pair["projection"]),
        "projection differs from original policy",
    )
    return effect


def _project(
    policy: ImpactPolicy, total: Fraction, additional: Fraction, effect: Row
) -> tuple[Row, Fraction]:
    """Price extra work at each use without adding it twice at break-even."""
    projected = policy._project(total + policy.uses * additional, effect)
    gain = (
        _bound(effect, "lower") * _amount(policy.value_per_unit)
        - _amount(policy.per_use_cost)
        - additional
    )
    threshold = total + _amount(policy.minimum_net)
    projected["first_passing_use"] = threshold // gain + 1 if gain > 0 else None
    return projected, policy.uses * gain - total


def _scenario(
    result: Result,
    uses: int | None,
    value_per_unit: float | None,
    extra_cost: float,
    extra_per_use_cost: float,
    host_seconds: float | None,
) -> FrozenMap:
    review = result.verification
    original, paid = _invoice(review)
    _check_result(result, original)
    policy = replace(
        original,
        uses=original.uses if uses is None else uses,
        value_per_unit=original.value_per_unit if value_per_unit is None else value_per_unit,
    )
    elapsed = Fraction()
    if host_seconds is not None:
        difference = _amount(host_seconds) - _prior_seconds(
            review["charged_through_measurement"]["seconds"], result.pilot
        )
        if not original.cost_per_second or difference < 0:
            raise ValueError(
                "inclusive host seconds need a positive clock price and the full duration"
            )
        elapsed = difference * _amount(original.cost_per_second)
    total = paid + _amount(extra_cost) + elapsed
    additional = _amount(extra_per_use_cost)
    per_use = _amount(original.per_use_cost) + additional
    panels: Row = {}
    reasons = list(review["reasons"])
    worst: tuple[Fraction, str, str] | None = None
    for panel, controls in review["panels"].items():
        _require(set(controls) == {"baseline", *original.controls}, "missing or extra control")
        rows = panels[panel] = {}
        for label, pair in controls.items():
            effect = _effect(pair, review["metric"], original, paid)
            comparison = pair["comparison"]
            # V1 stores only a display value for worst_gain. Preserve the
            # original case-loss decision even if that value rounded across
            # the cap. Metric lower bounds have exact ratios for replay.
            _require(
                not review["accepted"]
                or (
                    comparison["accepted"] is True
                    and not comparison["violations"]
                    and comparison.get("request_mix", {}).get("accepted", True) is True
                    and all(
                        _bound(row, "lower") >= _units(row["threshold"])
                        for row in comparison["metrics"].values()
                    )
                    and not pair["control_violations"]
                    and pair["projection"]["clears_net"]
                ),
                "a vetoed comparison was accepted",
            )
            projected, net = _project(policy, total, additional, effect)
            rows[label] = {
                **pair,
                "original_projection": pair["projection"],
                "projection": projected,
            }
            if not projected["clears_net"]:
                reasons.append(dict(panel=panel, control=label, reason="scenario-net"))
            entry = (net, panel, label)
            worst = entry if worst is None else min(worst, entry)
    assert worst is not None  # Every bound policy has a nonempty panel and a baseline.
    low, panel, label = worst
    first = panels[panel][label]["projection"]["first_passing_use"]
    body: Row = dict(
        schema="librsi.impact-scenario/v1",
        source_root=review["root"],
        observed_root=review["observed_root"],
        run_id=result.run_id,
        metric=review["metric"],
        direction=review["direction"],
        candidate=review["candidate"],
        baseline=review["baseline"],
        original={
            k: review[k]
            for k in (
                "policy",
                "accepted",
                "reasons",
                "charged_through_measurement",
                "pilot",
                "costs",
                "total_cost",
                "cost_ratios",
            )
            if k in review
        },
        uses=policy.uses,
        value_per_unit=policy.value_per_unit,
        minimum_net=policy.minimum_net,
        host_seconds=host_seconds,
        extra_cost=extra_cost,
        extra_elapsed_cost=_reported(elapsed),
        extra_per_use_cost=extra_per_use_cost,
        per_use_cost=_reported(per_use),
        total_cost=_reported(total),
        panels=panels,
        worst=dict(panel=panel, control=label, lower=_reported(low)),
        first_passing_use=first,
        clears_net=low > _amount(policy.minimum_net),
        accepted=not reasons,
        reasons=reasons,
        deployment_authorized=False,
    )
    amounts = {"total": total, "per_use": per_use, "extra_elapsed": elapsed}
    ratios = {
        k: (v.numerator, v.denominator) for k, v in amounts.items() if _units(_reported(v)) != v
    }
    if ratios:
        body["cost_ratios"] = ratios
    return FrozenMap(dict(body, root=digest(body)))


def reprice_impact(
    result: Result,
    *,
    uses: int | None = None,
    value_per_unit: float | None = None,
    extra_cost: float = 0.0,
    extra_per_use_cost: float = 0.0,
    host_seconds: float | None = None,
) -> FrozenMap | None:
    """Price every original comparison without opening cases or authorizing any change."""
    review = result.verification
    _require(isinstance(review, Mapping), "missing verification data")
    if review.get("schema") not in (_SCHEMA, _WITH_PILOT):
        _require(
            result.disposition != "impact-hold"
            and not {"observed_root", "charged_through_measurement", "panels"}.intersection(review)
            and not (
                result.disposition == "qualified"
                and "verification" in result.evidence.get("seals", {})
            ),
            "missing impact receipt",
        )
        return None
    try:
        return _scenario(result, uses, value_per_unit, extra_cost, extra_per_use_cost, host_seconds)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid impact receipt or scenario") from exc
