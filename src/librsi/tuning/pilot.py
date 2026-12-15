"""Screen explicit options with separate paired inputs before funding one study."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace

from ..autonomous import RSI, journal
from ..identity import FrozenMap, digest
from ..resources import AllocationPolicy, Budget, BudgetExceeded, Cancelled, Ledger
from ._pilot_journal import Slot, claim, pilot_record, require_current
from ._pilot_plan import Item, Pilot, Row, design
from ._pilot_review import assess, charged, verify_pilot
from .activity import Activity, Opportunity, _Application
from .priorities import _DEFAULT_POLICY, TrialDecision
from .profiling import ProfileReport
from .selection import Investigation
from .study import Trial, _measure

__all__ = ["Pilot", "PilotStudy", "prepare_pilot", "resume_pilot", "verify_pilot"]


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
            attempt.check_cancelled()
            if attempt.started or attempt.sampling or attempt.pilot is not None:
                raise RuntimeError("trial already started or sampled")
        for item in items:
            attempt = item.trial._attempt
            attempt.sampling = True
    try:
        yield
    finally:
        for item in items:
            with item.trial._attempt.gate:
                item.trial._attempt.sampling = False


@dataclass(frozen=True, slots=True, repr=False)
class PilotStudy:
    """A one-shot pilot for local trials. Review plan before authorizing run."""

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

    def _check_owner(self) -> None:
        if self._state.cancelled.is_set():
            raise Cancelled("pilot cancelled")

    def _check(self, *, cancellation_only: bool = False) -> None:
        self._check_owner()
        if not cancellation_only:
            for item in self._items:
                item.trial._attempt.check()
                self._check_owner()
        # A later adapter read can overlap withdrawal of an earlier member.
        for item in self._items:
            item.trial._attempt.check_cancelled()

    def _fresh(self) -> None:
        self._check()
        for item in self._items:
            item.trial._check()
            self._check_owner()
        self._check()

    def _sample(self, item: Item, ledger: Ledger, observed: Row, slot: Slot | None) -> None:
        source = item.trial._source
        roster = item.roster

        def check() -> None:
            self._check()
            item.trial._check()
            ledger.check()
            # Check every owner after the last host read without calling it again.
            self._check(cancellation_only=True)

        def charge() -> None:
            ledger.charge(compute_units=1)
            if slot is not None:
                slot.issue()
                check()

        score = _measure(
            source.target, roster, source.measure, source.repeats, check, charge=charge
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
                measurements = source.goal.measure(result)
                if slot is not None:
                    slot.receive(row["groups"][-1], measurements)
                row[label].append(measurements)
                check()

    def _abort(self, observed: Row, usage: Row) -> FrozenMap:
        body = dict(
            schema="librsi.pilot-decision/v2",
            plan_root=self.plan["root"],
            state="aborted",
            observations=observed,
            resource_usage=usage,
            selected=None,
            deployment_authorized=False,
        )
        return FrozenMap({**body, "root": digest(body)})

    def _carry(self, report: FrozenMap) -> None:
        work = charged(report)
        for item in self._items:
            with item.trial._attempt.gate:
                item.trial._attempt.pilot_work = work

    def _dispatch(self, ledger: Ledger, observed: Row) -> TrialDecision:
        if not self.plan["ready"]:
            report, _ = assess(self.plan, {}, dict(evaluations=0, compute_units=0))
            return TrialDecision(None, report)
        self._fresh()

        def admit() -> None:
            # Admission can run in a journal write transaction. Full freshness
            # checks surround the claim and run again before each dispatch.
            self._check(cancellation_only=True)
            ledger.check()
            calls = ledger.remaining_compute_units
            if (
                ledger.remaining_evaluations < 2 * len(self._items)
                or calls is None
                or calls < self.plan["pilot_calls"]
            ):
                raise BudgetExceeded("insufficient allowance for the entire pilot")

        with _claim(self._items), claim(self.plan, self._items, admit) as slot:
            for item in self._items:
                with item.trial._attempt.gate:
                    item.trial._attempt.pilot = item.roster
                    item.trial._attempt.pilot_family = FrozenMap(
                        dict(
                            plan=self.plan["root"],
                            ids=tuple(map(digest, item.markers)),
                            shared_knobs=item.record["shared_knobs"],
                        )
                    )
            if isinstance(slot, FrozenMap):
                report, order = assess(self.plan, slot["observations"], slot["resource_usage"])
            else:
                try:
                    for item in self._items:
                        self._fresh()
                        self._sample(item, ledger, observed, slot)
                    self._fresh()
                    ledger.check()
                    report, order = assess(self.plan, observed, ledger.usage)
                    self._check()
                    ledger.check()
                except BaseException:
                    failed = self._abort(observed, ledger.usage)
                    self._carry(failed)
                    with self._state.gate:
                        self._state.aborted = failed
                    if slot is not None:
                        slot.finish(failed)
                    raise
                if slot is not None:
                    slot.finish(report)
            self._carry(report)
            investigation = None
            if order:
                items = {i.trial.plan["component"]: i for i in self._items}
                winner = items[order[0]]
                assert winner.lead is not None
                alternatives = tuple(lead for n in order[1:] if (lead := items[n].lead) is not None)
                trial = winner.trial
                if trial._source.directory is not None:
                    trial = replace(trial, _pilot_root=report["root"])
                investigation = Investigation(winner.lead, alternatives, trial)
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
        # The plan cap survives a retry. Only this attempt's charges belong
        # on its receipt, including when another owner is using the same cap.
        if ledger is None:
            account = Ledger(budget)
        else:
            family = ledger.child("pilot-" + self.plan["root"], budget)
            account = family.child("attempt-" + secrets.token_hex(16))
        observed: Row = {}
        try:
            decision = self._dispatch(account, observed)
        except BaseException:
            with state.gate:
                if state.aborted is None:
                    state.aborted = self._abort(observed, account.usage)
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


def resume_pilot(trial: Trial, *, expected_root: str) -> TrialDecision:
    """Bind only the selected main trial to a completed, independently pinned decision.

    No budget, activity reconstruction, pilot inputs or new observations are
    required. This returns a proposal, with separate authority needed to run it.
    """
    source = trial._source
    if not source.directory or not source.run_id:
        raise ValueError("reopen the selected main trial in its original profile")
    trial._check()
    record = pilot_record(RSI.open(source.directory), source.run_id)
    if not record or record["state"] != "completed":
        raise ValueError("no completed pilot for this run")
    plan, report = record["plan"], record["report"]
    if report["root"] != expected_root:
        raise ValueError("different pilot receipt")
    require_current(record["review"])
    name = trial.plan["component"]
    if (
        report["selected"] != name
        or plan["trials"][name]["plan"] != digest(trial.plan)
        or plan["trials"][name]["native_request"] != trial._native_request
    ):
        raise ValueError("supply the selected trial with the original plan")
    journal.bind_all(source.directory, ((source.native, source.criteria),), existing=True)

    def lead(label: str) -> Opportunity:
        row = plan["trials"][label]
        return Opportunity(
            component=label,
            focus=row["signal"],
            share=row["share"],
            observed=row["observed"],
            evidence_root=plan["evidence_root"],
            application_root=plan["application_root"],
            leads=(),
            dropped=0,
        )

    _, order = assess(plan, report["observations"], report["resource_usage"])
    return TrialDecision(
        Investigation(
            lead(name), tuple(lead(k) for k in order[1:]), replace(trial, _pilot_root=expected_root)
        ),
        report,
    )
