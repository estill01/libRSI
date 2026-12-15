"""Seal fresh cases, original settings and whole-study pricing before observing advice."""

from __future__ import annotations

import inspect
import marshal
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

from ..autonomous import Budget, ImpactPolicy, Objective, Target
from ..autonomous.impact import _amount, _pilot_charge, _prior_seconds
from ..autonomous.scenario import original_cost
from ..experimental import EvidenceLedger
from ..experimental.evidence import _name
from ..identity import FrozenMap, digest
from ..objectives import _reported, _units
from ..resources import BudgetExceeded
from ._binding import Binding, Fn, _fingerprint, distinct_calls, signature
from ._cases import Case, Roster, freeze_calls
from ._cases import grouped as group_case

if TYPE_CHECKING:
    from .study import Measure, Recommendation, Trial

type Panels = Mapping[str, Sequence[Case]] | Sequence[Case]
type Controls = Mapping[str, Mapping[str, Any] | Fn]
type Mode = Literal["each", "batch", "fixed"]
type Dispatch = tuple[Fn, dict[str, Any]]


class RedundantControl(ValueError):
    """A fixed job would compare the identical implementation and setting to itself."""


@dataclass(frozen=True, slots=True, repr=False)
class Source:
    """Private inputs already retained by a trial. Never include the key in a report."""

    raw: Binding
    target: Binding
    roster: Roster
    key: bytes
    goal: Objective
    measure: Measure | None
    repeats: int
    directory: Path | None
    native: Target
    criteria: str
    run_id: str | None
    group: str | None = None
    validate: Callable[[Case], None] | None = None


@dataclass(frozen=True, slots=True, repr=False)
class Design:
    plan: FrozenMap
    cases: tuple[Case, ...]
    groups: tuple[str, ...]
    evidence: EvidenceLedger
    budget: Budget
    goal: Objective
    policy: ImpactPolicy
    paid: Fraction
    references: Mapping[str, Dispatch]
    choices: Mapping[str, Dispatch]
    extra: tuple[tuple[Fn, str], ...]

    def check(self) -> None:
        if any(_fingerprint(fn) != stamp for fn, stamp in self.extra):
            raise ValueError("a direct control changed after planning")


def _inputs(
    data: Panels, source: Source, *, pilot: bool = False
) -> tuple[tuple[tuple[str, int], ...], tuple[Case, ...], list[FrozenMap]]:
    """Retain group boundaries and the original input representation."""
    panels = data if isinstance(data, Mapping) else {"all": data}
    parts = []
    cases: list[Case] = []
    sig = signature(source.raw.function)
    grouped = any(c.group is not None for c in source.roster.cases.values())
    for name, rows in panels.items():
        if not isinstance(rows, Sequence) or len(rows) < 2 or len(cases) + len(rows) > 4096:
            raise ValueError(
                "supply two to 4096 fresh requests in total and at least two per panel"
            )
        part = tuple(rows)
        if len(part) != len(rows):
            raise ValueError("follow-up panel changed during registration")
        parts.append((_name(name), len(part)))
        for case in part:
            if pilot:
                if type(case) is not Case or case.labeled != source.roster.labeled:
                    raise ValueError("the pilot must retain the original reference requirements")
            elif type(case) is not Case or not case.labeled:
                raise ValueError("supply an independent reference answer on every follow-up case")
            if case.frequency not in (None, 1):
                raise ValueError(
                    "the serving check measures individual requests, supply fresh examples"
                )
            if source.group is not None:
                case = group_case(
                    case, source.group, sig, {} if source.raw.options else source.raw.initial
                )
            if grouped and case.group is None:
                raise ValueError("retain the original independent group labels")
            if source.validate is not None:
                source.validate(case)
            cases.append(case)
    if not cases:
        raise ValueError("supply at least one fresh follow-up panel")
    raw = source.raw
    tokens, values, _ = freeze_calls(
        cases,
        signature=sig,
        knobs={} if raw.options else raw.initial,
        names=() if raw.options else tuple(raw.domain),
        regressions=source.roster.regressions,
        key=source.key,
    )
    return tuple(parts), tuple(values.values()), tokens


def _rates(
    report: Recommendation,
    offered: ImpactPolicy | None,
    extra_cost: float,
    host_seconds: float | None,
) -> tuple[ImpactPolicy, Fraction, str]:
    """Retain any earlier invoice. Value earlier reported work if first pricing it here."""
    if review := report.impact:
        if offered is not None:
            raise ValueError("follow-up inherits the original impact policy")
        terms = dict(review["policy"])
        terms.pop("schema")
        policy = replace(ImpactPolicy(**terms), panels=(), setup_cost=0)
        if not report.reprice_impact():
            raise ValueError("missing impact receipt")
        paid = original_cost(review)
        elapsed = review["charged_through_measurement"]["seconds"]
        origin = "impact"
    else:
        if not isinstance(offered, ImpactPolicy):
            raise ValueError("supply impact prices for an unpriced recommendation")
        policy = offered
        usage = report.result.resource_usage
        elapsed = usage["seconds"]
        paid = (
            _amount(usage["cost_usd"])
            + _amount(policy.compute_unit_cost) * _amount(usage["compute_units"])
            + _amount(policy.cost_per_second) * _amount(elapsed)
            + _pilot_charge(report.result.pilot, policy)
        )
        origin = "reported-usage"
    if host_seconds is not None:
        extension = _amount(host_seconds) - _prior_seconds(elapsed, report.result.pilot)
        if extension < 0 or not policy.cost_per_second:
            raise ValueError("inclusive host time needs a positive price and the full duration")
        paid += extension * _amount(policy.cost_per_second)
    return policy, paid + _amount(extra_cost), origin


def _applicable(
    trial: Trial, selected: FrozenMap, cases: tuple[Case, ...], controls: Mapping[str, Any]
) -> None:
    """A fallback never calls the incompatible substitute on that input.

    The public lookup resolves observed forms. A registered direct policy
    instead follows its literal predicate, without a live lookup. Check
    each substitute on the union of requests it can receive under either.
    """
    source = trial._source
    if not source.raw.options:
        return
    resolver = trial._resolution
    projection = resolver.projection
    assigned: dict[str, list[Case]] = {}
    for case in cases:
        args, named = case.arguments()
        methods = {resolver.choice(selected, args, named)["method"]}
        for body in controls.values():
            if body["kind"] == "function":
                continue
            setting = body["setting"]
            if projection is not None and body["kind"] == "original":
                setting = projection.choice(setting, args, named)
            methods.add(setting["method"])
        for method in sorted(methods - {"current"}):
            assigned.setdefault(method, []).append(case)
    pilot = trial._attempt.pilot
    prior = (
        *source.roster.cases.values(),
        *source.roster.regressions,
        *(pilot.cases.values() if pilot else ()),
    )
    for name, rows in assigned.items():
        distinct_calls(resolver.substitutes[name], (*prior, *rows), source.key)


def _direct_key(dispatch: Dispatch) -> tuple[int, str]:
    """Recognize the same direct callable with explicit or implicit defaults."""
    fn, settings = dispatch
    nondefault = {}
    if settings:
        params = signature(fn).parameters
        for name, value in settings.items():
            default = params[name].default
            if default is inspect.Parameter.empty or marshal.dumps(default, 2) != marshal.dumps(
                value, 2
            ):
                nondefault[name] = value
    return id(fn), digest(nondefault)


def _paths(
    source: Source,
    fixed: FrozenMap,
    policy: ImpactPolicy,
    more: Controls | None,
    cases: tuple[Case, ...],
) -> tuple[dict[str, Dispatch], dict[str, Dispatch], dict[str, Any], tuple[tuple[Fn, str], ...]]:
    raw, target = source.raw, source.target
    paths: dict[str, Dispatch] = {}
    names: dict[str, Any] = {}
    seen = set()
    callbacks = []
    direct = set()

    def claim(dispatch: Dispatch) -> None:
        key = _direct_key(dispatch)
        if key in direct:
            raise ValueError("direct controls must be distinct")
        direct.add(key)

    def register(label: str, kind: str, value: Any, binding: Binding) -> None:
        config = binding.domain.validate(value)
        identity = digest([binding.domain.root, config])
        if identity in seen:
            raise ValueError("direct controls must be distinct")
        seen.add(identity)
        names[label] = dict(kind=kind, setting=config)
        paths[label] = binding.select(config)
        # A route with no active branch is just its raw incumbent.
        if binding is raw or label == "baseline":
            claim(paths[label])

    register("baseline", "original", target.initial, target)
    for label, config in policy.controls.items():
        register(label, "original", config, target)
    if more is not None:
        if not isinstance(more, Mapping) or len(more) + len(policy.controls) > 32:
            raise ValueError("supply at most 32 fixed controls")
        for label, control in more.items():
            if _name(label) in (*names, "candidate"):
                raise ValueError("use a distinct name for each additional direct control")
            if isinstance(control, Mapping):
                register(label, "setting", control, raw)
            else:
                if not inspect.isfunction(control) or control.__closure__:
                    raise TypeError("register a trusted plain function without closure state")
                distinct_calls(signature(control), (*cases, *source.roster.regressions), source.key)
                stamp = _fingerprint(control)
                if stamp in seen:
                    raise ValueError("direct controls must be distinct")
                seen.add(stamp)
                callbacks.append((control, stamp))
                paths[label] = (control, {})
                claim(paths[label])
                names[label] = dict(kind="function", revision=stamp)
    setting = fixed["route"]["setting"] if raw is not target else fixed
    # Python mapping equality collapses True, 1 and 1.0 as well as the two
    # signed zeros. Dispatch by the same typed key as the settings receipt.
    options = {digest(config): raw.select(config) for config in (raw.initial, setting)}
    return paths, options, names, tuple(callbacks)


def design(
    trial: Trial,
    report: Recommendation,
    data: Panels,
    *,
    impact: ImpactPolicy | None,
    controls: Controls | None,
    mode: Mode,
    budget: Budget | None,
    extra_cost: float,
    host_seconds: float | None,
    retain_measurements: bool,
) -> Design:
    source = trial._source
    candidate = report.config
    if not candidate or digest(report.fallback) != digest(source.target.initial):
        raise ValueError(
            "follow-up requires a qualified recommendation against the original baseline"
        )
    if type(retain_measurements) is not bool:
        raise TypeError("explicitly choose whether to retain measurements")
    if type(mode) is not str or mode not in ("each", "batch", "fixed"):
        raise ValueError("use each or batch for advisory lookup, or fixed for one job setting")
    fixed = mode == "fixed"
    if fixed and (source.raw is not source.target or source.raw.options):
        raise ValueError("a fixed setting cannot route requests or substitute callables")
    policy, paid, origin = _rates(report, impact, extra_cost, host_seconds)
    panels, cases, tokens = _inputs(data, source)
    from ._pilot_journal import fresh_panel

    pilot_plan = fresh_panel(trial, cases)
    if policy.panels and panels != policy.panels:
        raise ValueError("follow-up panels differ from the declared policy")
    groups = tuple(digest(t["group"]) for t in tokens)
    policy = replace(policy, panels=panels).bind(source.target.domain, len(cases), groups)
    # Reserve only new inputs in the profile. Check overlap against the full
    # precursor as well for trials without a profile.
    prior = EvidenceLedger.from_dict(report.result.evidence)
    prior.reserve("followup", tokens, families=groups)
    evidence = EvidenceLedger()
    evidence.reserve("followup", tokens, families=groups)
    goal = source.goal
    if not any(name == "matches_reference" for name, _, _ in goal.rules):
        goal = replace(goal, constraints=(*goal.constraints, "matches_reference == 1"))
    paths, choices, names, callbacks = _paths(source, candidate, policy, controls, cases)
    if fixed:
        dispatch = _direct_key(choices[digest(candidate)])
        if any(_direct_key(path) == dispatch for path in paths.values()):
            # A pair of identical paths cannot save work. Do not pay for noise.
            raise RedundantControl("the fixed setting is already available as a direct control")
    _applicable(trial, candidate, cases, names)
    units = (len(paths) + 1) * (len(cases) * source.repeats + len(source.roster.regressions))
    arms = len(paths) + 1
    if budget is None:
        budget = Budget(
            evaluations=arms, compute_units=units, model_calls=0, tokens=0, max_cost_usd=0
        )
    if not isinstance(budget, Budget):
        raise TypeError("supply a follow-up budget")
    if budget.evaluations < arms or (
        budget.compute_units is not None and budget.compute_units < units
    ):
        raise BudgetExceeded("insufficient budget for the complete follow-up")
    if budget.compute_units is None:
        budget = replace(budget, compute_units=units)
    body = dict(
        schema="librsi.followup-plan/v2" if fixed else "librsi.followup-plan/v1",
        source_root=digest(report.result.to_dict()),
        run_id=report.result.run_id,
        component=trial.plan["component"],
        source_plan=digest(trial.plan),
        candidate=candidate,
        baseline=report.fallback,
        controls=names,
        mode=mode,
        routed=source.raw is not source.target,
        objective=asdict(goal),
        policy=policy.to_dict(),
        price_source=origin,
        prior_cost=_reported(paid),
        extra_cost=extra_cost,
        host_seconds=host_seconds,
        budget=asdict(budget),
        maximum_calls=units,
        evaluations=arms,
        requests=len(cases),
        retain_measurements=retain_measurements,
        groups=len(set(groups)),
        repeats=source.repeats,
        regression_cases=len(source.roster.regressions),
        workload_root=digest(tokens),
        deployment_authorized=False,
    )
    pilot = report.result.pilot
    if pilot_plan != (pilot["plan_root"] if pilot is not None else None):
        raise ValueError("missing or changed pilot invoice")
    if pilot is not None:
        body["pilot_plan"] = pilot_plan
        body["pilot_decision"] = pilot["decision_root"]
    if _units(body["prior_cost"]) != paid:
        body["prior_ratio"] = [paid.numerator, paid.denominator]
    evidence.seal(
        "followup",
        candidates=[digest([k, v]) for k, v in {**names, "candidate": candidate}.items()],
        scorer=digest(body),
    )
    body["evidence_root"] = digest(evidence.to_dict())
    plan = FrozenMap({**body, "root": digest(body)})
    return Design(
        plan,
        cases,
        groups,
        evidence,
        budget,
        goal,
        policy,
        paid,
        MappingProxyType(paths),
        MappingProxyType(choices),
        callbacks,
    )
