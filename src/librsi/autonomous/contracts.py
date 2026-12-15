"""Versioned targets, admission contracts and immutable inspection views."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from functools import cached_property
from typing import Any

from ..experimental import EvidenceLedger
from ..experimental.evidence import _case_identity
from ..identity import FrozenMap, digest, freeze
from ..objectives import Objective, _frequencies
from ..recursion import (
    COMPONENTS,
    FixedProbes,
    RecursionPolicy,
    _minimum_cost,
    _probe_limit,
    _support,
)
from ..representations import Environment, Procedure
from ..resources import Budget, Ledger
from ..search import Space
from .adaptation import ContextualPolicy
from .impact import ImpactPolicy

type Evaluator = Callable[..., Any]
type Config = Mapping[str, Any]


def label(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("a normalized, nonempty identity is required")
    return value


def invoke(fn: Evaluator, a: Any, b: Any, ledger: Ledger) -> Any:
    """A binding can explicitly request a child account for nested work."""
    ledger.check()
    declared: Mapping[str, inspect.Parameter]
    try:
        declared = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        declared = {}
    result = fn(a, b, ledger=ledger) if "ledger" in declared else fn(a, b)
    ledger.check()
    return result


@dataclass(frozen=True)
class Target:
    """One adapter revision. Bump version when executable semantics change.

    Without implementation the evaluator measures configuration and case.
    With it, the evaluator receives the actual implementation output and case.
    """

    name: str
    initial: Config
    space: Space | Mapping[str, Any]
    implementation: Evaluator | None = None
    version: str = "1"
    family: str = "general"
    component: str | None = None
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        for item in (self.name, self.version, self.family):
            label(item)
        if self.implementation is not None and not callable(self.implementation):
            raise TypeError("target implementation must be callable")
        if self.name.startswith("librsi.") and self.name != f"librsi.{self.component}":
            raise ValueError("reserved internal component name")
        if self.component is not None and self.component not in COMPONENTS:
            raise ValueError("component is outside the delegated tuning surface")
        domain = self.space if isinstance(self.space, Space) else Space(self.space)
        object.__setattr__(self, "space", domain)
        object.__setattr__(self, "initial", domain.validate(self.initial))
        object.__setattr__(self, "dependencies", FrozenMap(self.dependencies))

    @property
    def domain(self) -> Space:
        assert isinstance(self.space, Space)
        return self.space

    @property
    def binding_root(self) -> str:
        """The interface persists across requalification of dependency revisions."""
        return digest(
            [
                self.name,
                self.version,
                self.family,
                self.initial,
                self.domain.root,
                self.component,
                sorted(self.dependencies),
            ]
        )

    @property
    def root(self) -> str:
        return digest([self.binding_root, self.dependencies])

    @classmethod
    def procedure(cls, procedure: Procedure, *, environment: Environment | None = None) -> Target:
        """Run the exact original at the initial point and revise only changed parameters."""
        if not procedure.parameters or "tune" not in procedure.transformations:
            raise ValueError("declare tunable procedure parameters and allow tuning")
        domain = Space.from_dict(procedure.parameters)
        initial = {k: procedure.config[k] for k in procedure.parameters if k in procedure.config}
        baseline = digest(domain.validate(initial))

        # Earlier adapters made a child even at the initial point. Host bindings
        # can observe the changed root. Normalizing a real parameter can also
        # change an expression's output type. Keep unaffected profiles replayable.
        version = procedure.root
        if (
            procedure.implementation not in ("expression", "pipeline")
            or digest(initial) != baseline
        ):
            version = digest(["librsi.procedure-target.v2", version])

        def run(config: Config, case: Mapping[str, Any], *, ledger: Ledger) -> FrozenMap:
            executable = procedure if digest(config) == baseline else procedure.revise(**config)
            return executable.run(
                {key: case[key] for key in executable.inputs},
                ledger=ledger,
                environment=environment,
            )

        return cls(procedure.name, initial, domain, run, version, procedure.kind)

    @classmethod
    def function(
        cls,
        function: Evaluator,
        *,
        initial: Config,
        space: Space | Mapping[str, Any],
        version: str,
        name: str | None = None,
    ) -> Target:
        """Adapt function(case, **configuration) without mutating its defaults."""
        try:
            signature = inspect.signature(function)
            parameter = signature.parameters.get("ledger")
            metered = (
                "ledger" not in space
                and parameter is not None
                and parameter.kind in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)
                and "ledger" not in signature.bind_partial(None).arguments
            )
        except (TypeError, ValueError):
            metered = False

        def run(config: Config, case: Any, *, ledger: Ledger) -> Any:
            if metered:
                return function(case, **config, ledger=ledger)
            return function(case, **config)

        return cls(
            name or function.__name__,
            initial,
            space,
            run,
            version,
        )

    def execute(self, config: Config, case: Any, ledger: Ledger) -> Any:
        point = self.domain.validate(config)
        return (
            point
            if self.implementation is None
            else invoke(self.implementation, point, case, ledger)
        )


_STAGE_TAGS = (
    "training",
    "development",
    "validation",
    "qualification",
    "verification",
    "monitoring",
)


def _without_stage(case: Any) -> Any:
    """A training or assessment tag cannot turn a repeated input into a fresh one."""
    if isinstance(case, Mapping) and case.get("stage") in _STAGE_TAGS:
        return {k: v for k, v in case.items() if k != "stage"}
    return case


@dataclass(frozen=True)
class Request:
    target: Target
    objective: Objective
    development: Sequence[Any]
    validation: Sequence[Any]
    qualification: Sequence[Any]
    verification: Sequence[Any]
    budget: Budget
    search: str | Sequence[str]
    adoption: str
    recursive: bool
    seed: int
    scorer: str
    group_key: str | None
    recursion_policy: RecursionPolicy
    transfer: bool
    strategy_ids: tuple[str, ...] = ()
    calibration: str | None = None
    evidence: EvidenceLedger = field(default_factory=EvidenceLedger, compare=False)
    contextual: ContextualPolicy | None = None
    impact: ImpactPolicy | None = None
    frequencies: Mapping[str, Sequence[int]] | None = None
    gepa: FrozenMap = field(default_factory=FrozenMap, kw_only=True, repr=False)

    @property
    def automatic(self) -> bool:
        return self.adoption == "automatic_if_qualified"

    @cached_property
    def development_evidence(self) -> Sequence[Any]:
        """Reserve private optimizer inputs without adding them to the scoring cohort."""
        if not self.gepa:
            return self.development
        rows = list(self.development)
        seen = {digest(_without_stage(row)) for row in rows}
        for method in self.gepa.values():
            for row in method["cases"]:
                key = digest(_without_stage(row))
                if key not in seen:
                    rows.append(row)
                    seen.add(key)
        return tuple(rows)

    @cached_property
    def gepa_payloads(self) -> frozenset[str]:
        """Match assessments with and without stage labels, including earlier runs."""
        aliases = set()
        for method in self.gepa.values():
            for row in method["cases"]:
                payload = row.get("payload", row)
                if not isinstance(payload, Mapping):
                    continue
                for tag in (None, *_STAGE_TAGS):
                    data = _without_stage(payload) if tag is None else {**payload, "stage": tag}
                    # An explicit payload can also appear as an ordinary
                    # assessment row. Only strip case IDs on implicit rows.
                    aliases.add(digest(data) if "payload" in row else _case_identity(data)[1])
        return frozenset(aliases)

    def groups(self, cases: Sequence[Any]) -> tuple[str, ...]:
        if self.group_key is None:
            return ()
        if any(not isinstance(c, Mapping) or c.get(self.group_key) is None for c in cases):
            raise ValueError("all cases must provide the declared group key")
        return tuple(digest(c[self.group_key]) for c in cases)

    def __post_init__(self) -> None:
        if (
            self.adoption not in ("automatic_if_qualified", "recommend")
            or type(self.seed) is not int
        ):
            raise ValueError("invalid adoption policy or seed")
        if type(self.recursive) is not bool or type(self.transfer) is not bool:
            raise TypeError("recursive and transfer must be booleans")
        if not isinstance(self.budget, Budget) or not isinstance(
            self.recursion_policy, RecursionPolicy
        ):
            raise TypeError("specify a budget and recursion policy")
        probe_sources: set[str] = set()
        if self.contextual is not None:
            if self.calibration is not None:
                raise ValueError("contextual comparisons need a direct development evaluator")
            if not isinstance(self.contextual, ContextualPolicy):
                raise TypeError("supply a contextual policy")
            _support(
                self.target.domain,
                self.contextual.direct_controls,
                trials=self.recursion_policy.downstream_trials,
            )
            for control in self.contextual.direct_controls:
                if isinstance(control, FixedProbes):
                    probe_sources.update(control._references)
            if (
                not self.transfer
                or (self.recursive and self.search != "adaptive")
                or self.strategy_ids
            ):
                raise ValueError(
                    "contextual learning needs transfer authority and native strategies. Recursive runs require adaptive search"
                )
        if not isinstance(self.search, str):
            object.__setattr__(self, "search", tuple(label(v) for v in self.search))
        if not self.search:
            raise ValueError("a search strategy is required")
        label(self.scorer)
        if self.group_key is not None:
            label(self.group_key)
        for stage in ("development", "validation", "qualification", "verification"):
            values = getattr(self, stage)
            if not values and stage in ("validation", "verification"):
                continue
            if isinstance(values, (bytes, str, Mapping)) or not isinstance(values, Sequence):
                raise TypeError("supply a sequence of JSON cases")
            cases = tuple(freeze(c) for c in values)
            object.__setattr__(self, stage, cases)
            groups = self.groups(cases)
            if len(cases) < 2 or (groups and len(set(groups)) < 2):
                raise ValueError(f"{stage} needs at least two independent cases")
            if probe_sources and (
                not probe_sources.isdisjoint(groups)
                or any(probe_sources.intersection((digest(c), *_case_identity(c))) for c in cases)
            ):
                raise ValueError(f"fixed probe training overlaps {stage} cases")
            if self.gepa and stage == "development":
                cases = tuple(self.development_evidence)
                groups = self.groups(cases)
            self.evidence.reserve(stage, cases, families=groups or None)
        # Preserve the exact fingerprints of all scoring cases for other runs.
        # Extra aliases apply only to the optimizer's private examples.
        if self.gepa:
            aliases = self.gepa_payloads
            for stage, split in self.evidence.to_dict()["splits"].items():
                if split["protected"] and not aliases.isdisjoint(split["payloads"]):
                    raise ValueError(f"evidence overlap between {stage} and GEPA development")
        if self.frequencies is not None:
            if self.automatic:
                raise ValueError("frequency review requires recommendation-only adoption")
            required = {
                stage
                for stage in ("development", "validation", "qualification", "verification")
                if getattr(self, stage)
            }
            if not isinstance(self.frequencies, Mapping) or set(self.frequencies) != required:
                raise ValueError("supply frequencies for every nonempty split")
            object.__setattr__(
                self,
                "frequencies",
                FrozenMap(
                    {
                        stage: _frequencies(self.frequencies[stage], len(getattr(self, stage)))
                        for stage in required
                    }
                ),
            )
        if self.impact is not None:
            if not isinstance(self.impact, ImpactPolicy):
                raise TypeError("supply an ImpactPolicy")
            if self.automatic:
                raise ValueError("impact comparison requires recommendation-only adoption")
            bound = self.impact.bind(
                self.target.domain, len(self.verification), self.groups(self.verification)
            )
            object.__setattr__(self, "impact", bound)

    @property
    def identity(self) -> dict[str, Any]:
        return dict(
            **(
                {"gepa": {name: method["binding"] for name, method in self.gepa.items()}}
                if self.gepa
                else {}
            ),
            **({"contextual": self.contextual.to_dict()} if self.contextual else {}),
            **({"impact": self.impact.to_dict()} if self.impact is not None else {}),
            **({"frequency_root": digest(self.frequencies)} if self.frequencies else {}),
            target=self.target.root,
            strategy_ids=self.strategy_ids,
            calibration=self.calibration,
            objective=asdict(self.objective),
            scorer=self.scorer,
            budget=asdict(self.budget),
            search=self.search,
            adoption=self.adoption,
            recursive=self.recursive,
            recursion_policy=asdict(self.recursion_policy),
            seed=self.seed,
            group_key=self.group_key,
            transfer=self.transfer,
            cases={
                stage: digest(getattr(self, stage))
                for stage in ("development", "validation", "qualification", "verification")
            },
        )

    @property
    def assessment_units(self) -> int:
        """Built-in sample costs beyond the development baseline and search."""
        units = 2 * (len(self.validation) + len(self.qualification))
        if self.impact is not None:
            units += self.impact.arms * len(self.verification)
        if self.automatic:
            units += 5 * len(self.development) + 2 * len(self.verification or self.qualification)
        return units

    def plan(self) -> dict[str, Any]:
        # Count one evaluation per configuration/cohort and account for
        # individual case executions separately as compute units.
        reserve = 1 + (2 if self.validation else 0) + (9 if self.automatic else 2)
        if self.impact is not None:
            reserve += self.impact.arms
        free = max(0, self.budget.evaluations - reserve)
        size = len(self.development)
        independent = len(set(self.groups(self.development))) if self.group_key else size
        minimum = 2 + 2 * self.contextual.panel_size if self.contextual else 3
        extra = (
            int(max(0, free - 2) * self.recursion_policy.fraction)
            if self.recursive and self.search == "adaptive" and independent >= minimum
            else 0
        )
        # In the worst case the full recursive allowance is returned to
        # ordinary search. Each such trial visits the whole development set.
        samples = (free + 1) * size + self.assessment_units
        minimum_search = 2 if self.automatic else 1
        direct = free - extra
        minimum_samples = (minimum_search + 1) * size + self.assessment_units
        if self.budget.compute_units is not None:
            # One selector evaluation needs one sample. Direct evaluations
            # need the entire cohort. Protect both search and final checks.
            samples = min(samples, int(self.budget.compute_units))
            units = samples - size - self.assessment_units
            extra = min(extra, max(0, units - minimum_search * size))
            direct = max(0, min(free - extra, (units - extra) // size))
        blockers = []
        if free < minimum_search:
            blockers.append("insufficient-evaluations")
        if self.budget.compute_units is not None and self.budget.compute_units < minimum_samples:
            blockers.append("insufficient-compute")
        if self.budget.seconds == 0:
            blockers.append("no-time")
        plan: dict[str, Any] = dict(
            target=self.target.name,
            **(
                {
                    "contextual": {
                        **self.contextual.to_dict(),
                        "minimum_groups": minimum,
                        "record_only": not self.recursive,
                        "scope": self.contextual.scope(self),
                    }
                }
                if self.contextual
                else {}
            ),
            planned_samples=samples,
            minimum_samples=minimum_samples,
            objective=asdict(self.objective),
            budget=asdict(self.budget),
            reserved_evaluations=reserve,
            recursive_evaluations=extra,
            search_evaluations=direct,
            ready=not blockers,
            blockers=blockers,
            cost_usd=None,
            model_calls=None,
            verification="independent" if self.verification else "repeat",
            verification_scheduled=self.automatic or self.impact is not None,
            **({"impact": self.impact.to_dict()} if self.impact is not None else {}),
            splits={
                s: len(getattr(self, s))
                for s in ("development", "validation", "qualification", "verification")
            },
        )
        if self.gepa:
            plan["gepa"] = {
                "examples": {name: len(method["cases"]) for name, method in self.gepa.items()},
                "reserved_development": len(self.development_evidence),
            }
        if self.frequencies:
            plan["request_mix"] = {
                stage: dict(
                    requests=sum(ns),
                    distinct=len(ns),
                    duplicates=sum(ns) - len(ns),
                    largest=max(ns),
                )
                for stage, ns in self.frequencies.items()
            }
        if self.recursive and self.contextual is None:
            trials = self.recursion_policy.downstream_trials
            price = _minimum_cost(
                self.recursion_policy, max(1, independent - 2) * trials, 2 * trials
            )
            plan["recursion"] = {
                "independent_groups": independent,
                "minimum_groups": minimum,
                "minimum_evaluations": price,
                "ready": not blockers and extra >= price,
            }
        elif (
            self.recursive
            and self.contextual
            and (self.contextual.direct_controls or self.contextual.preflight)
        ):
            # This is an ex ante quote, not a decision to open the panels.
            width = max(independent, minimum)
            training = width - 2 * self.contextual.panel_size
            trials = self.recursion_policy.downstream_trials
            comparison = width * sum(
                _probe_limit(m, trials) for m in self.contextual.direct_controls
            )
            one = comparison + 2 * width * trials
            plan["recursion"] = {
                "independent_groups": independent,
                "minimum_groups": minimum,
                "direct_evaluations": comparison,
                "minimum_evaluations": one,
                "maximum_quote": one + (self.recursion_policy.trials - 1) * training * trials,
                "ready": not blockers and independent >= minimum and extra >= one,
            }
            if self.contextual.preflight is not None:
                quote = self.contextual.preflight._screen(self, plan, step=training * trials)
                plan["recursion"].update(preflight=quote, ready=quote["ready"])
                plan["recursive_evaluations"] = quote["quote_evaluations"] if quote["ready"] else 0
                field = "trials_after_quote" if quote["ready"] else "trials_if_held"
                plan["search_evaluations"] = quote["current_search"][field]
        return plan


@dataclass(frozen=True)
class Result:
    run_id: str
    disposition: str
    best_candidate: FrozenMap | None
    improvements: FrozenMap
    experiments: tuple[FrozenMap, ...]
    discoveries: tuple[str, ...]
    search_strategies: tuple[str, ...]
    resource_usage: FrozenMap
    rejected_candidates: tuple[FrozenMap, ...]
    verification: FrozenMap
    remaining_uncertainties: tuple[str, ...]
    frontier: tuple[FrozenMap, ...]
    recursion: FrozenMap
    evidence: FrozenMap
    active: FrozenMap
    native_root: str | None = None
    calibration: FrozenMap | None = None
    pilot: FrozenMap | None = None

    @property
    def adopted(self) -> bool:
        return self.disposition == "verified"

    def reprice_impact(
        self,
        *,
        uses: int | None = None,
        value_per_unit: float | None = None,
        extra_cost: float = 0.0,
        extra_per_use_cost: float = 0.0,
        host_seconds: float | None = None,
    ) -> FrozenMap | None:
        """Reprice paid verification as advice, preserving all original vetoes.

        Host time includes the pilot, if any, and the main measurement interval. Supply only
        additional charges in the two extra cost fields. No callbacks run.
        """
        from .scenario import reprice_impact

        return reprice_impact(
            self,
            uses=uses,
            value_per_unit=value_per_unit,
            extra_cost=extra_cost,
            extra_per_use_cost=extra_per_use_cost,
            host_seconds=host_seconds,
        )

    def to_dict(self) -> dict[str, Any]:
        fields = dict(vars(self))
        if self.pilot is None:
            fields.pop("pilot")  # Preserve the identity of earlier receipts.
        return FrozenMap(fields).to_dict()

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> Result:
        return cls(**FrozenMap(row))
