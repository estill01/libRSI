"""Reconcile later advice with an inclusive host clock, preserving every prior hold."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from ..autonomous import ImpactPolicy, Result
from ..autonomous.impact import _amount
from ..autonomous.scenario import _effect, _exact, _project
from ..identity import FrozenMap, digest
from ..objectives import _reported, _units
from ._cases import Case
from ._follow_verify import verify_followup
from .followup import FollowUp

__all__ = ["PricedAdvice", "account_followup"]


def _account(
    plan: FrozenMap, report: FrozenMap, seconds: float | None, extra: float, per_use: float
) -> FrozenMap:
    """Only for a live result or an independently verified set of observations."""
    terms = dict(plan["policy"])
    terms.pop("schema")
    policy = ImpactPolicy(**terms)
    charged = _exact(report["costs"]["total"], report["cost_ratios"], "total")
    measured = report["resource_usage"]["seconds"]
    if seconds is None:
        if policy.cost_per_second:
            raise ValueError("supply the original inclusive followup_seconds for a saved result")
        elapsed = Fraction()
    else:
        difference = _amount(seconds) - _amount(measured)
        if difference < 0 or not policy.cost_per_second:
            raise ValueError("include the full follow-up time at a positive clock price")
        elapsed = difference * _amount(policy.cost_per_second)
    total = charged + elapsed + _amount(extra)
    marginal = _amount(per_use)
    reasons = list(report["reasons"])
    panels: dict[str, Any] = {}
    worst: tuple[Fraction, str, str] | None = None
    for panel, controls in report["panels"].items():
        rows = panels[panel] = {}
        for label, pair in controls.items():
            effect = _effect(pair, report["metric"], policy, charged)
            new, lower = _project(policy, total, marginal, effect)
            rows[label] = dict(original_projection=pair["projection"], projection=new)
            if pair["projection"]["clears_net"] and not new["clears_net"]:
                reasons.append(dict(panel=panel, control=label, reason="additional-cost"))
            entry = (lower, panel, label)
            worst = entry if worst is None else min(worst, entry)
    if worst is None or report["accepted"] is not (not report["reasons"]):
        raise ValueError("missing or inconsistent follow-up decision")
    low, panel, label = worst
    positive = low > _amount(policy.minimum_net)
    amounts = {"total": total, "original": charged, "extra_elapsed": elapsed}
    body = dict(
        schema="librsi.followup-account/v1",
        run_id=plan["run_id"],
        source_root=plan["source_root"],
        plan_root=plan["root"],
        report_root=report["root"],
        observed_root=report["observed_root"],
        original_accepted=report["accepted"],
        active=report["active"],
        candidate=plan["candidate"],
        metric=report["metric"],
        original_cost=_reported(charged),
        charged_seconds=measured,
        followup_seconds=seconds,
        extra_elapsed_cost=_reported(elapsed),
        extra_cost=extra,
        extra_per_use_cost=per_use,
        total_cost=_reported(total),
        cost_ratios={
            k: (v.numerator, v.denominator) for k, v in amounts.items() if _units(_reported(v)) != v
        },
        panels=panels,
        worst=dict(panel=panel, control=label, lower=_reported(low)),
        first_passing_use=panels[panel][label]["projection"]["first_passing_use"],
        clears_net=positive,
        accepted=bool(positive and not reasons),
        reasons=reasons,
        deployment_authorized=False,
    )
    return FrozenMap({**body, "root": digest(body)})


def account_followup(
    source: Result,
    plan: Mapping[str, Any],
    report: Mapping[str, Any],
    *,
    followup_seconds: float | None = None,
    extra_cost: float = 0.0,
    extra_per_use_cost: float = 0.0,
    expected_root: str | None = None,
) -> FrozenMap:
    """Verify a retained review, then recompute its margins without application access.

    Supply the time for the later comparison, including planning and closing
    work. Exclude the earlier experiment and work priced in the plan's
    extra_cost. The measurement charge is already part of this duration.
    Keep the trusted report root and host time independently.
    """
    frozen_plan, frozen_report = FrozenMap(plan), FrozenMap(report)
    verify_followup(source, frozen_plan, frozen_report, expected_root=expected_root)
    return _account(frozen_plan, frozen_report, followup_seconds, extra_cost, extra_per_use_cost)


@dataclass(frozen=True, slots=True, repr=False, init=False)
class PricedAdvice:
    """Use the same advisory path only when the broader cost check also passed."""

    _follow: FollowUp
    report: FrozenMap

    def __init__(
        self,
        check: FollowUp,
        *,
        followup_seconds: float | None = None,
        extra_cost: float = 0.0,
        extra_per_use_cost: float = 0.0,
    ) -> None:
        check._fresh()
        with check._state.gate:
            prior = check._state.result
            elapsed = check._state.measured_ns
        if prior is None:
            raise RuntimeError("complete the follow-up first")
        if elapsed is not None and check._design.policy.cost_per_second:
            local = elapsed / 1_000_000_000
            if followup_seconds is None:
                followup_seconds = local
            elif _amount(followup_seconds) < _amount(local):
                raise ValueError("followup_seconds omits observed planning or execution time")
        outcome = _account(check.plan, prior, followup_seconds, extra_cost, extra_per_use_cost)
        check._fresh()
        object.__setattr__(self, "_follow", check)
        object.__setattr__(self, "report", outcome)

    def fixed_setting(self) -> FrozenMap:
        """Recheck and retrieve the single fixed setting after all charged work."""
        setting = self._follow.fixed_setting()
        return setting if self.report["accepted"] else self._follow.plan["baseline"]

    def choice_for(self, /, *args: Any, **kwargs: Any) -> FrozenMap:
        """Resolve one checked request, retaining the incumbent if costs exceed value."""
        setting = self._follow.choice_for(*args, **kwargs)
        return setting if self.report["accepted"] else self._follow._trial._source.raw.initial

    def choices_for(self, cases: Sequence[Case], /) -> tuple[FrozenMap, ...]:
        """Resolve a checked batch on the same basis as the original comparison."""
        settings = self._follow.choices_for(cases)
        if self.report["accepted"]:
            return settings
        return (self._follow._trial._source.raw.initial,) * len(settings)
