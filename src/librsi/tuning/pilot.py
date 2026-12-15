"""Screen explicit options with separate paired inputs before funding one study."""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field

from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Budget, BudgetExceeded, Cancelled, Ledger
from ._pilot_plan import Item, Pilot, Row, design
from ._pilot_review import assess, verify_pilot
from .activity import Activity, _Application
from .priorities import _DEFAULT_POLICY, TrialDecision
from .profiling import ProfileReport
from .selection import Investigation
from .study import _measure

__all__ = ["Pilot", "PilotStudy", "prepare_pilot", "verify_pilot"]


@dataclass(slots=True)
class _State:
    plan: FrozenMap
    items: tuple[Item, ...]
    gate: threading.Lock = field(default_factory=threading.Lock)
    cancelled: threading.Event = field(default_factory=threading.Event)
    started: bool = False
    decision: TrialDecision | None = None
    aborted: FrozenMap | None = None


@contextmanager
def _claim(items: tuple[Item, ...]) -> Iterator[None]:
    # Claim the entire family or none of it. No host code runs under the gates.
    with ExitStack() as stack:
        for attempt in sorted((i.trial._attempt for i in items), key=id):
            stack.enter_context(attempt.gate)
            attempt.check()
            if attempt.started or attempt.pilot is not None:
                raise RuntimeError("trial already started or sampled")
        for item in items:
            attempt = item.trial._attempt
            attempt.sampling = True
            attempt.pilot = item.roster
    try:
        yield
    finally:
        for item in items:
            with item.trial._attempt.gate:
                item.trial._attempt.sampling = False


@dataclass(frozen=True, slots=True, repr=False)
class PilotStudy:
    """A one-shot pilot for in-memory trials. Review plan before authorizing run."""

    plan: FrozenMap
    _items: tuple[Item, ...]
    _state: _State

    def cancel(self) -> None:
        """Stop further pilot calls cooperatively. A running function must return."""
        self._state.cancelled.set()

    @property
    def report(self) -> FrozenMap | None:
        """Return completed or interrupted evidence without repeating any work."""
        with self._state.gate:
            if self._state.decision is not None:
                return self._state.decision.report
            return self._state.aborted

    def _check(self) -> None:
        if self._state.cancelled.is_set():
            raise Cancelled("pilot cancelled")
        for item in self._items:
            item.trial._attempt.check()

    def _fresh(self) -> None:
        self._check()
        for item in self._items:
            item.trial._check()
        self._check()

    def _sample(self, item: Item, ledger: Ledger, observed: Row) -> None:
        source = item.trial._source
        roster = item.roster

        def check() -> None:
            self._check()
            item.trial._check()
            ledger.check()

        score = _measure(
            source.target, roster, source.measure, source.repeats, check, first_charged=False
        )
        groups: dict[str, int] = {}
        row: Row = dict(groups=[], baseline=[], challenger=[])
        observed[item.trial.plan["component"]] = row
        arms = [("baseline", source.target.initial), ("challenger", item.setting)]
        for index, token in enumerate(roster.development):
            row["groups"].append(groups.setdefault(token["group"], len(groups)))
            for label, setting in arms[::-1] if index % 2 else arms:
                check()
                if index == 0:
                    ledger.charge(evaluations=1)
                result = score(setting, token, ledger=ledger)
                row[label].append(source.goal.measure(result))
                check()

    def _dispatch(self, ledger: Ledger, observed: Row) -> TrialDecision:
        if not self.plan["ready"]:
            report, _ = assess(self.plan, {}, dict(evaluations=0, compute_units=0))
            return TrialDecision(None, report)
        self._fresh()
        ledger.check()
        calls = ledger.remaining_compute_units
        if (
            ledger.remaining_evaluations < 2 * len(self._items)
            or calls is None
            or calls < self.plan["pilot_calls"]
        ):
            raise BudgetExceeded("insufficient allowance for the entire pilot")
        with _claim(self._items):
            for item in self._items:
                self._fresh()
                self._sample(item, ledger, observed)
            self._fresh()
            ledger.check()
            report, order = assess(self.plan, observed, ledger.usage)
            investigation = None
            if order:
                items = {i.trial.plan["component"]: i for i in self._items}
                winner = items[order[0]]
                assert winner.lead is not None
                alternatives = tuple(lead for n in order[1:] if (lead := items[n].lead) is not None)
                investigation = Investigation(winner.lead, alternatives, winner.trial)
            self._check()
            ledger.check()
            return TrialDecision(investigation, report)

    def run(self, *, ledger: Ledger | None = None) -> TrialDecision:
        """Authorize sampling only. A separate call to the decision starts a trial.

        The optional ledger is charged for pilot measurements. It cannot
        supply the main trial's independent authorization or resource budget.
        """
        if ledger is not None and not isinstance(ledger, Ledger):
            raise TypeError("supply a Ledger for pilot work")
        state = self._state
        if state.plan is not self.plan or state.items is not self._items:
            raise ValueError("changed pilot approval")
        with state.gate:
            if state.decision is not None:
                return state.decision
            if state.started:
                raise RuntimeError("pilot already started or interrupted")
            state.started = True
        budget = Budget(
            evaluations=2 * len(self._items),
            compute_units=self.plan["pilot_calls"],
            model_calls=0,
            tokens=0,
            max_cost_usd=0,
        )
        account = (
            Ledger(budget) if ledger is None else ledger.child("pilot-" + self.plan["root"], budget)
        )
        observed: Row = {}
        try:
            decision = self._dispatch(account, observed)
        except BaseException:
            body = dict(
                schema="librsi.pilot-decision/v1",
                plan_root=self.plan["root"],
                state="aborted",
                observations=observed,
                resource_usage=account.usage,
                selected=None,
                deployment_authorized=False,
            )
            with state.gate:
                state.aborted = FrozenMap({**body, "root": digest(body)})
            raise
        with state.gate:
            state.decision = decision
        return decision


def prepare_pilot(
    activity: Activity | ProfileReport,
    pilots: Sequence[Pilot],
    *,
    available: float,
    maximum_calls: int,
    unit: str = "elapsed_ns",
    policy: AllocationPolicy = _DEFAULT_POLICY,
    application: _Application | None = None,
    focus: str = "auto",
    minimum_calls: int = 3,
    minimum_time_coverage: float | None = None,
) -> PilotStudy:
    """Plan paired checks for every option plus at most one later investigation.

    No application calls. Inputs must be disjoint from all proposed trials.
    Price every pilot and the main trial in one host-defined unit. Quotes
    are planning estimates, not a means of enforcing an external tariff.
    """
    plan, items = design(
        activity,
        pilots,
        available=available,
        maximum_calls=maximum_calls,
        unit=unit,
        policy=policy,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    return PilotStudy(plan, items, _State(plan, items))
