"""Simultaneous contrasts for a fixed mix of independently sampled families."""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from ...identity import digest
from ..conditions import Plan
from ..contracts import Record, integer
from ._records import Clearance, Design, Observation, Registration, Screen


@dataclass(frozen=True, slots=True)
class Capacity(Record):
    population: str
    stratum: str | None
    families: int
    selected: int
    radius: int
    required_effect: int
    best_possible: int
    reasons: tuple[str, ...]


def _groups(design: Design) -> Iterator[tuple[str, str | None]]:
    for population in design.populations:
        yield population, None
        for stratum in design.strata:
            yield population, stratum


def _members(screen: Screen, population: str, stratum: str | None) -> bool:
    family = screen.family
    return family.population == population and (stratum is None or family.stratum == stratum)


def capacity(study: Registration) -> tuple[Capacity, ...]:
    """Check budget and a sufficient simultaneous power condition before reading outcomes."""
    cells: dict[tuple[str, str], tuple[int, int]] = {}
    for screen in study.screens:
        key = screen.family.population, screen.family.stratum
        total, selected = cells.get(key, (0, 0))
        cells[key] = total + 1, selected + screen.selected
    return project(study.plan, study.design, cells)


def project(
    plan: Plan, design: Design, allocation: Mapping[tuple[str, str], tuple[int, int]]
) -> tuple[Capacity, ...]:
    """Try (families, selected) counts per (population, stratum) before enrollment."""
    groups = tuple(_groups(design))
    counts: dict[tuple[str, str | None], tuple[int, int]] = dict.fromkeys(groups, (0, 0))
    total = 0
    for key, pair in allocation.items():
        if key not in counts or key[1] is None or not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError("supply counts only for declared population and stratum pairs")
        n, selected = pair
        integer(n, 0, 4096)
        integer(selected, 0, n)
        counts[key] = pair
        whole = key[0], None
        prior, chosen = counts[whole]
        counts[whole] = prior + n, chosen + selected
        total = integer(total + n, 0, 4096)
    looks = 2 * len(groups)
    # The prespecified screen cost is constant. The variable study charge
    # can range from zero to the whole per-family ceiling.
    width = 2 * plan.bound + design.per_family
    results = []
    for population, stratum in groups:
        n, selected = counts[population, stratum]
        reasons = []
        if n < plan.min_families:
            reasons.append("support")
        if design.per_family * total > design.budget or design.per_family < plan.screen_cost:
            reasons.append("budget")
        # Keep empty strata visible as infeasible. Never run them as n=1.
        divisor = max(n, 1)
        scale = width / math.sqrt(2 * divisor)
        radius = math.ceil(
            math.nextafter(scale * math.sqrt(math.log(2 * looks / plan.alpha)), math.inf)
        )
        margin = math.ceil(
            math.nextafter(scale * math.sqrt(math.log(looks / (1 - design.power))), math.inf)
        )
        attrition = -((-2 * plan.bound * design.max_censored) // divisor)
        required = plan.minimum + radius + margin + attrition + 1
        # An all-selected group cannot outperform blanket transfer. An
        # all-held group cannot outperform the strongest local choice.
        best = min(selected, n - selected) * plan.bound // divisor - plan.screen_cost
        if design.effect > best:
            reasons.append("mix")
        if design.effect < required:
            reasons.append("power")
        results.append(
            Capacity(population, stratum, n, selected, radius, required, best, tuple(reasons))
        )
    return tuple(results)


@dataclass(frozen=True, slots=True)
class Case(Record):
    """Actual transfer errors and net policy comparisons are distinct."""

    screen: Screen
    observation: Observation
    best_methods: tuple[str, ...]
    increment: int | None
    vs_local: int | None
    vs_blanket: int | None
    charge: int
    issues: tuple[str, ...]

    @property
    def loss(self) -> bool:
        measured = self.observation.outcome.increment_ceiling
        return measured is not None and measured < 0

    @property
    def net_loss(self) -> bool:
        row = self.observation.outcome
        measured = row.increment_ceiling if self.screen.selected else 0
        return measured is not None and measured < self.charge - row.cost

    @property
    def missed(self) -> bool:
        row = self.observation.outcome
        measured = row.increment
        return not (self.screen.selected or row.breaches) and measured is not None and measured > 0


@dataclass(frozen=True, slots=True)
class Interval(Record):
    total: int | None
    lower: int
    upper: int


@dataclass(frozen=True, slots=True)
class Result(Record):
    capacity: Capacity
    held: int
    losses: int
    selected_losses: int
    net_losses: int
    missed: int
    censored: int
    failures: int
    breaches: int
    charge: int
    vs_local: Interval | None
    vs_blanket: Interval | None
    decision: str
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Report(Record):
    """Private arithmetic and a bounded recommendation for independent review."""

    clearance: Clearance
    opened_at: int
    closed_at: int
    cases: tuple[Case, ...]
    groups: tuple[Result, ...]
    charge: int
    decision: str
    scope: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.field.report.v1", self.to_dict()])

    def settlement(self) -> dict[str, int | bool]:
        """Summarize a closed panel without exposing identities, observations or censor text.

        Count each family once, regardless of protected strata. Censoring
        alone cannot establish whether a callback started or was interrupted.
        """
        return {
            "assignments": len(self.cases),
            "held": sum(not case.screen.selected for case in self.cases),
            "losses": sum(case.loss for case in self.cases),
            "missed": sum(case.missed for case in self.cases),
            "censored": sum(case.increment is None for case in self.cases),
            "charge": self.charge,
            "authorization_lost": "authorization_lost" in self.reasons,
        }


def _case(study: Registration, screen: Screen, obs: Observation) -> Case:
    design, plan, family, row = study.design, study.plan, screen.family, obs.outcome
    # A v1 host may already have copied every graph binding into an Outcome
    # when the complete mapping fits its three-feature limit. Keep those exact
    # records replayable. Otherwise require the exact study feature projection.
    facts = family.facts if row.facts.keys() == family.facts.keys() else family.outcome_facts(plan)
    if (
        row.family != family.family
        or obs.panel != family.panel
        or row.lineage != family.lineage
        or digest(row.facts) != digest(facts)
    ):
        raise ValueError("changed family, panel, ancestry or facts")
    if tuple(o.method for o in row.alternatives) != design.alternatives or any(
        o.feasible != (o.method not in family.infeasible) for o in row.alternatives
    ):
        raise ValueError("changed local slate or feasibility")
    best = row.best_local
    names = []
    if best is not None:
        if best == 0:
            names.append(study.release.package.workload.baseline)
        names.extend(o.method for o in row.alternatives if o.feasible and o.net == best)
    extra = obs.study_cost + plan.screen_cost
    charge = row.cost + extra
    issues = []
    if obs.censor is not None:
        issues.append("censored")
    if row.measured_at > design.cutoff:
        issues.append("late")
    if row.failures:
        issues.append("failure")
    if row.benefit is None or best is None:
        issues.append("incomplete")
    increment = None if issues else row.increment
    if row.breaches:
        issues.append("breach")
    if charge > design.per_family:
        issues.append("cost_overrun")
    if row._outside_bound(plan.bound):
        issues.append("outside_bound")
    local = increment if screen.selected else 0
    blanket = 0 if screen.selected else increment
    return Case(
        screen,
        obs,
        tuple(names),
        increment,
        None if local is None else local - extra,
        None if blanket is None else -blanket - extra,
        charge,
        tuple(issues),
    )


def _interval(cases: list[Case], cap: Capacity, study: Registration, *, local: bool) -> Interval:
    # Use charged overhead even on a censored row. Only the contrast
    # depending on its unobserved increment needs the adverse endpoints.
    n, known, missing = len(cases), 0, 0
    for case in cases:
        value = case.vs_local if local else case.vs_blanket
        if value is None:
            missing += 1
            known -= case.observation.study_cost + study.plan.screen_cost
        else:
            known += value
    width = missing * study.plan.bound
    return Interval(
        None if missing else known,
        (known - width) // n - cap.radius,
        -((-known - width) // n) + cap.radius,
    )


def _group(study: Registration, cap: Capacity, cases: tuple[Case, ...]) -> Result:
    members = [c for c in cases if _members(c.screen, cap.population, cap.stratum)]
    issues = {issue for case in members for issue in case.issues}
    censored = sum(c.increment is None for c in members)
    failures = sum(c.observation.outcome.failures for c in members)
    breaches = sum(c.observation.outcome.breaches for c in members)
    reasons = sorted(issues.intersection({"cost_overrun", "outside_bound"}))
    local = blanket = None
    decision = "hold"
    if not reasons:
        local = _interval(members, cap, study, local=True)
        blanket = _interval(members, cap, study, local=False)
        if min(local.upper, blanket.upper) <= study.plan.minimum:
            reasons.append("insufficient_benefit")
            decision = "retire"
        elif min(local.lower, blanket.lower) <= study.plan.minimum:
            reasons.append("uncertain_benefit")
    if censored > study.design.max_censored:
        reasons.append("excess_censoring")
    if failures:
        reasons.append("failure")
    if breaches:
        reasons.append("breach")
        decision = "retire"
    if not reasons:
        decision = "clears_thresholds"
    return Result(
        cap,
        cap.families - cap.selected,
        sum(c.loss for c in members),
        sum(c.loss and c.screen.selected for c in members),
        sum(c.net_loss for c in members),
        sum(c.missed for c in members),
        censored,
        failures,
        breaches,
        sum(c.charge for c in members),
        local,
        blanket,
        decision,
        tuple(reasons),
    )


def summarize(
    study: Registration,
    clearance: Clearance,
    observations: Sequence[Observation],
    opened: int,
    closed: int,
    *,
    current: bool,
) -> Report:
    pin, plan = study.root, study.plan.root
    receipts = {identity for screen in study.screens for identity in screen.family.identities}
    receipts.update((pin, plan, study.original_report, study.graph, clearance.authorization))
    if clearance.compatibility is not None:
        receipts.add(clearance.compatibility)
    if len(observations) != len(study.screens):
        raise ValueError("supply every enrolled family including holds and censored results")
    ordered = sorted(observations, key=lambda o: o.outcome.family)
    for obs in ordered:
        if obs.registration != pin or obs.outcome.plan != plan or obs.receipt in receipts:
            raise ValueError("changed registration or reused measurement receipt")
        if not opened <= obs.outcome.started_at <= obs.outcome.measured_at <= closed:
            raise ValueError("measurement outside the reserved observation window")
        receipts.add(obs.receipt)
    cases = tuple(_case(study, s, o) for s, o in zip(study.screens, ordered, strict=True))
    groups = tuple(_group(study, cap, cases) for cap in capacity(study))
    charge = sum(c.charge for c in cases)
    reasons = []
    if charge > study.design.budget or any("cost_overrun" in c.issues for c in cases):
        reasons.append("cost_overrun")
    if any("outside_bound" in c.issues for c in cases):
        reasons.append("outside_bound")
    if clearance.compatibility is None:
        reasons.append("unreviewed")
    if closed >= clearance.expires_at:
        reasons.append("expired")
    if not current:
        reasons.append("authorization_lost")
    evidence = [study.release.package.evidence, *(r.evidence for r in study.release.replications)]
    if any(e.basis != "recorded" for e in evidence) or any(o.basis != "recorded" for o in ordered):
        reasons.append("non_field")
    scope = []
    retired = 0
    for population in study.design.populations:
        decisions = {g.decision for g in groups if g.capacity.population == population}
        if "retire" in decisions:
            retired += 1
        elif decisions == {"clears_thresholds"} and not reasons:
            scope.append(population)
    decision = "narrow" if scope else "hold"
    if retired == len(study.design.populations) and not reasons:
        decision = "retire"
    return Report(
        clearance, opened, closed, cases, groups, charge, decision, tuple(scope), tuple(reasons)
    )
