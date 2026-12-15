"""Bayesian selection of discriminating tests and matched causal interventions."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from functools import partial
from statistics import fmean
from types import MethodType, MethodWrapperType
from typing import Any

from ..identity import FrozenMap, digest, freeze
from ..resources import Ledger
from .evidence import EvidenceLedger, _name
from .statistics import Effect, _number, paired_effect


@dataclass(frozen=True, slots=True)
class Probe:
    """A binary test with conditional predictions under the competing hypotheses.

    Cost is in host-defined compute units. Each prediction is a calibrated
    probability at this specific fidelity, conditional on its hypothesis.
    """

    name: str
    family: str
    fidelity: str
    cost: float
    predictions: Mapping[str, float]

    def __post_init__(self) -> None:
        for key in (self.name, self.family, self.fidelity):
            _name(key)
        if _number(self.cost) <= 0 or len(self.predictions) < 2:
            raise ValueError("probes require positive cost and competing hypotheses")
        probabilities = {_name(k): _number(v) for k, v in self.predictions.items()}
        if not all(0 <= value <= 1 for value in probabilities.values()):
            raise ValueError("predictions must be probabilities")
        object.__setattr__(self, "predictions", FrozenMap(probabilities))


def _entropy(p: float) -> float:
    return 0.0 if p <= 0 or p >= 1 else -p * math.log2(p) - (1 - p) * math.log2(1 - p)


@dataclass(frozen=True, slots=True)
class DiscoveryStep:
    probe: Probe
    gain_bits: float
    outcome: bool
    posterior: FrozenMap


class BayesianDesign:
    """Adaptively select tests by expected mutual information per compute unit.

    The host declares conditionally independent families. Only one test per
    family contributes evidence, including alternate fidelities of one test.
    """

    def __init__(self, prior: Mapping[str, float], probes: Sequence[Probe]):
        self._options = {_name(item.name): item for item in probes}
        if not self._options or len(self._options) != len(probes):
            raise ValueError("supply a nonempty set of uniquely named probes")
        if any(set(item.predictions) != set(prior) for item in probes):
            raise ValueError("all probes must predict the same hypotheses as the prior")
        total = math.fsum(_number(value) for value in prior.values())
        if any(value < 0 for value in prior.values()) or not math.isclose(total, 1):
            raise ValueError("prior probabilities must be nonnegative and sum to one")
        self._posterior = FrozenMap({name: value / total for name, value in prior.items()})
        self._steps: list[DiscoveryStep] = []
        self._used: set[str] = set()

    @property
    def posterior(self) -> FrozenMap:
        return self._posterior

    @property
    def history(self) -> tuple[DiscoveryStep, ...]:
        return tuple(self._steps)

    def information_gain(self, name: str) -> float:
        """Predictive entropy less conditional entropy, in bits."""
        prediction = self._options[name].predictions
        p = math.fsum(self.posterior[k] * p for k, p in prediction.items())
        conditional = math.fsum(self.posterior[k] * _entropy(p) for k, p in prediction.items())
        return max(0.0, _entropy(p) - conditional)

    def choose(self, available: float) -> Probe | None:
        if _number(available) < 0:
            raise ValueError("available compute cannot be negative")
        feasible = [
            item
            for item in self._options.values()
            if item.cost <= available
            and item.family not in self._used
            and self.information_gain(item.name) > 1e-14
        ]
        return min(
            feasible,
            key=lambda item: (-self.information_gain(item.name) / item.cost, item.name),
            default=None,
        )

    def observe(self, name: str, outcome: bool) -> DiscoveryStep:
        probe = self._options[name]
        if probe.family in self._used or type(outcome) is not bool:
            raise ValueError("require a binary outcome from a fresh evidence family")
        mass = {
            k: self.posterior[k] * (p if outcome else 1 - p) for k, p in probe.predictions.items()
        }
        total = math.fsum(mass.values())
        if not total:
            raise ValueError("outcome contradicts every supported hypothesis, revise the model")
        gain = self.information_gain(name)
        self._posterior = FrozenMap({k: value / total for k, value in mass.items()})
        self._used.add(probe.family)
        self._steps.append(DiscoveryStep(probe, gain, outcome, self.posterior))
        return self._steps[-1]

    def investigate(
        self, execute: Callable[[Probe], bool], *, available: float, ledger: Ledger
    ) -> tuple[DiscoveryStep, ...]:
        """Charge resources before each execution, stopping when no test is justified."""
        start = len(self._steps)
        while option := self.choose(available):
            account = ledger.child(option.name)
            account.charge(evaluations=1, compute_units=option.cost)
            outcome = execute(option)
            account.check()
            self.observe(option.name, outcome)
            available -= option.cost
        return self.history[start:]


@dataclass(frozen=True, slots=True)
class Intervention:
    """One falsifiable causal claim and its only intended change in settings."""

    hypothesis: str
    control: Mapping[str, Any]
    changes: Mapping[str, Any]

    def __post_init__(self) -> None:
        _name(self.hypothesis)
        object.__setattr__(self, "control", FrozenMap(self.control))
        object.__setattr__(self, "changes", FrozenMap(self.changes))
        if not self.changes or not self.changes.keys() <= self.control.keys():
            raise ValueError("change at least one declared setting")
        if any(digest(value) == digest(self.control[key]) for key, value in self.changes.items()):
            raise ValueError("remove unchanged settings from the intervention")

    @property
    def treatment(self) -> FrozenMap:
        return FrozenMap({**self.control, **self.changes})

    @property
    def root(self) -> str:
        return digest([self.hypothesis, self.control, self.changes])


@dataclass(frozen=True, slots=True)
class SampleBalance:
    total_variation: float
    underrepresented: tuple[str, ...]
    missing: tuple[str, ...]


def sample_balance(strata: Sequence[str], expected: Mapping[str, float]) -> SampleBalance:
    """Describe coverage gaps against a predeclared target population mixture."""
    counts = Counter(_name(item) for item in strata)
    weights = {_name(key): _number(value) for key, value in expected.items()}
    if (
        not counts
        or any(v < 0 for v in weights.values())
        or not math.isclose(math.fsum(weights.values()), 1)
    ):
        raise ValueError("supply samples and a target mixture with probabilities summing to one")
    diff = {k: weights.get(k, 0) - counts[k] / len(strata) for k in counts.keys() | weights.keys()}
    return SampleBalance(
        0.5 * math.fsum(abs(v) for v in diff.values()),
        tuple(sorted(k for k, v in diff.items() if v > 0)),
        tuple(sorted(k for k, v in weights.items() if v > 0 and not counts[k])),
    )


@dataclass(frozen=True, slots=True)
class MatchedRun:
    executor: str
    environment: str
    scores: tuple[tuple[float, float], ...]
    effect: Effect


@dataclass(frozen=True, slots=True)
class CounterfactualResult:
    intervention: str
    cases: str
    seeds: tuple[int, ...]
    runs: tuple[MatchedRun, ...]
    replicated: bool
    robust: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _argument_key(value: Any) -> tuple[Any, ...]:
    """Compare data configurations by value and opaque host objects by identity."""
    try:
        return type(value), digest(value)
    except (TypeError, ValueError):
        return (id(value),)


def _executor_key(fn: Any) -> tuple[Any, ...]:
    """Identify transparent aliases without merging different methods or settings."""
    if isinstance(fn, partial) and type(fn).__call__ is partial.__call__:
        key = _executor_key(fn.func)
        if not fn.args and not fn.keywords:
            return key
        return (
            "partial",
            key,
            tuple(_argument_key(arg) for arg in fn.args),
            tuple((k, _argument_key(v)) for k, v in sorted(fn.keywords.items())),
        )
    if isinstance(fn, MethodType):
        if fn.__func__ is type(fn.__self__).__call__:
            return _executor_key(fn.__self__)
        return "method", id(fn.__self__), id(fn.__func__)
    if isinstance(fn, MethodWrapperType) and fn.__name__ == "__call__":
        return _executor_key(fn.__self__)
    return (id(fn),)


def counterfactual(
    intervention: Intervention,
    cases: Sequence[Any],
    executors: Mapping[str, Callable[[Mapping[str, Any], Any, str, int], float]],
    *,
    environments: Sequence[str],
    ledger: Ledger,
    families: Sequence[str] | None = None,
    seed: int = 0,
    higher_is_better: bool = True,
    threshold: float = 0,
    method: str = "student",
    alpha: float = 0.05,
) -> CounterfactualResult:
    """Match each pair by input, executor, environment and seed, then average by family.

    A claim is robust only if every adjusted lower bound clears the required
    gain. Independent replication additionally needs two distinct host runners.
    The host must establish independence beyond detectable callable aliases.
    """
    case_root = EvidenceLedger().reserve("controlled", cases, families=families)
    units = tuple(families) if families is not None else tuple(str(i) for i in range(len(cases)))
    threshold = _number(threshold)
    runners = {_executor_key(fn) for fn in executors.values()}
    if (
        not executors
        or len(runners) != len(executors)
        or any(not callable(fn) for fn in executors.values())
        or not environments
        or isinstance(environments, str)
        or len(set(environments)) != len(environments)
        or type(seed) is not int
        or seed < 0
        or type(higher_is_better) is not bool
    ):
        raise ValueError(
            "supply distinct executors and environments, direction and nonnegative seed"
        )
    for name in (*environments, *executors):
        _name(name)
    comparisons = len(executors) * len(environments)
    # Reject invalid plans before spending on the first executor.
    paired_effect([0.0] * len(set(units)), method=method, alpha=alpha, comparisons=comparisons)
    inputs = tuple(freeze(case) for case in cases)
    seeds = tuple(seed + i for i in range(len(cases)))
    runs = []
    for executor, execute in sorted(executors.items()):
        account = ledger.child(executor)
        for environment in sorted(environments):
            grouped: dict[str, list[float]] = defaultdict(list)
            scores = []
            for i, (case, unit) in enumerate(zip(inputs, units, strict=True)):
                # Counterbalance order to avoid systematic first-run advantage.
                pair = (intervention.control, intervention.treatment)
                values = []
                for settings in pair[::-1] if i % 2 else pair:
                    account.charge(evaluations=1)
                    value = execute(settings, case, environment, seeds[i])
                    account.check()
                    values.append(_number(value))
                before, after = reversed(values) if i % 2 else values
                scores.append((before, after))
                grouped[unit].append(after - before if higher_is_better else before - after)
            effect = paired_effect(
                [fmean(v) for v in grouped.values()],
                method=method,
                alpha=alpha,
                comparisons=comparisons,
            )
            runs.append(MatchedRun(executor, environment, tuple(scores), effect))
    robust = all(row.effect.lower > threshold for row in runs)
    return CounterfactualResult(
        intervention.root, case_root, seeds, tuple(runs), robust and len(executors) > 1, robust
    )
