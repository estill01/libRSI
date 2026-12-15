"""Minimal local comparisons over the native autonomous engine. Nothing deploys here."""

from __future__ import annotations

import hmac
import math
import re
import secrets
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import islice
from statistics import median
from typing import TYPE_CHECKING, Any

from ..autonomous import RSI, Budget, ImpactPolicy, Objective, Result, Target
from ..autonomous.client import _gepa_inputs
from ..autonomous.journal import criteria_root
from ..experimental.evidence import _name
from ..identity import FrozenMap, digest
from ..objectives import _bound, _number, _reported
from ..resources import BudgetExceeded, Cancelled, Ledger
from ..search import Proposal, Real, SearchContext, Space, Strategy
from ..search.history import _check_names
from ._binding import Binding, Fn, bind_function, signature, validate_calls
from ._cases import Case, Roster, bind
from ._follow_plan import Controls, Mode, Panels, Source
from ._regressions import normalize
from .project import Project
from .routing import Resolution, Route, bind_route
from .timing import Dispatch, TrialTiming

if TYPE_CHECKING:
    from .followup import FollowUp

_SCORER = "tuning-v2"  # Earlier comparisons accepted reordered keys and changes to signed zero.

type Measure = Callable[[Any, Case], Mapping[str, float]]
type Check = Callable[[], None]
type Checkpoint = Callable[[str, int], None]


def _objective(objective: Objective | str | None, measure: Measure | None) -> Objective:
    if objective is None:
        if measure is not None:
            raise ValueError("specify the direction and metric for a custom measurement")
        goal = Objective(minimize="elapsed_ns")
    else:
        goal = Objective.interpret(objective)
        if isinstance(objective, str) and not re.fullmatch(
            r"(?:increase|maximize|reduce|minimize|decrease)\s+[A-Za-z_][A-Za-z0-9_.-]*",
            objective.strip(),
            re.I,
        ):
            raise ValueError("specify a directional objective or use goal intake")
    if "matches_reference" in goal.priorities or any(
        k == "matches_reference" for k, _, _ in goal.rules
    ):
        raise ValueError("reference validation is a protected condition")
    fields = set(goal.priorities) | {k for k, _, _ in goal.rules}
    if measure is None and fields != {"elapsed_ns"}:
        raise ValueError("supply measure= for metrics other than elapsed_ns")
    return goal


def _goal(objective: Objective | str | None, roster: Roster, measure: Measure | None) -> Objective:
    goal = _objective(objective, measure)
    if measure is None and not roster.labeled:
        raise ValueError("supply an independent measurement or reference answers for timed cases")
    if roster.labeled or roster.regressions:
        goal = replace(goal, constraints=(*goal.constraints, "matches_reference == 1"))
    return goal


def _same(expected: Any, value: Any) -> bool:
    """Compare bounded literal references without coercion or invoking answer hooks."""
    if type(expected) is not type(value):
        return False
    if type(expected) in (list, tuple):
        return len(value) == len(expected) and all(
            _same(x, y) for x, y in zip(expected, value, strict=True)
        )
    if type(expected) is dict:
        return len(value) == len(expected) and all(
            _same(k, actual_key) and _same(v, actual_value)
            for (k, v), (actual_key, actual_value) in zip(
                expected.items(), value.items(), strict=True
            )
        )
    if type(expected) is float and expected == 0:
        return value == 0 and math.copysign(1, expected) == math.copysign(1, value)
    return bool(expected == value)


def _measure(
    binding: Binding,
    roster: Roster,
    judge: Measure | None,
    repeats: int,
    check: Check,
    *,
    charge: Callable[[], None] | None = None,
    attempt: _Attempt | None = None,
) -> Callable[..., dict[str, float]]:
    stage_starts = tuple(
        stage[0]
        for stage in (roster.development, roster.qualification, roster.verification)
        if stage
    )

    def evaluate(configuration: FrozenMap, token: FrozenMap, *, ledger: Ledger) -> dict[str, float]:
        fn, knobs = binding.select(configuration)
        samples = []
        matched = True
        # One paid regression pass per arm and stage. The ordinary native
        # receipt for the first row carries the veto, never a score bonus.
        if roster.regressions and token in stage_starts:
            for example in roster.regressions:
                check()
                if charge is None:
                    ledger.charge(compute_units=1)
                else:
                    charge()
                args, kwargs = deepcopy(example.arguments())
                controls = deepcopy(knobs)
                if attempt is not None and attempt.checkpoint is not None:
                    attempt.enter(token, ledger)
                answer = fn(*args, **kwargs, **controls)
                check()
                matched &= _same(example.expected, answer)
        for i in range(repeats):
            check()
            # The native trial reserves a first call before entering this
            # evaluator. Pilots pay only as each application call starts,
            # including when an earlier project regression aborts the arm.
            if charge is not None:
                charge()
            elif i:
                ledger.charge(compute_units=1)
            # Only the host scorer needs a copy of the complete case. Keep
            # aliases within one call while isolating arguments across repeats.
            original = roster.cases[token["case_id"]]
            args, kwargs = deepcopy(original.arguments())
            controls = deepcopy(knobs)
            if attempt is not None and attempt.checkpoint is not None:
                attempt.enter(token, ledger)
            else:
                ledger.check()
            before = time.perf_counter_ns()
            value = fn(*args, **kwargs, **controls)
            elapsed = time.perf_counter_ns() - before
            check()
            ledger.check()
            if original.labeled:
                matched &= _same(original.expected, value)
            measured = judge(value, roster.copy(token)) if judge is not None else {}
            check()
            if not isinstance(measured, Mapping):
                raise ValueError("measurement must return named metrics")
            metrics = dict(measured)
            if {"elapsed_ns", "matches_reference"}.intersection(metrics):
                raise ValueError("a measurement cannot supply protected observations")
            metrics["elapsed_ns"] = elapsed
            samples.append(metrics)
        result = {k: median(_number(s[k]) for s in samples) for k in samples[0]}
        if roster.labeled or roster.regressions:
            result["matches_reference"] = float(matched)
        return result

    return evaluate


@dataclass(frozen=True, slots=True)
class Recommendation:
    """The native receipt, baseline and qualified configuration, if one survived."""

    plan: FrozenMap
    result: Result

    @property
    def config(self) -> FrozenMap | None:
        if (
            self.result.disposition == "qualified"
            and self.result.improvements["qualification"]["accepted"]
        ):
            return self.result.best_candidate
        return None

    @property
    def fallback(self) -> FrozenMap:
        return self.result.active

    @property
    def impact(self) -> FrozenMap | None:
        """The final paid review if a qualified candidate reached it."""
        review = self.result.verification
        return (
            review
            if review.get("schema") in {"librsi.impact-result/v1", "librsi.impact-result/v2"}
            else None
        )

    def reprice_impact(
        self,
        *,
        uses: int | None = None,
        value_per_unit: float | None = None,
        extra_cost: float = 0.0,
        extra_per_use_cost: float = 0.0,
        host_seconds: float | None = None,
    ) -> FrozenMap | None:
        """Reprice every fresh impact comparison, retaining all original holds."""
        return self.result.reprice_impact(
            uses=uses,
            value_per_unit=value_per_unit,
            extra_cost=extra_cost,
            extra_per_use_cost=extra_per_use_cost,
            host_seconds=host_seconds,
        )

    def net_lower(
        self,
        *,
        uses: int,
        value_per_unit: float,
        investigation_cost: float,
        per_use_cost: float = 0.0,
    ) -> float | None:
        """Price qualification only. For the separate paid comparison use reprice_impact."""
        if (
            type(uses) is not int
            or uses < 0
            or any(_number(x) < 0 for x in (value_per_unit, investigation_cost, per_use_cost))
        ):
            raise ValueError("use nonnegative volume and prices")
        if self.config is None:
            return None
        primary = self.plan["objective"]["priorities"][0]
        lower = _bound(self.result.improvements["qualification"]["metrics"][primary], "lower")
        # Convert at the boundary only. A binary rounding residual at break-even
        # can otherwise look like a gain after multiplication by a large horizon.
        gain = lower * Fraction(str(value_per_unit))
        net = uses * (gain - Fraction(str(per_use_cost))) - Fraction(str(investigation_cost))
        return _reported(net)


@dataclass(slots=True)
class _Attempt:
    gate: threading.Lock = field(default_factory=threading.Lock)
    cancelled: threading.Event = field(default_factory=threading.Event)
    started: bool = False
    result: Recommendation | None = None
    timing: TrialTiming | None = None
    followup: FrozenMap | None = None
    pilot: Roster | None = None
    pilot_family: FrozenMap | None = None
    pilot_work: FrozenMap | None = None
    sampling: bool = False
    validate_adapter: Check | None = None
    decision: str | None = None
    decision_guard: Check | None = None
    interrupted: bool = False
    checkpoint: Checkpoint | None = None
    checkpoint_owner: int | None = None
    phases: dict[str, str] = field(default_factory=dict)
    phase: str = "preparation"
    application_calls: int | None = None

    def enter(self, token: FrozenMap, ledger: Ledger) -> None:
        """Mark a real callback boundary, before timing the application itself."""
        self.phase = self.phases[token["case_id"]]
        self.check()
        ledger.check()
        with self.gate:
            self.check_cancelled()
            assert self.application_calls is not None
            self.application_calls += 1

    def check_cancelled(self) -> None:
        """Safe under a trial gate or journal transaction. Calls no host code."""
        if self.cancelled.is_set():
            raise Cancelled("local comparison cancelled")

    def check(self) -> None:
        self.check_cancelled()
        if self.checkpoint is not None and threading.get_ident() == self.checkpoint_owner:
            assert self.application_calls is not None
            self.checkpoint(self.phase, self.application_calls)
            self.check_cancelled()
        if self.validate_adapter is not None:
            self.validate_adapter()
            self.check_cancelled()
        if self.decision_guard is not None:
            self.decision_guard()
            self.check_cancelled()


@dataclass(frozen=True, slots=True)
class Trial:
    """A single-use, recommendation-only comparison with an inspectable plan."""

    plan: FrozenMap
    _run: Callable[[str | None], Result] = field(repr=False)
    _check: Check = field(repr=False)
    _attempt: _Attempt = field(repr=False)
    _resolution: Resolution = field(repr=False)
    _source: Source = field(repr=False)
    _native_request: str | None = field(repr=False)
    _pilot_root: str | None = field(default=None, repr=False)

    @property
    def available(self) -> bool:
        with self._attempt.gate:
            return (
                bool(self.plan["ready"])
                and not self._attempt.started
                and not self._attempt.sampling
                and not self._attempt.cancelled.is_set()
            )

    def cancel(self) -> None:
        """Prevent further local dispatch. Already running host code must return."""
        self._attempt.cancelled.set()

    def run(self) -> Recommendation:
        """Authorize this local comparison on the prepared inputs only."""
        return self._execute()

    def _execute(
        self,
        dispatch: Dispatch | None = None,
        *,
        decision: str | None = None,
        guard: Check | None = None,
        preflight: Check | None = None,
        checkpoint: Checkpoint | None = None,
    ) -> Recommendation:
        attempt = self._attempt
        self._check()
        if guard is not None:
            guard()
            attempt.check_cancelled()
        if preflight is not None and not attempt.started:
            preflight()
        with attempt.gate:
            attempt.check_cancelled()
            if attempt.result is not None:
                return attempt.result
            if attempt.sampling:
                raise RuntimeError("comparison cannot start during pilot sampling")
            if attempt.started:
                raise RuntimeError("comparison already started or interrupted")
            if not self.plan["ready"]:
                raise BudgetExceeded("insufficient budget for the planned comparison")
            attempt.started = True
            attempt.decision = decision
            attempt.decision_guard = guard
            if checkpoint is not None:
                attempt.phases = {
                    token["case_id"]: phase
                    for phase in ("development", "qualification", "verification")
                    for token in getattr(self._source.roster, phase)
                }
                attempt.checkpoint_owner = threading.get_ident()
                attempt.application_calls = 0
                attempt.checkpoint = checkpoint
        try:
            if checkpoint is not None:
                attempt.check()
            result = self._run(self._pilot_root)
            self._check()
            with attempt.gate:
                if dispatch is not None and attempt.pilot_work is None:
                    attempt.timing = dispatch.finish(result, self.plan["maximum_calls"])
                attempt.result = Recommendation(self.plan, result)
                return attempt.result
        except BaseException:
            with attempt.gate:
                attempt.interrupted = True
            raise
        finally:
            if checkpoint is not None:
                with attempt.gate:
                    attempt.checkpoint = None
                    attempt.checkpoint_owner = None
                    attempt.phases.clear()

    def prepare_followup(
        self,
        cases: Panels,
        *,
        impact: ImpactPolicy | None = None,
        controls: Controls | None = None,
        mode: Mode = "each",
        budget: Budget | None = None,
        extra_cost: float = 0.0,
        host_seconds: float | None = None,
        retain_measurements: bool = False,
    ) -> FollowUp:
        """Preview one later comparison of the frozen advice on fresh, labeled cases.

        Every prior hold remains binding. The returned follow-up spends its
        own bounded allowance only when the host calls run().
        """
        started = time.perf_counter_ns()
        from ._follow_plan import design
        from .followup import FollowUp

        self._check()
        report = self._attempt.result
        if report is None:
            raise RuntimeError("complete the comparison first")
        proposal = design(
            self,
            report,
            cases,
            impact=impact,
            controls=controls,
            mode=mode,
            budget=budget,
            extra_cost=extra_cost,
            host_seconds=host_seconds,
            retain_measurements=retain_measurements,
        )
        self._check()
        return FollowUp(self, proposal, time.perf_counter_ns() - started)

    def followup_record(self) -> FrozenMap | None:
        """Read the local spending record even after cancellation. No application calls."""
        from ._follow_journal import record

        with self._attempt.gate:
            report = self._attempt.result
            if self._source.directory is None or report is None:
                return self._attempt.followup
        return record(
            self._source.directory,
            self.plan["component"],
            report.result.run_id,
            digest(report.result.to_dict()),
        )

    def choice(self) -> FrozenMap:
        """Check freshness before returning a recommendation or the existing baseline."""
        self._check()
        result = self._attempt.result
        if result is None:
            raise RuntimeError("complete the comparison first")
        return result.config or result.fallback

    def choice_for(self, /, *args: Any, **kwargs: Any) -> FrozenMap:
        """Resolve the recommendation for a call without executing the application."""
        config = self.choice()
        return self._resolution.choice(config, args, kwargs)

    def choices_for(self, cases: Sequence[Case], /) -> tuple[FrozenMap, ...]:
        """Resolve a bounded batch with source checks at both ends.

        Each row is one call. Only its arguments are read. A cancellation
        or detected source change discards the entire batch. No operation
        is executed and no deployment permission is granted.
        """
        config = self.choice()
        if type(cases) not in (tuple, list) or not 1 <= len(cases) <= 4096:
            raise ValueError("supply a list or tuple of 1 to 4096 cases")
        results = []
        for case in tuple(cases):
            self._attempt.check()
            if type(case) is not Case:
                raise TypeError("use Case or Case.call for each request")
            args, kwargs = case.arguments()
            results.append(self._resolution.choice(config, args, kwargs))
        self._check()
        return tuple(results)


@dataclass(frozen=True, slots=True)
class _Guarded:
    source: Strategy
    check: Check

    def propose(self, context: SearchContext) -> Mapping[str, Any] | Proposal | None:
        self.check()
        proposal = self.source.propose(context)
        self.check()
        return proposal


def _scores(actual: Mapping[str, float], token: FrozenMap) -> Mapping[str, float]:
    return actual


def prepare(
    function: Fn,
    cases: Sequence[Case],
    *,
    qualification: Sequence[Case] | None = None,
    group: str | None = None,
    verification: Mapping[str, Sequence[Case]] | Sequence[Case] | None = None,
    impact: ImpactPolicy | None = None,
    alternatives: Mapping[str, Fn] | None = None,
    route: Route | None = None,
    space: Space | Mapping[str, Any] | None = None,
    initial: Mapping[str, Any] | None = None,
    objective: Objective | str | None = None,
    measure: Measure | None = None,
    name: str | None = None,
    version: str | None = None,
    trials: int = 8,
    budget: Budget | None = None,
    repeats: int | None = None,
    seed: int = 0,
    search: str | Sequence[str] | None = None,
    strategies: Mapping[str, Strategy] | None = None,
    project: Project | None = None,
    profile: RSI | None = None,
    case_key: bytes | None = None,
    run_id: str | None = None,
) -> Trial:
    """Plan a pure callable experiment without invoking it, a scorer or any proposal source.

    Cases and outputs stay in memory. A persistent profile needs a stable private
    case key and host revision covering all callables and measurement semantics.
    Set group to a function argument to keep related requests and project
    checks together across all stages, including later confirmation.
    """
    if type(trials) is not int or not 1 <= trials <= 4096:
        raise ValueError("supply a positive challenger count of at most 4096")
    if profile is not None and (not isinstance(profile, RSI) or not version or case_key is None):
        raise ValueError("persistent studies require a profile, version and private case key")
    if case_key is not None and (type(case_key) is not bytes or len(case_key) < 32):
        raise ValueError("supply at least 32 private bytes for case identities")
    if strategies:
        strategies = dict(strategies)
        _check_names(strategies)
    if strategies and (version is None or budget is None):
        raise ValueError("register a strategy version and its explicit resource allowance")
    for strategy in (strategies or {}).values():
        try:
            signature(strategy.propose).bind(None)
        except (AttributeError, TypeError, ValueError):
            raise TypeError("a strategy needs a synchronous propose(context) method") from None
    if run_id is not None:
        _name(run_id)
    if repeats is None:
        repeats = 1 if measure is not None else 3
    if type(repeats) is not int or not 1 <= repeats <= 101 or measure is not None and repeats != 1:
        raise ValueError("use 1 to 101 repeats for timing, one for custom measurement")
    key = case_key or secrets.token_bytes(32)
    binding = bind_function(
        function,
        alternatives=alternatives,
        space=space,
        initial=initial,
        version=version,
        scorer=measure,
    )
    regressions: tuple[Case, ...] = ()
    source_root = None
    matrix = None
    if project is not None:
        inspected, regressions = project.bind(function)
        regressions, matrix = normalize(binding, regressions)
        if name is not None and name != inspected:
            raise ValueError("registered name differs from the inspected component")
        name = inspected
        source_root = project.application.root
    if (impact is None) != (verification is None):
        raise ValueError("supply an impact policy and fresh verification cases together")
    if impact is not None and not isinstance(impact, ImpactPolicy):
        raise TypeError("supply an ImpactPolicy")
    additional: Sequence[Case] = ()
    if isinstance(verification, Mapping) and impact is not None:
        if any(not isinstance(rows, Sequence) for rows in verification.values()):
            raise TypeError("supply a sequence of cases for each impact panel")
        panels = tuple((label, len(rows)) for label, rows in verification.items())
        if impact.panels and impact.panels != panels:
            raise ValueError("the declared panels differ from the verification cases")
        if sum(size for _, size in panels) > 4096:
            raise ValueError("too many verification cases")
        impact = replace(impact, panels=panels)
        additional = tuple(case for rows in verification.values() for case in rows)
    elif isinstance(verification, Sequence):
        additional = verification
    elif verification is not None:
        raise TypeError("supply a sequence or mapping of verification cases")
    roster = bind(
        cases,
        qualification,
        verification=additional,
        group=group,
        signature=signature(function),
        knobs={} if binding.options else binding.initial,
        names=() if binding.options else tuple(binding.domain),
        regressions=regressions,
        key=key,
    )
    validate_calls(
        binding, (*roster.cases.values(), *regressions), key=key, persistent=profile is not None
    )
    original = binding
    projection = None
    if route is not None:
        routed = bind_route(route, binding, roster)
        projection = routed.projection
        binding = routed
    if impact is not None and any(
        digest(binding.domain.validate(control)) == digest(binding.initial)
        for control in impact.controls.values()
    ):
        raise ValueError("a fixed control cannot duplicate the original baseline")
    resolution = Resolution.prepare(original, projection, roster)
    goal = _goal(objective, roster, measure)
    component = _name(name if name is not None else getattr(function, "__name__", "callable"))
    if search is None:
        search = "adaptive" if any(isinstance(d, Real) for d in binding.domain.values()) else "grid"
    if not isinstance(search, str):
        search = tuple(search)
    # The guarded strategies below see keyed case identities. A GEPA method's
    # raw feedback examples cannot be matched against those identities.
    if _gepa_inputs(strategies, search):
        raise ValueError(
            "Callable tuning cannot match private GEPA examples to encoded inputs. "
            "Use RSI.improve with declared development cases and fresh qualification cases"
        )
    if not any(isinstance(d, Real) for d in binding.domain.values()):
        trials = sum(1 for _ in islice(binding.domain.grid(), trials + 1)) - 1
        if trials <= 0:
            raise ValueError("the registered search space has no challenger")
    review_arms = 0 if impact is None else impact.arms
    reserve = 3 + review_arms
    if budget is None:
        budget = Budget(evaluations=trials + reserve, model_calls=0, tokens=0, max_cost_usd=0)
    if not isinstance(budget, Budget):
        raise TypeError("use a native Budget")
    cap = min(budget.evaluations, trials + reserve)
    first = len(roster.development) * repeats + len(regressions)
    final = 2 * (len(roster.qualification) * repeats + len(regressions))
    final += review_arms * (len(roster.verification) * repeats + len(regressions))
    if budget.compute_units is not None:
        affordable = (int(budget.compute_units) - final) // first
        cap = min(cap, max(0, affordable) + reserve - 1)
    maximum = (1 + max(0, cap - reserve)) * first + final
    if budget.compute_units is None:
        budget = replace(budget, compute_units=maximum)
    budget = replace(budget, evaluations=cap)
    attempt = _Attempt()
    directory = profile.directory if profile is not None else None

    def check() -> None:
        attempt.check()
        if profile is not None and profile.directory != directory:
            raise ValueError("the prepared profile directory changed")
        binding.live()

    target = Target(
        component,
        binding.initial,
        binding.domain,
        _measure(binding, roster, measure, repeats, check, attempt=attempt),
        binding.revision,
        "local-callable",
    )
    frequencies = roster.frequencies()
    kwargs: dict[str, Any] = dict(
        target=target,
        frequencies=frequencies,
        objective=goal,
        evaluator=_scores,
        development_cases=roster.development,
        qualification_cases=roster.qualification,
        verification_cases=roster.verification,
        impact=impact,
        group_key="group",
        scorer_id=digest(
            [
                _SCORER,
                binding.revision,
                binding.implementation_root,
                hmac.digest(key, b"librsi/identity/v1", "sha256").hex(),
                repeats,
                roster.labeled,
                *([source_root] if source_root is not None else []),
                *([{"group_argument": group}] if group is not None else []),
            ]
        ),
        budget=budget,
        seed=seed,
        transfer=False,
        adoption="recommend",
        run_id=run_id,
        search=search,
        strategies={k: _Guarded(v, check) for k, v in strategies.items()} if strategies else None,
    )
    preview, request = (profile or RSI.open("."))._validated_plan(**kwargs)
    native_request = digest(request.identity) if profile is not None else None
    if budget.compute_units is not None and budget.compute_units < repeats * preview[
        "minimum_samples"
    ] + (4 + review_arms) * len(regressions):
        preview["blockers"].append("insufficient-measurement-budget")
    preview.update(
        ready=not preview["blockers"],
        component=component,
        revision=binding.revision,
        implementation_root=binding.implementation_root,
        project_root=source_root,
        regression_cases=len(regressions),
        initial=binding.initial,
        space=binding.domain.to_dict(),
        groups=roster.groups,
        repeats=repeats,
        maximum_calls=maximum,
        search=search,
        seed=seed,
        strategy_names=tuple(sorted(strategies or ())),
        request_id=digest(run_id) if run_id is not None else None,
        answer_rule=_SCORER,
        workload_root=digest(
            [
                roster.development,
                roster.qualification,
                *([roster.verification] if roster.verification else []),
                *([frequencies] if frequencies else []),
            ]
        ),
        persistence=profile is not None,
    )

    def execute(pilot_root: str | None) -> Result:
        work = attempt.pilot_work
        if attempt.pilot is not None and work is None:
            raise ValueError("pilot work is unresolved")
        if profile is not None:
            if pilot_root is not None or work is not None:
                assert directory is not None
                return profile.improve(**kwargs, _pilot=(directory, pilot_root), _pilot_work=work)
            return profile.improve(**kwargs)
        return RSI._trial(**kwargs, _pilot_work=work)

    def current() -> None:
        check()
        if project is not None:
            project.check()

    if group is not None:
        preview["group_argument"] = group
    if matrix is not None:
        preview["regression_matrix"] = matrix
    if projection is not None:
        preview["routing"] = projection.record()
    source = Source(
        original,
        binding,
        roster,
        key,
        goal,
        measure,
        repeats,
        directory,
        target,
        criteria_root(goal.root, kwargs["scorer_id"], "group", weighted=bool(frequencies)),
        run_id,
        group=group,
    )
    return Trial(FrozenMap(preview), execute, current, attempt, resolution, source, native_request)


def tune(function: Fn, cases: Sequence[Case], **options: Any) -> Recommendation:
    """Authorize one local comparison. See prepare to inspect limits first."""
    return prepare(function, cases, **options).run()
