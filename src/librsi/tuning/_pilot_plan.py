"""Bind a proposed fixed comparison without running an application callback."""

from __future__ import annotations

import hmac
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import KW_ONLY, asdict, dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from itertools import islice
from types import MethodType
from typing import Any

from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Opportunity
from ..resources.allocation import _discount, _display, _price
from ..resources.ledger import _number, _text
from ..search import Choice, Integer, Real, Space
from ._binding import Fn, distinct_calls, signature
from ._cases import Case, Roster, _canonical, _commit, _encoded, _safe
from ._follow_plan import Source, _inputs
from .activity import Activity, _Application
from .activity import Opportunity as Lead
from .priorities import TrialEstimate
from .profiling import ProfileReport
from .selection import _candidates
from .study import Trial

type Row = dict[str, Any]

_SCHEMA = "librsi.pilot-plan/v2"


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
    markers: tuple[str, ...] = field(default=(), repr=False)


def ratio(amount: Fraction) -> list[int]:
    return [amount.numerator, amount.denominator]


def _shared_knobs(sources: Sequence[Source]) -> tuple[dict[str, tuple[str, ...]], ...]:
    """Identify controls on a callable also registered through another component."""

    def owner(fn: Fn) -> tuple[int, ...]:
        # Two lookups on an instance create distinct bound method objects.
        if isinstance(fn, MethodType):
            return id(fn.__self__), id(fn.__func__)
        return (id(fn),)

    counts: Counter[tuple[int, ...]] = Counter()
    controls: dict[tuple[int, ...], set[str]] = {}
    callbacks = []
    for source in sources:
        raw = source.raw
        options = raw.options or {"current": raw.function}
        keys = {label: owner(fn) for label, fn in options.items()}
        callbacks.append(keys)
        counts.update(keys.values())
        if not raw.options:
            controls.setdefault(keys["current"], set()).update(raw.domain)
    # Retain only the public callback labels and parameter names. Process
    # identities must never become part of an input or receipt digest.
    return tuple(
        {
            label: tuple(sorted(controls[key]))
            for label, key in entry.items()
            if key in controls and counts[key] > 1
        }
        for entry in callbacks
    )


def _identity_parts(
    cases: Sequence[Case], source: Source, *, knobs: Mapping[str, Sequence[str]] | None = None
) -> Iterator[tuple[str, Any]]:
    """Yield transient, private identities for binding under a host's case key."""
    raw = source.raw
    options = raw.options or {"current": raw.function}
    forms = {label: signature(fn) for label, fn in options.items()}
    settings = {} if raw.options else raw.initial
    names = () if raw.options else tuple(raw.domain)
    for case in cases:
        args, named = case.arguments()
        yield "arguments", _canonical((args, named))
        if case.group is not None:
            yield "group", case.group
        # Two components can share a substitute whose defaults differ from
        # both callers'. Compare what each applicable function can observe.
        for label, sig in forms.items():
            try:
                call = sig.bind(*args, **named, **settings)
            except TypeError:
                if label == "current":
                    raise
                continue  # Serving can fall back on an unsupported form.
            call.apply_defaults()
            data = {k: v for k, v in call.arguments.items() if k not in names}
            _safe(data, [64 * 1024 * 1024])
            yield "input", _canonical(data)
            # If one component tunes this function and another calls it as
            # a substitute, those controls cannot identify fresh requests.
            if knobs and (omit := knobs.get(label)):
                common = {k: v for k, v in data.items() if k not in omit}
                yield "shared-input", (tuple(omit), _canonical(common))


def _identity(
    cases: Sequence[Case],
    source: Source,
    key: bytes,
    *,
    knobs: Mapping[str, Sequence[str]] | None = None,
) -> set[str]:
    # Compare private arguments even with different per-trial keys.
    return {
        _commit(key, role, value) for role, value in _identity_parts(cases, source, knobs=knobs)
    }


def _protect(items: list[Item]) -> list[Item]:
    """Commit the complete family separately under each host's private case key.

    Also record the ordinary input and group commitments. Those are the
    identities native trials will reserve even without the original pilot.
    Additional call forms protect later panels on the chosen component.
    """
    keys: dict[bytes, set[str]] = {i.trial._source.key: set() for i in items}
    for item in items:
        for role, value in _identity_parts(
            tuple(item.roster.cases.values()), item.trial._source, knobs=item.record["shared_knobs"]
        ):
            message = _encoded(role, value)
            for key, markers in keys.items():
                markers.add(hmac.digest(key, message, "sha256").hex())
                # Bound the expanded set of per-component reservations before
                # allocating journals. One case can bind many alternatives.
                if len(markers) * len(items) > 131072:
                    raise ValueError(
                        "reduce the number of pilot inputs or participating substitutes"
                    )
    labels = {key: tuple(sorted(values)) for key, values in keys.items()}
    roots = {key: digest(tuple(map(digest, values))) for key, values in labels.items()}
    return [
        replace(
            i,
            record=FrozenMap({**i.record, "family_root": roots[i.trial._source.key]}),
            markers=labels[i.trial._source.key],
        )
        for i in items
    ]


def _grid_rank(trial: Trial, setting: FrozenMap) -> int | None:
    """Find the challenger in the deterministic, non-transferring main search."""
    search = trial.plan["search"]
    methods = {search} if isinstance(search, str) else set(search)
    if not trial.plan["ready"] or not methods <= {"grid", "exhaustive"}:
        return None
    domain = trial._source.target.domain
    if type(domain) is not Space or any(
        type(d) not in (Choice, Integer, Real) for d in domain.values()
    ):
        return None  # No predictions about arbitrary host implementations.
    # Choice and Integer already stream their values. Real builds a tuple of
    # linspace points for each active dimension before the first yield.
    points = sum(d.points for d in domain.values() if isinstance(d, Real))
    if points and ("exhaustive" in methods or points > 4096):
        raise ValueError("use grid with up to 4096 real points in total or choose adaptive search")
    limit = trial.plan["search_evaluations"]
    wanted = digest(setting)
    seen = {digest(trial._source.target.initial)}
    # At most 4096 challengers and one skipped incumbent. Float rounding
    # can duplicate points, so require a witnessed rank within this prefix.
    for point in islice(domain.grid(), limit + 1):
        key = digest(point)
        if key in seen:
            continue
        if len(seen) > limit:
            break
        if key == wanted:
            return len(seen)
        seen.add(key)
    raise ValueError("cannot confirm the pilot setting within the main trial's grid allowance")


def _roster(pilot: Pilot, setting: FrozenMap) -> Roster:
    trial = pilot.estimate.trial
    source = trial._source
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
    if source.raw.options:
        # A different signature can bind a call the serving lookup would
        # return to the incumbent. A pilot must not extend the observed menu.
        resolver = trial._resolution
        active: dict[str, list[Case]] = {}
        for case in cases:
            args, named = case.arguments()
            expected = (
                resolver.projection.choice(setting, args, named)
                if resolver.projection is not None
                else setting
            )
            if digest(resolver.choice(setting, args, named)) != digest(expected):
                raise ValueError("the serving lookup would not use this pilot substitution")
            if expected["method"] != "current":
                active.setdefault(expected["method"], []).append(case)
        for label, rows in active.items():
            distinct_calls(
                resolver.substitutes[label],
                (*prior.cases.values(), *prior.regressions, *rows),
                source.key,
            )
    values = {t["case_id"]: c for t, c in zip(tokens, cases, strict=True)}
    return Roster(tuple(tokens), (), (), values, prior.labeled, len(groups), prior.regressions)


def _item(
    pilot: Pilot,
    unit: str,
    policy: AllocationPolicy,
    lead: Lead | None,
    knobs: Mapping[str, Sequence[str]],
) -> Item:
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
    roster = _roster(pilot, setting)
    discount = _discount(Decimal(str(policy.depth_discount)), estimate.depth)
    calls = 2 * (source.repeats * len(roster.cases) + len(roster.regressions))
    record: Row = dict(
        plan=digest(trial.plan),
        request_id=trial.plan["request_id"],
        native_request=trial._native_request,
        grid_rank=_grid_rank(trial, setting),
        shared_knobs=knobs,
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
    # Reuse the first participant's commitment below. No fingerprints
    # of the other studies' protected inputs are retained.
    protected = set()
    key = trials[0]._source.key
    items = []
    reasons = []
    shared = _shared_knobs(tuple(t._source for t in trials))
    for p, knobs in zip(entries, shared, strict=True):
        trial = p.estimate.trial
        name = trial.plan["component"]
        lead = ranked.get(name)
        if not lead:
            reasons.append(dict(component=name, reason=skipped.get(name, "no-supported-signal")))
        elif lead.dropped:
            reasons.append(dict(component=name, reason="dropped-observations"))
        item = _item(p, unit, policy, lead, knobs)
        # A sampled trial can still be available for its main comparison.
        # Refuse a second pilot before advertising it as ready to run.
        with trial._attempt.gate:
            if trial._attempt.pilot is not None:
                raise RuntimeError("trial already sampled")
        source = trial._source
        protected.update(
            _identity(
                (*source.roster.cases.values(), *source.roster.regressions),
                source,
                key,
                knobs=knobs,
            )
        )
        items.append(item)
    items = _protect(items)
    if not protected.isdisjoint(items[0].markers):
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
        schema=_SCHEMA,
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
