"""Prospective quotes for competing investigations under one existing grant.

Estimates are hypothetical and contain only development information. The session
controller retains responsibility for reservations, fresh evidence and execution.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field, fields, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from ..experimental.evidence import _name
from ..experimental.statistics import _number
from ..identity import FrozenMap, digest

if TYPE_CHECKING:
    from ..sessions.host import Host
    from ..sessions.policies import Policy

type Vector = Mapping[str, float]
type Report = dict[str, Any]
type History = Sequence[Mapping[str, Any]]
_EMPTY = FrozenMap()


def _amount(value: float) -> float:
    if _number(value) < 0:
        raise ValueError("costs, widths and unit conversions must be nonnegative")
    return value


def _fraction(value: float) -> float:
    if _amount(value) > 1:
        raise ValueError("expected a fraction between zero and one")
    return value


def _vector(data: Vector, *, signed: bool = False) -> FrozenMap:
    for key, value in data.items():
        _name(key)
        _number(value) if signed else _amount(value)
    return FrozenMap(data)


def _names(values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, str) or len(set(values)) != len(values):
        raise ValueError("supply a sequence of distinct identifiers")
    return tuple(_name(v) for v in values)


@dataclass(frozen=True, slots=True)
class Option:
    """A proposed route with signed changes in favorable directions.

    The effect is the failure-adjusted marginal effect of the *whole* route.
    Named prerequisites contribute their outstanding costs once. Only the
    terminal effect is credited. External prerequisites must already be met.
    Delay is time in the same units as the caller's delay price. Risk applies
    to positive benefit independently of the policy's general risk haircut.
    """

    name: str
    kind: str
    cost: Vector
    gains: Vector
    _: KW_ONLY
    checks: Vector = field(default_factory=FrozenMap)
    uncertainty: Vector = field(default_factory=FrozenMap)
    requires: tuple[str, ...] = ()
    probability: float | None = None
    savings_per_use: float = 0.0
    risk: float = 0.0
    delay: float = 0.0
    quality: str = "assumed"
    feasible: bool = True
    funded: bool = True
    config: Mapping[str, Any] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        from ..sessions.host import amounts

        for key in (self.name, self.kind, self.quality):
            _name(key)
        if self.name == "stop":
            raise ValueError("stop is reserved for retaining the incumbent")
        if type(self.feasible) is not bool or type(self.funded) is not bool:
            raise ValueError("feasibility and funding require boolean declarations")
        if self.probability is not None:
            _fraction(self.probability)
        _fraction(self.risk)
        _amount(self.delay)
        _number(self.savings_per_use)
        if set(self.uncertainty) - self.gains.keys():
            raise ValueError("uncertainty must describe a proposed effect")
        object.__setattr__(self, "cost", amounts(self.cost))
        object.__setattr__(self, "checks", amounts(self.checks))
        object.__setattr__(self, "gains", _vector(self.gains, signed=True))
        object.__setattr__(self, "uncertainty", _vector(self.uncertainty))
        object.__setattr__(self, "config", FrozenMap(self.config))
        object.__setattr__(self, "requires", _names(self.requires))

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> Report:
        return FrozenMap({f.name: getattr(self, f.name) for f in fields(self)}).to_dict()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Option:
        return cls(**data)


def _order(
    name: str, dependencies: Mapping[str, Sequence[str]], completed: set[str]
) -> tuple[list[str], list[str]]:
    """Resolve shared prerequisites once in declared order, without recursion."""
    seen = set(completed)
    active: set[str] = set()
    steps: list[str] = []
    missing: list[str] = []
    stack = [(name, False)]
    while stack:
        key, ready = stack.pop()
        if ready:
            active.remove(key)
            seen.add(key)
            steps.append(key)
            continue
        if key in active:
            raise ValueError("cyclic action dependency")
        if key in seen:
            continue
        if key not in dependencies:
            missing.append(key)
            seen.add(key)
        else:
            active.add(key)
            stack.append((key, True))
            stack.extend((k, False) for k in reversed(dependencies[key]))
    return steps, missing


def static_paths(
    host: Host, available: set[int], completed: set[str], rounds_left: int
) -> dict[int, tuple[int, ...]]:
    """Complete, uniquely bound future paths in a frozen menu.

    A repeated method identifies no particular configuration. Keep such offers
    available for ordinary single-step decisions without guessing a chain.
    """
    spec = host.discovery
    if (
        not spec
        or spec.propose is not None
        or not host.routes
        or not spec.actions
        or rounds_left < 2
    ):
        return {}
    counts = Counter(r.method for r in host.routes)
    bound = {
        r.method: i
        for i, r in enumerate(host.routes)
        if i in available and counts[r.method] == 1 and r.method not in completed
    }
    dependencies = {k: spec.actions[k].requires for k in bound}
    paths = {}
    for name, requires in dependencies.items():
        if not set(requires) - completed:
            continue
        steps, missing = _order(name, dependencies, completed)
        if missing or len(steps) > rounds_left:
            continue
        if not host.exploratory:
            gates = sum(not spec.actions[k].diagnostic for k in steps)
            if gates > min(len(host.cohorts.confirmations), len(host.cohorts.verifications)):
                continue
        paths[bound[name]] = tuple(bound[k] for k in steps)
    return paths


def _adjust(value: Decimal, survival: Decimal) -> Decimal:
    return value * survival if value > 0 else value


def _price(
    option: Option, steps: Sequence[Option], prices: Vector, delay_price: float
) -> tuple[float | None, float, float, float, Decimal]:
    """Return priced effects, delay, delay cost and survival of the whole route."""
    survival, delay = Decimal(1), Decimal(0)
    for step in steps:
        survival *= 1 - Decimal(str(step.risk))
        delay += Decimal(str(step.delay))
    late = float(delay * Decimal(str(delay_price)))
    if not option.gains or option.gains.keys() - prices.keys():
        return None, 0.0, float(delay), late, survival
    effects = [Decimal(str(effect)) * Decimal(str(prices[k])) for k, effect in option.gains.items()]
    effects.append(Decimal(str(option.savings_per_use)))
    positive = sum((_adjust(x, survival) for x in effects if x > 0), Decimal(0))
    negative = sum((x for x in effects if x < 0), Decimal(0))
    return float(positive), float(negative), float(delay), late, survival


def _frontier(estimates: Mapping[str, Report], eligible: Sequence[str]) -> list[str]:
    """Compare only complete effect vectors. No absent metric counts as a zero."""

    def dominates(a: Report, b: Report) -> bool:
        if a["gains"].keys() != b["gains"].keys():
            return False
        deltas = [a["gains"][k] - b["gains"][k] for k in a["gains"]]
        deltas.extend(
            b["cost"].get(k, 0) - a["cost"].get(k, 0) for k in a["cost"].keys() | b["cost"].keys()
        )
        deltas.extend(
            (
                b["risk"] - a["risk"],
                b["delay"] - a["delay"],
                a["savings_per_use"] - b["savings_per_use"],
            )
        )
        return min(deltas) >= 0 and max(deltas) > 0

    return sorted(
        key
        for key in eligible
        if not any(dominates(estimates[other], estimates[key]) for other in eligible)
    )


def rank(
    options: Sequence[Option],
    *,
    available: Vector,
    policy: Policy | None = None,
    history: History = (),
    completed: Sequence[str] = (),
    mandatory: Vector = _EMPTY,
    preparation: Vector = _EMPTY,
    prices: Vector = _EMPTY,
    after_review: int = 0,
    hard_stop: str | None = None,
    due: bool = True,
    delay_price: float = 0.0,
    remaining: float | None = None,
    space_size: int | None = None,
    probe_history: History | None = None,
    methods: Mapping[str, str] | None = None,
) -> Report:
    """Rank routes, returning the first executable step of the chosen route.

    Pass remaining *balances*, including any still unreserved mandatory costs.
    Already protected funds must be excluded from both amounts. Recompute after
    each step. Price any outstanding one-time preparation separately from
    the individual stages. An estimate grants no authority to dispatch.
    A registered search engine may supply a method per alternative. Preserve
    its order for equal offers and count diversity by method, not ticket ID.
    """
    from ..sessions.host import amounts, total
    from ..sessions.policies import Policy

    amounts(available)
    amounts(mandatory)
    amounts(preparation)
    _amount(delay_price)
    if type(due) is not bool:
        raise ValueError("declare whether the scheduled slot is due")
    menu = {item.name: item for item in options}
    if len(menu) != len(options):
        raise ValueError("action identifiers must be unique")
    if methods is not None and methods.keys() != menu.keys():
        raise ValueError("supply exactly one method per alternative")
    done = set(_names(completed))
    policy = policy or Policy()
    if remaining is None and "dollars" in available:
        remaining = max(
            0.0,
            float(Decimal(str(available["dollars"])) - Decimal(str(mandatory.get("dollars", 0)))),
        )
    if remaining is not None:
        _amount(remaining)
    estimates: dict[str, Report] = {}
    quotes: dict[str, Report] = {}
    priority: dict[str, float] = {}
    plans = {}
    dependencies = {k: item.requires for k, item in menu.items()}
    for name in menu:
        keys, missing = _order(name, dependencies, done)
        steps = [menu[key] for key in keys]
        reasons = [f"missing:{key}" for key in missing]
        for item in steps:
            if not item.feasible:
                reasons.append(f"infeasible:{item.name}")
            if not item.funded:
                reasons.append(f"unfunded:{item.name}")
        if not steps:
            reasons.append("already_completed")
        quote = total(preparation, *(total(s.cost, s.checks) for s in steps))
        cost = total(quote, mandatory)
        for unit, amount in cost.items():
            if amount > available.get(unit, 0):
                reasons.append(f"cap:{unit}")
        if (
            remaining is not None
            and quote.get("dollars", 0) > remaining
            and "cap:dollars" not in reasons
        ):
            reasons.append("cap:dollars")
        plans[name] = (steps, reasons, quote, cost)
    # An inadmissible experiment on an unrelated outcome must not change the
    # units, ranking or prices of the surviving menu.
    dimensions = {
        k for name, (_, reasons, _, _) in plans.items() if not reasons for k in menu[name].gains
    }
    rates = dict(_vector(prices))
    if len(dimensions) == 1 and policy.dollars_per_unit is not None:
        rates.setdefault(next(iter(dimensions)), policy.dollars_per_unit)
    for name, (steps, reasons, quote, cost) in plans.items():
        option = menu[name]
        positive, negative, delay, late, survival = _price(option, steps, rates, delay_price)
        if positive is not None:
            score = positive + negative
        elif len(dimensions) == 1 and option.gains:
            effect = next(iter(option.gains.values()))
            score = float(_adjust(Decimal(str(effect)), survival))
        else:
            score = 0.0
        priority[name] = score
        price = total(cost, {"dollars": late})["dollars"]
        # Bind the complete monetary projection to Policy. Keep unsupported
        # estimates distinct from a free, zero-benefit experiment.
        if policy.economic and positive is None:
            reasons.append("missing_conversion")
        estimates[name] = dict(
            option.to_dict(),
            cost=cost,
            steps=[s.name for s in steps],
            risk=float(1 - survival),
            delay=delay,
            delay_cost=late,
            eligible=not reasons,
            reasons=reasons,
            score=score,
            net=None,
        )
        first = steps[0] if steps else option
        quotes[name] = dict(
            cost=price,
            quote=quote,
            method=_name(methods[first.name]) if methods is not None else first.name,
            config=first.config or {"action": first.name},
            expected_gain=positive,
            savings_per_use=negative,
            probability=option.probability,
            funded=not reasons,
        )
    ordered = sorted(
        menu, key=lambda k: (-priority[k], quotes[k]["cost"], k if methods is None else "")
    )
    eligible = [k for k in ordered if estimates[k]["eligible"]]
    frontier = _frontier(estimates, eligible)
    # Only a real unresolved choice warrants a request for preferences.
    if len(dimensions) > 1 and not dimensions <= rates.keys():
        ordered.sort(key=lambda name: name not in frontier)
    active = replace(policy, dollars_per_unit=1) if rates else policy
    decision = active.decide(
        history,
        [quotes[k] for k in ordered],
        after_review=after_review,
        remaining=remaining if policy.exploration else None,
        hard_stop=hard_stop if due or hard_stop else "not_due",
        space_size=space_size,
        probe_history=probe_history,
    )
    for key, estimate in zip(ordered, decision["estimates"], strict=True):
        row = estimates[key]
        row.update(
            net=estimate["net"] if quotes[key]["expected_gain"] is not None else None,
            benefit=estimate["benefit"] if quotes[key]["expected_gain"] is not None else None,
            uses=estimate.get("uses") if quotes[key]["expected_gain"] is not None else None,
            cost_per_success=estimate["cost_per_success"],
        )
        if (
            row["eligible"]
            and policy.economic
            and (row["net"] is None or row["net"] <= policy.margin)
        ):
            row["reasons"].append("low_value" if row["net"] is not None else "missing_conversion")
        if (
            row["eligible"]
            and policy.least_cost
            and not decision["target_met"]
            and row["cost_per_success"] is None
        ):
            row["reasons"].append("missing_probability")
        row["eligible"] = not row["reasons"]
    eligible = [k for k in ordered if estimates[k]["eligible"]]
    if policy.economic:
        eligible.sort(key=lambda k: -estimates[k]["net"])
    if policy.least_cost and not decision["target_met"]:
        eligible.sort(key=lambda k: estimates[k]["cost_per_success"])
    frontier = _frontier(estimates, eligible)
    reason = decision["reason"]
    choice = decision["choice"]
    route = None if choice is None else ordered[choice]
    if (
        route is not None
        and not dimensions <= rates.keys()
        and len(dimensions) > 1
        and not (policy.least_cost and not decision["target_met"])
    ):
        # Retaining the incumbent is also an alternative. Even a sole
        # investigation can require trading one outcome against another.
        gains = menu[route].gains.values()
        conflict = min(gains, default=0) < 0 < max(gains, default=0)
        if conflict or len({digest(menu[k].gains) for k in frontier}) > 1:
            route, reason = None, "tradeoff_review"
    if (
        not hard_stop
        and reason == "budget_exhausted"
        and any(r["reasons"] == ["missing_conversion"] for r in estimates.values())
    ):
        reason = "insufficient_information"
    if reason != decision["reason"]:
        decision = dict(
            decision,
            reason=reason,
            choice=None,
            rationale="Competing outcomes need an explicit preference."
            if reason == "tradeoff_review"
            else "Missing a monetary conversion for the proposed effects.",
        )
    if route is not None:
        eligible.remove(route)
        eligible.insert(0, route)
    return dict(
        choice=estimates[route]["steps"][0] if route else None,
        route=route,
        reason=reason,
        ranking=[*eligible, "stop"],
        frontier=frontier,
        estimates=estimates,
        stop={"cost": {}, "gain": 0.0, "retains_incumbent": True},
        decision=decision,
    )


def information(
    prior: float,
    posterior: float | Mapping[str, float],
    *,
    cost: float,
    probabilities: Vector | None = None,
    family: str | None = None,
    observed: Sequence[str] = (),
    delay_cost: float = 0,
    risk: float = 0,
    reliable: bool = True,
    sensitivity: Sequence[Vector] = (),
) -> Report:
    """Price mutually exclusive answers in the same currency and horizon.

    Each supplied value is the *best feasible downstream net value*, excluding
    the probe fee. A scalar posterior is an already averaged best value. Zero
    is always available by stopping. Priors and fees must be explicit.
    """
    _amount(cost)
    _amount(delay_cost)
    _fraction(risk)
    if type(reliable) is not bool:
        raise ValueError("declare whether the outcome model is reliable")
    current = max(0.0, _number(prior))
    if family is not None and _name(family) in _names(observed):
        return dict(reason="already_observed", gross=0.0, net=None, buy=False)
    if isinstance(posterior, Mapping):
        if not posterior or probabilities is None:
            raise ValueError("each answer needs a value and probability")
        best = {k: Decimal(str(max(0.0, _number(v)))) for k, v in posterior.items()}
        models = (probabilities, *sensitivity)
    else:
        if probabilities is not None or sensitivity:
            raise ValueError("provide per-answer values for scenario analysis")
        best = {"expected": Decimal(str(max(0.0, _number(posterior))))}
        models = ({"expected": 1.0},)
    expectations, nets = [], []
    for model in models:
        weights = {k: Decimal(str(_fraction(v))) for k, v in _vector(model).items()}
        mass = sum(weights.values(), Decimal(0))
        if weights.keys() != best.keys() or abs(mass - 1) > Decimal("1e-12"):
            raise ValueError("probabilities must describe all answers and sum to one")
        expected = sum((best[k] * w for k, w in weights.items()), Decimal(0)) / mass
        benefit = _adjust(expected - Decimal(str(current)), 1 - Decimal(str(risk)))
        net = benefit - Decimal(str(cost)) - Decimal(str(delay_cost))
        expectations.append(expected)
        nets.append(_number(float(net)))
    uncertain = not reliable or min(nets) <= 0 < max(nets)
    return dict(
        reason="uncertain" if uncertain else "valuable" if nets[0] > 0 else "low_value",
        prior=current,
        posterior=float(expectations[0]),
        gross=float(expectations[0] - Decimal(str(current))),
        cost=cost,
        delay_cost=delay_cost,
        risk=risk,
        net=None if uncertain else nets[0],
        sensitivity=[min(nets), max(nets)],
        buy=not uncertain and nets[0] > 0,
    )


def quote_probe(
    probe: Option,
    current: Sequence[Option],
    answers: Mapping[str, Sequence[Option]],
    *,
    probabilities: Vector,
    available: Vector,
    policy: Policy,
    family: str,
    observed: Sequence[str] = (),
    prices: Vector = _EMPTY,
    mandatory: Vector = _EMPTY,
    completed: Sequence[str] = (),
    delay_price: float = 0,
    reliable: bool = True,
    sensitivity: Sequence[Vector] = (),
) -> Report:
    """Value a pure information purchase, accounting for downstream affordability."""
    from ..sessions.host import total

    # A fixed policy can ask for an economic comparison without changing the
    # session policy. No price may be inferred from an unknown conversion.
    appraisal = replace(
        policy, economic=True, least_cost=False, exploration=None, increment=None, min_gain=None
    )
    funded = rank(
        [probe],
        available=available,
        completed=completed,
        mandatory=mandatory,
        delay_price=delay_price,
    )["estimates"][probe.name]
    if not funded["eligible"]:
        return dict(reason="ineligible_probe", reasons=funded["reasons"], buy=False, net=None)
    remaining = dict(available)
    for key, amount in total(probe.cost, probe.checks).items():
        if key != "memory_mb" and key in remaining:
            remaining[key] = float(Decimal(str(remaining[key])) - Decimal(str(amount)))

    dimensions: set[str] = set()

    def best(options: Sequence[Option], room: Vector, solved: Sequence[str]) -> Report:
        result = rank(
            options,
            available=room,
            policy=appraisal,
            prices=prices,
            mandatory=mandatory,
            delay_price=delay_price,
            completed=solved,
        )
        # A scalar price can describe only one unit across the *entire*
        # decision tree. A different outcome could appear only after an
        # answer. Never infer a price for it from a single-axis branch.
        for item in result["estimates"].values():
            if set(item["reasons"]) <= {"low_value", "missing_conversion"}:
                dimensions.update(item["gains"])
        if result["reason"] == "insufficient_information" or (
            len(dimensions) > 1 and not dimensions <= prices.keys()
        ):
            raise ValueError("supply a common horizon and conversion for downstream choices")
        route = result["route"]
        return dict(
            route=route or "stop", value=result["estimates"][route]["net"] if route else 0.0
        )

    before = best(current, available, completed)
    after = {key: best(menu, remaining, (*completed, probe.name)) for key, menu in answers.items()}
    result = information(
        before["value"],
        {key: item["value"] for key, item in after.items()},
        cost=total(probe.cost, probe.checks).get("dollars", 0.0),
        probabilities=probabilities,
        family=family,
        observed=observed,
        delay_cost=funded["delay_cost"],
        risk=probe.risk,
        reliable=reliable,
        sensitivity=sensitivity,
    )
    return {**result, "current": before, "decisions": after}
