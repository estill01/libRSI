"""Choose among owner-appraised sources without granting permission or dispatching.

The ordinary forecast uses the session economic policy. An optional, independently
qualified Discovery research policy can advise within that same funded menu.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, fields, replace
from fractions import Fraction
from typing import Any

from ..discovery._journal import context as public_context
from ..discovery._journal import pins
from ..discovery.calibration import prospect, resolve
from ..discovery.economics import _amount, _fraction, _names
from ..discovery.learning import Episode, ResearchMemory, ResearchTask
from ..discovery.records import label, number
from ..identity import FrozenMap, digest
from ..resources.allocation import _display, _price
from ..sessions.policies import Policy
from .contracts import _names as _source_names
from .contracts import _pin

__all__ = ["Offer", "PolicyBinding", "Selection", "choose"]

_SCHEMA = "intelligence.selection.v1"
# A willingness to investigate or participate is not an advisory dispatch.
_APPRAISAL_ONLY = frozenset(("evaluate", "sponsor", "contribute"))
_KINDS = frozenset(
    (
        "local",
        "model",
        "computation",
        "knowledge",
        "license",
        "advice",
        "research",
        "experiment",
        "combined",
    )
)
type Row = dict[str, Any]


def _body(record: Offer | Selection) -> Row:
    return FrozenMap({f.name: getattr(record, f.name) for f in fields(record)}).to_dict()


@dataclass(frozen=True, slots=True)
class Offer:
    """One host estimate for a whole route in one currency and one horizon.

    Sources are ordered identities including versions. Cost caps acquisition
    alone. Verification and implementation are additional mandatory outlays.
    Delay is in seconds. A missing benefit never authorizes a speculative call.
    """

    name: str
    kind: str
    sources: tuple[str, ...]
    benefit: float | None
    cost: float
    _: KW_ONLY
    verification: float = 0
    implementation: float = 0
    uncertainty: float = 0
    delay: float = 0
    risk: float = 0
    blocked: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if label(self.name) == "stop" or self.kind not in _KINDS | _APPRAISAL_ONLY:
            raise ValueError("reserved offer name or invalid intelligence kind")
        if not self.sources:
            raise ValueError("identify the ordered source or combination")
        if not isinstance(self.blocked, (tuple, list)):
            raise ValueError("supply a sequence of restrictions")
        object.__setattr__(self, "sources", _source_names(self.sources))
        object.__setattr__(self, "blocked", tuple(sorted(_names(self.blocked))))
        if self.benefit is not None:
            number(self.benefit)
        for value in (
            self.cost,
            self.verification,
            self.implementation,
            self.uncertainty,
            self.delay,
        ):
            _amount(value)
        _fraction(self.risk)

    @property
    def _outlay(self) -> Fraction:
        return _price(self.cost) + _price(self.verification) + _price(self.implementation)

    @property
    def total(self) -> float:
        return _display(self._outlay)

    def to_dict(self) -> Row:
        return _body(self)

    @property
    def root(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class PolicyBinding:
    """Pin an approved revision and its live authorization, never an untested model."""

    memory: ResearchMemory
    scope: str
    dependencies: Mapping[str, str]
    expected: str

    def __post_init__(self) -> None:
        if not isinstance(self.memory, ResearchMemory):
            raise TypeError("supply a local ResearchMemory")
        label(self.scope)
        label(self.expected)
        object.__setattr__(self, "dependencies", pins(self.dependencies))


def _show(row: Row, key: str, value: Fraction | None) -> None:
    row[key] = None if value is None else _display(value)
    if value is not None and _price(row[key]) != value:
        row[key + "_ratio"] = [value.numerator, value.denominator]


def _estimate(
    offer: Offer,
    available: float,
    delay_price: float,
    max_delay: float | None,
    margin: float,
) -> tuple[Row, Fraction | None]:
    cash = offer._outlay
    delay = _price(offer.delay) * _price(delay_price)
    # The native policy discounts upside only. Charge the entire width as a
    # downside, and keep the time penalty separate from the cash admission test.
    policy = Policy(economic=True, dollars_per_unit=1, uses_per_period=1, risk=offer.risk)
    _, net = policy._value(cost=cash + delay, gain=offer.benefit, savings=-offer.uncertainty)
    row: Row = dict(offer=offer.to_dict(), offer_root=offer.root, evidence=None)
    _show(row, "total", cash)
    _show(row, "delay_cost", delay)
    _show(row, "benefit", None if net is None else net + cash + delay)
    _show(row, "net", net)
    reasons = list(offer.blocked)
    if cash > _price(available):
        reasons.append("cap:dollars")
    if max_delay is not None and _price(offer.delay) > _price(max_delay):
        reasons.append("cap:delay")
    if net is None:
        reasons.append("insufficient_information")
    elif net <= _price(margin) or row["net"] <= 0:
        reasons.append("low_value")
    row.update(eligible=not reasons, reasons=reasons)
    return row, net


@dataclass(frozen=True, slots=True)
class Selection:
    """Immutable owner receipt. Only a recommendation, including when learned."""

    choice: str | None
    default: str | None
    ranking: tuple[str, ...]
    reason: str
    estimates: FrozenMap
    context: FrozenMap
    available: float
    delay_price: float
    margin: float
    max_delay: float | None
    policy: FrozenMap
    binding: str | None = None

    def to_dict(self) -> Row:
        body = _body(self)
        if self.binding is None:
            body.pop("binding")
        return {"schema": _SCHEMA, **body}

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def validate(self) -> None:
        """Check recorded prices, eligibility and decision shape without consulting a store.

        Historical evidence cannot establish that the policy was authorized.
        Compare the root to an independent commitment before relying on this record.
        """
        try:
            base = choose(
                [Offer(**row["offer"]) for row in self.estimates.values()],
                context=self.context,
                available=self.available,
                margin=self.margin,
                delay_price=self.delay_price,
                max_delay=self.max_delay,
                binding=self.binding,
            )
            status = self.policy["status"]
            if status != "unconfigured":
                details = dict(
                    expected=label(self.policy["expected"]),
                    scope=label(self.policy["scope"]),
                    dependencies=pins(self.policy["dependencies"]),
                    status=status,
                    changed=False,
                )
                if status == "unavailable":
                    base = replace(base, policy=FrozenMap(details))
                elif status in ("advised", "abstained"):
                    details.update(
                        reason=label(self.policy["reason"]),
                        advice=self.policy["advice"],
                        training_cost=_amount(self.policy["training_cost"]),
                    )
                    support = {
                        name: row["evidence"]
                        for name, row in self.estimates.items()
                        if row["evidence"] is not None
                    }
                    base = _project(base, details, support)
                else:
                    raise ValueError("unknown acquisition policy status")
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("invalid selection record") from error
        if self.root != base.root:
            raise ValueError("selection contradicts the recorded offers or policy")

    @staticmethod
    def verify(
        document: Mapping[str, Any], *, expected: str, policy: PolicyBinding | None = None
    ) -> Selection:
        """Recompute from an owner-pinned snapshot and, if used, current approval."""
        if document.get("schema") != _SCHEMA or digest(document) != expected:
            raise ValueError("selection schema or digest mismatch")
        try:
            replayed = choose(
                [Offer(**row["offer"]) for row in document["estimates"].values()],
                context=document["context"],
                available=document["available"],
                margin=document["margin"],
                delay_price=document["delay_price"],
                max_delay=document["max_delay"],
                binding=document.get("binding"),
                policy=policy,
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("invalid selection document") from error
        if replayed.root != expected:
            raise ValueError("selection or effective approval changed")
        return replayed

    def _research(self) -> tuple[FrozenMap, dict[str, float]]:
        # Names alone do not pin a source. Match exactly on context and on the
        # ordered components of every eligible route. Reprice under today's fees.
        routes = {}
        quotes: dict[str, float] = {"stop": 0}
        for name, row in self.estimates.items():
            if row["eligible"]:
                offer = row["offer"]
                routes[name] = {
                    k: offer[k] for k in ("kind", "sources", "risk", "delay", "uncertainty")
                }
                # ResearchPolicy takes floating quotes. Never round a charge
                # down for comparison when the actual cash sum lies between ticks.
                total = row["total"]
                exact = Fraction(*row["total_ratio"]) if "total_ratio" in row else _price(total)
                q = float(total)
                quotes[name] = math.nextafter(q, math.inf) if _price(q) < exact else q
        features = FrozenMap(
            {
                "protocol": _SCHEMA,
                "regime": digest(self.context),
                "menu": digest([routes, self.delay_price, self.margin, self.max_delay]),
            }
        )
        return features, quotes

    def task(
        self, *, task_id: str, adaptive: str, transfer: str, lineage: tuple[str, ...] = ()
    ) -> ResearchTask:
        """Freeze native assessment controls before observing any protected score."""
        features, quotes = self._research()
        return ResearchTask(
            task_id,
            _SCHEMA,
            "generation",
            features,
            quotes,
            self.default or "stop",
            adaptive,
            transfer,
            self.available,
            lineage=lineage,
        )

    def episode(
        self,
        *,
        run_id: str,
        cost: float,
        before: float | None = None,
        after: float | None = None,
        elapsed: float | None = None,
        failure: str | None = None,
        lineage: tuple[str, ...] = (),
        step: int = 0,
        uncertainty: float = 0,
        role: str = "development",
    ) -> Episode:
        """Prepare a development record. Only the owner can attest to a matched pair.

        Higher utility is better. Report inclusive monetary cost even for a
        failure. Supply measured seconds for a time-sensitive comparison.
        """
        if role != "development":
            raise PermissionError("only development outcomes can train acquisition")
        _amount(cost)
        _amount(uncertainty)
        if elapsed is not None:
            _amount(elapsed)
        features, quotes = self._research()
        choice = self.choice or "stop"
        observation: Row = {
            "selection": self.root,
            "forecast": self.forecast(run_id=run_id, step=step)["seal"],
        }
        reward = None
        components: tuple[str, ...] = ()
        if self.choice is None:
            if cost or failure is not None or before is not None or after is not None or elapsed:
                raise ValueError("a stop cannot claim work")
            status = "stopped"
        else:
            row = self.estimates[choice]
            selected = Offer(**row["offer"])
            components = selected.sources
            observation.update(offer=row["offer_root"], overrun=_price(cost) > selected._outlay)
            if elapsed is not None:
                observation["elapsed"] = elapsed
                observation["late"] = self.max_delay is not None and elapsed > self.max_delay
            if failure is not None:
                if before is not None or after is not None:
                    raise ValueError("failed calls have no paired outcome")
                status = "failed"
            else:
                if (
                    before is None
                    or after is None
                    or (elapsed is None and (self.delay_price or self.max_delay is not None))
                ):
                    raise ValueError("supply paired measurements and any priced time")
                number(before)
                number(after)
                observation.update(before=before, after=after)
                if observation["overrun"]:
                    status, failure = "invalid", "overrun"
                elif observation.get("late"):
                    status, failure = "invalid", "late"
                else:
                    status = "observed"
                    reward = _display(
                        _price(after)
                        - _price(before)
                        - _price(elapsed or 0) * _price(self.delay_price)
                    )
        return Episode(
            run_id,
            step,
            _SCHEMA,
            "generation",
            features,
            quotes,
            choice,
            reward,
            cost,
            status=status,
            failure=failure,
            lineage=lineage,
            components=components,
            uncertainty=uncertainty,
            observation=observation,
            reason=self.reason,
        )

    def forecast(self, *, run_id: str, step: int = 0) -> Row:
        """Seal prospective net estimates by source combination for calibration."""
        if type(step) is not int or step < 0:
            raise ValueError("invalid development step")
        checkpoint = digest([label(run_id), step])
        predictions = {}
        for name, row in self.estimates.items():
            method = row["offer"]
            width = method["uncertainty"]
            predictions[name] = dict(
                kind=digest([method["kind"], method["sources"]]),
                gain=None
                if row["net"] is None
                else _display(
                    (Fraction(*row["net_ratio"]) if "net_ratio" in row else _price(row["net"]))
                    + _price(width)
                ),
                width=width,
            )
        return prospect(
            checkpoint,
            predictions,
            self.choice or "stop",
            family=_SCHEMA,
            horizon=1,
            regime=digest(self.context),
        )

    def realized(self, episode: Episode) -> Row:
        """Resolve this choice only. Never impute results for untried methods."""
        observed = episode.observation
        if observed.get("selection") != self.root:
            raise ValueError("development record belongs to another selection")
        reconstructed = self.episode(
            run_id=episode.run_id,
            step=episode.step,
            cost=episode.cost,
            lineage=episode.lineage,
            uncertainty=episode.uncertainty or 0,
            elapsed=observed.get("elapsed"),
            before=observed.get("before"),
            after=observed.get("after"),
            failure=episode.failure if episode.status == "failed" else None,
        )
        if reconstructed.root != episode.root:
            raise ValueError("outcome differs from the paired evidence")
        known = (
            {}
            if episode.reward is None
            else {episode.choice: _display(_price(episode.reward) - _price(episode.cost))}
        )
        return resolve(self.forecast(run_id=episode.run_id, step=episode.step), known)


def _advise(base: Selection, binding: PolicyBinding) -> Selection:
    policy = binding.memory.active(
        scope=binding.scope, dependencies=binding.dependencies, expected=binding.expected
    )
    details: Row = dict(
        status="unavailable",
        changed=False,
        expected=binding.expected,
        scope=binding.scope,
        dependencies=binding.dependencies,
    )
    if policy is None or policy.price != 1:
        return replace(base, policy=FrozenMap(details))
    features, quotes = base._research()
    fallback = base.default or "stop"
    advice = policy.choose(
        stage="generation",
        features=features,
        alternatives=quotes,
        fallback=fallback,
        budget=base.available,
    )
    details.update(
        status="abstained" if advice.abstained else "advised",
        reason=advice.reason,
        advice=advice.choice,
        training_cost=policy.training_cost,
    )
    return _project(base, details, advice.estimates)


def _project(base: Selection, details: Row, support: Mapping[str, Any]) -> Selection:
    """Apply the host's final economic veto to a captured recommendation."""
    fallback = base.default or "stop"
    selected = details["advice"]
    abstained = details["status"] == "abstained"
    if selected not in base.ranking or abstained and selected != fallback:
        raise ValueError("policy proposed an unavailable action or changed an abstention")
    estimates = base.estimates.to_dict()
    scores = {}
    for name, row in estimates.items():
        if row["eligible"]:
            row["evidence"] = support[name]
            if (score := support[name]["score"]) is not None:
                scores[name] = number(score)
    if abstained != (not scores):
        raise ValueError("policy abstention contradicts the recorded support")
    if not abstained:
        scores["stop"] = 0.0
        if scores.get(selected) != max(scores.values()):
            raise ValueError("policy choice contradicts the recorded support")
    # A learned tie at zero can retain the policy's fixed fallback. The
    # host's strictly positive margin still applies to every informed call.
    if (
        not abstained
        and selected != "stop"
        and estimates[selected]["evidence"]["score"] <= base.margin
    ):
        selected = "stop"
        details["reason"] = "low_value"
    details["changed"] = selected != fallback
    ranking = (selected, *(key for key in base.ranking if key != selected))
    reason = base.reason if abstained else "learned_stop" if selected == "stop" else "learned"
    return replace(
        base,
        choice=None if selected == "stop" else selected,
        ranking=ranking,
        reason=reason,
        policy=FrozenMap(details),
        estimates=FrozenMap(estimates),
    )


def choose(
    offers: Sequence[Offer],
    *,
    available: float,
    context: Mapping[str, Any],
    delay_price: float = 0,
    margin: float = 0,
    max_delay: float | None = None,
    policy: PolicyBinding | None = None,
    binding: str | None = None,
) -> Selection:
    """Select under current owner limits. Refresh authority before any effect."""
    _amount(available)
    _amount(delay_price)
    _amount(margin)
    if max_delay is not None:
        _amount(max_delay)
    features = public_context(context)
    rows: dict[str, Row] = {}
    order = []
    reasons = set()
    for offer in offers:
        if not isinstance(offer, Offer):
            raise TypeError("owner-supplied Offer required")
        if offer.name in rows:
            raise ValueError("duplicate offer")
        row, net = _estimate(offer, available, delay_price, max_delay, margin)
        rows[offer.name] = row
        if row["eligible"] and net is not None:
            order.append((-net, offer._outlay, offer.delay, offer.kind != "local", offer.name))
        elif not offer.blocked and not any(k.startswith("cap:") for k in row["reasons"]):
            reasons.update(row["reasons"])
    ranking = tuple(entry[-1] for entry in sorted(order)) + ("stop",)
    default = ranking[0] if order else None
    reason = "no_eligible_offer"
    if default:
        reason = "expected_net_benefit"
    elif reasons:
        reason = (
            "insufficient_information" if "insufficient_information" in reasons else "low_value"
        )
    result = Selection(
        default,
        default,
        ranking,
        reason,
        FrozenMap(rows),
        features,
        available,
        delay_price,
        margin,
        max_delay,
        FrozenMap({"status": "unconfigured", "changed": False}),
        _pin(binding) if binding is not None else None,
    )
    if policy is None:
        return result
    if not isinstance(policy, PolicyBinding):
        raise TypeError("supply a pin to a governed research policy")
    return _advise(result, policy)
