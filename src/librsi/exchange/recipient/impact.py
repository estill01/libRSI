"""Effect measurements from fresh local pairs. Raw rows are never journaled."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from fractions import Fraction

from ...sessions.inputs import Case, Cohort
from ..contracts import (
    Evidence,
    Record,
    Release,
    Row,
    bounded_mean,
    cohort_root,
    fingerprint,
    nested,
)
from ..scoring import Profile, assess
from .choices import Decision, Policy, _amount, _best_ceiling, _bounds, _value


@dataclass(frozen=True, slots=True, kw_only=True)
class Stratum(Record):
    stratum: str
    attempted: int
    groups: int
    gain: float | None
    lower: float
    upper: float
    passed: bool
    cohort: str | None = None

    def __post_init__(self) -> None:
        if self.cohort is not None:
            fingerprint(self.cohort)

    def to_dict(self) -> Row:
        # Preserve historical receipts without fabricating a membership digest.
        row = Record.to_dict(self)
        if self.cohort is None:
            del row["cohort"]
        return row


@dataclass(frozen=True, slots=True, kw_only=True)
class Impact(Record):
    """One paired study. A dollar valuation of metric units remains an assumption."""

    phase: str
    status: str
    reasons: tuple[str, ...]
    metric: str
    unit: str
    forecast_gain: float
    observed: Evidence
    gain_error: float | None
    lower: float
    upper: float
    strata: tuple[Stratum, ...]
    paired_operating_savings_usd: float | None
    paired_value_usd: float | None
    forecast_net_usd: float
    conditional_net_usd: float | None
    comparator: str | None = None
    local_upper_usd: float | None = None
    increment_lower_usd: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "observed", nested(Evidence, self.observed))
        object.__setattr__(self, "strata", tuple(nested(Stratum, row) for row in self.strata))
        object.__setattr__(self, "reasons", tuple(self.reasons))


class Pairs:
    """Apply registered guards to the same complete pairs used in the aggregate."""

    def __init__(self, panel: Cohort, policy: Policy):
        groups: dict[str, list[str]] = {g.stratum: [] for g in policy.protections}
        for case in panel.cases:
            if case.stratum in groups:
                groups[case.stratum].append(case.group)
        self.counts = {key: len(ids) for key, ids in groups.items()}
        if any(self.counts[g.stratum] < g.min_groups for g in policy.protections):
            raise ValueError("insufficient prespecified groups for a protected stratum")
        self.cohorts = {key: cohort_root(ids) for key, ids in groups.items()}
        self.policy = policy
        self.effects: dict[str, list[float]] = {g.stratum: [] for g in policy.protections}
        self.groups = 0

    def add(self, case: Case, gain: float) -> None:
        self.groups += 1
        if case.stratum in self.effects:
            self.effects[case.stratum].append(gain)

    def results(self, span: float, reports: int) -> tuple[Stratum, ...]:
        results = []
        for guard in self.policy.protections:
            key = guard.stratum
            effects = self.effects[key]
            n = len(effects)
            gain = bounded_mean(math.fsum(effects), n, span)
            low, high = _bounds(gain, n, span, self.policy, reports)
            results.append(
                Stratum(
                    stratum=key,
                    cohort=self.cohorts[key],
                    attempted=self.counts[key],
                    groups=n,
                    gain=gain if n else None,
                    lower=low,
                    upper=high,
                    passed=n == self.counts[key] and low >= guard.floor,
                )
            )
        return tuple(results)


def _contrast(
    profile: Profile,
    decision: Decision,
    policy: Policy,
    sample: Evidence,
    low: float,
    trial: Impact | None,
) -> tuple[Fraction, str, Fraction]:
    """Qualify using opposite simultaneous bounds, never two downside estimates."""
    choice = decision.chosen
    assert choice.lower is not None and choice.operating_delta_usd is not None
    extra = max(sample.extra_cost, choice.operating_delta_usd)
    floor = min(low, choice.lower)
    if trial:
        extra = max(extra, trial.observed.extra_cost)
        floor = min(floor, trial.lower)
    total = (
        _amount(profile.trial_cost)
        + _amount(choice.access_usd)
        + _amount(choice.setup_usd)
        + policy.max_monitors * _amount(policy.monitor_cost_usd)
    )
    method, ceiling = _best_ceiling(profile, decision)
    return _value(profile, floor, extra) - total, method, ceiling


def summarize(
    profile: Profile,
    decision: Decision,
    release: Release,
    pairs: Pairs,
    sample: Evidence,
    now: int,
    *,
    trial: Impact | None,
    reasons: list[str],
) -> Impact:
    """Keep source, trial and follow-up effects separate, including adverse results."""
    policy = pairs.policy
    reports = 1 + len(release.replications)
    sample.check(profile.workload)
    # v1 checks each study against its own precommitted evaluation cost. The
    # all-in calculation below accounts for *every* reserved measurement once.
    settings = replace(profile, trial_cost=policy.monitor_cost_usd) if trial else profile
    reasons.extend(assess(release, settings, local=sample, now=now).reasons)
    span = profile.workload.span
    strata = pairs.results(span, reports)
    reasons.extend("stratum:" + s.stratum for s in strata if not s.passed)
    low, high = _bounds(sample.gain, sample.groups, span, policy, reports, sample.uncertainty)
    if low <= profile.min_gain:
        reasons.append("gain_bound")
    if trial and high < trial.lower:
        reasons.append("adverse_drift")

    choice = decision.chosen
    assert choice.gain is not None
    conditional, comparator, ceiling = _contrast(profile, decision, policy, sample, low, trial)
    increment = conditional - ceiling
    if increment <= _amount(policy.min_increment_usd):
        reasons.append("increment")
    # Incomplete comparisons remain recorded but carry no aggregate value claim.
    complete = not sample.failures and sample.groups > 0
    savings = -sample.groups * sample.extra_cost
    value = savings + sample.groups * sample.gain * profile.value_per_unit
    success, failure = ("retain", "withdraw") if trial else ("eligible", "hold")
    return Impact(
        phase="monitor" if trial else "trial",
        status=failure if reasons else success,
        reasons=tuple(dict.fromkeys(reasons)),
        metric=profile.workload.metric,
        unit=profile.workload.unit,
        forecast_gain=choice.gain,
        observed=sample,
        gain_error=sample.gain - choice.gain if complete else None,
        lower=low,
        upper=high,
        strata=strata,
        paired_operating_savings_usd=savings if complete else None,
        paired_value_usd=value if complete else None,
        forecast_net_usd=decision.net_usd,
        conditional_net_usd=float(conditional) if complete else None,
        comparator=comparator,
        local_upper_usd=float(ceiling),
        increment_lower_usd=float(increment) if complete else None,
    )
