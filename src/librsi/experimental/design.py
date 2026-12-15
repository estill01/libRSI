"""Bayesian selection of discriminating tests and matched causal interventions."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import partial
from threading import RLock
from types import MethodType, MethodWrapperType
from typing import Any

from ..identity import FrozenMap, digest, freeze
from ..resources import Ledger
from ..resources.allocation import _price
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


def _allowance(available: float) -> Fraction:
    if _number(available) < 0:
        raise ValueError("available compute cannot be negative")
    return _price(available)


@dataclass(frozen=True, slots=True)
class DiscoveryStep:
    probe: Probe
    gain_bits: float
    outcome: bool
    posterior: FrozenMap


class BayesianDesign:
    """Adaptively select tests by expected mutual information per compute unit.

    The host declares conditionally independent families. Dispatch consumes the
    family, including alternate fidelities, even if the measurement fails.
    Only accepted observations update the posterior and appear in history.
    """

    def __init__(self, prior: Mapping[str, float], probes: Sequence[Probe]):
        prior = dict(prior)
        probes = tuple(probes)
        self._options = {_name(item.name): item for item in probes}
        if not self._options or len(self._options) != len(probes):
            raise ValueError("supply a nonempty set of uniquely named probes")
        if any(set(item.predictions) != set(prior) for item in probes):
            raise ValueError("all probes must predict the same hypotheses as the prior")
        total = math.fsum(_number(value) for value in prior.values())
        if any(not 0 <= value <= 1 for value in prior.values()) or not math.isclose(total, 1):
            raise ValueError("prior probabilities must be nonnegative and sum to one")
        self._posterior = FrozenMap({name: value / total for name, value in prior.items()})
        self._costs = {name: _price(item.cost) for name, item in self._options.items()}
        self._steps: list[DiscoveryStep] = []
        self._used: set[str] = set()
        self._lock = RLock()
        self._investigating = False

    @property
    def posterior(self) -> FrozenMap:
        with self._lock:
            return self._posterior

    @property
    def history(self) -> tuple[DiscoveryStep, ...]:
        with self._lock:
            return tuple(self._steps)

    @property
    def exposed_families(self) -> frozenset[str]:
        """Families consumed by observations or charged attempts in this design."""
        with self._lock:
            return frozenset(self._used)

    def information_gain(self, name: str) -> float:
        """Predictive entropy less conditional entropy, in bits."""
        prediction = self._options[name].predictions
        posterior = self.posterior
        p = math.fsum(posterior[k] * p for k, p in prediction.items())
        conditional = math.fsum(posterior[k] * _entropy(p) for k, p in prediction.items())
        return max(0.0, _entropy(p) - conditional)

    def choose(self, available: float) -> Probe | None:
        return self._choose(_allowance(available))

    def _choose(self, available: Fraction) -> Probe | None:
        # Compare in the same declared decimal units as the ledger. A floating
        # quotient can tie distinct large prices or overflow for tiny prices.
        with self._lock:
            ranks = (
                (-Fraction(gain) / self._costs[name], name)
                for name, item in self._options.items()
                if item.family not in self._used
                and self._costs[name] <= available
                and (gain := self.information_gain(name)) > 1e-14
            )
            best = min(ranks, default=None)
            return self._options[best[1]] if best is not None else None

    def observe(self, name: str, outcome: bool) -> DiscoveryStep:
        with self._lock:
            if self._investigating:
                raise RuntimeError("an investigation is in progress")
            probe = self._options[name]
            if probe.family in self._used:
                raise ValueError("require a binary outcome from a fresh evidence family")
            return self._record(probe, outcome)

    def _record(self, probe: Probe, outcome: bool) -> DiscoveryStep:
        if type(outcome) is not bool:
            raise ValueError("require a binary outcome from a fresh evidence family")
        mass = {
            k: self._posterior[k] * (p if outcome else 1 - p) for k, p in probe.predictions.items()
        }
        total = math.fsum(mass.values())
        if not total:
            raise ValueError("outcome contradicts every supported hypothesis, revise the model")
        gain = self.information_gain(probe.name)
        self._posterior = FrozenMap({k: value / total for k, value in mass.items()})
        self._used.add(probe.family)
        self._steps.append(DiscoveryStep(probe, gain, outcome, self.posterior))
        return self._steps[-1]

    def investigate(
        self, execute: Callable[[Probe], bool], *, available: float, ledger: Ledger
    ) -> tuple[DiscoveryStep, ...]:
        """Charge before each execution within this call's compute allowance.

        Writes to the same design during an investigation raise RuntimeError.
        No state lock is held across a ledger operation or host callback.
        """
        if not callable(execute):
            raise TypeError("supply a probe execution callback")
        remaining = _allowance(available)
        with self._lock:
            if self._investigating:
                raise RuntimeError("an investigation is in progress")
            self._investigating = True
            start = len(self._steps)
        try:
            while option := self._choose(remaining):
                account = ledger.child(option.name)
                account.charge(evaluations=1, compute_units=option.cost)
                with self._lock:
                    self._used.add(option.family)
                outcome = execute(option)
                account.check()
                with self._lock:
                    self._record(option, outcome)
                remaining -= self._costs[option.name]
            return self.history[start:]
        finally:
            with self._lock:
                self._investigating = False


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


def _sequence(items: Sequence[Any], label: str) -> None:
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        raise ValueError(f"supply a sequence of {label}")


def sample_balance(strata: Sequence[str], expected: Mapping[str, float]) -> SampleBalance:
    """Describe coverage gaps against a predeclared target population mixture."""
    _sequence(strata, "strata")
    counts = Counter(_name(item) for item in strata)
    n = sum(counts.values())
    weights = {_name(key): _number(value) for key, value in expected.items()}
    total = math.fsum(weights.values())
    if not counts or any(not 0 <= v <= 1 for v in weights.values()) or not math.isclose(total, 1):
        raise ValueError("supply samples and a target mixture with probabilities summing to one")
    diff = {k: weights.get(k, 0) / total - counts[k] / n for k in counts.keys() | weights.keys()}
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
    # Bind the digest, multiplicity correction, callback schedule and final
    # replication decision to one snapshot. Hosts can still edit their inputs.
    _sequence(cases, "cases")
    _sequence(environments, "environments")
    if families is not None:
        _sequence(families, "families")
        families = tuple(families)
    inputs = tuple(freeze(case) for case in cases)
    case_root = EvidenceLedger().reserve("controlled", inputs, families=families)
    units = families if families is not None else tuple(str(i) for i in range(len(inputs)))
    _number(threshold)
    runners = tuple((_name(key), fn) for key, fn in executors.items())
    schedule = sorted(_name(env) for env in environments)
    if (
        not runners
        or len({_executor_key(fn) for _, fn in runners}) != len(runners)
        or len({key for key, _ in runners}) != len(runners)
        or any(not callable(fn) for _, fn in runners)
        or not schedule
        or len(set(schedule)) != len(schedule)
        or type(seed) is not int
        or seed < 0
        or type(higher_is_better) is not bool
    ):
        raise ValueError(
            "supply distinct executors and environments, direction and nonnegative seed"
        )
    comparisons = len(runners) * len(schedule)
    counts = Counter(units)
    # Reject invalid plans before spending on the first executor.
    paired_effect([0.0] * len(counts), method=method, alpha=alpha, comparisons=comparisons)
    seeds = tuple(seed + i for i in range(len(inputs)))
    pair = (intervention.control, intervention.treatment)
    required = Fraction(str(threshold))
    robust = True
    runs = []
    dispatched = set()
    for executor, execute in sorted(runners):
        # A previous callback can have changed the arguments of a partial.
        identity = _executor_key(execute)
        if identity in dispatched:
            raise ValueError("executors must remain distinct at dispatch")
        dispatched.add(identity)
        account = ledger.child(executor)
        for environment in schedule:
            totals: dict[str, Fraction] = defaultdict(Fraction)
            scores = []
            for i, (case, unit) in enumerate(zip(inputs, units, strict=True)):
                # Counterbalance order to avoid systematic first-run advantage.
                values = []
                for settings in pair[::-1] if i % 2 else pair:
                    account.charge(evaluations=1)
                    value = execute(settings, case, environment, seeds[i])
                    account.check()
                    _number(value)
                    values.append(value)
                before, after = reversed(values) if i % 2 else values
                scores.append((before, after))
                # Subtract before converting large integer counters to floats.
                # A decimal difference of 0.4 - 0.1 must not clear a 0.3 gate.
                delta = Fraction(str(after)) - Fraction(str(before))
                totals[unit] += delta if higher_is_better else -delta
            means = [total / counts[unit] for unit, total in totals.items()]
            effect = paired_effect(
                [float(mean) for mean in means],
                method=method,
                alpha=alpha,
                comparisons=comparisons,
            )
            # Even a rounded-up confidence bound cannot justify a claim if
            # the exact, equally weighted family mean only ties the threshold.
            robust = (
                robust
                and effect.lower > threshold
                and sum(means, Fraction()) > required * len(means)
            )
            runs.append(MatchedRun(executor, environment, tuple(scores), effect))
    robust = robust and len(runs) == comparisons
    return CounterfactualResult(
        intervention.root, case_root, seeds, tuple(runs), robust and len(dispatched) > 1, robust
    )
