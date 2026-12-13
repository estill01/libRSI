"""Bounded downstream experiments on the policies that conduct experiments."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from statistics import fmean
from typing import Any

from .experimental import paired_effect
from .identity import FrozenMap, digest
from .resources import Budget, Ledger
from .search import Space, search, selector_defaults, selector_space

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
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in self.baseline)
        ):
            raise ValueError("expected finite baseline scores")
        object.__setattr__(self, "baseline", tuple(self.baseline))
        if type(self.gain_index) is not int or not 0 <= self.gain_index < len(self.baseline):
            raise ValueError("gain index is outside the score vector")
        if (
            type(self.cost_weight) not in (int, float)
            or not math.isfinite(self.cost_weight)
            or self.cost_weight < 0
        ):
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
        )


def evaluate_selector(
    selector: Configuration, problem: SelectorProblem, *, ledger: Ledger, family: str = ""
) -> dict[str, float]:
    """Return realized downstream gain and invoice, including unsuccessful work."""
    if ledger.remaining_evaluations < problem.maximum:
        from .resources import BudgetExceeded

        raise BudgetExceeded("insufficient allowance for an equal-budget selector trial")
    before = ledger.usage["evaluations"]

    def evaluate(config: Configuration) -> Sequence[float]:
        if problem.child is None:
            return problem.evaluate(config)
        score = evaluate_selector(
            config, problem.child, ledger=ledger.child(problem.child.name), family=family
        )
        return (score["gain"],)

    experiment = search(
        problem.space,
        evaluate,
        ledger=ledger,
        seed=problem.seed,
        family=family,
        selector=selector,
        baseline=problem.baseline,
        max_trials=problem.trials,
    )
    index = problem.gain_index
    best = experiment.best
    gain = 0.0
    # A favorable primary gain may not offset a failed hard constraint.
    if best and all(x >= 0 for x in best.scores[:index]):
        gain = max(0.0, best.scores[index] - problem.baseline[index])
    cost = ledger.usage["evaluations"] - before
    return {"gain": gain, "cost": float(cost), "utility": gain - cost * problem.cost_weight}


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
            or type(self.cost_weight) not in (int, float)
            or not math.isfinite(self.cost_weight)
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
        if (
            type(self.minimum_gain) not in (int, float)
            or not math.isfinite(self.minimum_gain)
            or self.minimum_gain < 0
        ):
            raise ValueError("invalid recursive threshold")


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
            float(self.levels[-1]["effect"]["mean"])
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
    Distinct workload identities are required at every split. The host remains
    responsible for ensuring that the IDs identify independent tasks.
    """
    collection = (*development, *held_out)
    if len({p.name for p in collection}) != len(collection):
        raise ValueError("recursive tasks must have unique, disjoint identities")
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
        minimum = train_cost * (policy.trials + 1) + policy.trials + 2 * test_cost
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
        ) -> list[dict[str, float]]:
            owner = account.child(digest(selector))
            return [evaluate_selector(selector, p, ledger=owner.child(p.name)) for p in cases]

        def score(selector: Configuration) -> tuple[float, ...]:
            return (fmean(r["utility"] for r in measure({**current, **selector}, train)),)

        baseline = score(current)
        space = selector_space()
        original = {k: current[k] for k in space}
        trial = search(
            space,
            score,
            ledger=account.child("candidates"),
            selector=prior.selector,
            seed=seed + depth,
            baseline=baseline,
            max_trials=policy.trials,
            exclude=[original],
        )
        best = trial.best
        if best is None or best.scores[0] <= baseline[0] + policy.minimum_gain:
            rejected = FrozenMap(
                {
                    "depth": depth,
                    "training": [p.name for p in train],
                    "baseline_utility": baseline[0],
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
        deltas = [b["utility"] - a["utility"] for a, b in zip(previous, revised, strict=True)]
        effect = paired_effect(deltas)
        accepted = effect.lower > policy.minimum_gain
        level = FrozenMap(
            {
                "depth": depth,
                "tasks": [p.name for p in test],
                "training": [p.name for p in train],
                "baseline_utility": baseline[0],
                "baseline": previous,
                "revision": revised,
                "candidates": [t.to_dict() for t in trial.trials],
                "original": original,
                "proposed": best.config,
                "effect": effect.to_dict(),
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
