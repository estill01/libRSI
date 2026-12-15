"""Explicitly projected, read-only views of economic decisions and native results."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from .activity import _outer_calls
from .study import Recommendation

if TYPE_CHECKING:
    from .priorities import TrialDecision


# Never forward a component, metric, reason from a provider, panel label,
# request, configuration, operation version or exception as display text.
_DECISIONS = frozenset(
    [
        "selected",
        "alternative",
        "held",
        "unavailable",
        "call-limit",
        "insufficient-coverage",
        "no-supported-signal",
        "not-permitted",
        "outside-target",
        "incomplete-capture",
        "dropped-observations",
        "unsupported-horizon",
        "unpriced-overhead",
        "no-comparable-timing",
        "unbounded-horizon",
        "unfunded",
        "low-value",
        "stagnation",
        "insufficient-reference",
        "reference-hold",
        "no-observations",
        "insufficient-groups",
        "conflicting-answers",
        "blocked",
        "invalid-baseline",
        "pilot-failed",
    ]
)
_IMPACT = frozenset(
    ("invalid-control", "request-mix", "constraint", "insufficient-effect", "case-loss", "net")
)


def _numbers(row: FrozenMap, *fields: str) -> dict[str, int | float | None]:
    return {
        field: value if type(value := row.get(field)) in (float, int) else None for field in fields
    }


def _unit(name: str) -> str:
    return name if name in ("work", "elapsed_ns") else "custom"


def _usage(row: FrozenMap) -> dict[str, int | float | None]:
    return _numbers(
        row,
        "compute_units",
        "cost_usd",
        "model_calls",
        "evaluations",
        "seconds",
        "tokens",
        "memory_mb",
    )


def _comparison(row: FrozenMap, primary: str) -> dict[str, Any]:
    return dict(
        accepted=row["accepted"],
        violations=len(row["violations"]),
        **_numbers(
            row["metrics"][primary],
            "n",
            "baseline",
            "candidate",
            "mean",
            "lower",
            "upper",
            "threshold",
            "alpha",
            "wins",
            "losses",
            "ties",
        ),
    )


def _impact(impact: FrozenMap, primary: str) -> dict[str, Any]:
    comparisons = []
    policy = impact["policy"]
    controls = {"baseline": 0, **{name: i for i, name in enumerate(policy["controls"], 1)}}
    for i, (panel, pairs) in enumerate(impact["panels"].items(), 1):
        for name, pair in pairs.items():
            price = pair["projection"]
            reasons = [
                reason["reason"] if reason["reason"] in _IMPACT else "other"
                for reason in impact["reasons"]
                if reason["panel"] == panel and reason["control"] == name
            ]
            comparisons.append(
                dict(
                    panel=i,
                    control=controls[name],
                    reasons=reasons,
                    control_violations=len(pair["control_violations"]),
                    worst_gain=pair["worst_gain"],
                    **_comparison(pair["comparison"], primary),
                    **_numbers(price, "uses", "net", "first_passing_use"),
                    net_lower=price["lower"],
                    net_upper=price["upper"],
                    clears_net=price["clears_net"],
                )
            )
    return dict(
        accepted=impact["accepted"],
        total_cost=impact["total_cost"],
        cost_source="native-usage-at-host-rates",
        **_numbers(
            policy,
            "setup_cost",
            "compute_unit_cost",
            "cost_per_second",
            "value_per_unit",
            "per_use_cost",
            "minimum_net",
            "max_case_loss",
        ),
        comparisons=comparisons,
    )


def _result(result: Recommendation) -> dict[str, Any]:
    goal = result.plan["objective"]
    primary = goal["priorities"][0]
    qualification = result.result.improvements.get("qualification")
    impact = result.impact
    return dict(
        result_root=digest(result.result.to_dict()),
        recommended=result.config is not None,
        primary=_unit(primary),
        direction="minimize" if primary in goal["minimize"] else "maximize",
        constraints=len(goal["constraints"]),
        qualification=_comparison(qualification, primary) if qualification else None,
        usage=_usage(result.result.resource_usage),
        impact=_impact(impact, primary) if impact else None,
        scope="recommendation-only",
        realized_impact=None,
    )


def _pricing(price: FrozenMap) -> dict[str, Any]:
    """Project every operand of the capture quote without timing identities."""
    timing = price["timing"]
    return dict(
        **_numbers(
            price,
            "observed_ns",
            "observed_calls",
            "call_floor_ns",
            "estimated_call_ns",
            "callback_ns",
            "execution_ns",
            "setup_ns",
            "overhead_ns",
            "serving_ns",
            "captured_groups",
            "forecast_uses",
            "verification_uses",
            "minimum_net_ns",
        ),
        forecast_unit="group" if price["forecast_unit"] == "group" else "outer-call",
        setup_covered=price["setup_covered"],
        declared_execution_ns=price["declared_ns"] - price["setup_ns"],
        timing_floor_ns=timing["floor_ns"],
        timing_required=timing["required"],
        matched_timings=len(timing["matched"]),
    )


def _candidate(ordinal: int, row: FrozenMap) -> dict[str, Any]:
    observed = row.get("observed")
    reference = row.get("reference_observed")
    splits = row.get("splits")
    signal = row.get("signal")
    forecast = row.get("expected_net", row.get("screened_net"))
    capture = row.get("capture")
    price = row.get("pricing")
    return dict(
        ordinal=ordinal,
        decision=row["decision"] if row["decision"] in _DECISIONS else "other",
        reference_reason=(
            row["reference_reason"] if row.get("reference_reason") in _DECISIONS else None
        ),
        permitted=row.get("permitted"),
        primary=_unit(row["primary"]) if "primary" in row else None,
        direction=(("minimize" if row["minimize"] else "maximize") if "minimize" in row else None),
        source=row.get("source") if row.get("source") in ("operation", "callable") else None,
        search=row["search"] if row.get("search") in ("grid", "adaptive") else "other",
        splits=(
            _numbers(splits, "development", "qualification", "verification") if splits else None
        ),
        signal=signal if signal in ("work", "time", "tail", "errors") else None,
        calls=_outer_calls(observed) if observed else None,
        reference_calls=_outer_calls(reference) if reference else None,
        **_numbers(observed or FrozenMap(), "work", "elapsed_ns", "failed", "p95_floor_ns"),
        **_numbers(
            row,
            "activity_rank",
            "constraints",
            "registered_strategies",
            "share",
            "signal_total",
            "next_cost",
            "maximum_calls",
            "future_uses",
            "remaining_gain_per_use",
            "marginal_gain_per_use",
            "reference_future_uses",
            "reference_net",
            "historical_cost",
            "depth",
            "dropped",
        ),
        expected_net=forecast,
        ranking_net=row.get("ranking_net", forecast)
        if row["decision"] != "insufficient-reference"
        else None,
        prior_returns=len(row.get("returns", ())),
        measured_cap=row.get("measured_cap"),
        capture=(
            _numbers(capture["counts"], "accepted", "groups", "dropped", "overrides", "unsupported")
            if capture
            else None
        ),
        pricing=_pricing(price) if price else None,
    )


def summarize(decision: TrialDecision) -> FrozenMap:
    """Read the selected attempt once. Never relabel another dispatch's evidence."""
    root = decision._validate()
    report = decision.report
    plan = decision.investigation
    state, result = "held", None
    application_calls = None
    if plan is not None:
        attempt = plan.trial._attempt
        with attempt.gate:
            if attempt.decision == root:
                result = attempt.result
                application_calls = attempt.application_calls
            if attempt.cancelled.is_set():
                state = "cancelled"
            elif attempt.sampling or (attempt.started and attempt.decision != root):
                state = "unavailable"
            elif result is not None:
                state = "completed"
            elif attempt.interrupted:
                state = "interrupted"
            else:
                state = "running" if attempt.started else "selected"
    policy = report.get("policy", FrozenMap())
    ordinals = {name: i for i, name in enumerate(report["trials"], 1)}
    pilot = "pilot_quote" in report
    source = (
        "pilot-screen"
        if pilot
        else (
            "host-estimate"
            if report["schema"] == "librsi.trial-decision/v1"
            else "measured-estimate"
        )
    )
    body = dict(
        schema="librsi.opportunity-summary/v1",
        decision_root=root,
        mode="explicit" if report.get("target") is not None else "autonomous",
        state=state,
        application_calls=application_calls,
        target=ordinals.get(report.get("target")),
        selected=ordinals.get(report["selected"]),
        unit=_unit(report["unit"]),
        cost_source=source,
        scope="local-comparison",
        revision_guard=report.get("revision_root") is not None,
        permit_list=report.get("permit_list", False),
        paired_windows="reference_root" in report,
        **_numbers(
            report,
            "available",
            "maximum_calls",
            "minimum_calls",
            "time_coverage",
            "reference_time_coverage",
            "minimum_time_coverage",
            "pilot_quote",
        ),
        **_numbers(policy, "minimum_net", "periods", "initial_fraction", "depth_discount"),
        candidates=[_candidate(index, report["trials"][name]) for name, index in ordinals.items()],
        pilot_usage=_usage(report["resource_usage"]) if pilot else None,
        result=_result(result) if result is not None else None,
        deployment_authorized=False,
    )
    return FrozenMap({**body, "root": digest(body)})
