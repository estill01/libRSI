"""Bind a proposed fixed comparison without running an application callback."""

from __future__ import annotations

import secrets
from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, asdict, dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Any

from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Opportunity
from ..resources.allocation import _discount, _display, _price
from ..resources.ledger import _number, _text
from ._binding import signature, validate_calls
from ._cases import Case, Roster, _canonical, _commit
from ._follow_plan import Source, _inputs
from .activity import Activity, _Application
from .activity import Opportunity as Lead
from .priorities import TrialEstimate
from .profiling import ProfileReport
from .selection import _candidates
from .study import Trial

type Row = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Pilot:
    """One explicitly approved challenger, fresh inputs and the all-in pilot quote.

    Cost and the main estimate share one unit. A conversion factor is
    required if a unit of the primary objective is worth a different amount.
    """

    estimate: TrialEstimate
    _: KW_ONLY
    setting: Mapping[str, Any]
    cases: Sequence[Case] = field(repr=False)
    cost: float
    value_per_unit: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.estimate, TrialEstimate):
            raise TypeError("supply the estimate of the main trial")
        if not isinstance(self.setting, Mapping):
            raise TypeError("supply one setting within the prepared search space")
        if not isinstance(self.cases, Sequence) or not 2 <= len(self.cases) <= 256:
            raise ValueError("supply two to 256 pilot cases per trial")
        _number("pilot cost", self.cost)
        if self.value_per_unit is not None:
            _number("value per unit", self.value_per_unit)
            if not self.value_per_unit:
                raise ValueError("supply a positive value per primary unit")


@dataclass(frozen=True, slots=True, repr=False)
class Item:
    trial: Trial
    setting: FrozenMap
    roster: Roster
    lead: Lead | None
    upper: Fraction
    record: FrozenMap


def ratio(amount: Fraction) -> list[int]:
    return [amount.numerator, amount.denominator]


def _identity(cases: Sequence[Case], source: Source, key: bytes) -> set[str]:
    # Compare private arguments across components even with different per-trial
    # keys. Do not export a reusable or unkeyed corpus of input fingerprints.
    result = set()
    sig = signature(source.raw.function)
    knobs = {} if source.raw.options else source.raw.initial
    names = () if source.raw.options else tuple(source.raw.domain)
    for case in cases:
        args, named = case.arguments()
        call = sig.bind(*args, **named, **knobs)
        call.apply_defaults()
        data = {k: v for k, v in call.arguments.items() if k not in names}
        result.add(_commit(key, "input", _canonical(data)))
        result.add(_commit(key, "arguments", _canonical((args, named))))
        if case.group is not None:
            result.add(_commit(key, "group", case.group))
    return result


def _roster(pilot: Pilot, source: Source) -> Roster:
    _, cases, tokens = _inputs(pilot.cases, source, pilot=True)
    groups = {t["group"] for t in tokens}
    if len(groups) < 2 or len(cases) > 256:
        raise ValueError(
            "each pilot requires at least two independent groups and at most 256 cases"
        )
    prior = source.roster
    all_old = (*prior.development, *prior.qualification, *prior.verification)
    if any(t["group"] in groups for t in all_old) or any(
        t["case_id"] in prior.cases for t in tokens
    ):
        raise ValueError("pilot inputs and groups must be fresh")
    validate_calls(
        source.raw,
        (*prior.cases.values(), *prior.regressions, *cases),
        key=source.key,
        persistent=False,
    )
    values = {t["case_id"]: c for t, c in zip(tokens, cases, strict=True)}
    return Roster(tuple(tokens), (), (), values, prior.labeled, len(groups), prior.regressions)


def _item(pilot: Pilot, unit: str, policy: AllocationPolicy, lead: Lead | None) -> Item:
    estimate = pilot.estimate
    trial = estimate.trial
    source = trial._source
    setting = source.target.domain.validate(pilot.setting)
    if digest(setting) == digest(source.target.initial):
        raise ValueError("a pilot needs a distinct challenger")
    primary = source.goal.priorities[0]
    if primary != unit and pilot.value_per_unit is None:
        raise ValueError("specify the value per primary unit when changing units")
    rate = _price(pilot.value_per_unit or 1)
    if estimate._measured(unit) and rate != 1:
        raise ValueError("measured work and time are already in the specified unit")
    roster = _roster(pilot, source)
    discount = _discount(Decimal(str(policy.depth_discount)), estimate.depth)
    calls = 2 * (source.repeats * len(roster.cases) + len(roster.regressions))
    record: Row = dict(
        plan=digest(trial.plan),
        request_id=trial.plan["request_id"],
        baseline=source.target.initial,
        challenger=setting,
        primary=primary,
        value_per_unit=pilot.value_per_unit or 1,
        objective=asdict(source.goal),
        requests=len(roster.cases),
        groups=roster.groups,
        workload_root=digest(roster.development),
        repeats=source.repeats,
        regressions=len(roster.regressions),
        pilot_calls=calls,
        maximum_calls=trial.plan["maximum_calls"],
        pilot_cost=pilot.cost,
        next_cost=estimate.next_cost,
        depth=estimate.depth,
        returns=[asdict(r) for r in estimate.returns],
        declared_ceiling=estimate.remaining_gain_per_use,
    )
    ceiling = upper = Fraction()
    if lead is not None:
        uses = lead.observed["calls"] * policy.periods
        ceiling = estimate._ceiling(lead, unit)
        upper = ceiling * uses * discount - _price(estimate.next_cost)
        if estimate.returns:
            study = Opportunity(
                lead.component,
                record["plan"],
                (lead.observed["calls"],),
                estimate.returns,
                estimate.next_cost,
                _display(ceiling),
                estimate.depth,
            )
            forecast, prior = policy._estimate(study, measured_cap=ceiling)
            upper = min(upper, prior)
            if forecast.decision != "continue":
                upper = min(upper, Fraction())
            record["prior_decision"] = forecast.decision
        record.update(
            observed=lead.observed,
            signal=lead.focus,
            share=lead.share,
            future_uses=uses,
            ceiling_ratio=ratio(ceiling),
            upper_before_pilots=_display(upper),
            upper_ratio=ratio(upper),
        )
    return Item(trial, setting, roster, lead, upper, FrozenMap(record))


def design(
    activity: Activity | ProfileReport,
    pilots: Sequence[Pilot],
    *,
    unit: str,
    available: float,
    policy: AllocationPolicy,
    maximum_calls: int,
    application: _Application | None,
    focus: str,
    minimum_calls: int,
    minimum_time_coverage: float | None,
) -> tuple[FrozenMap, tuple[Item, ...]]:
    _number("available", available)
    _number("maximum calls", maximum_calls, count=True)
    _text(unit)
    if not isinstance(policy, AllocationPolicy):
        raise TypeError("supply an AllocationPolicy")
    if not isinstance(pilots, Sequence) or not 1 <= len(pilots) <= 32:
        raise ValueError("supply one to 32 proposed pilots")
    entries = tuple(pilots)
    if len(entries) != len(pilots) or not all(isinstance(p, Pilot) for p in entries):
        raise TypeError("supply a stable sequence of Pilot proposals")
    if sum(len(p.cases) for p in entries) > 1024:
        raise ValueError("at most 1024 pilot cases in total")
    trials = [p.estimate.trial for p in entries]
    directories = {t._source.directory for t in trials}
    if len(directories) != 1:
        raise ValueError("use one shared local profile for every pilot or keep them all in memory")
    persistent = next(iter(directories)) is not None
    if persistent:
        ids = {t._source.run_id for t in trials}
        if None in ids or len(ids) != len(trials):
            raise ValueError("each persistent pilot requires a distinct explicit main run_id")
    if len({id(t._attempt) for t in trials}) != len(trials):
        raise ValueError("supply a separate prepared trial per pilot")
    _, leads, skipped = _candidates(
        activity,
        trials,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    ranked = {lead.component: lead for lead in leads}
    probes = set()
    protected = set()
    key = secrets.token_bytes(32)
    items = []
    reasons = []
    for p in entries:
        trial = p.estimate.trial
        name = trial.plan["component"]
        lead = ranked.get(name)
        if not lead:
            reasons.append(dict(component=name, reason=skipped.get(name, "no-supported-signal")))
        elif lead.dropped:
            reasons.append(dict(component=name, reason="dropped-observations"))
        item = _item(p, unit, policy, lead)
        source = trial._source
        protected.update(
            _identity((*source.roster.cases.values(), *source.roster.regressions), source, key)
        )
        probes.update(_identity(tuple(item.roster.cases.values()), source, key))
        items.append(item)
    if probes & protected:
        raise ValueError("a pilot overlaps a protected input or group in another study")
    # Preserve activity order as the last tie-breaker. Never drop a member
    # and run a smaller, unreviewed family of comparisons.
    order = {name: rank for rank, name in enumerate(ranked)}
    items.sort(key=lambda item: order.get(item.trial.plan["component"], len(entries)))
    cost = sum((_price(p.cost) for p in entries), Fraction())
    calls = sum(i.record["pilot_calls"] for i in items)
    if any(calls + i.record["maximum_calls"] > maximum_calls for i in items):
        reasons.append(dict(reason="call-limit"))
    if any(cost + _price(i.record["next_cost"]) > _price(available) for i in items):
        reasons.append(dict(reason="unfunded"))
    if not reasons and all(i.upper - cost <= _price(policy.minimum_net) for i in items):
        reasons.append(dict(reason="low-value"))
    body = dict(
        schema="librsi.pilot-plan/v1",
        unit=unit,
        policy=asdict(policy),
        evidence_root=leads[0].evidence_root if leads else None,
        application_root=application.root if application else None,
        focus=focus,
        minimum_calls=minimum_calls,
        minimum_time_coverage=minimum_time_coverage,
        trials={i.trial.plan["component"]: i.record for i in items},
        order=[i.trial.plan["component"] for i in items],
        available=available,
        maximum_calls=maximum_calls,
        pilot_cost=_display(cost),
        pilot_ratio=ratio(cost),
        pilot_calls=calls,
        comparisons=len(items),
        persistence=persistent,
        ready=not reasons,
        reasons=reasons,
        deployment_authorized=False,
    )
    return FrozenMap({**body, "root": digest(body)}), tuple(items)
