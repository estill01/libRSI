"""Develop measurement proxies against independently established outcomes.

A learned proxy is an estimate for development. Protected criteria and final
target qualification always require the host's original direct observations.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from statistics import fmean
from typing import Any

from .experimental import Effect, EvidenceLedger, paired_effect
from .experimental.evidence import _name
from .experimental.statistics import _number
from .fitting import LinearSolver
from .identity import FrozenMap, digest, freeze
from .objectives import Objective
from .resources import Ledger


def _unit(value: float) -> float:
    if not 0 <= _number(value) <= 1:
        raise ValueError("normalize reference outcomes and evaluator signals to [0,1]")
    return float(value)


@dataclass(frozen=True, slots=True)
class ReferenceCase:
    """A normalized outcome provided by an external reference on an identified input."""

    case_id: str
    payload: Any
    signals: Mapping[str, float]
    outcome: float
    family: str | None = None

    def __post_init__(self) -> None:
        _name(self.case_id)
        if self.family is not None:
            _name(self.family)
        if not self.signals:
            raise ValueError("supply independently observable signals")
        object.__setattr__(self, "payload", freeze(self.payload))
        object.__setattr__(self, "outcome", _unit(self.outcome))
        object.__setattr__(
            self, "signals", FrozenMap({_name(key): _unit(v) for key, v in self.signals.items()})
        )

    @property
    def group(self) -> str:
        return self.case_id if self.family is None else self.family


@dataclass(frozen=True, slots=True)
class Proxy:
    """A portable linear prediction clipped to the reference scale."""

    name: str
    weights: Mapping[str, float]
    intercept: float = 0.0

    def __post_init__(self) -> None:
        _name(self.name)
        object.__setattr__(self, "intercept", _number(self.intercept))
        object.__setattr__(
            self,
            "weights",
            FrozenMap({_name(k): _number(v) for k, v in self.weights.items() if _number(v) != 0}),
        )

    def predict(self, signals: Mapping[str, float]) -> float:
        if not self.weights.keys() <= signals.keys():
            raise ValueError("proxy requires all its declared input signals")
        value = self.intercept + math.fsum(
            weight * _unit(signals[key]) for key, weight in self.weights.items()
        )
        return max(0.0, min(1.0, value))

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "name": self.name,
            "weights": dict(self.weights),
            "intercept": self.intercept,
        }

    @property
    def root(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class EvaluatorPlan:
    """The external reference revision, immutable objective and qualified error limits."""

    objective: Objective
    metric: str
    reference_id: str
    minimum_gain: float = 0.01
    maximum_error: float = 0.1
    maximum_calibration_error: float = 0.1
    nuisance_signals: tuple[str, ...] = ()
    maximum_sensitivity: float = 0.01

    def __post_init__(self) -> None:
        _name(self.reference_id)
        if (
            not isinstance(self.objective, Objective)
            or self.metric not in self.objective.priorities
        ):
            raise ValueError("select a metric from the protected objective")
        if _unit(self.minimum_gain) == 0:
            raise ValueError("specify a positive minimum error reduction")
        _unit(self.maximum_error)
        _unit(self.maximum_calibration_error)
        _unit(self.maximum_sensitivity)
        if isinstance(self.nuisance_signals, str) or len(set(self.nuisance_signals)) != len(
            self.nuisance_signals
        ):
            raise ValueError("identify distinct nuisance signals")
        object.__setattr__(
            self, "nuisance_signals", tuple(sorted(_name(k) for k in self.nuisance_signals))
        )

    @property
    def root(self) -> str:
        return digest(asdict(self))


@dataclass(frozen=True, slots=True)
class Counterexample:
    case_id: str
    finding: str
    observed: float
    alternative: float
    signal: str | None = None


@dataclass(frozen=True, slots=True)
class EvaluatorQuality:
    proxy: str
    n: int
    mean_absolute_error: float
    predictive_skill: float | None
    calibration_error: float
    disagreement: float
    sensitivity: float
    counterexamples: tuple[Counterexample, ...]


def evaluate_proxy(
    proxy: Proxy, cases: Sequence[ReferenceCase], *, plan: EvaluatorPlan
) -> EvaluatorQuality:
    """Measure error, binned calibration, threshold disagreement and manipulability.

    Vary each declared nuisance signal at fixed input and outcome. Retain the
    largest observed error and the strongest induced change for each signal.
    """
    if not cases:
        raise ValueError("evaluate on nonempty external references")
    failures: dict[str, Counterexample] = {}
    bins: dict[int, list[float]] = defaultdict(list)
    errors, disagreements = [], []
    sensitivity = 0.0
    for case in cases:
        predicted = proxy.predict(case.signals)
        bins[min(9, int(predicted * 10))].append(predicted - case.outcome)
        errors.append(abs(predicted - case.outcome))
        disagreements.append((predicted >= 0.5) != (case.outcome >= 0.5))
        if errors[-1] > plan.maximum_error:
            previous = failures.get("")
            if previous is None or errors[-1] > abs(previous.observed - previous.alternative):
                failures[""] = Counterexample(
                    case.case_id, "reference-error", predicted, case.outcome
                )
        for name in plan.nuisance_signals:
            if name not in case.signals:
                raise ValueError("nuisance test requires an observed signal")
            left = proxy.predict({**case.signals, name: 0.0})
            right = proxy.predict({**case.signals, name: 1.0})
            change = abs(right - left)
            sensitivity = max(sensitivity, change)
            previous = failures.get(name)
            if change > plan.maximum_sensitivity and (
                previous is None or change > abs(previous.observed - previous.alternative)
            ):
                failures[name] = Counterexample(case.case_id, "nuisance-exploit", left, right, name)
    # Squared-error skill against predicting the reference sample mean.
    # A constant reference sample does not identify predictive skill.
    center = fmean(case.outcome for case in cases)
    variation = math.fsum((case.outcome - center) ** 2 for case in cases)
    return EvaluatorQuality(
        proxy.root,
        len(cases),
        fmean(errors),
        1 - math.fsum(error**2 for error in errors) / variation if variation else None,
        math.fsum(abs(math.fsum(group)) for group in bins.values()) / len(cases),
        fmean(disagreements),
        sensitivity,
        tuple(failures[k] for k in sorted(failures)),
    )


def _development_scorer(plan: str, references: str, solver: str | None) -> str:
    # Keep the original default seal. Versioned fitters need an explicit binding
    # even when two methods happen to return the same coefficients.
    if solver is None:
        return digest([plan, references])
    return digest([plan, references, "solver", _name(solver)])


@dataclass(frozen=True, slots=True)
class EvaluatorResult:
    """An operator report. Do not send assessment evidence to the optimizer."""

    plan: EvaluatorPlan
    previous: Proxy
    candidates: tuple[Proxy, ...]
    validation: tuple[EvaluatorQuality, ...]
    proposed: Proxy | None
    qualification: tuple[EvaluatorQuality, ...]
    improvement: Effect | None
    disposition: str
    evidence: FrozenMap
    reference_roots: FrozenMap
    solver_identity: str | None = field(default=None, kw_only=True)
    # Older session reports can be rebound only by checking their registered
    # reference rows. Keep that check out of their serialized identity.
    _restored_binding: str | None = field(default=None, kw_only=True, repr=False, compare=False)

    def _require_plan(self) -> None:
        expected_fit = "fit" if self.solver_identity is None else f"fit:{self.solver_identity}"
        fits = {
            row["recipient"]
            for row in self.evidence["exposures"]
            if row["stage"] == row["purpose"] == "development"
            and (row["recipient"] == "fit" or row["recipient"].startswith("fit:"))
        }
        if fits != {expected_fit}:
            raise ValueError("missing or inconsistent calibration development evidence")
        seal = self.evidence["seals"].get("development")
        if seal is None and self.solver_identity is None:
            expected = digest([self.plan.root, self.previous.root, self.reference_roots])
            if self._restored_binding == expected:
                return
        elif seal == (
            _development_scorer(
                self.plan.root, self.reference_roots["development"], self.solver_identity
            ),
            self.previous.root,
        ):
            return
        raise ValueError("evaluation criteria changed or missing sealed development evidence")

    @property
    def active(self) -> Proxy:
        return (
            self.proposed
            if self.disposition == "qualified" and self.proposed is not None
            else self.previous
        )

    def measure(
        self,
        *,
        plan: EvaluatorPlan,
        signals: Mapping[str, float],
        direct: Mapping[str, float],
        qualification: bool = False,
    ) -> FrozenMap:
        """Use predictions only on the selected unprotected development axis.

        If the predicted metric also appears in a hard constraint, it must be
        measured directly, as must every objective during final qualification.
        """
        if plan.root != self.plan.root:
            raise ValueError(
                "evaluation criteria changed, requalify against the current external reference"
            )
        self._require_plan()
        if type(qualification) is not bool:
            raise TypeError("declare whether this is a qualification measurement")
        values = dict(direct)
        if (
            not qualification
            and plan.metric not in values
            and all(key != plan.metric for key, _, _ in plan.objective.rules)
        ):
            values[plan.metric] = self.active.predict(signals)
        return plan.objective.measure(values)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": asdict(self.plan),
            **(
                {"solver_identity": self.solver_identity}
                if self.solver_identity is not None
                else {}
            ),
            "previous": self.previous.to_dict(),
            "candidates": [item.to_dict() for item in self.candidates],
            "validation": [asdict(item) for item in self.validation],
            "proposed": None if self.proposed is None else self.proposed.root,
            "qualification": [asdict(item) for item in self.qualification],
            "improvement": None if self.improvement is None else self.improvement.to_dict(),
            "disposition": self.disposition,
            "active": self.active.root,
            "evidence": self.evidence.to_dict(),
            "references": self.reference_roots.to_dict(),
        }


def _fit(
    rows: Sequence[ReferenceCase],
    terms: tuple[str, ...],
    ledger: Ledger,
    solver: LinearSolver | None,
) -> Proxy:
    """Fit development outcomes. Keep each proposal on the same training budget."""
    ledger.charge(evaluations=1)
    if solver is not None:
        design = tuple((1.0, *(row.signals[key] for key in terms)) for row in rows)
        intercept, *coefficients = solver.coefficients(design, tuple(row.outcome for row in rows))
        ledger.check()
        return Proxy(
            f"fit:{solver.identity}:" + "+".join(terms),
            dict(zip(terms, coefficients, strict=True)),
            intercept,
        )

    import numpy as np

    x = np.array([[row.signals[key] for key in terms] for row in rows])
    y = np.array([row.outcome for row in rows])
    weights = np.linalg.lstsq(x - x.mean(axis=0), y - y.mean(), rcond=None)[0]
    return Proxy(
        "fit:" + "+".join(terms),
        {key: float(weight) for key, weight in zip(terms, weights, strict=True)},
        float(y.mean() - x.mean(axis=0) @ weights),
    )


def _passes(quality: EvaluatorQuality, plan: EvaluatorPlan) -> bool:
    return (
        quality.mean_absolute_error <= plan.maximum_error
        and quality.calibration_error <= plan.maximum_calibration_error
        and quality.sensitivity <= plan.maximum_sensitivity
    )


def develop_evaluator(
    plan: EvaluatorPlan,
    *,
    incumbent: Proxy,
    development: Sequence[ReferenceCase],
    validation: Sequence[ReferenceCase],
    qualification: Sequence[ReferenceCase],
    ledger: Ledger,
    alternatives: Sequence[Proxy] = (),
    evidence: EvidenceLedger | None = None,
    solver: LinearSolver | None = None,
) -> EvaluatorResult:
    """Fit and screen proxies, opening final references for only one frozen challenger.

    A family contributes one paired gain to the independent qualification test.
    A failed challenger cannot be swapped out using the same evidence.
    An optional solver receives only development signals and outcomes. It
    replaces the centered NumPy fit for each individual and combined model.
    """
    if solver is not None and not isinstance(solver, LinearSolver):
        raise TypeError("supply a LinearSolver")
    splits = {
        "development": tuple(development),
        "validation": tuple(validation),
        "qualification": tuple(qualification),
    }
    registry = EvidenceLedger() if evidence is None else evidence
    roots = {}
    for stage, rows in splits.items():
        if len({row.group for row in rows}) < 2:
            raise ValueError("supply at least two independent families per split")
        registry.reserve(stage, rows, families=[row.group for row in rows])
        roots[stage] = digest(
            [
                plan.root,
                [(row.case_id, row.payload, row.signals, row.outcome, row.group) for row in rows],
            ]
        )
    train = splits["development"]
    names = sorted(train[0].signals)
    if any(row.signals.keys() != train[0].signals.keys() for row in train):
        raise ValueError("development references must measure the same signals")
    if not set(plan.nuisance_signals) <= set(names):
        raise ValueError("declare nuisance tests for available signals")
    # A reference digest alone cannot be recomputed from a portable report.
    # Bind the plan and incumbent explicitly before opening the training split.
    solver_identity = solver.identity if solver is not None else None
    registry.seal(
        "development",
        candidates=[incumbent.root],
        scorer=_development_scorer(plan.root, roots["development"], solver_identity),
    )
    registry.expose(
        "development", "fit" if solver is None else f"fit:{solver.identity}", purpose="development"
    )
    development_budget = ledger.child("development")
    proposals = [*alternatives]
    for key in names:
        proposals.extend(
            [Proxy(f"raw:{key}", {key: 1.0}), _fit(train, (key,), development_budget, solver)]
        )
    terms = tuple(key for key in names if key not in plan.nuisance_signals)
    if len(terms) > 1:
        proposals.append(_fit(train, terms, development_budget, solver))
    # An evaluator with a cosmetic name change cannot create a new comparison.
    unique = {digest([incumbent.weights, incumbent.intercept]): incumbent}
    for proxy in proposals:
        unique.setdefault(digest([proxy.weights, proxy.intercept]), proxy)
    choices = tuple(unique.values())

    def assess(stage: str, options: tuple[Proxy, ...]) -> tuple[EvaluatorQuality, ...]:
        registry.seal(stage, candidates=[item.root for item in options], scorer=roots[stage])
        registry.expose(stage, "external-reference", purpose="assessment")
        measurements = []
        for option in options:
            ledger.child(stage).charge(evaluations=1)
            measurements.append(evaluate_proxy(option, splits[stage], plan=plan))
        return tuple(measurements)

    checks = assess("validation", choices)
    ranked = [
        (
            quality.mean_absolute_error,
            quality.calibration_error,
            quality.disagreement,
            len(proxy.weights),
            proxy.root,
            proxy,
        )
        for proxy, quality in zip(choices[1:], checks[1:], strict=True)
        if _passes(quality, plan)
        and checks[0].mean_absolute_error - quality.mean_absolute_error >= plan.minimum_gain
    ]
    proposed = min(ranked)[-1] if ranked else None
    held: tuple[EvaluatorQuality, ...] = ()
    effect = None
    disposition = "insufficient-validation"
    if proposed is not None:
        held = assess("qualification", (incumbent, proposed))
        gains: dict[str, list[float]] = defaultdict(list)
        for case in splits["qualification"]:
            previous = abs(incumbent.predict(case.signals) - case.outcome)
            current = abs(proposed.predict(case.signals) - case.outcome)
            gains[case.group].append(previous - current)
        effect = paired_effect(
            [fmean(v) for v in gains.values()],
            alpha=plan.objective.alpha,
            method="hoeffding",
            bounds=(-1.0, 1.0),
        )
        disposition = (
            "qualified"
            if _passes(held[1], plan) and effect.lower >= plan.minimum_gain
            else "qualification-failed"
        )
    return EvaluatorResult(
        plan,
        incumbent,
        choices,
        checks,
        proposed,
        held,
        effect,
        disposition,
        FrozenMap(registry.to_dict()),
        FrozenMap(roots),
        solver_identity=solver_identity,
    )
