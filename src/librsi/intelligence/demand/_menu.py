"""Compare owner-priced alternatives without brokering, dispatching or buying."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil

from ...discovery.economics import _amount
from ...identity import digest
from ...resources.allocation import _price
from ..contracts import _expiry, _pin
from ..opportunities import Signal, _timestamp
from ..selection import _APPRAISAL_ONLY, Offer, PolicyBinding, Selection, choose
from ._evidence import Assessment
from ._leads import Check, Lead, Permit, _allowed
from ._needs import Demand


@dataclass(frozen=True, slots=True, kw_only=True)
class Alternative:
    """One complete forecast for the recipient's declared horizon.

    The host estimates a joint route once, including interactions. Downside
    is the host's valuation of evidence uncertainty, already included in the
    offer's total allowance. An absent valuation is never interpreted as zero.
    The optional forecast pins the private model behind the amounts. Evaluation,
    sponsorship and contribution can be priced independently of commissioning.
    """

    demand: str
    offer: Offer
    expires_at: int
    leads: tuple[Lead, ...] = ()
    assessment: Assessment | None = None
    downside: float | None = None
    forecast: str | None = None

    def __post_init__(self) -> None:
        _pin(self.demand)
        _expiry(self.expires_at)
        if self.forecast is not None:
            _pin(self.forecast)
        if type(self.offer) is not Offer:
            raise TypeError("use an owner-priced Offer")
        if type(self.leads) not in (tuple, list) or any(
            type(lead) is not Lead for lead in self.leads
        ):
            raise TypeError("require exact leads")
        object.__setattr__(self, "leads", tuple(self.leads))
        kind = self.offer.kind
        if kind in ("local", "experiment", "computation", "model"):
            if self.leads:
                raise ValueError("a direct method cannot carry an external listing")
        else:
            if self.offer.sources != tuple(lead.root for lead in self.leads):
                raise ValueError("identify each listed source by its exact lead root in order")
            if (kind == "combined") != (len(self.leads) > 1):
                raise ValueError("price a combination as one joint route")
            if len({(k.issuer, k.item) for k in self.leads}) != len(self.leads):
                raise ValueError("do not combine revisions of one item")
            intent = "commission" if kind == "research" else "acquire"
            if kind in _APPRAISAL_ONLY:
                intent = kind
            if any(k.intent != intent for k in self.leads):
                raise ValueError("lead intent differs from proposed use")
        if self.assessment is not None and (
            type(self.assessment) is not Assessment
            or not self.leads
            or self.assessment.demand != self.demand
            or self.assessment.request.sources != self.offer.sources
        ):
            raise ValueError("require a joint assessment of these exact sources and demand")
        if self.downside is not None:
            _amount(self.downside)
            if self.assessment is None:
                raise ValueError("supply the evidence behind a downside valuation")

    @property
    def root(self) -> str:
        route = digest(
            [
                "librsi.alternative/v1",
                self.demand,
                self.offer.root,
                self.expires_at,
                self.assessment.root if self.assessment else None,
                self.downside,
            ]
        )
        if self.forecast is None:
            return route
        return digest(["librsi.priced-forecast/v1", route, self.forecast])


def _screen(demand: Demand, item: Alternative, permit: Permit, now: int) -> Offer:
    offer = item.offer
    pin = item.demand
    blocked = set(offer.blocked)
    if now >= item.expires_at:
        blocked.add("expired_quote")
    if demand.status == "satisfied":
        blocked.add("goal_met")
    if demand.target.origin == "inferred" and not _allowed(
        permit, Check(pin, "confirm-objective", demand.target.root)
    ):
        blocked.add("unconfirmed_objective")
    if item.leads:
        # Inspection, interpretation and eligibility are independent. An
        # unavailable outside service need not prevent a direct alternative.
        if not all(
            now < lead.expires_at and _allowed(permit, Check(pin, "inspect", lead.root))
            for lead in item.leads
        ):
            blocked.add("lead_unavailable")
        elif not _allowed(permit, Check(pin, "appraise", item.root)):
            blocked.add("unapproved_terms")
        if offer.kind != "research" and offer.kind not in _APPRAISAL_ONLY:
            if demand.status == "unresolved":
                blocked.add("incomplete_objective")
            if item.assessment is None:
                blocked.add("missing_assessment")
    if item.assessment is not None:
        assessment = item.assessment
        result = assessment.evidence
        if not result.issued_at <= now < result.expires_at:
            blocked.add("stale_assessment")
        if result.status != "supported":
            blocked.add("applicability:" + result.status)
        if result.verification not in ("conditional", "verified"):
            blocked.add("verification:" + result.verification)
        if result.uncertainty is None or item.downside is None:
            blocked.add("unknown_downside")
        elif _price(offer.uncertainty) < _price(item.downside):
            blocked.add("underpriced_downside")
        if not blocked and not _allowed(permit, Check(pin, "use-evidence", assessment.root)):
            blocked.add("unconfirmed_premises")
    return replace(offer, blocked=tuple(sorted(blocked)))


def _deny(_: Check) -> bool:
    return False


def _menu(
    demand: Demand, alternatives: Sequence[Alternative]
) -> tuple[tuple[Alternative, ...], str]:
    pin = demand.root
    menu = tuple(alternatives)
    if any(type(item) is not Alternative or item.demand != pin for item in menu):
        raise ValueError("alternatives must share one objective, context and horizon")
    if len({item.offer.name for item in menu}) != len(menu):
        raise ValueError("duplicate alternative")
    menu = tuple(sorted(menu, key=lambda a: a.offer.name))
    return menu, digest(["librsi.menu/v1", pin, [item.root for item in menu]])


def compare(
    demand: Demand,
    alternatives: Sequence[Alternative],
    *,
    now: int,
    available: float,
    permit: Permit = _deny,
    delay_price: float = 0,
    margin: float = 0,
    max_delay: float | None = None,
    policy: PolicyBinding | None = None,
) -> Selection:
    """Retain every comparison and reason, including the explicit stop option."""
    _timestamp(now)
    if type(demand) is not Demand:
        raise TypeError("supply a local demand")
    menu, binding = _menu(demand, alternatives)
    return choose(
        [_screen(demand, item, permit, now) for item in menu],
        available=available,
        context={"scope": demand.target.root},
        delay_price=delay_price,
        margin=margin,
        max_delay=max_delay,
        policy=policy,
        binding=binding,
    )


@dataclass(frozen=True, slots=True)
class PriceLimit:
    """What-if sensitivity to one price, in exact owner units. No bidding authority."""

    selection: str
    route: str
    competitor: str
    quantum: Fraction
    maximum: Fraction | None
    cash_limit: Fraction | None
    break_even: Fraction | None
    blocked: tuple[str, ...]


def price_limit(
    demand: Demand,
    alternatives: Sequence[Alternative],
    route: str,
    *,
    quantum: float,
    now: int,
    available: float,
    permit: Permit = _deny,
    delay_price: float = 0,
    margin: float = 0,
    max_delay: float | None = None,
) -> PriceLimit:
    """Highest whole price increment strictly beating the best feasible rival.

    Vary just the route's quoted cost, holding its other commitments fixed.
    The cash limit is inclusive. Matching a rival or the owner's margin is
    insufficient. This is a direct forecast, independent of learned advice.
    Every actual new quote requires another comparison and terms review.
    """
    tick = _price(_amount(quantum))
    if not tick:
        raise ValueError("supply a positive price increment")
    plan = compare(
        demand,
        alternatives,
        now=now,
        available=available,
        permit=permit,
        delay_price=delay_price,
        margin=margin,
        max_delay=max_delay,
    )
    if route not in plan.estimates:
        raise ValueError("unknown alternative")
    best = next(name for name in plan.ranking if name != route)
    row = plan.estimates[route]
    # A price change cannot clear a held premise, even if the owner chose
    # the same reason text as the native price or margin checks.
    blocked = set(row["offer"]["blocked"])
    blocked.update(set(row["reasons"]) - {"cap:dollars", "low_value"})
    if blocked:
        return PriceLimit(plan.root, route, best, tick, None, None, None, tuple(sorted(blocked)))

    def net(name: str) -> Fraction:
        result = plan.estimates[name]
        if "net_ratio" in result:
            return Fraction(*result["net_ratio"])
        return _price(result["net"])

    offer = row["offer"]
    cash = _price(available) - _price(offer["implementation"]) - _price(offer["verification"])
    threshold = _price(margin) if best == "stop" else max(_price(margin), net(best))
    limit = net(route) + _price(offer["cost"]) - threshold
    ticks = min(cash // tick, ceil(limit / tick) - 1)
    if cash < 0:
        blocked.add("fixed_cost")
    if limit <= 0:
        blocked.add("insufficient_advantage")
    return PriceLimit(
        plan.root,
        route,
        best,
        tick,
        ticks * tick if ticks >= 0 else None,
        cash,
        limit,
        tuple(sorted(blocked)),
    )


def commission(
    demand: Demand,
    alternatives: Sequence[Alternative],
    decision: Selection,
    signal: Signal,
    *,
    now: int,
    available: float,
    permit: Permit,
    policy: PolicyBinding | None = None,
) -> Signal:
    """Review an exact public brief after rechecking the menu. No order is sent."""
    if type(signal) is not Signal or signal.kind != "commission" or type(decision) is not Selection:
        raise TypeError("supply a commission signal and an owner selection")
    menu = tuple(alternatives)
    current = compare(
        demand,
        menu,
        now=now,
        available=available,
        permit=permit,
        delay_price=decision.delay_price,
        margin=decision.margin,
        max_delay=decision.max_delay,
        policy=policy,
    )
    if decision.root != current.root or current.choice is None:
        raise PermissionError("no current selection for this commission")
    selected = next(a for a in menu if a.offer.name == current.choice)
    if selected.offer.kind != "research":
        raise PermissionError("the owner chose another route")
    (lead,) = selected.leads
    if (
        signal.topic not in lead.topics
        or signal.topic != demand.target.topic
        or not signal.issued_at
        <= now
        < signal.expires_at
        <= min(lead.expires_at, selected.expires_at)
    ):
        raise PermissionError("brief is outside the selected topic or lifetime")
    subject = digest([current.root, signal.root])
    if not (
        _allowed(permit, Check(demand.root, "disclose", signal.root, lead.issuer))
        and _allowed(permit, Check(demand.root, "commission", subject, lead.issuer))
    ):
        raise PermissionError("owner must approve the exact brief, decision and destination")
    return signal
