"""Interchangeable, observation-driven proposers. No optimizer runs the evaluator."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from random import Random
from typing import Any

from ..identity import FrozenMap, digest
from .records import SearchContext, Strategy
from .space import Choice, Integer, Real, Space


class Grid:
    def __init__(self, *, exhaustive: bool = False):
        self.exhaustive = exhaustive

    def propose(self, context: SearchContext) -> FrozenMap | None:
        seen = {digest(point) for point in context.seen}
        return self.first_eligible(context, lambda point: digest(point) not in seen)

    def first_eligible(
        self, context: SearchContext, eligible: Callable[[FrozenMap], bool]
    ) -> FrozenMap | None:
        if self.exhaustive and any(isinstance(dim, Real) for dim in context.space.values()):
            raise ValueError("continuous spaces require a finite grid instead of exhaustion")
        for point in context.space.grid():
            context.ledger.check()
            if eligible(point):
                return point
        return None


class OrderedProbe:
    """Compare both ends of a single ranked choice, then follow the better end.

    Register explicitly. Only the ordering and ordinary observed scores are
    available. The first end wins ties. Use sequential proposals to observe
    both endpoints before deciding on a direction.
    """

    def propose(self, context: SearchContext) -> FrozenMap | None:
        seen = {digest(item) for item in context.seen}
        return self.first_eligible(context, lambda point: digest(point) not in seen)

    def first_eligible(
        self, context: SearchContext, eligible: Callable[[FrozenMap], bool]
    ) -> FrozenMap | None:
        if len(context.space) != 1:
            raise ValueError("ordered probing requires a single Choice")
        key, dim = next(iter(context.space.items()))
        if not isinstance(dim, Choice):
            raise ValueError("ordered probing requires a single Choice")
        excluded = {digest(item) for item in context.excluded}
        scores = {digest(trial.config): trial.scores for trial in context.trials}

        def probe(reverse: bool) -> tuple[tuple[float, ...] | None, FrozenMap | None]:
            endpoint = None
            for value in reversed(dim.values) if reverse else iter(dim.values):
                context.ledger.check()
                config = FrozenMap({key: value})
                identity = digest(config)
                if identity in excluded:
                    continue
                if identity in scores:
                    if endpoint is None:
                        endpoint = scores[identity]
                elif eligible(config):
                    return endpoint, config
            return endpoint, None

        first, left = probe(False)
        if first is None or left is None:
            return left
        last, right = probe(True)
        return right if last is None or last > first else left


class RandomSearch:
    def propose(self, context: SearchContext) -> Mapping[str, Any]:
        return context.space.sample(context.seed)


def _cross(
    space: Space, left: Mapping[str, Any], right: Mapping[str, Any], rng: Random, mutation: float
) -> dict[str, Any]:
    child: dict[str, Any] = {}
    for k, d in space.items():
        if not d.active(child):
            continue
        parent = rng.choice((left, right))
        child[k] = d.draw(rng) if k not in parent or rng.random() < mutation else parent[k]
    return child


class Evolution:
    """Tournament selection, uniform crossover and expected one mutation per child."""

    def propose(self, context: SearchContext) -> Mapping[str, Any]:
        rng = Random(context.seed)
        if len(context.trials) < 2:
            return context.space.sample(context.seed)

        def parent() -> FrozenMap:
            return max(rng.choices(context.trials, k=3), key=lambda t: t.scores).config

        return _cross(context.space, parent(), parent(), rng, min(0.4, 1 / len(context.space)))


class Local:
    """Coordinate search over the incumbent, shrinking on stalled progress."""

    def propose(self, context: SearchContext) -> Mapping[str, Any]:
        rng = Random(context.seed)
        best = context.best
        if best is None:
            return context.space.sample(context.seed)
        name = rng.choice(tuple(best.config))
        stalled = len(context.trials) - context.trials.index(best) - 1
        fraction = 0.25 * (0.5 ** min(20, (stalled + context.attempt) // (2 * len(context.space))))
        point: dict[str, Any] = {}
        for key, dim in context.space.items():
            if not dim.active(point):
                continue
            if key not in best.config or key == name and isinstance(dim, Choice):
                point[key] = dim.draw(rng)
            elif key == name and isinstance(dim, Integer | Real):
                step = (dim.high - dim.low) * fraction
                move = max(1, round(step)) if isinstance(dim, Integer) else step
                point[key] = min(
                    dim.high, max(dim.low, best.config[key] + rng.choice((-1, 1)) * move)
                )
            else:
                point[key] = best.config[key]
        return point


class Bayesian:
    """Reconstruct an Optuna TPE study from cross-method development observations."""

    def propose(self, context: SearchContext) -> Mapping[str, Any]:
        import optuna
        from optuna.distributions import CategoricalDistribution, FloatDistribution, IntDistribution

        study = optuna.create_study(
            sampler=optuna.samplers.TPESampler(seed=context.seed % (2**32), n_startup_trials=3),
            directions=["maximize"] * (len(context.trials[0].scores) if context.trials else 1),
            study_name=f"development-{context.seed}",
        )
        distributions: dict[str, Any] = {}
        for name, dim in context.space.items():
            if isinstance(dim, Integer):
                distributions[name] = IntDistribution(dim.low, dim.high)
            elif isinstance(dim, Real):
                distributions[name] = FloatDistribution(dim.low, dim.high)
            elif isinstance(dim, Choice):
                distributions[name] = CategoricalDistribution(
                    tuple(digest(item) for item in dim.values)
                )
        for trial in context.trials:
            study.add_trial(
                optuna.trial.create_trial(
                    values=trial.scores,
                    params={
                        k: digest(v) if isinstance(context.space[k], Choice) else v
                        for k, v in trial.config.items()
                    },
                    distributions={k: distributions[k] for k in trial.config},
                )
            )
        proposal = study.ask()
        point: dict[str, Any] = {}
        for key, dim in context.space.items():
            if not dim.active(point):
                continue
            if isinstance(dim, Integer):
                point[key] = proposal.suggest_int(key, dim.low, dim.high)
            elif isinstance(dim, Real):
                point[key] = proposal.suggest_float(key, dim.low, dim.high)
            elif isinstance(dim, Choice):
                lookup = {digest(value): value for value in dim.values}
                point[key] = lookup[proposal.suggest_categorical(key, tuple(lookup))]
        return point


class Quadratic:
    """Fit a separable quadratic surrogate and minimize its negative with SciPy."""

    def propose(self, context: SearchContext) -> Mapping[str, Any] | None:
        import numpy as np
        from scipy.optimize import minimize  # type: ignore[import-untyped]

        dims = [d for d in context.space.values() if isinstance(d, Real | Integer) and not d.when]
        if len(dims) != len(context.space):
            return None
        low = np.array([d.low for d in dims], dtype=float)
        span = np.array([d.high - d.low for d in dims], dtype=float)
        rows = [t for t in context.trials if len(t.config) == len(dims)]
        n = len(dims)
        point = np.full(n, 0.5)
        if len(rows) + context.attempt < 2 * n + 1:
            index = len(rows) + context.attempt
            if index:
                point[(index - 1) // 2] = float(index % 2)
        elif len(rows) >= 2 * n + 1 and context.attempt == 0:
            x = (np.array([[t.config[k] for k in context.space] for t in rows]) - low) / np.maximum(
                span, 1e-300
            )
            design = np.column_stack((np.ones(len(rows)), x, x * x))
            # Skip a tied leading feasibility indicator before fitting the
            # first score that actually discriminates among observations.
            columns = zip(*(t.scores for t in rows), strict=True)
            response = next(
                (col for col in columns if len(set(col)) > 1), tuple(t.scores[0] for t in rows)
            )
            coef = np.linalg.lstsq(design, response, rcond=None)[0]
            optimum = minimize(
                lambda y: -(y @ coef[1 : n + 1] + (y * y) @ coef[n + 1 :]),
                point,
                method="L-BFGS-B",
                bounds=[(0, 1)] * n,
            )
            point = optimum.x
        else:
            return context.space.sample(context.seed)
        result = {}
        for key, dim, value in zip(context.space, dims, low + span * point, strict=True):
            clipped = min(dim.high, max(dim.low, float(value)))
            result[key] = round(clipped) if isinstance(dim, Integer) else clipped
        return result


@dataclass(frozen=True)
class ConstraintStrategy:
    """Enumerate satisfying bounded integer models with an optional Z3 predicate."""

    predicate: Callable[[Mapping[str, Any]], Any] | None = None
    max_models: int = 32

    def __post_init__(self) -> None:
        if type(self.max_models) is not int or self.max_models < 1:
            raise ValueError("max_models must be a positive integer")

    def propose(self, context: SearchContext) -> Mapping[str, Any] | None:
        return self.first_eligible(context, lambda _: True)

    def first_eligible(
        self, context: SearchContext, eligible: Callable[[FrozenMap], bool]
    ) -> FrozenMap | None:
        """Try distinct satisfying models against the host filter in one solver session."""
        context.ledger.check()
        import z3  # type: ignore[import-untyped]

        if context.attempt >= self.max_models or any(
            not isinstance(d, Integer) or d.when for d in context.space.values()
        ):
            return None
        environment = z3.Context()
        solver = z3.Solver(ctx=environment)
        solver.set(timeout=2000)
        variables = {k: z3.Int(k, ctx=environment) for k in context.space}
        for key, d in context.space.items():
            assert isinstance(d, Integer)
            solver.add(variables[key] >= d.low, variables[key] <= d.high)
        if self.predicate is not None:
            solver.add(self.predicate(variables))
        for previous in context.seen:
            if previous.keys() == variables.keys() and all(
                type(v) is int for v in previous.values()
            ):
                solver.add(z3.Or(*(variables[k] != v for k, v in previous.items())))
        for i in range(self.max_models):
            context.ledger.check()
            remaining = context.ledger.remaining_seconds
            if remaining is not None and remaining < 2:
                # A solver timeout of zero disables the timeout entirely.
                solver.set(timeout=max(1, int(1000 * remaining)))
            status = solver.check()
            context.ledger.check()
            if status == z3.unknown:
                raise RuntimeError(f"constraint search unresolved: {solver.reason_unknown()}")
            if status == z3.unsat:
                return None
            model = solver.model()
            solution = FrozenMap({k: model[var].as_long() for k, var in variables.items()})
            if i >= context.attempt and eligible(solution):
                context.ledger.check()
                return solution
            context.ledger.check()
            solver.add(z3.Or(*(variables[k] != v for k, v in solution.items())))
        return None


BUILTINS: dict[str, Strategy] = {
    "grid": Grid(),
    "exhaustive": Grid(exhaustive=True),
    "random": RandomSearch(),
    "evolution": Evolution(),
    "local": Local(),
    "bayesian": Bayesian(),
    "scipy": Quadratic(),
    "constraint": ConstraintStrategy(),
}
