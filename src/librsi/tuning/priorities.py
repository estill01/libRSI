"""Choose among local experiments using measured traffic and declared costs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import KW_ONLY, asdict, dataclass, replace
from fractions import Fraction
from typing import Any

from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Opportunity, Return
from ..resources.allocation import _display, _price
from ..resources.ledger import _number, _text
from .activity import Activity, _Application
from .activity import Opportunity as Lead
from .profiling import ProfileReport
from .selection import Investigation, _candidates
from .study import Recommendation, Trial
from .timing import Dispatch, TrialTiming

_DEFAULT_POLICY = AllocationPolicy()


@dataclass(frozen=True, slots=True)
class TrialEstimate:
    """An all-in prospective price and optional evidence in one declared unit.

    Only use prior returns from sufficiently similar studies. Each must include
    its qualification status. Without a supplied ceiling, the target must
    minimize the observed elapsed_ns or work in the same units.
    """

    trial: Trial
    _: KW_ONLY
    next_cost: float
    remaining_gain_per_use: float | None = None
    returns: tuple[Return, ...] = ()
    depth: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.trial, Trial):
            raise TypeError("supply a prepared trial")
        _number("next cost", self.next_cost)
        _number("depth", self.depth, count=True)
        if self.remaining_gain_per_use is not None:
            _number("remaining gain", self.remaining_gain_per_use)
        object.__setattr__(self, "returns", tuple(self.returns))
        if not all(isinstance(r, Return) for r in self.returns):
            raise TypeError("supply prior Return records")

    def _measured(self, unit: str) -> bool:
        goal = self.trial.plan["objective"]
        measured = (
            unit in ("elapsed_ns", "work")
            and goal["priorities"][0] == unit
            and unit in goal["minimize"]
        )
        if not measured and self.remaining_gain_per_use is None:
            raise ValueError(
                "supply a per-use ceiling in the declared utility unit for this objective"
            )
        return measured

    def _ceiling(self, lead: Lead, unit: str) -> Fraction:
        limit = self.remaining_gain_per_use
        if not self._measured(unit):
            assert limit is not None
            return _price(limit)
        # The measured work includes the entire recursion tree. Each replay
        # starts at its root, so the per-use ceiling must use that same unit.
        average = Fraction(lead.observed[unit], lead.outer_calls)
        return average if limit is None else min(_price(limit), average)


@dataclass(frozen=True, slots=True)
class TrialDecision:
    """A frozen comparison of options. Only the selected experiment may run."""

    investigation: Investigation | None
    report: FrozenMap

    @property
    def timing(self) -> TrialTiming | None:
        """The original measured dispatch, if this exact decision started it."""
        plan = self.investigation
        if plan is None:
            return None
        attempt = plan.trial._attempt
        with attempt.gate:
            record = attempt.timing
            return record if record and record.decision == self.report["root"] else None

    def run(self) -> Recommendation:
        """Run just the selected local trial, subject to its original checks."""
        plan = self.investigation
        if plan is None:
            raise ValueError("no trial cleared the activity and economic checks")
        body = self.report.to_dict()
        root = body.pop("root", None)
        selected = self.report["selected"]
        if (
            root != digest(body)
            or selected != plan.lead.component
            or self.report["trials"][selected]["decision"] != "selected"
            or plan.lead.evidence_root != self.report["evidence_root"]
            or self.report["trials"][selected]["plan"] != digest(plan.trial.plan)
        ):
            raise ValueError("the selected trial differs from the recorded decision")
        price = self.report["trials"][selected].get("pricing")
        if price and "timing" in price and plan.trial.available:
            return plan.trial._execute(Dispatch.begin(root, price["timing"]))
        return plan.run()


def prioritize(
    activity: Activity | ProfileReport,
    estimates: Sequence[TrialEstimate],
    *,
    available: float,
    unit: str = "elapsed_ns",
    policy: AllocationPolicy = _DEFAULT_POLICY,
    application: _Application | None = None,
    focus: str = "auto",
    minimum_calls: int = 3,
    maximum_calls: int | None = None,
    minimum_time_coverage: float | None = None,
) -> TrialDecision:
    """Price one representative window and select at most one investigation.

    This does no profiling, execution, deployment or fund reservation. The
    window is one period. All estimates, observed returns and available funds
    must use the same unit. The host remains responsible for authorization.
    """
    return _prioritize(
        activity,
        estimates,
        available=available,
        unit=unit,
        policy=policy,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )


def _prioritize(
    activity: Activity | ProfileReport,
    estimates: Sequence[TrialEstimate],
    *,
    available: float,
    policy: AllocationPolicy,
    application: _Application | None,
    minimum_calls: int,
    maximum_calls: int | None,
    minimum_time_coverage: float | None,
    unit: str = "elapsed_ns",
    focus: str = "auto",
    prices: dict[str, FrozenMap] | None = None,
) -> TrialDecision:
    _number("available", available)
    _text(unit)
    if not isinstance(policy, AllocationPolicy):
        raise TypeError("supply an allocation policy")
    options = tuple(estimates)
    if not all(isinstance(option, TrialEstimate) for option in options):
        raise TypeError("supply a trial estimate for each option")
    trials = [option.trial for option in options]
    eligible, leads, skipped = _candidates(
        activity,
        trials,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    offers = {option.trial.plan["component"]: option for option in options}
    rows: dict[str, dict[str, Any]] = {}
    for name, option in offers.items():
        plan = option.trial.plan
        rows[name] = dict(
            plan=digest(plan),
            maximum_calls=plan["maximum_calls"],
            next_cost=option.next_cost,
            declared_ceiling=option.remaining_gain_per_use,
            measured_cap=option._measured(unit),
            returns=[asdict(r) for r in option.returns],
            depth=option.depth,
            decision=skipped.get(name, "no-supported-signal"),
        )
        if prices is not None:
            rows[name]["pricing"] = prices[name]
            rows[name]["next_cost"] = prices[name]["total_ns"]
    candidates: list[tuple[Fraction, Fraction, Lead]] = []
    for index, lead in enumerate(leads, 1):
        name = lead.component
        row = rows[name]
        option = offers[name]
        row.update(signal=lead.focus, share=lead.share, activity_rank=index, observed=lead.observed)
        price = prices[name] if prices is not None else None
        if price is not None and set(price["omissions"]) - {"after_capacity"}:
            row.update(decision="incomplete-capture")
            continue
        if lead.dropped:
            row.update(decision="dropped-observations", dropped=lead.dropped)
            continue
        if (
            price is not None
            and price["verification_uses"] is not None
            and price["verification_uses"] > price["forecast_uses"]
        ):
            row.update(decision="unsupported-horizon")
            continue
        if price is not None and not price["setup_covered"]:
            row.update(decision="unpriced-overhead")
            continue
        if price is not None and price["timing"]["required"] and not price["timing"]["matched"]:
            row.update(decision="no-comparable-timing")
            continue
        if price is not None and price["uses"] >= 2**63:
            row.update(decision="unbounded-horizon")
            continue
        if _price(option.next_cost) > _price(available):
            row.update(decision="unfunded")
            continue
        exact = option._ceiling(lead, unit)
        ceiling = _display(exact)
        study = Opportunity(
            target=name,
            strategy=row["plan"],
            recent_uses=(lead.outer_calls if price is None else price["uses"],),
            returns=option.returns,
            next_cost=option.next_cost,
            remaining_gain_per_use=ceiling,
            depth=option.depth,
        )
        # A measured price already applies periods and the approved use
        # horizon. Keep a shorter horizon exact even for multiple periods.
        forecast_policy = policy if price is None else replace(policy, periods=1)
        forecast, net = forecast_policy._estimate(study, measured_cap=exact)
        row.update(
            remaining_gain_per_use=ceiling,
            future_uses=forecast.future_uses if price is None else price["uses"],
            marginal_gain_per_use=forecast.marginal_gain_per_use,
            expected_net=forecast.expected_net,
            historical_cost=forecast.historical_cost,
            decision=forecast.decision,
        )
        if _price(forecast.expected_net) != net:
            row["net_ratio"] = [net.numerator, net.denominator]
        if price is not None and net <= price["minimum_net_ns"]:
            row["decision"] = "low-value"
            continue
        if forecast.decision == "continue":
            candidates.append((-net, _price(option.next_cost), lead))
            row["decision"] = "alternative"

    # Stable ordering preserves the activity ranking at a genuine economic tie.
    candidates.sort(key=lambda item: item[:2])
    investigation = None
    selected = None
    if candidates:
        best = candidates[0][2]
        selected = best.component
        rows[selected]["decision"] = "selected"
        investigation = Investigation(
            best, tuple(item[2] for item in candidates[1:]), eligible[selected]
        )
    report = dict(
        schema="librsi.trial-decision/v1"
        if prices is None
        else "librsi.measured-trial-decision/v1",
        selected=selected,
        trials=rows,
        unit=unit,
        available=available,
        policy=asdict(policy),
        evidence_root=leads[0].evidence_root if leads else None,
        application_root=application.root if application else None,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
        deployment_authorized=False,
    )
    return TrialDecision(investigation, FrozenMap({**report, "root": digest(report)}))
