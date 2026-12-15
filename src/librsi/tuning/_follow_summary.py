"""Project one trusted trial's subsequent evidence without serving its advice."""

from __future__ import annotations

from typing import Any

from ..identity import FrozenMap, digest
from ..resources import Cancelled
from ._follow_journal import _checked, _terminal
from ._follow_verify import verify_followup
from ._opportunity_summary import _IMPACT, _comparison, _numbers, _result, _usage
from .accounting import PricedAdvice, _account
from .followup import FollowUp
from .study import Recommendation

type Row = dict[str, Any]
_MAX_COMPARISONS = 4096


def source(review: FollowUp | PricedAdvice) -> tuple[str, Recommendation]:
    """Resolve the dispatch that actually ran, never just a matching candidate."""
    check = review._follow if isinstance(review, PricedAdvice) else review
    if not isinstance(check, FollowUp):
        raise TypeError("supply the host's FollowUp or PricedAdvice")
    attempt = check._trial._attempt
    with attempt.gate:
        if not attempt.result or not attempt.decision or attempt.result.config is None:
            raise ValueError("a follow-up requires a selected trial with a recommendation")
        return attempt.decision, attempt.result


def _freshness(check: FollowUp, state: str) -> str:
    """Explicit publication can check host guards. It never grants future use."""
    if check._state.cancelled.is_set() or check._trial._attempt.cancelled.is_set():
        return "cancelled"
    if state != "completed":
        return "not-checked"
    try:
        check._fresh()
    except Cancelled:
        return "cancelled"
    except PermissionError:
        return "denied"
    except ValueError:
        return "stale"
    except Exception:
        return "unconfirmed"
    return "checked-at-capture"


def _verify(
    check: FollowUp,
    original: Recommendation,
    plan: FrozenMap,
    report: FrozenMap,
    price: FrozenMap | None,
) -> str:
    with check._state.gate:
        local = check._state.result
        elapsed = check._state.measured_ns
    if local is not None and digest(local) != digest(report):
        raise ValueError("follow-up differs from the completed handle")
    retained = plan["retain_measurements"]
    if retained:
        verify_followup(
            original.result,
            plan,
            report,
            expected_root=local["root"] if local is not None else None,
        )
    elif local is None:
        raise ValueError("an unretained result needs the completed host handle")
    if price is not None:
        seconds = price["followup_seconds"]
        if local is None or (
            elapsed is not None
            and plan["policy"]["cost_per_second"]
            and (seconds is None or seconds < elapsed / 1e9)
        ):
            raise ValueError("missing completed handle or inclusive follow-up time")
        # Use the native accounting operation even after advice is withdrawn.
        # The saved journal contains neither this clock nor these extra costs.
        restored = _account(plan, report, seconds, price["extra_cost"], price["extra_per_use_cost"])
        if digest(restored) != digest(price):
            raise ValueError("the final price differs from the bound follow-up")
    return "recomputed" if retained else "native-only"


def _projection(row: FrozenMap) -> Row:
    return dict(
        **_numbers(row, "uses", "net", "lower", "upper", "first_passing_use"),
        clears_net=row["clears_net"],
    )


def _comparisons(
    plan: FrozenMap, report: FrozenMap, price: FrozenMap | None
) -> tuple[list[Row], Row | None]:
    # Inherited controls retain the same ordinals as the original opportunity.
    # Extra settings and functions remain distinct even on a numerical tie.
    labels = ["baseline", *plan["policy"]["controls"]]
    prior = set(labels) if plan["price_source"] == "impact" else set()
    labels.extend(name for name in plan["controls"] if name not in labels)
    ids = {name: index for index, name in enumerate(labels)}
    reasons: dict[tuple[str, str], list[str]] = {}
    for reason in (price or report)["reasons"]:
        code = reason["reason"]
        reasons.setdefault((reason["panel"], reason["control"]), []).append(
            code if code in _IMPACT or code == "additional-cost" else "other"
        )
    rows, panels = [], {}
    for index, (panel, controls) in enumerate(report["panels"].items(), 1):
        panels[panel] = index
        for label in labels:
            item = controls[label]
            kind = plan["controls"][label]["kind"]
            if kind not in ("original", "setting", "function"):
                raise ValueError("unknown comparator")
            if kind == "original" and label not in prior:
                # A first price policy supplied at follow-up can also add
                # fixed settings. Those were never original impact controls.
                kind = "setting"
            rows.append(
                dict(
                    panel=index,
                    control=ids[label],
                    kind="baseline" if label == "baseline" else kind,
                    original_control=ids[label] if label in prior else None,
                    **_comparison(item["comparison"], report["metric"]),
                    control_violations=len(item["control_violations"]),
                    worst_gain=item["worst_gain"],
                    reasons=reasons.get((panel, label), []),
                    projection=_projection(item["projection"]),
                    priced=_projection(price["panels"][panel][label]["projection"])
                    if price
                    else None,
                )
            )
    if not price:
        return rows, None
    worst = price["worst"]
    account = dict(
        **_numbers(
            price,
            "total_cost",
            "extra_cost",
            "extra_per_use_cost",
            "extra_elapsed_cost",
            "charged_seconds",
            "followup_seconds",
            "first_passing_use",
        ),
        accepted=price["accepted"],
        worst=dict(
            panel=panels[worst["panel"]], control=ids[worst["control"]], lower=worst["lower"]
        ),
    )
    return rows, account


def summarize(review: FollowUp | PricedAdvice) -> Row:
    """Validate the host-held records and expose aggregates with no application labels."""
    decision, original = source(review)
    check = review._follow if isinstance(review, PricedAdvice) else review
    price = review.report if isinstance(review, PricedAdvice) else None
    plan = check.plan
    _checked(plan, "plan")
    record = check._trial.followup_record()
    if (
        record is None
        or digest(record["plan"]) != digest(plan)
        or plan["source_plan"] != digest(original.plan)
        or plan["source_root"] != digest(original.result.to_dict())
        or plan["run_id"] != original.result.run_id
        or digest(plan["candidate"]) != digest(original.config)
        or digest(plan["baseline"]) != digest(original.fallback)
        or plan["deployment_authorized"] is not False
    ):
        raise ValueError("no matching native follow-up reservation")
    state, report = record["state"], record["report"]
    policy = plan["policy"]
    if len(policy["panels"]) * len(plan["controls"]) > _MAX_COMPARISONS:
        raise ValueError("too many comparisons for a local aggregate")
    if state != "pending" or report is not None:
        _terminal(plan, report, state)
    if price and state != "completed":
        raise ValueError("only completed follow-ups can be priced")
    verification = "incomplete"
    rows: list[Row] = []
    account: Row | None = None
    if state == "completed":
        verification = _verify(check, original, plan, report, price)
        rows, account = _comparisons(plan, report, price)
    source_result = _result(original)
    impact = source_result["impact"]
    costs = report["costs"] if state == "completed" else FrozenMap()
    freshness = _freshness(check, state)
    if state == "pending":
        reason = "pending"
    elif state == "aborted":
        reason = report["reason"] if report["reason"] in ("cancelled", "budget") else "interrupted"
    elif freshness != "checked-at-capture":
        reason = freshness
    elif not report["accepted"] or (account and not account["accepted"]):
        reason = "hold"
    else:
        reason = "supported" if account else "unpriced"
    return dict(
        decision_root=decision,
        source_root=plan["source_root"],
        source_plan=plan["source_plan"],
        original_root=digest(source_result),
        plan_root=plan["root"],
        report_root=report["root"] if report else None,
        account_root=price["root"] if price else None,
        state=state,
        mode=plan["mode"],
        reason=reason,
        freshness=freshness,
        verification=verification,
        censored=state != "completed",
        original=dict(
            primary=source_result["primary"],
            direction=source_result["direction"],
            usage=source_result["usage"],
            qualification=source_result["qualification"],
            total_cost=impact["total_cost"] if impact else None,
            worst=min(impact["comparisons"], key=lambda row: row["net_lower"]) if impact else None,
        ),
        followup=dict(
            **_numbers(
                plan,
                "requests",
                "groups",
                "maximum_calls",
                "evaluations",
                "prior_cost",
                "repeats",
                "regression_cases",
                "extra_cost",
                "host_seconds",
            ),
            **_numbers(
                policy,
                "uses",
                "value_per_unit",
                "compute_unit_cost",
                "cost_per_second",
                "setup_cost",
                "per_use_cost",
                "minimum_net",
                "max_case_loss",
            ),
            **_numbers(report or FrozenMap(), "lookups", "advice_ns"),
            usage=_usage(report["resource_usage"]) if report else None,
            additional_cost=costs.get("additional"),
            total_cost=costs.get("total"),
            accepted=report["accepted"] if report else None,
        ),
        account=account,
        comparison_count=len(rows),
        comparisons=rows,
        realized_impact=None,
        deployment_authorized=False,
    )
