"""Choose among local experiments using measured traffic and declared costs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import KW_ONLY, asdict, dataclass, field, replace
from fractions import Fraction
from typing import Any

from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Opportunity, Return
from ..resources.allocation import _display, _price
from ..resources.ledger import _number, _text
from .activity import Activity, _Application, _label
from .activity import Opportunity as Lead
from .profiling import ProfileReport
from .selection import Investigation, _candidates
from .study import Checkpoint, Recommendation, Trial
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
    _guard: Callable[[], None] | None = field(default=None, repr=False, compare=False)
    _fresh: Callable[[], None] | None = field(default=None, repr=False, compare=False)

    def summary(self) -> FrozenMap:
        """Return a name-free local view of this decision and its own dispatch.

        Includes potentially sensitive aggregate demand, prices and outcomes.
        It reads no application callbacks and grants no permission to share.
        """
        from ._opportunity_summary import summarize

        return summarize(self)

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

    def _validate(self) -> str:
        plan = self.investigation
        body = self.report.to_dict()
        root = body.pop("root", None)
        selected = self.report["selected"]
        if (
            root != digest(body)
            or (selected is None) != (plan is None)
            or (self._guard is not None) != (body.get("revision_root") is not None)
            or (self._fresh is not None) != body.get("check_windows", False)
        ):
            raise ValueError("the selected trial differs from the recorded decision")
        if plan is not None and (
            selected != plan.lead.component
            or self.report["trials"][selected]["decision"] != "selected"
            or not self.report["trials"][selected].get("permitted", True)
            or self.report.get("target") not in (None, selected)
            or plan.lead.evidence_root != self.report["evidence_root"]
            or self.report["trials"][selected]["plan"] != digest(plan.trial.plan)
        ):
            raise ValueError("the selected trial differs from the recorded decision")
        return root

    def run(self, *, checkpoint: Checkpoint | None = None) -> Recommendation:
        """Run just the selected local trial, subject to its original checks.

        A synchronous checkpoint may govern a fresh dispatch. It receives a
        stage and cumulative application callbacks started. It can be called
        more than once per measurement, including before and after host work.
        It sees no inputs or outputs. Raising aborts the comparison. Retrieving
        cached advice invokes no checkpoint.
        """
        if checkpoint is not None and not callable(checkpoint):
            raise TypeError("supply a callable checkpoint")
        plan = self.investigation
        if plan is None:
            raise ValueError("no trial cleared the activity and economic checks")
        root = self._validate()
        selected = plan.lead.component
        price = self.report["trials"][selected].get("pricing")
        dispatch = None
        if price and "timing" in price and plan.trial.available:
            dispatch = Dispatch.begin(root, price["timing"])
        return plan.trial._execute(
            dispatch, decision=root, guard=self._guard, preflight=self._fresh, checkpoint=checkpoint
        )


def _revision(read: Callable[[], str]) -> str:
    token = read()
    if type(token) is not str:
        raise ValueError("provide a current host revision")
    return digest(_label(token))


def _watch(read: Callable[[], str], expected: str) -> Callable[[], None]:
    def check() -> None:
        if _revision(read) != expected:
            raise ValueError("host revision changed, request a fresh decision")

    return check


def _windows(activity: Activity, reference: Activity) -> Callable[[], None]:
    def hashes() -> tuple[str, str]:
        return digest(activity.snapshot()), digest(reference.snapshot())

    observed = hashes()

    def check() -> None:
        if hashes() != observed:
            raise ValueError("traffic changed, request a fresh decision")

    return check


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
    target: str | None = None,
    permitted: Sequence[str] | None = None,
    reference: Activity | ProfileReport | None = None,
    current_revision: Callable[[], str] | None = None,
) -> TrialDecision:
    """Price one representative window and select at most one investigation.

    This does no profiling, execution, deployment or fund reservation. The
    window is one period. All estimates, observed returns and available funds
    must use the same unit. The host remains responsible for authorization.

    A target restricts selection to one registered component. An optional
    permit list limits dispatch through this decision. With a second comparable
    window, require positive value in both and rank by the weaker forecast.
    Supply a cheap, local current_revision getter to invalidate dispatch and
    advice when permission, pricing or other host assumptions change.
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
        target=target,
        permitted=permitted,
        reference=reference,
        current_revision=current_revision,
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
    captures: FrozenMap | None = None,
    target: str | None = None,
    permitted: Sequence[str] | None = None,
    reference: Activity | ProfileReport | None = None,
    current_revision: Callable[[], str] | None = None,
) -> TrialDecision:
    _number("available", available)
    _text(unit)
    if not isinstance(policy, AllocationPolicy):
        raise TypeError("supply an allocation policy")
    options = tuple(estimates)
    if not all(isinstance(option, TrialEstimate) for option in options):
        raise TypeError("supply a trial estimate for each option")
    trials = [option.trial for option in options]
    offers = {option.trial.plan["component"]: option for option in options}
    registered = set(offers) | set(captures or ())
    if target is not None and (type(target) is not str or target not in registered):
        raise ValueError("target must be a registered trial component")
    allowed = registered
    if permitted is not None:
        if isinstance(permitted, str) or not isinstance(permitted, Sequence):
            raise TypeError("supply a sequence of permitted trial names")
        names = tuple(permitted)
        if any(type(name) is not str or name not in registered for name in names):
            raise ValueError("permit only registered trial components")
        allowed = set(names)
        if len(allowed) != len(names):
            raise ValueError("permit each registered component only once")
    revision = None
    guard = fresh = None
    if current_revision is not None:
        revision = _revision(current_revision)
        guard = _watch(current_revision, revision)
    previous: dict[str, Lead] = {}
    previous_skipped: dict[str, str] = {}
    if reference is not None:
        if reference is activity or type(reference) is not type(activity) or prices is not None:
            raise ValueError("use two distinct comparable windows of the same kind")
        if isinstance(activity, Activity) and isinstance(reference, Activity):
            fresh = _windows(activity, reference)
        _, prior, previous_skipped = _candidates(
            reference,
            trials,
            application=application,
            focus=focus,
            minimum_calls=minimum_calls,
            maximum_calls=maximum_calls,
            minimum_time_coverage=minimum_time_coverage,
        )
        previous = {lead.component: lead for lead in prior}
    if isinstance(activity, ProfileReport) and minimum_time_coverage is None:
        minimum_time_coverage = 0.5
    eligible, leads, skipped = _candidates(
        activity,
        trials,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    rows: dict[str, dict[str, Any]] = {}
    for name, option in offers.items():
        plan = option.trial.plan
        objective = plan["objective"]
        primary = objective["priorities"][0]
        rows[name] = dict(
            plan=digest(plan),
            primary=primary,
            minimize=primary in objective["minimize"],
            constraints=len(objective["constraints"]),
            splits=plan["splits"],
            source="operation" if "operation" in plan else "callable",
            search=plan["search"],
            registered_strategies=len(plan["strategy_names"]),
            maximum_calls=plan["maximum_calls"],
            next_cost=option.next_cost,
            declared_ceiling=option.remaining_gain_per_use,
            measured_cap=(
                option._measured(unit) if name in allowed and target in (None, name) else None
            ),
            returns=[asdict(r) for r in option.returns],
            depth=option.depth,
            decision=skipped.get(name, "no-supported-signal"),
            permitted=name in allowed,
        )
        if prices is not None:
            rows[name]["pricing"] = prices[name]
            rows[name]["next_cost"] = prices[name]["total_ns"]
    if captures is not None:
        # A rejected capture remains a registered target. Selecting one
        # explicitly must never authorize another operation by fallback.
        for name, capture in captures.items():
            row = rows.setdefault(
                name, {"decision": capture["state"], "permitted": name in allowed}
            )
            row["capture"] = capture
    for name, row in rows.items():
        if name not in allowed:
            row["decision"] = "not-permitted"
        elif target is not None and target != name:
            row["decision"] = "outside-target"
    candidates: list[tuple[Fraction, Fraction, Lead]] = []
    for index, lead in enumerate(leads, 1):
        name = lead.component
        row = rows[name]
        option = offers[name]
        row.update(signal=lead.focus, share=lead.share, activity_rank=index, observed=lead.observed)
        row["signal_total"] = lead.signal_total
        if name not in allowed or (target is not None and target != name):
            continue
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
        if reference is not None and forecast.decision == "continue":
            earlier = previous.get(name)
            if earlier is None or earlier.dropped:
                row["decision"] = "insufficient-reference"
                row["reference_reason"] = (
                    "dropped-observations"
                    if earlier
                    else previous_skipped.get(name, "no-supported-signal")
                )
                continue
            cap = option._ceiling(earlier, unit)
            comparison = replace(
                study,
                recent_uses=(earlier.outer_calls,),
                remaining_gain_per_use=_display(cap),
            )
            prior_forecast, prior_net = policy._estimate(comparison, measured_cap=cap)
            net = min(net, prior_net)
            row.update(
                reference_observed=earlier.observed,
                reference_net=prior_forecast.expected_net,
                reference_future_uses=prior_forecast.future_uses,
                reference_ceiling=_display(cap),
                ranking_net=_display(net),
            )
            if _price(prior_forecast.expected_net) != prior_net:
                row["reference_net_ratio"] = [prior_net.numerator, prior_net.denominator]
            if prior_forecast.decision != "continue":
                row["decision"] = "reference-hold"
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
        target=target,
        permit_list=permitted is not None,
        revision_root=revision,
        check_windows=fresh is not None,
        time_coverage=activity.time_coverage if isinstance(activity, ProfileReport) else None,
    )
    if captures is not None:
        report["schema"] = "librsi.collection-decision/v1"
    if reference is not None:
        report["reference_root"] = prior[0].evidence_root if prior else None
        if isinstance(reference, ProfileReport):
            report["reference_time_coverage"] = reference.time_coverage
    if fresh is not None:
        fresh()
    if guard is not None:
        guard()
    return TrialDecision(investigation, FrozenMap({**report, "root": digest(report)}), guard, fresh)
