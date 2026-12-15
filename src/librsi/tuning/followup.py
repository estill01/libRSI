"""One opt-in, fresh comparison of what a host would actually run."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from fractions import Fraction
from statistics import median
from typing import TYPE_CHECKING, Any, Protocol

from ..autonomous.impact import _comparisons
from ..identity import FrozenMap, digest
from ..objectives import _number, _reported, _units
from ..resources import BudgetExceeded, Cancelled, Ledger
from ._cases import Case
from ._follow_journal import open_followup
from ._follow_plan import Design, Dispatch
from .study import Trial, _same

if TYPE_CHECKING:
    from .accounting import PricedAdvice

__all__ = ["FollowUp"]


class _Slot(Protocol):
    @property
    def result(self) -> FrozenMap | None: ...
    def finish(self, report: FrozenMap, *, aborted: bool = False) -> None: ...


@dataclass(slots=True)
class _Memory:
    trial: Trial
    plan: FrozenMap
    result: FrozenMap | None

    def finish(self, report: FrozenMap, *, aborted: bool = False) -> None:
        with self.trial._attempt.gate:
            self.trial._attempt.followup = FrozenMap(
                dict(state="aborted" if aborted else "completed", plan=self.plan, report=report)
            )


@contextmanager
def _reserve(trial: Trial, review: Design) -> Iterator[_Slot]:
    plan = review.plan
    path = trial._source.directory
    if path is not None:
        with open_followup(
            path, plan["component"], plan["run_id"], plan["source_root"], plan, review.evidence
        ) as slot:
            yield slot
        return
    attempt = trial._attempt
    with attempt.gate:
        previous = attempt.followup
        if previous is None:
            attempt.followup = FrozenMap(dict(state="pending", plan=plan, report=None))
        elif previous["plan"]["root"] != plan["root"]:
            raise ValueError("different follow-up plan for this investigation")
        elif previous["state"] != "completed":
            raise RuntimeError(f"follow-up already {previous['state']}, inspect its record")
    yield _Memory(trial, plan, previous["report"] if previous else None)


def _receipt(plan: FrozenMap, state: str, **fields: Any) -> FrozenMap:
    data = dict(
        schema="librsi.followup/v2" if plan["mode"] == "fixed" else "librsi.followup/v1",
        source_root=plan["source_root"],
        plan_root=plan["root"],
        state=state,
        active=plan["baseline"],
        deployment_authorized=False,
        **fields,
    )
    return FrozenMap({**data, "root": digest(data)})


@dataclass(slots=True)
class _State:
    gate: threading.Lock = field(default_factory=threading.Lock)
    cancelled: threading.Event = field(default_factory=threading.Event)
    started: bool = False
    result: FrozenMap | None = None
    measured_ns: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class FollowUp:
    """A fixed advisory study. Running this object cannot change the original choice."""

    _trial: Trial
    _design: Design
    _planning_ns: int
    _state: _State = field(default_factory=_State, init=False)

    @property
    def plan(self) -> FrozenMap:
        """Review the exact comparison family, original charges and maximum new work."""
        return self._design.plan

    def cancel(self) -> None:
        """Prevent further dispatch. Already executing host calls must return."""
        self._state.cancelled.set()

    def _check_owner(self) -> None:
        if self._state.cancelled.is_set():
            raise Cancelled("follow-up cancelled")

    def _check(self) -> None:
        self._check_owner()
        self._trial._attempt.check()
        # The owner can cancel this review during the trial's version read.
        self._check_owner()

    def _fresh(self) -> None:
        self._check()
        self._trial._check()
        self._design.check()
        self._check()

    def _accepted(self, mode: str) -> bool:
        self._check()
        if mode != self.plan["mode"]:
            raise ValueError(f"follow-up measured only {self.plan['mode']} lookups")
        with self._state.gate:
            result = self._state.result
            if result is None:
                raise RuntimeError("complete the follow-up first")
            return bool(result["accepted"])

    def _one(self, /, *args: Any, **kwargs: Any) -> FrozenMap:
        self._design.check()
        return self._trial.choice_for(*args, **kwargs)

    def _batch(self, cases: Sequence[Case], /) -> tuple[FrozenMap, ...]:
        self._design.check()
        return self._trial.choices_for(cases)

    def choice_for(self, /, *args: Any, **kwargs: Any) -> FrozenMap:
        """Resolve one setting after an individual-call check, honoring a later hold."""
        use = self._accepted("each")
        suggested = self._one(*args, **kwargs)
        self._check()
        return suggested if use else self._trial._source.raw.initial

    def choices_for(self, cases: Sequence[Case], /) -> tuple[FrozenMap, ...]:
        """Resolve a batch after a batch check. A hold keeps every incumbent setting."""
        use = self._accepted("batch")
        suggested = self._batch(cases)
        self._check()
        return suggested if use else (self._trial._source.raw.initial,) * len(suggested)

    def fixed_setting(self) -> FrozenMap:
        """Recheck one job setting at handoff, retaining the incumbent on a hold.

        The host owns version checks after handoff. Receiving a value does
        not install it or authorize deployment.
        """
        use = self._accepted("fixed")
        self._fresh()
        chosen = self.plan["candidate"] if use else self.plan["baseline"]
        self._check()
        return chosen

    def account(
        self,
        *,
        followup_seconds: float | None = None,
        extra_cost: float = 0.0,
        extra_per_use_cost: float = 0.0,
    ) -> PricedAdvice:
        """Check the original advice after paying for planning, execution and host work.

        A live check times planning and its first run, excluding any approval
        wait. Supply the inclusive duration for a replay or a wider interval.
        Additional costs can withhold advice and can never clear a prior hold.
        """
        from .accounting import PricedAdvice

        return PricedAdvice(
            self,
            followup_seconds=followup_seconds,
            extra_cost=extra_cost,
            extra_per_use_cost=extra_per_use_cost,
        )

    def run(self) -> FrozenMap:
        """Authorize this plan once, or read the outcome of this exact completed plan."""
        started = time.perf_counter_ns()
        self._fresh()
        state = self._state
        with state.gate:
            if state.result is not None:
                return state.result
            if state.started:
                raise RuntimeError("follow-up started or interrupted, inspect the trial record")
            state.started = True
        with _reserve(self._trial, self._design) as slot:
            cached = slot.result
            if cached is None:
                ledger = Ledger(self._design.budget)
                try:
                    self._fresh()
                    self._design.evidence.expose("followup", "host-advice", purpose="assessment")
                    report = _Measurement(self, ledger).run()
                    self._fresh()
                    ledger.check()
                except BaseException as error:
                    reason = (
                        "cancelled"
                        if isinstance(error, Cancelled)
                        else ("budget" if isinstance(error, BudgetExceeded) else "interrupted")
                    )
                    stopped = _receipt(
                        self.plan,
                        "aborted",
                        reason=reason,
                        accepted=False,
                        resource_usage=ledger.usage,
                        evidence=self._design.evidence.to_dict(),
                    )
                    slot.finish(stopped, aborted=True)
                    raise
                slot.finish(report)
            else:
                report = cached
        self._fresh()
        with state.gate:
            if cached is None:
                state.measured_ns = self._planning_ns + (time.perf_counter_ns() - started)
            state.result = report
        return report


class _Measurement:
    """Record proposal resolution separately from the timed application calls."""

    def __init__(self, review: FollowUp, ledger: Ledger) -> None:
        self.review = review
        self.ledger = ledger
        self.trial = review._trial
        self.source = self.trial._source
        self.design = review._design
        self.plan = review.plan
        self.labels = tuple(sorted((*self.design.references, "candidate")))
        self.regressions: dict[str, bool] = {}
        self.advice_ns = 0
        self.lookups = 0
        self.decisions: dict[str, int] = {}
        self.fixed = digest(self.plan["candidate"]) if self.plan["mode"] == "fixed" else None

    def check(self) -> None:
        self.review._check()
        self.source.target.live()
        self.design.check()
        self.ledger.check()
        self.review._check()

    def advice(self, cases: list[Case]) -> tuple[tuple[str, ...], int]:
        """Include the same public lookup and, for batches, input construction."""
        self.check()
        start = time.perf_counter_ns()
        if self.plan["mode"] == "batch":
            configs = self.review._batch([Case.call(*case.arguments()) for case in cases])
        else:
            (case,) = cases
            args, kwargs = case.arguments()
            configs = (self.review._one(*args, **kwargs),)
        elapsed = time.perf_counter_ns() - start
        self.lookups += 1
        self.advice_ns += elapsed
        self.check()
        keys = tuple(digest(config) for config in configs)
        for key in keys:
            self.decisions[key] = self.decisions.get(key, 0) + 1
        return keys, elapsed

    def invoke(self, dispatch: Dispatch, case: Case) -> tuple[Any, int]:
        """Charge before entering the application, including failed or cancelled calls."""
        fn, knobs = dispatch
        args, kwargs = case.arguments()
        safe = deepcopy(knobs)
        self.check()
        self.ledger.charge(compute_units=1)
        start = time.perf_counter_ns()
        value = fn(*args, **kwargs, **safe)
        elapsed = time.perf_counter_ns() - start
        self.check()
        return value, elapsed

    def start(self, label: str) -> None:
        if label in self.regressions:
            return
        self.check()
        self.ledger.charge(evaluations=1)
        ok = True
        for row in self.source.roster.regressions:
            example = deepcopy(row)
            if label == "candidate" and self.fixed is not None:
                dispatch = self.design.choices[self.fixed]
            elif label == "candidate":
                # Check the advised branch without adding test calls to traffic.
                args, kwargs = example.arguments()
                selected = self.trial.choice_for(*args, **kwargs)
                dispatch = self.design.choices[digest(selected)]
            else:
                dispatch = self.design.references[label]
            value, _ = self.invoke(dispatch, example)
            ok &= _same(row.expected, value)
        self.regressions[label] = ok

    def observe(self, label: str, indices: list[int]) -> list[dict[str, float]]:
        cases = [deepcopy(self.design.cases[i]) for i in indices]
        batch = label == "candidate" and self.plan["mode"] == "batch"
        if batch:
            configs, time_ns = self.advice(cases)
            # Divide once per independent group. Keep every nanosecond.
            share, residual = divmod(time_ns, len(indices))
        rows = []
        for j, (i, case) in enumerate(zip(indices, cases, strict=True)):
            if label != "candidate":
                dispatch = self.design.references[label]
                overhead = 0
            elif self.fixed is not None:
                # Invoke the already bound setting exactly like a direct control.
                # Source and cancellation checks still guard the experiment.
                dispatch = self.design.choices[self.fixed]
                self.decisions[self.fixed] = self.decisions.get(self.fixed, 0) + 1
                overhead = 0
            elif batch:
                dispatch = self.design.choices[configs[j]]
                overhead = share + int(j < residual)
            else:
                (setting,), overhead = self.advice([case])
                dispatch = self.design.choices[setting]
            value, elapsed = self.invoke(dispatch, case)
            reference = deepcopy(self.design.cases[i])
            correct = _same(reference.expected, value) and self.regressions[label]
            judge = self.source.measure
            observation = {} if judge is None else judge(value, reference)
            self.check()
            if not isinstance(observation, Mapping):
                raise ValueError("measurement must return named metrics")
            metrics = dict(observation)
            if {"matches_reference", "elapsed_ns"}.intersection(metrics):
                raise ValueError("a measurement cannot supply protected observations")
            rows.append(
                dict(metrics, elapsed_ns=elapsed + overhead, matches_reference=float(correct))
            )
        return rows

    def run(self) -> FrozenMap:
        # Each independent group is also one batch. Groups never straddle panels.
        groups: dict[str, list[int]] = {}
        for i, name in enumerate(self.design.groups):
            groups.setdefault(name, []).append(i)
        samples = {label: [FrozenMap() for _ in self.design.cases] for label in self.labels}
        width = len(self.labels)
        start = int(self.plan["root"][:8], 16)
        for position, indices in enumerate(groups.values()):
            self.review._fresh()
            rows: dict[str, list[list[dict[str, float]]]] = {name: [] for name in self.labels}
            for repeat in range(self.source.repeats):
                first = (start + position + repeat) % width
                for label in (*self.labels[first:], *self.labels[:first]):
                    self.start(label)
                    rows[label].append(self.observe(label, indices))
            for name, arm in rows.items():
                for i, observed in zip(indices, zip(*arm, strict=True), strict=True):
                    metrics = {k: median(_number(row[k]) for row in observed) for k in observed[0]}
                    metrics["matches_reference"] = float(
                        all(row["matches_reference"] for row in observed)
                    )
                    samples[name][i] = self.design.goal.measure(metrics)
        self.review._fresh()
        self.ledger.check()
        usage, charges = self.ledger._invoice_snapshot()
        if usage["compute_units"] != self.plan["maximum_calls"] or usage["evaluations"] != width:
            raise RuntimeError("incomplete follow-up charges")
        billed = self.design.policy._invoice(usage, charges)
        extra = sum(billed.values(), Fraction())
        total = self.design.paid + extra
        panel, reasons = _comparisons(
            self.design.goal,
            self.design.policy,
            total,
            samples["candidate"],
            {k: v for k, v in samples.items() if k != "candidate"},
            self.design.groups,
            [1] * len(self.design.cases),
        )
        costs = {**billed, "prior": self.design.paid, "additional": extra, "total": total}
        ratios = {
            k: [v.numerator, v.denominator] for k, v in costs.items() if _units(_reported(v)) != v
        }
        return _receipt(
            self.plan,
            "completed",
            accepted=not reasons,
            reasons=reasons,
            panels=panel,
            metric=self.design.goal.priorities[0],
            observed_root=digest([self.plan["root"], samples]),
            **({"measurements": samples} if self.plan["retain_measurements"] else {}),
            evidence=self.design.evidence.to_dict(),
            resource_usage=usage,
            advice_ns=self.advice_ns,
            lookups=self.lookups,
            settings=self.decisions,
            regressions=self.regressions,
            costs={k: _reported(v) for k, v in costs.items()},
            cost_ratios=ratios,
        )
