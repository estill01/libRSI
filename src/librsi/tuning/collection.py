"""Plan for several approved operations from one separate, local replay."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from threading import Lock
from typing import TYPE_CHECKING, Any, SupportsIndex, TypedDict, Unpack

from ..autonomous import Budget, ImpactPolicy, Objective
from ..identity import FrozenMap
from ..resources import AllocationPolicy, Cancelled
from ._binding import Fn
from ._collection import collect_windows
from .capturing import Capture, _Verification
from .priorities import TrialDecision, TrialEstimate, _prioritize
from .routing import Route
from .study import Measure, Trial
from .timing import History, TrialTiming, shape

if TYPE_CHECKING:
    from .scouting import Scout


_DEFAULT = AllocationPolicy()

type Operation = str | Fn
type _PerOperation[T] = Mapping[str, T] | Mapping[Fn, T] | Mapping[Operation, T]
type Setting[T] = T | _PerOperation[T]


class _Options(TypedDict, total=False):
    objective: Objective | str | None
    measure: Measure | None
    verification: _Verification | None
    impact: ImpactPolicy | None
    route: Route | None
    trials: int
    budget: Budget | None
    repeats: int | None
    seed: int
    allow_partial: bool


def _label(ranking: Scout, operation: Operation) -> str:
    for op in ranking.opportunities:
        name = op.component
        if (type(operation) is str and operation == name) or operation is ranking._functions[name]:
            return name
    raise ValueError("choose only measured eligible functions or their exact component names")


def _expand[T](ranking: Scout, names: tuple[str, ...], setting: Setting[T]) -> dict[str, T]:
    if not isinstance(setting, Mapping):
        return dict.fromkeys(names, setting)
    by_name = {_label(ranking, key): value for key, value in setting.items()}
    if len(by_name) != len(setting) or set(by_name) != set(names):
        raise ValueError("provide each selected operation exactly once in a per-operation setting")
    return by_name


def _ns(value: int) -> int:
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("use nonnegative integer nanoseconds within the signed 64-bit range")
    return value


def _amount(value: float) -> Fraction:
    return Fraction(str(value))


@dataclass(frozen=True, slots=True)
class _Prepared:
    trial: Trial
    structure: str
    groups: int


def _hold(info: FrozenMap) -> str | None:
    if info["state"] == "conflict":
        return "conflicting-answers"
    if info["state"] == "cancelled":
        raise Cancelled("collection cancelled")
    if info["state"] not in ("full", "collected") or info["pending"]:
        raise RuntimeError("capture is no longer available")
    if info["dropped"] or info["overrides"]:
        return "incomplete-capture"
    if not info["accepted"]:
        return "no-observations"
    if info["groups"] < 4:
        return "insufficient-groups"
    return None


class CaptureSet:
    """Private windows with one observation scope and individually authorized trials.

    Open via Scout.capture_many. No workload is run until collect. Call prepare
    for each desired comparison, then prioritize for a time-based decision or
    use the underlying trials directly. The application always owns deployment.
    """

    def __init__(
        self,
        ranking: Scout,
        operations: Sequence[Operation],
        *,
        group: Setting[str | None] = None,
        capacity: Setting[int] = 32,
        max_bytes: Setting[int] = 1 << 20,
    ) -> None:
        if (
            isinstance(operations, (str, bytes))
            or not isinstance(operations, Sequence)
            or not 1 <= len(operations) <= 64
        ):
            raise ValueError("supply one to 64 eligible operations")
        names = tuple(_label(ranking, op) for op in operations)
        if len(set(names)) != len(names):
            raise ValueError("list each operation only once")
        groups = _expand(ranking, names, group)
        capacities = _expand(ranking, names, capacity)
        limits = _expand(ranking, names, max_bytes)
        self._ranking = ranking
        with ranking._project._binding_phase(names):
            self._windows: dict[str, Capture[..., Any]] = {
                name: ranking.capture(
                    component=name,
                    group=groups[name],
                    capacity=capacities[name],
                    max_bytes=limits[name],
                )
                for name in names
            }
        self._plans: dict[str, _Prepared] = {}
        self._planning: set[str] = set()
        self._batch: FrozenMap | None = None
        self._lock = Lock()
        self._state = "open"

    def __reduce_ex__(self, protocol: SupportsIndex) -> Any:
        raise TypeError("a local collection cannot be serialized or copied")

    @property
    def components(self) -> tuple[str, ...]:
        """Names in the requested order, unaffected by later ranking changes."""
        return tuple(self._windows)

    def summary(self) -> FrozenMap:
        """Per-operation status and quotas. No captured values are included."""
        return FrozenMap({name: window.summary() for name, window in self._windows.items()})

    def cancel(self) -> None:
        """Discard retained examples and stop future dispatch, including prepared trials."""
        with self._lock:
            self._state = "cancelled"
            plans = tuple(self._plans.values())
            self._plans.clear()
        for entry in plans:
            entry.trial.cancel()
        for window in self._windows.values():
            # A successful handoff belongs to a Trial. An in-flight prepare
            # must check cancellation before it can return that Trial.
            with suppress(RuntimeError):
                window.cancel()

    def collect(self, workload: Fn) -> FrozenMap:
        """Authorize one synchronous workload. A failed joint observation discards every window."""
        with self._lock:
            if self._state == "cancelled":
                raise Cancelled("collection cancelled")
            if self._state != "open":
                raise RuntimeError("use a fresh collection for another workload")
            self._state = "collecting"
        try:
            collect_windows(tuple(self._windows.values()), workload)
            with self._lock:
                if self._state == "cancelled":
                    raise Cancelled("collection cancelled")
                self._state = "collected"
        except BaseException:
            self.cancel()
            raise
        return self.summary()

    def _check(self, *, pricing: bool = False) -> None:
        if self._state == "cancelled":
            raise Cancelled("collection cancelled")
        if pricing and self._state == "planned":
            return
        if self._state != "collected":
            raise RuntimeError("complete one collection before planning")

    def prepare(self, operation: Operation, **options: Unpack[_Options]) -> Trial:
        """Use Capture.prepare arguments for one operation. Executes no application calls."""
        name = _label(self._ranking, operation)
        with self._lock:
            self._check()
            if name not in self._windows:
                raise ValueError("operation is outside this collection")
            if name in self._planning:
                raise RuntimeError("operation already being prepared")
            self._planning.add(name)
        try:
            groups = self._windows[name].summary()["groups"]
            trial = self._windows[name].prepare(**options)
            entry = _Prepared(trial, shape(trial), groups)
            with self._lock:
                if self._state == "cancelled":
                    trial.cancel()
                    raise Cancelled("collection cancelled")
                self._plans[name] = entry
            return trial
        finally:
            with self._lock:
                self._planning.remove(name)

    def prepare_many(
        self,
        *,
        budget: Setting[Budget] | None = None,
        verification: _PerOperation[_Verification] | None = None,
        impact: Setting[ImpactPolicy] | None = None,
        repeats: int = 3,
        trials: int = 8,
        seed: int = 0,
    ) -> FrozenMap:
        """Prepare elapsed-time comparisons for this entire collection, without dispatch.

        Use this once instead of calling prepare for individual operations.
        A missing sample, incomplete capture or insufficient groups holds only
        its own operation. Invalid plans and changes during preparation fail
        the entire batch. Call prioritize separately to price all the options.
        """
        if type(trials) is not int or not 1 <= trials <= 4096:
            raise ValueError("supply a positive challenger count of at most 4096")
        if type(repeats) is not int or not 1 <= repeats <= 101:
            raise ValueError("use 1 to 101 repeats for timing")
        if type(seed) is not int:
            raise TypeError("supply an integer seed")
        if (impact is None) != (verification is None):
            raise ValueError("supply an impact policy and fresh verification cases together")
        ranking, names = self._ranking, self.components
        budgets = {} if budget is None else _expand(ranking, names, budget)
        if any(not isinstance(v, Budget) for v in budgets.values()):
            raise TypeError("supply a Budget for each operation")
        policies = {} if impact is None else _expand(ranking, names, impact)
        if any(not isinstance(v, ImpactPolicy) for v in policies.values()):
            raise TypeError("supply an ImpactPolicy for each operation")
        answers: dict[str, _Verification] = {}
        if verification is not None:
            if not isinstance(verification, Mapping):
                raise TypeError("supply verification by operation")
            answers = _expand(ranking, names, verification)
            if any(
                not isinstance(v, (Mapping, Sequence)) or isinstance(v, (str, bytes))
                for v in answers.values()
            ):
                raise TypeError("supply a sequence or mapping of cases per operation")
        with self._lock:
            self._check()
            if self._plans or self._planning:
                raise RuntimeError("choose either individual or batch preparation")
            self._state = "batch-planning"

        prepared: dict[str, _Prepared] = {}
        results = {}
        try:
            with ranking._project._binding_phase(names):
                for name, window in self._windows.items():
                    with self._lock:
                        if self._state == "cancelled":
                            raise Cancelled("collection cancelled")
                    info = window.summary()
                    reason = _hold(info)
                    blockers: tuple[str, ...] = ()
                    if reason:
                        window.cancel()
                    else:
                        trial = window.prepare(
                            budget=budgets.get(name),
                            verification=answers.get(name),
                            impact=policies.get(name),
                            trials=trials,
                            repeats=repeats,
                            seed=seed,
                        )
                        prepared[name] = _Prepared(trial, shape(trial), info["groups"])
                        blockers = trial.plan["blockers"]
                    results[name] = {
                        "state": reason or ("blocked" if blockers else "prepared"),
                        "blockers": blockers,
                        "counts": info,
                    }
            report = FrozenMap(results)
            with self._lock:
                if self._state == "cancelled":
                    raise Cancelled("collection cancelled")
                self._plans = prepared
                self._batch = report
                self._state = "planned"
            return report
        except BaseException:
            for entry in prepared.values():
                entry.trial.cancel()
            self.cancel()
            raise

    def prioritize(
        self,
        *,
        available_ns: int,
        policy: AllocationPolicy = _DEFAULT,
        call_floor_ns: Setting[int] = 0,
        overhead_ns: Setting[int] = 0,
        maximum_calls: int | None = None,
        history: Sequence[TrialTiming] = (),
        timing_scope: str = "local",
        require_timing: bool = False,
        target: Operation | None = None,
        permitted: Sequence[Operation] | None = None,
        current_revision: Callable[[], str] | None = None,
    ) -> TrialDecision:
        """Screen the prepared elapsed-time trials in whole ns, without authorizing execution.

        Charge the larger of a measured time estimate and the declared impact
        charges converted to time. Account for the entire call ceiling, including
        verification. Prior complete dispatches can raise the estimate for
        a matching plan and runtime in the same host-defined timing scope.
        For a trial with an impact review, its setup_cost
        must cover the host's fixed overhead before automatic selection.
        Use the explicit prioritize API for other objectives and price units.

        Restrict the decision to one target or a permit list of registered
        operations. These apply only to the trial and never authorize capture.
        A changing host revision withdraws queued work and later advice.
        """
        with self._lock:
            self._check(pricing=True)
            plans = dict(self._plans)
            batch = self._batch
        if not plans and batch is None:
            raise ValueError("prepare at least one trial first")
        if not isinstance(policy, AllocationPolicy):
            raise TypeError("supply an allocation policy")
        timings = History(history, timing_scope, require_timing)
        ranking = self._ranking
        if permitted is not None and (
            isinstance(permitted, str) or not isinstance(permitted, Sequence)
        ):
            raise TypeError("supply a sequence of permitted operations")
        ranking._project.check()
        names = tuple(plans) if batch is None else self.components
        floors = {k: _ns(v) for k, v in _expand(ranking, names, call_floor_ns).items()}
        overhead = {k: _ns(v) for k, v in _expand(ranking, names, overhead_ns).items()}
        profiles = {p.component: p for p in ranking.profile.functions}
        estimates = []
        prices = {}
        for name, entry in plans.items():
            trial, structure = entry.trial, entry.structure
            impact = trial.plan.get("impact")
            goal = trial.plan["objective"]
            if goal["priorities"][0] != "elapsed_ns" or "elapsed_ns" not in goal["minimize"]:
                raise ValueError(
                    "use prioritize with explicit TrialEstimate prices for other objectives"
                )
            row = profiles[name]
            count = trial.plan["maximum_calls"]
            # Self time limits possible savings. Inclusive time estimates the
            # expense of replay and counts each recursion tree only once.
            average = ceil(Fraction(row.total_ns, row.outer_calls))
            rate = max(average, _ns(floors[name]))
            timing = timings.quote(structure, count)
            work = max(rate * count, timing["floor_ns"])
            setup = _ns(overhead[name])
            # A verified use is one group at its mean workload. The profile
            # records no keys. Bound group volume by both independent windows.
            # Verification data and dropped/duplicate cases add no demand.
            supported = min(row.outer_calls, entry.groups) if impact else row.outer_calls
            forecast = uses = supported * policy.periods
            declared = running = required = 0
            fixed = Fraction()
            if impact:
                uses = min(uses, impact["uses"])
                value = _amount(impact["value_per_unit"])
                fixed = _amount(impact["setup_cost"]) / value
                declared = ceil(
                    (
                        _amount(impact["compute_unit_cost"]) * count
                        + _amount(impact["cost_per_second"]) * work / 10**9
                    )
                    / value
                )
                running = ceil(_amount(impact["per_use_cost"]) * uses / value)
                required = ceil(_amount(impact["minimum_net"]) / value)
            # Fixed charges are never absorbed into the replay estimate.
            # A paid trial can qualify only under the policy it was actually
            # assigned. Require its setup cost to cover the host's floor.
            cost = max(work, declared) + max(setup, ceil(fixed)) + running
            prices[name] = FrozenMap(
                dict(
                    observed_calls=row.outer_calls,
                    observed_ns=row.total_ns,
                    call_floor_ns=floors[name],
                    estimated_call_ns=rate,
                    callback_ns=rate * count,
                    timing=timing,
                    execution_ns=work,
                    overhead_ns=setup,
                    setup_ns=ceil(fixed),
                    setup_covered=impact is None or fixed >= setup,
                    declared_ns=declared + ceil(fixed),
                    total_ns=cost,
                    captured_groups=entry.groups,
                    forecast_unit="group" if impact else "outer-call",
                    forecast_uses=forecast,
                    verification_uses=impact["uses"] if impact else None,
                    serving_ns=running,
                    minimum_net_ns=required,
                    uses=uses,
                    omissions=trial.plan["capture_omissions"],
                )
            )
            # An exact quote can exceed every possible signed-64-bit budget,
            # even the finite-float range accepted by TrialEstimate. Retain the
            # full price in the receipt and stop before forecasting this option.
            estimates.append(TrialEstimate(trial, next_cost=min(cost, 2**63)))
        decision = _prioritize(
            ranking.profile,
            estimates,
            application=ranking.application,
            available=_ns(available_ns),
            policy=policy,
            minimum_calls=ranking._minimum_calls,
            maximum_calls=maximum_calls,
            minimum_time_coverage=ranking._minimum_time_coverage,
            prices=prices,
            target=None if target is None else _label(ranking, target),
            permitted=None if permitted is None else tuple(_label(ranking, op) for op in permitted),
            current_revision=current_revision,
            captures=batch,
        )
        with self._lock:
            self._check(pricing=True)
        return decision
