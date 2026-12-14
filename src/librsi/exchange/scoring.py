"""Conservative, inspectable triage for development trials. No adoption authority."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from fractions import Fraction

from ..discovery.records import subset
from .contracts import (
    BASES,
    MAX_REPORTS,
    STAGES,
    TERMS,
    Evidence,
    Record,
    Release,
    Workload,
    identifier,
    integer,
    nested,
    number,
    one_of,
    symbol,
    timestamp,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Profile(Record):
    """Local constraints and scenario values in USD, metric units and milliseconds.

    Empty allow-lists authorize nothing. These values stay on the host unless a
    user explicitly requests a what-if calculation on a trusted server.
    """

    workload: Workload
    stage: str
    methods: tuple[str, ...]
    publishers: tuple[str, ...]
    terms: tuple[str, ...]
    uses: int
    value_per_unit: float
    trial_cost: float
    min_gain: float = 0.0
    min_groups: int = 30
    min_replications: int = 0
    max_extra_cost: float = 0.0
    max_latency_ms: float = 0.0
    max_age_days: int = 90
    bases: tuple[str, ...] = ("recorded",)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workload", nested(Workload, self.workload))
        one_of(self.stage, STAGES)
        for name in ("methods", "publishers", "terms", "bases"):
            items = getattr(self, name)
            if not isinstance(items, (tuple, list)) or len(items) > 128:
                raise ValueError("expected a bounded list of allowed names")
            for item in items:
                if name == "methods":
                    symbol(item)
                elif name == "publishers":
                    identifier(item)
                else:
                    one_of(item, TERMS if name == "terms" else BASES)
            if len(set(items)) != len(items):
                raise ValueError("duplicate permission")
            object.__setattr__(self, name, tuple(sorted(items)))
        integer(self.uses, 1, 10**12)
        integer(self.min_groups, 1)
        integer(self.min_replications, 0, MAX_REPORTS)
        integer(self.max_age_days, 1, 3650)
        for key in ("value_per_unit", "trial_cost", "min_gain"):
            object.__setattr__(self, key, number(getattr(self, key), 0))
        for key in ("max_extra_cost", "max_latency_ms"):
            object.__setattr__(self, key, number(getattr(self, key)))


@dataclass(frozen=True, slots=True)
class Estimate(Record):
    source: str
    basis: str
    groups: int
    mean: float
    lower: float
    upper: float
    failures: int
    breaches: int
    cost: float
    extra_cost: float
    latency_ms: float


@dataclass(frozen=True, slots=True)
class Assessment(Record):
    root: str
    decision: str
    reasons: tuple[str, ...]
    estimates: tuple[Estimate, ...]
    lower: float
    upper: float
    conservative_net: float | None
    break_even_uses: int | None
    external_reports: int
    internal_reports: int
    publisher: str
    name: str
    version: int
    method: str
    destination: str


def interval(results: Evidence, span: float, comparisons: int = 1) -> tuple[float, float]:
    """Two-sided 95% Hoeffding bound with Bonferroni correction across included studies.

    A paired delta lies in [-span, span]. One independent, equally weighted
    observation per group is assumed. Reported systematic uncertainty widens
    the interval. A failed or unmeasured group always blocks use.
    """
    span = number(span, 1e-12)
    integer(comparisons, 1, MAX_REPORTS + 2)
    if abs(results.gain) > span or results.uncertainty > span:
        raise ValueError("evidence exceeds the stated range")
    if not results.groups:
        return -span, span
    radius = span * math.sqrt(2 * math.log(40 * comparisons) / results.groups)
    radius += results.uncertainty
    return max(-span, results.gain - radius), min(span, results.gain + radius)


def _mismatches(release: Release, profile: Profile) -> list[str]:
    package = release.package
    required = package.workload
    actual = profile.workload
    mismatches = [
        key
        for key in (
            "family",
            "metric",
            "unit",
            "direction",
            "minimum",
            "maximum",
            "definition",
            "baseline",
        )
        if getattr(required, key) != getattr(actual, key)
    ]
    for name in ("features", "dependencies"):
        if not subset(getattr(required, name), getattr(actual, name)):
            mismatches.append(name)
    for key, matches in (
        ("stage", package.stage == profile.stage),
        ("method", package.method in profile.methods),
        ("publisher", release.publisher in profile.publishers),
        (
            "terms",
            package.terms in profile.terms
            and all(r.terms is None or r.terms in profile.terms for r in release.replications),
        ),
    ):
        if not matches:
            mismatches.append(key)
    return mismatches


def assess(
    release: Release, profile: Profile, *, local: Evidence | None = None, now: int | None = None
) -> Assessment:
    """A pessimistic envelope, never a pooled vote or a causal transfer promise.

    A local comparison must be on fresh, disjoint development groups. This
    function is pure given the clock. It cannot grant permission or fund a trial.
    """
    now = timestamp(int(time.time()) if now is None else now)
    package = release.package
    mismatch = _mismatches(release, profile)
    reasons = list(mismatch)
    if release.state != "published":
        reasons.append("unpublished")
    if now >= package.expires_at or any(
        r.expires_at is not None and now >= r.expires_at for r in release.replications
    ):
        reasons.append("expired")
    if now < release.submitted_at or any(now < r.submitted_at for r in release.replications):
        reasons.append("future_submission")
    if release.retracted:
        reasons.append("retracted_report")
    if release.external_reports < profile.min_replications:
        reasons.append("replications")
    studies = [(release.publisher, package.evidence)]
    studies.extend((item.actor, item.evidence) for item in release.replications)
    if local is not None:
        local.check(package.workload)
        if local.cohort in {result.cohort for _, result in studies}:
            reasons.append("reused_cohort")
        if local.measured_at < release.submitted_at:
            reasons.append("prior_local_result")
        studies.append(("local", local))

    estimates = []
    for source, results in studies:
        lower, upper = interval(results, package.workload.span, len(studies))
        estimates.append(
            Estimate(
                source,
                results.basis,
                results.groups,
                results.gain,
                lower,
                upper,
                results.failures,
                results.breaches,
                results.cost,
                results.extra_cost,
                results.latency_ms,
            )
        )
        if results.basis not in profile.bases:
            reasons.append("basis")
        if not 0 <= now - results.measured_at <= profile.max_age_days * 86400:
            reasons.append("age")
        if results.groups < profile.min_groups:
            reasons.append("groups")
        if results.failures:
            reasons.append("failures")
        if results.breaches:
            reasons.append("breaches")
        if results.gain <= 0:
            reasons.append("nonpositive_gain")
        if lower <= profile.min_gain:
            reasons.append("gain_bound")
        if results.extra_cost > profile.max_extra_cost:
            reasons.append("operating_cost")
        if results.latency_ms > profile.max_latency_ms:
            reasons.append("latency")
    if local and local.cost > profile.trial_cost:
        reasons.append("trial_overrun")
    floor = min(e.lower for e in estimates)
    ceiling = max(e.upper for e in estimates)
    net = None
    break_even = None
    if not mismatch:
        # A nominal decimal tie (3 × $0.10 == $0.30) grants no authority.
        unit_margin = Fraction(str(floor)) * Fraction(str(profile.value_per_unit)) - Fraction(
            str(max(e.extra_cost for e in estimates))
        )
        trial_cost = Fraction(str(profile.trial_cost))
        net = float(unit_margin * profile.uses - trial_cost)
        if unit_margin > 0:
            break_even = max(1, math.ceil(trial_cost / unit_margin))
        if net <= 0:
            reasons.append("net_value")
    decision = (
        "incompatible" if mismatch else "hold" if reasons else "eligible" if local else "trial"
    )
    return Assessment(
        release.root,
        decision,
        tuple(dict.fromkeys(reasons)),
        tuple(estimates),
        floor,
        ceiling,
        net,
        break_even,
        release.external_reports,
        len(release.replications) - release.external_reports,
        release.publisher,
        package.name,
        package.version,
        package.method,
        package.destination,
    )
