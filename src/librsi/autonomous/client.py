"""Persistent, host-authorized improvement across heterogeneous computational targets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from fractions import Fraction
from itertools import islice
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import Any

from ..discovery import DiscoveryLibrary
from ..identity import FrozenMap, digest
from ..objectives import Objective
from ..recursion import COMPONENTS, RecursionPolicy
from ..representations import Procedure
from ..resources import Budget, BudgetExceeded, Ledger
from ..search import Choice, Integer, SearchSession, Strategy, selector_defaults, selector_space
from . import engine, journal
from .adaptation import ContextualPolicy, reconcile
from .calibration import CalibratedEvaluator
from .contracts import Config, Evaluator, Request, Result, Target, label
from .impact import ImpactPolicy
from .maintenance import MaintenancePolicy, monitor
from .monitoring_journal import MonitoringJournal
from .qualification import Survey

_BUDGET = Budget()
_RECURSION = RecursionPolicy()


def _gepa_inputs(
    strategies: Mapping[str, Strategy] | None, search: str | Sequence[str]
) -> FrozenMap:
    """Bind private development data for directly registered GEPA methods."""
    if not strategies:
        return FrozenMap()
    from ..reasoning.dspy import GEPAProposer

    selected = {search} if isinstance(search, str) else set(search)
    return FrozenMap(
        {
            name: {"binding": method._binding(), "cases": method.development_cases}
            for name, method in strategies.items()
            if isinstance(method, GEPAProposer) and (search == "adaptive" or name in selected)
        }
    )


def _current(history: tuple[FrozenMap, ...], head: str, key: str) -> bool:
    """Permit the original lifecycle state or recovery of this exact publication."""
    latest = history[-1]
    return bool(
        latest["root"] == head
        or (
            len(history) >= 2
            and history[-2]["root"] == head
            and latest["kind"] == "adopted"
            and latest["pass_id"] == key
        )
    )


class RSI:
    """The profile owns local configurations. Bindings remain under host control."""

    def __init__(self, directory: Path, *, compact_checkpoints: bool = False) -> None:
        if type(compact_checkpoints) is not bool:
            raise TypeError("compact_checkpoints must be a boolean")
        self.directory = directory
        self.compact_checkpoints = compact_checkpoints
        self._single_use: tuple[Path, Connection] | None = None

    @classmethod
    def _trial(cls, **kwargs: Any) -> Result:
        """Use a fresh profile and discard the result store after one local comparison.

        No existing directory can be passed here. The caller keeps the ordinary
        Result. Pilot handover and interrupted-run recovery use durable profiles.
        """
        with TemporaryDirectory(prefix="librsi-") as temporary, journal.disposable() as db:
            profile = cls.open(temporary, compact_checkpoints=True)
            profile._single_use = (profile.directory, db)
            return profile.improve(**kwargs)

    @classmethod
    def open(cls, directory: str | Path, *, compact_checkpoints: bool = False) -> RSI:
        """Optionally omit reproducible split fingerprints from unfinished run bodies.

        Only upgraded readers can resume compact checkpoints. Completed
        investigations always include their full evidence ledger.
        """
        path = Path(directory).expanduser().resolve()
        if compact_checkpoints is False:
            return cls(path)
        return cls(path, compact_checkpoints=compact_checkpoints)

    def configure_journal(self, mode: str) -> str:
        """Persist 'wal' or 'delete' for the local investigation database.

        Stop all profile users and back up the whole directory first.
        WAL requires a local filesystem with SQLite shared memory support.
        """
        return journal.configure(self.directory, mode)

    @property
    def search_selector(self) -> Target:
        space = selector_space()
        defaults = selector_defaults()
        return self.component("search-selector", {k: defaults[k] for k in space}, space)

    def component(
        self,
        name: str,
        initial: Config,
        space: Mapping[str, Any],
        *,
        version: str = "1",
        implementation: Evaluator | None = None,
    ) -> Target:
        """Expose tunable parameters only. Authorization and scoring stay external."""
        if name not in COMPONENTS:
            raise ValueError("not a tunable component")
        return Target("librsi." + name, initial, space, implementation, version, "internal", name)

    def _request(
        self,
        *,
        target: Target | Procedure,
        objective: Objective | str,
        evaluator: Evaluator,
        development_cases: Sequence[Any],
        qualification_cases: Sequence[Any],
        budget: Budget = _BUDGET,
        validation_cases: Sequence[Any] = (),
        verification_cases: Sequence[Any] = (),
        search: str | Sequence[str] = "adaptive",
        adoption: str = "recommend",
        recursive: bool = False,
        seed: int = 0,
        scorer_id: str = "1",
        group_key: str | None = None,
        recursion_policy: RecursionPolicy = _RECURSION,
        contextual: ContextualPolicy | None = None,
        transfer: bool = True,
        strategies: Mapping[str, Strategy] | None = None,
        impact: ImpactPolicy | None = None,
        frequencies: Mapping[str, Sequence[int]] | None = None,
    ) -> Request:
        if isinstance(target, Procedure):
            target = Target.procedure(target)
        if not isinstance(target, Target) or not callable(evaluator):
            raise TypeError("bind a Target or Procedure and a callable evaluator")
        names = tuple(sorted(label(k) for k in strategies or {}))
        request = Request(
            target,
            Objective.interpret(objective),
            development_cases,
            validation_cases,
            qualification_cases,
            verification_cases,
            budget,
            search,
            adoption,
            recursive,
            seed,
            scorer_id,
            group_key,
            recursion_policy,
            transfer,
            names,
            evaluator.root if isinstance(evaluator, CalibratedEvaluator) else None,
            contextual=contextual,
            impact=impact,
            frequencies=frequencies,
            gepa=_gepa_inputs(strategies, search),
        )
        if isinstance(evaluator, CalibratedEvaluator):
            evaluator.validate(request)
        # Check the portfolio without executing any user code or reserving data.
        SearchSession(
            target.domain,
            ledger=Ledger(budget),
            strategy=request.search,
            family=target.family,
            strategies=strategies,
        )
        return request

    def plan(
        self,
        *,
        run_id: str | None = None,
        strategies: Mapping[str, Strategy] | None = None,
        cost_per_sample_usd: float | None = None,
        model_calls_per_sample: int | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Validate splits and bound work without opening storage or calling providers."""
        plan, _ = self._validated_plan(
            run_id=run_id,
            strategies=strategies,
            cost_per_sample_usd=cost_per_sample_usd,
            model_calls_per_sample=model_calls_per_sample,
            **kwargs,
        )
        return plan

    def _validated_plan(
        self,
        *,
        run_id: str | None = None,
        cost_per_sample_usd: float | None = None,
        model_calls_per_sample: int | None = None,
        **kwargs: Any,
    ) -> tuple[dict[str, Any], Request]:
        """Retain the exact request for callers that pin a later admission."""
        if run_id is not None:
            label(run_id)
        request = self._request(**kwargs)
        plan = request.plan()
        rates = Budget(max_cost_usd=cost_per_sample_usd, model_calls=model_calls_per_sample)
        if rates.max_cost_usd is not None:
            # Match the ledger's decimal interpretation even when the host
            # has lowered its decimal precision or enabled rounding traps.
            rate = Fraction(str(rates.max_cost_usd))
            try:
                plan["cost_usd"] = float(rate * plan["planned_samples"])
            except OverflowError as exc:
                raise ValueError("estimated cost exceeds the finite reporting range") from exc
            cap = request.budget.max_cost_usd
            if cap is not None and rate * plan["minimum_samples"] > Fraction(str(cap)):
                plan["blockers"].append("insufficient-estimated-cost-allowance")
        if rates.model_calls is not None:
            plan["model_calls"] = rates.model_calls * plan["planned_samples"]
            calls = request.budget.model_calls
            if calls is not None and rates.model_calls * plan["minimum_samples"] > calls:
                plan["blockers"].append("insufficient-estimated-model-calls")
        # Native automatic publication requires the baseline and two distinct
        # challengers. Inspect at most three built-in discrete combinations.
        domain = request.target.domain
        if (
            request.automatic
            and all(type(dim) in (Integer, Choice) for dim in domain.values())
            and len(tuple(islice(domain.grid(), 3))) < 3
        ):
            plan["blockers"].append("insufficient-competing-hypotheses")
        plan["ready"] = not plan["blockers"]
        return plan, request

    def improve(
        self,
        *,
        target: Target | Procedure,
        objective: Objective | str,
        evaluator: Evaluator,
        development_cases: Sequence[Any],
        qualification_cases: Sequence[Any],
        budget: Budget = _BUDGET,
        validation_cases: Sequence[Any] = (),
        verification_cases: Sequence[Any] = (),
        search: str | Sequence[str] = "adaptive",
        adoption: str = "recommend",
        recursive: bool = False,
        seed: int = 0,
        scorer_id: str = "1",
        group_key: str | None = None,
        recursion_policy: RecursionPolicy = _RECURSION,
        contextual: ContextualPolicy | None = None,
        transfer: bool = True,
        run_id: str | None = None,
        strategies: Mapping[str, Strategy] | None = None,
        impact: ImpactPolicy | None = None,
        frequencies: Mapping[str, Sequence[int]] | None = None,
        _expected_head: str | None = None,
        _pilot: tuple[Path, str | None] | None = None,
        _pilot_work: FrozenMap | None = None,
    ) -> Result:
        from ..lifecycle import Lifecycle, RequalificationRequired

        directory = self.directory
        if _pilot is not None and (
            directory != _pilot[0] or not (directory / "investigations.sqlite").is_file()
        ):
            raise ValueError("missing or changed selected pilot profile")
        # Plan and dispatch against the same strategy objects, even if the
        # caller changes its registry while this investigation is running.
        strategies = dict(strategies or {})
        request = self._request(
            target=target,
            objective=objective,
            evaluator=evaluator,
            development_cases=development_cases,
            qualification_cases=qualification_cases,
            budget=budget,
            validation_cases=validation_cases,
            verification_cases=verification_cases,
            search=search,
            adoption=adoption,
            recursive=recursive,
            seed=seed,
            scorer_id=scorer_id,
            group_key=group_key,
            recursion_policy=recursion_policy,
            contextual=contextual,
            impact=impact,
            frequencies=frequencies,
            transfer=transfer,
            strategies=strategies,
        )
        target = request.target
        if not request.plan()["ready"]:
            raise BudgetExceeded(
                "allow enough evaluations, time and compute for search and independent qualification"
            )
        key = digest(request.identity) if run_id is None else label(run_id)
        temporary = self._single_use
        if temporary is not None and (
            temporary[0] != directory or _expected_head is not None or _pilot is not None
        ):
            raise ValueError("a disposable trial requires a fresh isolated profile")
        with (
            (
                journal.owner(directory, target.name)
                if temporary is None
                else nullcontext(temporary[1])
            ) as db,
            Lifecycle(directory / "lifecycle.sqlite", compress=True) as lifecycle,
        ):
            saved = journal.check_pilot(db, key, request, _pilot[1] if _pilot else None)
            if _pilot is not None and (
                saved is None or (_pilot_work is not None and digest(saved) != digest(_pilot_work))
            ):
                raise ValueError("missing or changed pilot invoice")
            pilot = saved["plan_root"] if saved is not None else None
            criteria = journal.criteria_root(
                request.objective.root,
                request.scorer,
                request.group_key,
                weighted=bool(request.frequencies),
            )
            journal.bind_all(directory, ((target, criteria),), existing=pilot is not None)
            if _expected_head is not None:
                changes = lifecycle.history(target.name)
                if not _current(changes, _expected_head, key):
                    raise ValueError("maintenance handoff is stale")
            baseline = lifecycle.initialize(
                target.name, target.initial, dependencies=target.dependencies
            )
            history = lifecycle.history(target.name)
            if _expected_head is not None and not _current(history, _expected_head, key):
                raise ValueError("maintenance handoff is stale")
            if digest(history[-1]["state"]["active"]) != digest(baseline):
                raise ValueError("lifecycle changed during admission")
            selector = self.search_selector
            journal.bind(directory, selector)
            try:
                config: FrozenMap | None = lifecycle.initialize(selector.name, selector.initial)
            except RequalificationRequired:
                if request.search != "adaptive" and (
                    isinstance(request.search, str) or len(request.search) == 1
                ):
                    # No selector chooses between methods in a single fixed search.
                    config = FrozenMap()
                elif db.execute("SELECT 1 FROM runs WHERE id=?", (key,)).fetchone():
                    # A completed run is historical and may still be replayed.
                    config = None
                else:
                    # Fail before reserving the evidence for a new investigation.
                    raise
            pending = journal.Journal(
                db,
                directory,
                key,
                request,
                baseline,
                history[-1],
                compact_checkpoints=self.compact_checkpoints,
                pilot=pilot,
                pilot_work=saved if saved is not None else _pilot_work,
            )
            if "result" in pending.state:
                return Result.from_dict(pending.state["result"])
            if config is None:
                raise RequalificationRequired("the search selector needs fresh qualification")
            if not _current(history, pending.state["head"], key):
                raise ValueError("investigation baseline or monitoring context is stale")
            with DiscoveryLibrary(directory / "knowledge.sqlite", context="profile") as library:
                survey = Survey(request, pending, evaluator)
                try:
                    return engine.run(
                        survey, library, lifecycle, dict(sorted(strategies.items())), config
                    )
                finally:
                    # finish() atomically published the immutable completed
                    # record. A second save would alter its elapsed-time digest.
                    if "result" not in pending.state:
                        pending.save()

    def reconcile_measurement(
        self,
        target: Target | Procedure,
        run_id: str,
        *,
        operation_id: str,
        additional_usage: Mapping[str, int | float],
    ) -> None:
        """Attest missing usage for a disputed native case, without supplying a result.

        The original compute unit is already charged. Include every additional
        meter attributable to this attempt. A retry needs its own allowance.
        """
        if isinstance(target, Procedure):
            target = Target.procedure(target)
        with journal.owner(self.directory, target.name) as db:
            journal.reconcile_measurement(
                db, target, label(run_id), label(operation_id), additional_usage
            )

    def reconcile_monitoring(
        self,
        target: Target | Procedure,
        tick_id: str,
        *,
        operation_id: str,
        additional_usage: Mapping[str, int | float],
    ) -> None:
        """Settle an interrupted monitoring callback without supplying an observation."""
        if isinstance(target, Procedure):
            target = Target.procedure(target)
        with journal.owner(self.directory, target.name) as db:
            tick = MonitoringJournal(db, label(tick_id), target.root, for_update=True)
            tick.reconcile(label(operation_id), additional_usage)

    def reconcile_selector(
        self,
        target: Target,
        run_id: str,
        *,
        operation_id: str,
        additional_usage: Mapping[str, int | float],
    ) -> None:
        """Settle an interrupted selector callback without accepting a result.

        Record only usage missing from the saved ledger. Resubmission of the
        same investigation will skip the interrupted comparison entirely.
        """
        with journal.owner(self.directory, target.name) as db:
            reconcile(db, target, label(run_id), label(operation_id), additional_usage)

    def history(self, target: Target | Procedure | None = None) -> tuple[dict[str, Any], ...]:
        """Return fresh copies. Entries describe the decision at the time of each run."""
        return journal.history(self.directory, None if target is None else target.name)

    def active(self, target: Target | Procedure) -> FrozenMap:
        from ..lifecycle import Lifecycle

        if isinstance(target, Procedure):
            target = Target.procedure(target)
        journal.bind(self.directory, target)
        with Lifecycle(self.directory / "lifecycle.sqlite", compress=True) as lifecycle:
            return lifecycle.initialize(
                target.name, target.initial, dependencies=target.dependencies
            )

    def execute(
        self, target: Target | Procedure, case: Any, *, ledger: Ledger | None = None
    ) -> Any:
        """Pin the serving configuration for one call across concurrent improvement."""
        if isinstance(target, Procedure):
            target = Target.procedure(target)
        return target.execute(self.active(target), case, ledger or Ledger(Budget()))

    def maintain(
        self,
        *,
        target: Target | Procedure,
        objective: Objective | str,
        evaluator: Evaluator,
        policy: MaintenancePolicy,
    ) -> dict[str, Any]:
        if isinstance(target, Procedure):
            target = Target.procedure(target)
        return monitor(self, target, Objective.interpret(objective), evaluator, policy)
