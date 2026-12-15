"""One host-scheduled monitoring tick and optional bounded replacement pass."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING, Any

from ..experimental import EvidenceLedger
from ..identity import FrozenMap, digest, freeze
from ..lifecycle import Lifecycle, RequalificationRequired
from ..longitudinal import EffectivenessPolicy, Observation
from ..objectives import Objective
from ..resources import Budget, Ledger
from .calibration import CalibratedEvaluator
from .contracts import Evaluator, Target, invoke, label
from .journal import bind, owner
from .monitoring_journal import MonitoringJournal

if TYPE_CHECKING:
    from .client import RSI


def _groups(cases: Sequence[Any], key: str | None) -> tuple[str, ...]:
    if key is None:
        return ()
    if any(not isinstance(c, Mapping) or c.get(key) is None for c in cases):
        raise ValueError("all cases must provide the declared group key")
    groups = tuple(digest(c[key]) for c in cases)
    if len(set(groups)) < 2:
        raise ValueError("monitoring and replacement cohorts require two independent groups")
    return groups


@dataclass(frozen=True)
class MaintenancePolicy:
    """A tick's authority and inputs. Monitoring cases cannot qualify replacements."""

    qualification_cases: Sequence[Any]
    now: int
    development_cases: Sequence[Any] = ()
    replacement_cases: Sequence[Any] = ()
    verification_cases: Sequence[Any] = ()
    context: str = "default"
    max_age: int = 5
    retire_after: int = 3
    authorized: bool = False
    replace_on_drift: bool = False
    budget: Budget = Budget()
    scorer_id: str = "1"
    group_key: str | None = None

    def __post_init__(self) -> None:
        if (
            type(self.now) is not int
            or self.now < 0
            or type(self.authorized) is not bool
            or type(self.replace_on_drift) is not bool
        ):
            raise ValueError("invalid monitoring tick or authority")
        if not isinstance(self.budget, Budget):
            raise TypeError("specify a monitoring budget")
        label(self.context)
        label(self.scorer_id)
        if self.group_key is not None:
            label(self.group_key)
        EffectivenessPolicy(self.max_age, self.retire_after)
        splits = EvidenceLedger()
        for stage, key in (
            ("monitoring", "qualification_cases"),
            ("development", "development_cases"),
            ("qualification", "replacement_cases"),
            ("verification", "verification_cases"),
        ):
            cases = getattr(self, key)
            if isinstance(cases, (str, bytes)) or not isinstance(cases, Sequence):
                raise TypeError("supply a sequence of JSON cases")
            cases = tuple(freeze(c) for c in cases)
            object.__setattr__(self, key, cases)
            if (
                cases
                or stage == "monitoring"
                or (self.replace_on_drift and stage != "verification")
            ):
                if len(cases) < 2:
                    raise ValueError("supply independent monitoring and replacement cohorts")
                splits.reserve(stage, cases, families=_groups(cases, self.group_key) or None)

    def _replacement(self) -> EvidenceLedger | None:
        if not self.replace_on_drift:
            return None
        evidence = EvidenceLedger()
        for stage, cases in (
            ("development", self.development_cases),
            ("qualification", self.replacement_cases),
            ("verification", self.verification_cases),
        ):
            if cases:
                evidence.reserve(stage, cases, families=_groups(cases, self.group_key) or None)
        return evidence


def _measure(
    tick: MonitoringJournal,
    ledger: Ledger,
    target: Target,
    goal: Objective,
    evaluator: Evaluator,
    policy: MaintenancePolicy,
    state: FrozenMap,
    guard: Callable[[], None],
) -> None:
    cohort = policy.qualification_cases

    def sample(role: str) -> list[FrozenMap]:
        config = state[role]
        guard()
        ledger.charge(evaluations=1, operation_id=digest([tick.key, role]))

        def evaluate(case: Any) -> FrozenMap:
            # A registry change can commit during the write-ahead receipt.
            guard()
            output = target.execute(config, case, ledger)
            guard()
            return goal.measure(invoke(evaluator, output, case, ledger))

        measurements = []
        for index, case in enumerate(cohort):
            if index:
                guard()
            measurements.append(
                tick.measurement(digest([role, config, case]), ledger, partial(evaluate, case))
            )
        return measurements

    rows = sample("tracked")
    protected = any(goal.violations(row) for row in rows)
    reference = "fallback" if state["fallback"] is not None else "withdrawn_fallback"
    if state.get(reference) is not None:
        prior = sample(reference)
        comparison = goal.compare(prior, rows, groups=_groups(cohort, policy.group_key))
        # Both revisions were measured. Never restore a fallback observed to
        # violate the same absolute criteria on this very cohort.
        comparison["fallback_violations"] = sorted(
            {name for row in prior for name in goal.violations(row)}
        )
        comparison["reference_role"] = reference
        passed = comparison["accepted"]
    else:
        # An initial baseline has no proven predecessor. Only explicit
        # absolute criteria are sufficient for a positive determination.
        passed = bool(goal.constraints) and not protected
        comparison = {"accepted": passed, "absolute_criteria_only": True}
    verdict = (
        "accepted"
        if passed
        else "rejected"
        if protected or state.get(reference) is not None
        else "inconclusive"
    )
    observation = Observation(
        digest([target.root, state["subject"], goal.root, policy.scorer_id, cohort]),
        state["subject"],
        policy.context,
        policy.now,
        verdict,
        protected,
        passed,
    )
    if reference == "fallback":
        tick.state["fallback_check"] = {
            "configuration": digest(state["fallback"]),
            "evidence_id": observation.evidence_id,
            "violations": comparison["fallback_violations"],
        }
    tick.state.update(observation=asdict(observation), comparison=comparison)
    tick.save(ledger)


def _decision(
    tick: MonitoringJournal,
    ledger: Ledger,
    target: Target,
    policy: MaintenancePolicy,
    lifecycle: Lifecycle,
    history: tuple[FrozenMap, ...],
) -> FrozenMap:
    """Reconcile a crash between the lifecycle commit and the tick's own commit."""
    observation = Observation(**tick.state["observation"])
    authorized = policy.authorized and observation.disposition != "inconclusive"
    criteria = EffectivenessPolicy(policy.max_age, policy.retire_after)
    index = tick.state["sequence"] + 1
    comparison = tick.state["comparison"]
    violations = (
        comparison["fallback_violations"] if comparison.get("reference_role") == "fallback" else []
    )
    if history[-1]["root"] == tick.state["prior"]:
        ledger.check()
        try:
            lifecycle.monitor(
                target.name,
                observations=(observation,),
                now=policy.now,
                policy=criteria,
                context=policy.context,
                authorized=authorized,
                dependencies=target.dependencies,
                expected_head=tick.state["prior"],
                fallback_violations=violations,
                fallback_checked=comparison.get("reference_role") == "fallback",
            )
        finally:
            # A replacement must also pay for time spent committing the decision.
            tick.save(ledger)
        history = lifecycle.history(target.name)
    if index < len(history):
        event = history[index]
        # An earlier failure may be enforced despite a clean same-tick
        # measurement. Reconcile the sampled pair separately from the action.
        # Older committed ticks only recorded adverse fallback reviews.
        if "fallback_check" in tick.state:
            matched = event.get("fallback_check") == FrozenMap(tick.state["fallback_check"])
        else:
            matched = event.get("fallback_review", {}).get("violations", ()) == tuple(violations)
        if (
            event["previous"] == tick.state["prior"]
            and event["now"] == policy.now
            and event.get("policy") == asdict(criteria)
            and event["authorized"] is authorized
            and tick.state["observation"] in event["observations"]
            and matched
        ):
            return event
    raise ValueError("monitoring evidence was superseded before publication")


def _with_replacement(summary: dict[str, Any], revised: dict[str, Any]) -> dict[str, Any]:
    """The child runs sequentially, so all meters except peak memory are additive."""
    usage = dict(summary["resource_usage"])
    for key, value in revised["resource_usage"].items():
        if key == "memory_mb":
            usage[key] = max(usage[key], value)
        elif isinstance(value, int):
            usage[key] += value
        else:
            usage[key] = float(Decimal(str(usage[key])) + Decimal(str(value)))
    return {**summary, "replacement": revised, "active": revised["active"], "resource_usage": usage}


def monitor(
    client: RSI, target: Target, goal: Objective, evaluator: Evaluator, policy: MaintenancePolicy
) -> dict[str, Any]:
    if not isinstance(policy, MaintenancePolicy):
        raise TypeError("supply an explicit maintenance policy")
    if not callable(evaluator):
        raise TypeError("supply a callable evaluator")
    calibration = None
    if isinstance(evaluator, CalibratedEvaluator):
        if evaluator.result.plan.objective != goal:
            raise ValueError("calibration objective mismatch")
        calibration = evaluator.root
        evaluator.validate_monitor(policy.qualification_cases, policy.group_key)
        if policy.replace_on_drift:
            for cases in (
                policy.development_cases,
                policy.replacement_cases,
                policy.verification_cases,
            ):
                evaluator.validate_monitor(cases, policy.group_key)
    bind(client.directory, target, digest([goal.root, policy.scorer_id, policy.group_key]))
    request = {**vars(policy), "budget": asdict(policy.budget)}
    key = digest(["monitor.v1", target.root, goal.root, calibration, request])
    run_id = f"maintenance-{key}"
    with (
        owner(client.directory, target.name) as db,
        Lifecycle(client.directory / "lifecycle.sqlite", compress=True) as lifecycle,
    ):
        tick = MonitoringJournal(db, key, target.root)
        if "result" in tick.state:
            return tick.state["result"]
        if not tick.state:
            with suppress(RequalificationRequired):
                lifecycle.initialize(target.name, target.initial, dependencies=target.dependencies)
        try:
            history = lifecycle.history(target.name)
        except KeyError as error:
            # A suspended subject can be reviewed. A failed first registration
            # has no subject until the host supplies current parent versions.
            if not tick.state and target.dependencies and error.args == (target.name,):
                raise RequalificationRequired("register with live dependencies first") from error
            raise
        head = history[-1]
        # Report any unsettled callback invoice even if a retry would be stale.
        ledger = tick.account() if tick.state else Ledger(policy.budget)
        guard = None
        if not tick.state or head["root"] == tick.state["prior"]:
            # Validate before reserving cases or resuming a partially sampled
            # tick. A previously committed decision is historical on replay.
            guard = lifecycle.review_guard(
                target.name, expected_head=head["root"], dependencies=target.dependencies
            )
        if not tick.state:
            if policy.now < head["now"]:
                raise ValueError("lifecycle time must be monotonic")
            evidence = EvidenceLedger()
            cohort = policy.qualification_cases
            evidence.reserve(
                "monitoring", cohort, families=_groups(cohort, policy.group_key) or None
            )
            tick.begin(head, evidence, policy._replacement(), ledger)
        # A pre-upgrade tick may lack the paired fallback check. Bind its
        # stored measurements to the unchanged sampled head before commit.
        if "observation" not in tick.state or (
            head["root"] == tick.state["prior"]
            and head["state"]["fallback"] is not None
            and "fallback_check" not in tick.state
        ):
            if guard is None:
                raise ValueError("monitoring evidence was superseded before publication")
            _measure(tick, ledger, target, goal, evaluator, policy, head["state"], guard)
        if "summary" not in tick.state:
            event = _decision(tick, ledger, target, policy, lifecycle, history)
            summary = dict(
                decision=event["decision"],
                comparison=tick.state["comparison"],
                active=event["state"]["active"],
                resource_usage=ledger.usage,
            )
            if "fallback_review" in event:
                summary["fallback_review"] = event["fallback_review"]
            if not (
                policy.replace_on_drift
                and summary["decision"]["requalify"]
                and summary["active"] is not None
            ):
                return tick.finish(summary)
            ledger.check()
            remaining = replace(
                policy.budget,
                evaluations=ledger.remaining_evaluations,
                seconds=ledger.remaining_seconds,
                tokens=ledger.remaining_tokens,
                model_calls=ledger.remaining_model_calls,
                max_cost_usd=ledger.remaining_cost_usd,
                compute_units=ledger.remaining_compute_units,
            )
            # Freeze even fractional remaining time before releasing the lease.
            tick.state.update(summary=summary, head=event["root"], remaining=asdict(remaining))
            tick.save(ledger)
        elif head["root"] != tick.state["head"]:
            # The nested run may already have published and been superseded.
            for previous in client.history(target):
                if previous["run_id"] == run_id:
                    return tick.finish(_with_replacement(tick.state["summary"], previous))
            if head["previous"] != tick.state["head"] or head.get("pass_id") != run_id:
                raise ValueError("maintenance handoff is stale")

    revised = client.improve(
        target=target,
        objective=goal,
        evaluator=evaluator,
        development_cases=policy.development_cases,
        qualification_cases=policy.replacement_cases,
        verification_cases=policy.verification_cases,
        scorer_id=policy.scorer_id,
        group_key=policy.group_key,
        budget=Budget(**tick.state["remaining"]),
        adoption="automatic_if_qualified" if policy.authorized else "recommend",
        run_id=run_id,
        _expected_head=tick.state["head"],
    )
    with owner(client.directory, target.name) as db:
        completed = MonitoringJournal(db, key, target.root)
        if "result" in completed.state:
            return completed.state["result"]
        return completed.finish(_with_replacement(completed.state["summary"], revised.to_dict()))
