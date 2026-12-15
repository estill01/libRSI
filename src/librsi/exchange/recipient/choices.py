"""Compare a bounded slate of independent local and shared proposals before dispatch.

This is a recipient-side scenario calculation. Only a fresh local trial can
qualify a method. The portable gate can rule a candidate out, never qualify it.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from ...identity import FrozenMap, digest, thaw
from ..contracts import (
    DESTINATION,
    Evidence,
    Record,
    Release,
    Workload,
    fingerprint,
    integer,
    nested,
    number,
    symbol,
    timestamp,
)
from ..portable import Fact, Knowledge, evaluate
from ..scoring import Profile, assess


@dataclass(frozen=True, slots=True, kw_only=True)
class Protection(Record):
    """Minimum lower confidence bound required in an independently labeled stratum."""

    stratum: str
    min_groups: int
    floor: float

    def __post_init__(self) -> None:
        symbol(self.stratum)
        integer(self.min_groups, 1)
        number(self.floor)


@dataclass(frozen=True, slots=True, kw_only=True)
class Policy(Record):
    """Prespecify one bounded selection horizon. No permission to call a host."""

    destination: str
    expires_at: int
    max_cost_usd: float
    max_screens: int = 16
    max_monitors: int = 2
    monitor_cost_usd: float = 0
    min_increment_usd: float = 0
    protections: tuple[Protection, ...] = ()
    alpha: float = 0.05

    def __post_init__(self) -> None:
        if not isinstance(self.destination, str) or not re.fullmatch(DESTINATION, self.destination):
            raise ValueError("pin an exact registry destination")
        timestamp(self.expires_at)
        integer(self.max_screens, 1, 10_000)
        integer(self.max_monitors, 0, 100)
        number(self.max_cost_usd, 0)
        number(self.monitor_cost_usd, 0)
        number(self.min_increment_usd, 0)
        number(self.alpha, 1e-9, 0.05)
        if not isinstance(self.protections, (tuple, list)):
            raise ValueError("supply a list of protected strata")
        guards = tuple(nested(Protection, item) for item in self.protections)
        if len(guards) > 32 or len({g.stratum for g in guards}) != len(guards):
            raise ValueError("use at most 32 distinct strata")
        object.__setattr__(self, "protections", guards)


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """The recipient pins the sidecar and supplies costs, facts and probability."""

    knowledge: Knowledge
    expected_root: str
    facts: Mapping[str, Any] = field(repr=False)
    success_probability: float
    setup_usd: float = 0
    access_usd: float = 0
    registered: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.knowledge, Knowledge) or not isinstance(self.facts, Mapping):
            raise TypeError("bind a portable knowledge document to local facts")
        if not self.knowledge.package:
            raise ValueError("an Exchange candidate must name its package")
        if type(self.registered) is not bool:
            raise ValueError("explicitly choose whether to require a live publication")
        fingerprint(self.expected_root)
        number(self.success_probability, 0, 1)
        number(self.setup_usd, 0)
        number(self.access_usd, 0)
        object.__setattr__(
            self,
            "facts",
            FrozenMap(
                {
                    k: fact.to_dict() if isinstance(fact, Fact) else fact
                    for k, fact in self.facts.items()
                }
            ),
        )

    @property
    def package(self) -> str:
        assert self.knowledge.package is not None
        return self.knowledge.package

    @property
    def root(self) -> str:
        return digest(
            [
                "exchange.candidate.v1",
                self.knowledge.root,
                self.expected_root,
                self.facts,
                self.success_probability,
                self.setup_usd,
                self.access_usd,
                self.registered,
            ]
        )


def _check_partition(total: Evidence, parts: tuple[Evidence, ...], span: float) -> None:
    """Reject contradictions that are visible without any of the original group IDs."""
    if not parts:
        return
    if len({p.cohort for p in parts}) != len(parts) or any(
        (p.cohort == total.cohort and p.groups != total.groups)
        or (not total.failures and p.groups == total.groups and p.cohort != total.cohort)
        for p in parts
    ):
        raise ValueError("local stratum cohorts must identify disjoint subsets of one study")
    remaining = total.groups - sum(p.groups for p in parts)
    failures = total.failures - sum(p.failures for p in parts)
    breaches = total.breaches - sum(p.breaches for p in parts)
    if remaining < 0 or failures < 0 or not 0 <= breaches <= remaining + failures:
        raise ValueError("local stratum counts must fit the total study")

    # Completed pairs have equal weights. Each omitted pair can contribute
    # at most one metric span either way. Check signed operating means only
    # for complete partitions. Price and systematic uncertainty need not add.
    for metric in ("gain", "extra_cost", "latency_ms"):
        if remaining and metric != "gain":
            continue
        terms = [total.groups * getattr(total, metric)]
        terms.extend(-p.groups * getattr(p, metric) for p in parts)
        # Means can be reduced independently by fsum, divided by the group
        # count, then multiplied back. Bound rounding before cancellation.
        rounding = 4 * math.fsum(p.groups * math.ulp(getattr(p, metric)) for p in (total, *parts))
        if abs(math.fsum(terms)) > remaining * span + rounding:
            raise ValueError(f"local stratum means cannot produce the overall {metric}")


@dataclass(frozen=True, slots=True, kw_only=True)
class Alternative(Record):
    """A host-attested local comparison with the same baseline and population.

    Each reported stratum must be a disjoint subset of the same paired
    study. Any unreported groups must be able to account for the residual
    gain. The host still attests to membership and independence.
    """

    method: str
    workload: Workload
    evidence: Evidence
    setup_usd: float = 0
    strata: tuple[tuple[str, Evidence], ...] = ()

    def __post_init__(self) -> None:
        symbol(self.method)
        number(self.setup_usd, 0)
        object.__setattr__(self, "workload", nested(Workload, self.workload))
        object.__setattr__(self, "evidence", nested(Evidence, self.evidence))
        self.evidence.check(self.workload)
        if self.method == self.workload.baseline:
            raise ValueError("the unchanged baseline is always included")
        if not isinstance(self.strata, (tuple, list)):
            raise ValueError("supply a list of local strata")
        strata = tuple((symbol(key), nested(Evidence, result)) for key, result in self.strata)
        if len(strata) > 32 or len(dict(strata)) != len(strata):
            raise ValueError("identify each local stratum once")
        for _, result in strata:
            result.check(self.workload)
            if (
                result.basis != self.evidence.basis
                or result.measured_at != self.evidence.measured_at
            ):
                raise ValueError("local strata must come from the same study")
        _check_partition(self.evidence, tuple(e for _, e in strata), self.workload.span)
        object.__setattr__(self, "strata", strata)


@dataclass(frozen=True, slots=True, kw_only=True)
class Option(Record):
    """A local record. Ineligible options have no comparable net value."""

    kind: str
    method: str | None
    package: str | None
    reasons: tuple[str, ...]
    net_usd: float | None
    gain: float | None = None
    lower: float | None = None
    upper: float | None = None
    operating_delta_usd: float | None = None
    setup_usd: float = 0
    access_usd: float = 0
    success_probability: float | None = None
    fallback: str | None = None
    fallback_net_usd: float = 0
    reserve_usd: float = 0
    candidate: str | None = None
    knowledge: str | None = None
    release: str | None = None
    receipt: str | None = None
    verdict: str | None = None
    has_forecast: bool | None = None
    evidence: Evidence | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "reasons", tuple(self.reasons))
        if self.evidence is not None:
            object.__setattr__(self, "evidence", nested(Evidence, self.evidence))

    @property
    def feasible_local(self) -> bool:
        """Local options with weak projected value still need a measured comparison."""
        return self.kind == "local" and set(self.reasons) <= {"gain_bound", "net_value"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision(Record):
    """A screening result. The local record includes all options, including holds."""

    action: str
    selected: str | None
    method: str
    net_usd: float
    increment_usd: float
    options: tuple[Option, ...]
    request: str
    screened_at: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", tuple(nested(Option, item) for item in self.options))

    @property
    def root(self) -> str:
        return digest(["exchange.decision.v1", self.to_dict()])

    @property
    def chosen(self) -> Option:
        return next(
            o for o in self.options if o.package == self.selected and o.method == self.method
        )


def _amount(value: float) -> Fraction:
    # Avoid converting ties at a decimal threshold into spurious improvements.
    return Fraction(str(value))


def _bounds(
    gain: float,
    groups: int,
    span: float,
    policy: Policy,
    reports: int,
    uncertainty: float = 0,
) -> tuple[float, float]:
    # Split error across screens, then across reports and all prespecified
    # paired looks and strata in a screen. Do not infer independence between looks.
    if not groups:
        return -span, span
    looks = reports + (1 + policy.max_monitors) * (1 + len(policy.protections))
    radius = span * math.sqrt(2 * math.log(2 * looks * policy.max_screens / policy.alpha) / groups)
    return max(-span, gain - radius - uncertainty), min(span, gain + radius + uncertainty)


def _value(profile: Profile, lower: float, extra: float) -> Fraction:
    return profile.uses * (_amount(lower) * _amount(profile.value_per_unit) - _amount(extra))


def _local_ceiling(profile: Profile, option: Option) -> Fraction | None:
    """An inconclusive local effect can still rule out a claim of superiority."""
    if not option.feasible_local:
        return None
    assert option.upper is not None and option.operating_delta_usd is not None
    value = _value(profile, option.upper, option.operating_delta_usd) - _amount(option.setup_usd)
    return value if option.upper > profile.min_gain and value > 0 else None


def _best_ceiling(profile: Profile, decision: Decision) -> tuple[str, Fraction]:
    """Maximize over simultaneous upper bounds and the unchanged baseline."""
    method, ceiling = profile.workload.baseline, Fraction()
    for option in decision.options:
        value = _local_ceiling(profile, option)
        if value is not None and value > ceiling:
            assert option.method is not None
            method, ceiling = option.method, value
    return method, ceiling


def _local(
    profile: Profile, choice: Alternative, policy: Policy, now: int, reasons: list[str]
) -> tuple[Option, Fraction]:
    e = choice.evidence
    low, high = _bounds(e.gain, e.groups, choice.workload.span, policy, 1, e.uncertainty)
    for name, failed in (
        ("method", choice.method not in profile.methods),
        ("workload", digest(choice.workload.to_dict()) != digest(profile.workload.to_dict())),
        ("age", not 0 <= now - e.measured_at <= profile.max_age_days * 86400),
        ("basis", e.basis not in profile.bases),
        ("groups", e.groups < profile.min_groups),
        ("failures", e.failures),
        ("breaches", e.breaches),
        ("operating_cost", e.extra_cost > profile.max_extra_cost),
        ("latency", e.latency_ms > profile.max_latency_ms),
        ("gain_bound", low <= profile.min_gain),
        ("budget", choice.setup_usd > policy.max_cost_usd),
    ):
        if failed:
            reasons.append(name)
    by_name = dict(choice.strata)
    for guard in policy.protections:
        sample = by_name.get(guard.stratum)
        if (
            sample is None
            or sample.groups < guard.min_groups
            or sample.failures
            or sample.breaches
            or _bounds(
                sample.gain, sample.groups, choice.workload.span, policy, 1, sample.uncertainty
            )[0]
            < guard.floor
        ):
            reasons.append("stratum:" + guard.stratum)
    net = _value(profile, low, e.extra_cost) - _amount(choice.setup_usd)
    if net <= 0:
        reasons.append("net_value")
    return Option(
        kind="local",
        method=choice.method,
        package=None,
        reasons=tuple(reasons),
        evidence=e,
        gain=e.gain,
        lower=low,
        upper=high,
        operating_delta_usd=e.extra_cost,
        setup_usd=choice.setup_usd,
        net_usd=None if reasons else float(net),
    ), net


def _shared(
    profile: Profile,
    candidate: Candidate,
    release: Release | None,
    policy: Policy,
    now: int,
    locals_: list[tuple[Option, Fraction]],
    reasons: list[str],
) -> tuple[Option, Fraction]:
    key = candidate.package
    if release is None:
        return Option(
            kind="trial",
            method=None,
            package=key,
            reasons=("unavailable",),
            net_usd=None,
            candidate=candidate.root,
            knowledge=candidate.knowledge.root,
            success_probability=candidate.success_probability,
            setup_usd=candidate.setup_usd,
            access_usd=candidate.access_usd,
        ), Fraction()
    result = assess(release, profile, now=now)
    reasons.extend(result.reasons)
    if release.package.destination != policy.destination:
        reasons.append("destination")
    receipt = None
    if candidate.knowledge.root != candidate.expected_root:
        reasons.append("knowledge_pin")
    else:
        try:
            receipt = evaluate(candidate.knowledge, thaw(candidate.facts), release=release, now=now)
        except (TypeError, ValueError):
            reasons.append("invalid_facts")
        if receipt and receipt.verdict != "clear":
            reasons.append("knowledge_" + receipt.verdict)
    studies = [release.package.evidence, *(r.evidence for r in release.replications)]
    reports = len(studies)
    spans = [
        _bounds(e.gain, e.groups, release.package.workload.span, policy, reports, e.uncertainty)
        for e in studies
    ]
    low, high = min(s[0] for s in spans), max(s[1] for s in spans)
    if low <= profile.min_gain:
        reasons.append("gain_bound")
    # Retain an authorized budget for a *different* method on a failed trial.
    fallback, fallback_net = max(
        (
            (opt, value)
            for opt, value in locals_
            if opt.method != result.method or opt.kind == "unchanged"
        ),
        key=lambda pair: pair[1],
    )
    upfront = _amount(profile.trial_cost) + _amount(candidate.access_usd)
    setup = _amount(candidate.setup_usd) + policy.max_monitors * _amount(policy.monitor_cost_usd)
    reserve = max(setup, _amount(fallback.setup_usd))
    if upfront + reserve > _amount(policy.max_cost_usd):
        reasons.append("budget")
    extra = max(e.extra_cost for e in studies)
    probability = candidate.success_probability
    p = _amount(probability)
    net = p * (_value(profile, low, extra) - setup) + (1 - p) * fallback_net - upfront
    if net <= 0:
        reasons.append("net_value")
    return Option(
        kind="trial",
        method=result.method,
        package=key,
        candidate=candidate.root,
        knowledge=candidate.knowledge.root,
        release=digest(release.to_dict()),
        receipt=receipt.root if receipt else None,
        verdict=receipt.verdict if receipt else None,
        has_forecast=receipt.has_forecast if receipt else None,
        reasons=tuple(dict.fromkeys(reasons)),
        net_usd=None if reasons else float(net),
        evidence=release.package.evidence,
        gain=release.package.evidence.gain,
        lower=low,
        upper=high,
        operating_delta_usd=extra,
        success_probability=probability,
        setup_usd=candidate.setup_usd,
        access_usd=candidate.access_usd,
        reserve_usd=float(reserve),
        fallback=fallback.method,
        fallback_net_usd=float(fallback_net),
    ), net


def compare(
    profile: Profile,
    *,
    releases: Sequence[Release],
    candidates: Sequence[Candidate],
    policy: Policy,
    alternatives: Sequence[Alternative] = (),
    now: int | None = None,
) -> Decision:
    """Compare one fixed slate offline. Missing releases remain visible as unavailable.

    This helper cannot check a live host, a catalog veto, permissions or prior
    screens. Use Agent.screen before running any local trial.
    """
    return _compare(
        profile,
        releases,
        candidates,
        policy,
        alternatives,
        timestamp(int(time.time()) if now is None else now),
        {},
        None,
        set(),
    )


def _slate(
    profile: Profile,
    candidates: Sequence[Candidate],
    policy: Policy,
    alternatives: Sequence[Alternative],
) -> set[str]:
    if not 1 <= len(candidates) + len(alternatives) <= policy.max_screens:
        raise ValueError("the full slate must fit the screen limit")
    if any(abs(g.floor) > profile.workload.span for g in policy.protections):
        raise ValueError("stratum effect floors must fit the metric range")
    keys = {c.package for c in candidates}
    if len(keys) != len(candidates) or len({a.method for a in alternatives}) != len(alternatives):
        raise ValueError("use one release per candidate and distinct local alternatives")
    return keys


def _slate_root(
    binding: str | None,
    policy: Policy,
    profile: Profile,
    alternatives: Sequence[Alternative],
    candidate_roots: Sequence[str],
) -> str:
    """Commit in method and package order, with no dependency on a live source."""
    return digest(
        [
            "exchange.slate.v1",
            binding,
            policy.to_dict(),
            profile.to_dict(),
            [a.to_dict() for a in alternatives],
            list(candidate_roots),
        ]
    )


def _compare(
    profile: Profile,
    releases: Sequence[Release],
    candidates: Sequence[Candidate],
    policy: Policy,
    alternatives: Sequence[Alternative],
    now: int,
    blocked: Mapping[str, str],
    binding: str | None,
    publications: set[str],
    prior_trials: frozenset[str] = frozenset(),
) -> Decision:
    keys = _slate(profile, candidates, policy, alternatives)
    by_root = {release.root: release for release in releases}
    if len(by_root) != len(releases) or not by_root.keys() <= keys:
        raise ValueError("use one release per candidate and distinct local alternatives")

    def reasons(method: str) -> list[str]:
        why = ["horizon_expired"] if now >= policy.expires_at else []
        if method in blocked:
            why.append(blocked[method])
        return why

    winner = Option(
        kind="unchanged",
        method=profile.workload.baseline,
        package=None,
        reasons=(),
        net_usd=0,
    )
    best = Fraction()
    options = [winner]
    feasible = [(winner, best)]
    # Commit to the fixed slate independently of registry response order.
    alternatives = sorted(alternatives, key=lambda a: a.method)
    candidates = sorted(candidates, key=lambda c: c.package)
    for alternative in alternatives:
        option, net = _local(profile, alternative, policy, now, reasons(alternative.method))
        options.append(option)
        if not option.reasons:
            feasible.append((option, net))
            if net > best:
                winner, best = option, net
    local_net = best
    for proposal in candidates:
        release = by_root.get(proposal.package)
        why = reasons(release.package.method) if release else []
        if release and release.package.method in prior_trials:
            why.append("already_tested")
        if proposal.registered and proposal.package not in publications:
            why.append("publication_unverified")
        option, net = _shared(profile, proposal, release, policy, now, feasible, why)
        options.append(option)
        if (
            not option.reasons
            and net > best
            and net - local_net > _amount(policy.min_increment_usd)
        ):
            winner, best = option, net

    assert winner.method is not None
    request = _slate_root(binding, policy, profile, alternatives, [c.root for c in candidates])
    return Decision(
        action=winner.kind,
        selected=winner.package,
        method=winner.method,
        net_usd=float(best),
        increment_usd=float(best - local_net),
        options=tuple(options),
        request=request,
        screened_at=now,
    )
