"""Bounded downstream experiments on the policies that conduct experiments."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from statistics import fmean
from typing import Any

from .experimental import paired_effect
from .identity import FrozenMap, digest
from .objectives import _bound, _paired, _reported, _units
from .resources import Budget, Ledger
from .search import Choice, OrderedProbe, Space, Strategy, search, selector_defaults, selector_space
from .search.history import _value

# These are tuning surfaces, never the authorization, qualification, or
# accounting code. A host binds a real implementation and downstream workload.
COMPONENTS = frozenset(
    {
        "reasoning",
        "investigator",
        "semantic-program",
        "search-strategy",
        "search-selector",
        "experiment-design",
        "evaluator",
        "retrieval",
        "allocation",
        "reflection",
        "recursive-controller",
        "objective-interpretation",
        "problem-classification",
        "hypothesis-generation",
        "failure-diagnosis",
        "candidate-construction",
        "evidence-interpretation",
        "generalization",
        "algorithm-discovery",
    }
)

type Configuration = Mapping[str, Any]
type Evaluation = Callable[[Configuration], Sequence[float]]
type _Amount = float | Fraction


def _finite(value: float) -> bool:
    return type(value) in (int, float) and -sys.float_info.max <= value <= sys.float_info.max


def _exact(value: _Amount) -> Fraction:
    return value if isinstance(value, Fraction) else _value(value)


def _display(value: _Amount) -> float:
    return _reported(value) if isinstance(value, Fraction) else value


def _put(row: dict[str, Any], name: str, value: _Amount) -> None:
    """Keep a numeric display and the exact amount if the display loses precision."""
    row[name] = shown = _display(value)
    if isinstance(value, Fraction) and _units(shown) != value:
        row.setdefault("ratios", {})[name] = [value.numerator, value.denominator]


def _mean(values: Sequence[_Amount]) -> _Amount:
    if any(isinstance(x, Fraction) for x in values):
        return sum(map(_exact, values), Fraction()) / len(values)
    return fmean(values)


def _delta(row: Mapping[str, Any], reference: Mapping[str, Any] | None = None) -> _Amount:
    """Settle large invoices before differencing. Preserve ordinary float records."""
    if any(
        r is not None and ("ratios" in r or max(abs(r["gain"]), abs(r["utility"])) >= 2**53)
        for r in (row, reference)
    ):
        return _bound(row, "utility") - (_bound(reference, "utility") if reference else 0)
    return row["utility"] - reference["utility"] if reference else row["utility"]


def _effect(
    changes: Sequence[_Amount], *, alpha: float = 0.05, comparisons: int = 1
) -> dict[str, Any]:
    if any(isinstance(x, Fraction) for x in changes):
        result = _paired(list(map(_exact, changes)), alpha=alpha, comparisons=comparisons)
        del result["deltas"]
        return result
    return paired_effect(list(map(float, changes)), alpha=alpha, comparisons=comparisons).to_dict()


def _lower(effect: Mapping[str, Any]) -> _Amount:
    if "ratios" in effect or abs(effect["lower"]) >= 2**53:
        return _bound(effect, "lower")
    return effect["lower"]


def _clears(effect: Mapping[str, Any], minimum: float) -> bool:
    return _exact(_lower(effect)) > _value(minimum)


@dataclass(frozen=True)
class _TargetSearch:
    """A profile's frozen adaptive search contract, applied only to target points."""

    family: str
    initial: FrozenMap
    exclude: tuple[FrozenMap, ...]
    strategies: tuple[tuple[str, Strategy], ...]

    @property
    def identity(self) -> FrozenMap:
        return FrozenMap(
            dict(
                version=1,
                family=self.family,
                initial=digest(self.initial),
                excluded=[digest(point) for point in self.exclude],
                strategy_ids=[key for key, _ in self.strategies],
            )
        )


@dataclass(frozen=True)
class SelectorProblem:
    """One versioned task. Its evaluator must maximize the first component.

    A lifted task tests a selector by using it to search for better lower-level
    selectors. Cost always includes the work done by the lower levels.
    """

    name: str
    space: Space
    evaluate: Evaluation
    baseline: tuple[float, ...]
    trials: int
    seed: int = 0
    cost_weight: float = 0.0
    child: SelectorProblem | None = field(default=None, repr=False)
    gain_index: int = 0
    _target: _TargetSearch | None = field(default=None, kw_only=True, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip() or not callable(self.evaluate):
            raise ValueError("a versioned downstream workload is required")
        if type(self.trials) is not int or self.trials < 1 or type(self.seed) is not int:
            raise ValueError("supply a positive trial allowance and integer seed")
        if not isinstance(self.space, Space) or (
            self.child is not None and not isinstance(self.child, SelectorProblem)
        ):
            raise ValueError("expected a search space and optional downstream problem")
        if (
            not isinstance(self.baseline, Sequence)
            or not self.baseline
            or any(not _finite(x) for x in self.baseline)
        ):
            raise ValueError("expected finite baseline scores")
        object.__setattr__(self, "baseline", tuple(self.baseline))
        if type(self.gain_index) is not int or not 0 <= self.gain_index < len(self.baseline):
            raise ValueError("gain index is outside the score vector")
        if not _finite(self.cost_weight) or self.cost_weight < 0:
            raise ValueError("invalid cost in utility units")

    @property
    def maximum(self) -> int:
        return self.trials * (1 + (self.child.maximum if self.child else 0))

    def lift(self, trials: int) -> SelectorProblem:
        return SelectorProblem(
            "selector/" + self.name,
            selector_space(),
            self.evaluate,
            (0.0,),
            trials,
            self.seed,
            self.cost_weight,
            self,
            _target=self._target,
        )


def _knobs(selector: Configuration) -> Configuration:
    """Selector-space experiments have no target history or custom programs."""
    return {key: selector[key] for key in selector_space()}


def _controls(names: Sequence[str]) -> tuple[str, ...]:
    if (
        not isinstance(names, Sequence)
        or isinstance(names, str | bytes)
        or any(
            type(k) is not str or k not in {"grid", "random", "local", "evolution", "ordered"}
            for k in names
        )
        or len(names) != len(set(names))
    ):
        raise ValueError(
            "supply unique direct controls from grid, random, local, evolution and ordered"
        )
    return tuple(names)


def _support(space: Space, controls: Sequence[str]) -> None:
    if "ordered" in controls and (
        len(space) != 1 or not isinstance(next(iter(space.values())), Choice)
    ):
        raise ValueError("ordered probing requires a single Choice")


def evaluate_selector(
    selector: Configuration, problem: SelectorProblem, *, ledger: Ledger, family: str = ""
) -> dict[str, Any]:
    """Return gain and invoice, including unsuccessful work.

    Optional ratios preserve gain or utility that a numeric field can only
    approximate. A lifted task needs a single lossless numeric child gain.
    """
    return _measure_method(selector, problem, ledger, family, "adaptive")


def evaluate_direct(
    method: str, problem: SelectorProblem, *, ledger: Ledger, family: str = ""
) -> dict[str, Any]:
    """Run one fixed search with the same target, exclusion and gain accounting."""
    _support(problem.space, _controls((method,)))
    if problem.child is not None:
        raise ValueError("direct controls need point-level search problems")
    return _measure_method({}, problem, ledger, family, method)


def _measure_method(
    selector: Configuration, problem: SelectorProblem, ledger: Ledger, family: str, method: str
) -> dict[str, Any]:
    if ledger.remaining_evaluations < problem.maximum:
        from .resources import BudgetExceeded

        raise BudgetExceeded("insufficient allowance for an equal-budget selector trial")
    before = ledger.usage["evaluations"]
    target = problem._target
    account = ledger
    if target is not None:
        if problem.child is not None:
            selector = _knobs(selector)
            family = ""
            target = None
        else:
            # A lifted search proposes knobs alone. Restore the same frozen
            # development history the production selector will have.
            selector = {**target.initial, **selector}
            family = target.family
            if target.strategies:
                account = ledger.child(f"trial-{before}", Budget(evaluations=problem.trials))

    def evaluate(config: Configuration) -> Sequence[float]:
        if problem.child is None:
            return problem.evaluate(config)
        score = evaluate_selector(
            config, problem.child, ledger=ledger.child(problem.child.name), family=family
        )
        if "gain" in score.get("ratios", {}):
            raise ValueError("rescale the downstream score before lifting an inexact gain")
        return (score["gain"],)

    strategies = dict(target.strategies) if target else None
    if method != "adaptive":
        strategies = {"ordered": OrderedProbe()} if method == "ordered" else None
    experiment = search(
        problem.space,
        evaluate,
        ledger=account,
        seed=problem.seed,
        family=family,
        strategy=method,
        strategies=strategies,
        exclude=target.exclude if target else (),
        selector=selector if method == "adaptive" else None,
        baseline=problem.baseline,
        max_trials=problem.trials,
    )
    index = problem.gain_index
    best = experiment.best
    # A favorable primary gain may not offset a failed hard constraint.
    base = problem.baseline[index]
    value = best.scores[index] if best and all(x >= 0 for x in best.scores[:index]) else base
    cost = int(ledger.usage["evaluations"] - before)
    charge = cost * problem.cost_weight
    if max(abs(base), abs(value), abs(value - base), charge) < 2**53:
        gain = max(0.0, value - base)
        return {"gain": gain, "cost": float(cost), "utility": gain - charge}

    # A zero floating tariff alone can round an integer gain by many units.
    # Keep exact count differences and settle the published decimal tariff.
    gross = max(Fraction(), _value(value) - _value(base))
    net = gross - cost * _units(problem.cost_weight)
    receipt: dict[str, Any] = {"cost": float(cost)}
    _put(receipt, "gain", gross)
    _put(receipt, "utility", net)
    return receipt


@dataclass(frozen=True)
class RecursionPolicy:
    """Spend only the delegated fraction. Additional levels need fresh problems."""

    fraction: float = 0.4
    trials: int = 2
    minimum_gain: float = 0.0
    max_depth: int | None = None
    downstream_trials: int = 3
    cost_weight: float = 0.0

    def __post_init__(self) -> None:
        if (
            type(self.downstream_trials) is not int
            or self.downstream_trials < 2
            or not _finite(self.cost_weight)
            or self.cost_weight < 0
        ):
            raise ValueError("invalid downstream allowance or cost")
        if (
            type(self.fraction) not in (int, float)
            or not 0 < self.fraction <= 1
            or type(self.trials) is not int
            or self.trials < 2
        ):
            raise ValueError("invalid recursive allowance")
        if self.max_depth is not None and (type(self.max_depth) is not int or self.max_depth < 1):
            raise ValueError("invalid maximum depth")
        if not _finite(self.minimum_gain) or self.minimum_gain < 0:
            raise ValueError("invalid recursive threshold")


def _minimum_cost(policy: RecursionPolicy, train_cost: int, test_cost: int) -> int:
    """Reserve one complete selector comparison before funding deeper work."""
    return train_cost * (policy.trials + 1) + policy.trials + 2 * test_cost


@dataclass(frozen=True)
class RecursiveStudy:
    selector: FrozenMap
    levels: tuple[FrozenMap, ...]
    stop_reason: str

    @property
    def cumulative_gain(self) -> float:
        # Effects from different depths overlap. Only the outer downstream
        # outcome represents benefit to the actual target.
        return (
            self.levels[-1]["effect"]["mean"]
            if self.stop_reason == "qualified"
            and self.levels
            and self.levels[-1]["depth"] == 1
            and self.levels[-1]["accepted"]
            else 0.0
        )


def optimize_selector(
    development: Sequence[SelectorProblem],
    held_out: Sequence[SelectorProblem],
    *,
    ledger: Ledger,
    initial: Configuration | None = None,
    policy: RecursionPolicy = RecursionPolicy(),
    seed: int = 0,
) -> RecursiveStudy:
    """Propose a per-investigation revision. Never activate a persistent component.

    Both arms receive the same downstream task seeds and evaluation limits.
    Each workload identity, including the children of lifted problems, must
    occur once. Only the host can identify distinct names for the same data.
    """
    seen: set[str] = set()
    for problem in (*development, *held_out):
        node: SelectorProblem | None = problem
        while node is not None:
            if node.name in seen:
                raise ValueError("recursive tasks must have unique, disjoint identities")
            seen.add(node.name)
            node = node.child
    if len(held_out) < 2 or not development:
        raise ValueError("recursive study needs development and two unseen tasks")
    current = FrozenMap({**selector_defaults(), **(initial or {})})

    def run(
        train: Sequence[SelectorProblem],
        test: Sequence[SelectorProblem],
        account: Ledger,
        depth: int,
    ) -> RecursiveStudy:
        account.check()
        train_cost = sum(p.maximum for p in train)
        test_cost = sum(p.maximum for p in test)
        minimum = _minimum_cost(policy, train_cost, test_cost)
        remaining = account.remaining_evaluations - minimum
        if remaining < 0:
            return RecursiveStudy(current, (), "insufficient-budget")
        prior = RecursiveStudy(current, (), "evidence-limit")
        if policy.max_depth is not None and depth >= policy.max_depth:
            prior = RecursiveStudy(current, (), "depth-limit")
        elif len(train) >= 3 and remaining:
            lifted = [p.lift(policy.trials) for p in train]
            # Reserve this level's entire comparison before authorizing a child.
            prior = run(
                lifted[:-2],
                lifted[-2:],
                account.child("nested", Budget(evaluations=remaining)),
                depth + 1,
            )

        def measure(
            selector: Configuration, cases: Sequence[SelectorProblem]
        ) -> list[dict[str, Any]]:
            owner = account.child(digest(selector))
            return [evaluate_selector(selector, p, ledger=owner.child(p.name)) for p in cases]

        means: dict[str, _Amount] = {}
        ratios = {}

        def score(selector: Configuration) -> tuple[float, ...]:
            value = _mean([_delta(r) for r in measure({**current, **selector}, train)])
            key = digest(_knobs(selector))
            means[key] = value
            shown = _display(value)
            if isinstance(value, Fraction) and _units(shown) != value:
                ratios[key] = [value.numerator, value.denominator]
            return (shown,)

        baseline = score(current)
        space = selector_space()
        original = {k: current[k] for k in space}
        trial = search(
            space,
            score,
            ledger=account.child("candidates"),
            selector=_knobs(prior.selector) if train[0]._target else prior.selector,
            seed=seed + depth,
            baseline=baseline,
            max_trials=policy.trials,
            exclude=[original],
        )
        # A fractional mean on a large offset can tie in the search display.
        # Compare the original measurements and retain any lost precision.
        best = max(trial.trials, key=lambda t: means[digest(t.config)], default=None)
        previous_mean = means[digest(original)]
        winner = means[digest(best.config)] if best else previous_mean
        improved = (
            _exact(winner) - _exact(previous_mean) > _value(policy.minimum_gain)
            if isinstance(winner, Fraction) or isinstance(previous_mean, Fraction)
            else winner > previous_mean + policy.minimum_gain
        )
        if best is None or not improved:
            rejected = FrozenMap(
                {
                    "depth": depth,
                    "training": [p.name for p in train],
                    "baseline_utility": baseline[0],
                    **({"utility_ratios": ratios} if ratios else {}),
                    "candidates": [t.to_dict() for t in trial.trials],
                    "original": original,
                    "accepted": False,
                    "cost": account.usage,
                    "nested_stop": prior.stop_reason,
                    "reason": "no-development-gain",
                }
            )
            return RecursiveStudy(current, (*prior.levels, rejected), "no-development-gain")
        proposed = FrozenMap({**current, **best.config})
        previous = measure(current, test)
        revised = measure(proposed, test)
        effect = _effect([_delta(b, a) for a, b in zip(previous, revised, strict=True)])
        accepted = _clears(effect, policy.minimum_gain)
        level = FrozenMap(
            {
                "depth": depth,
                "tasks": [p.name for p in test],
                "training": [p.name for p in train],
                "baseline_utility": baseline[0],
                **({"utility_ratios": ratios} if ratios else {}),
                "baseline": previous,
                "revision": revised,
                "candidates": [t.to_dict() for t in trial.trials],
                "original": original,
                "proposed": best.config,
                "effect": effect,
                "accepted": accepted,
                "cost": account.usage,
                "nested_stop": prior.stop_reason,
            }
        )
        return RecursiveStudy(
            proposed if accepted else current,
            (*prior.levels, level),
            "qualified" if accepted else "insufficient-downstream-gain",
        )

    return run(development, held_out, ledger, 1)
