"""Learn compact polynomial hypotheses and use them as development surrogates."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations_with_replacement
from typing import Any

from ..fitting import LinearSolver
from ..identity import FrozenMap, digest
from ..records import Observation
from ..resources import Ledger
from ..search import Integer, Real, SearchContext
from .algebra import Expression, _number, _variables


@dataclass(frozen=True)
class PolynomialFit:
    expression: Expression
    degree: int
    development_rmse: float
    data_root: str
    solver_id: str | None = field(default=None, kw_only=True)

    @property
    def record(self) -> Observation:
        return Observation(
            kind="symbolic.development-fit.v1",
            target_snapshot=self.expression.procedure().snapshot,
            value={
                "degree": self.degree,
                "development_rmse": self.development_rmse,
                "data_root": self.data_root,
                **({"solver": self.solver_id} if self.solver_id is not None else {}),
            },
        )


def _coefficients(
    rows: list[list[int | float]],
    targets: list[int | float],
    degree: int,
    count: int,
    solver: LinearSolver | None,
) -> tuple[Sequence[float], Sequence[Sequence[int]]] | None:
    if solver is None:
        from sklearn.linear_model import LinearRegression  # type: ignore[import-untyped]
        from sklearn.preprocessing import PolynomialFeatures  # type: ignore[import-untyped]

        basis = PolynomialFeatures(degree)
        model = LinearRegression(fit_intercept=False).fit(basis.fit_transform(rows), targets)
        return None if model.rank_ < count else (model.coef_, basis.powers_)

    import numpy as np

    # Enumerate the same bounded basis without requiring a scikit-learn adapter.
    # The solver cannot waive identifiability or choose extra terms.
    columns = range(len(rows[0]))
    terms = tuple(
        term
        for power in range(degree + 1)
        for term in combinations_with_replacement(columns, power)
    )
    design = tuple(
        tuple(math.prod((float(row[i]) for i in term), start=1.0) for term in terms) for row in rows
    )
    if np.linalg.matrix_rank(design) < count:
        return None
    coefficients = solver.coefficients(design, tuple(map(float, targets)))
    return coefficients, tuple(tuple(term.count(i) for i in columns) for term in terms)


def fit_polynomial(
    inputs: Sequence[Mapping[str, float]],
    outputs: Sequence[float],
    *,
    max_degree: int = 3,
    tolerance: float = 1e-8,
    ledger: Ledger | None = None,
    solver: LinearSolver | None = None,
) -> PolynomialFit | None:
    """Fit rationalized full-rank polynomial models, trying simpler models first.

    Return None when no identifiable, executable model can be fitted. The reported
    error is measured on development rows by running the generated expression.
    A custom solver receives a constant followed by monomials in increasing
    degree and then lexicographic order over the sorted input names.
    """
    import sympy as sp  # type: ignore[import-untyped]

    if solver is not None and not isinstance(solver, LinearSolver):
        raise TypeError("supply a LinearSolver")
    if type(max_degree) is not int or not 1 <= max_degree <= 6 or _number(tolerance) < 0:
        raise ValueError("expected degree 1..6 and nonnegative error tolerance")
    if not 2 <= len(inputs) == len(outputs) <= 2048:
        raise ValueError("expected 2..2048 matching development rows")
    names = _variables(tuple(sorted(inputs[0])))
    if not names or any(row.keys() != set(names) for row in inputs):
        raise ValueError("development rows require one consistent numeric signature")
    rows = [[_number(row[k]) for k in names] for row in inputs]
    targets = [_number(v) for v in outputs]
    roots = digest({"variables": names, "rows": rows, "targets": targets})
    terms = [sp.Symbol(k, real=True) for k in names]
    best: PolynomialFit | None = None
    for degree in range(1, max_degree + 1):
        count = math.comb(len(names) + degree, degree)
        if count > min(len(rows), 64):
            break
        if ledger is not None:
            ledger.child("symbolic-fit").charge(compute_units=count * len(rows))
        solution = _coefficients(rows, targets, degree, count, solver)
        if solution is None:
            break
        coefficients, exponents = solution
        equation = sum(
            sp.Rational(Fraction(float(coef)).limit_denominator(1_000_000))
            * math.prod(x ** int(power) for x, power in zip(terms, powers, strict=True))
            for coef, powers in zip(coefficients, exponents, strict=True)
        )
        try:
            expression = Expression(str(equation), names).simplify()
            rmse = math.hypot(
                *(
                    expression.evaluate(row) - actual
                    for row, actual in zip(inputs, targets, strict=True)
                )
            ) / math.sqrt(len(inputs))
        except ValueError:
            # Large bases can exceed the bounded procedure language.
            continue
        if best is None or rmse < best.development_rmse:
            best = PolynomialFit(
                expression, degree, rmse, roots, solver_id=solver.identity if solver else None
            )
        if rmse <= tolerance:
            break
    if ledger is not None:
        ledger.check()
    return best


@dataclass(frozen=True)
class SymbolicRegression:
    """A search Strategy maximizing a learned polynomial of the primary score."""

    max_degree: int = 3
    solver: LinearSolver | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        if self.solver is not None and not isinstance(self.solver, LinearSolver):
            raise TypeError("supply a LinearSolver")
        if type(self.max_degree) is not int or not 1 <= self.max_degree <= 6:
            raise ValueError("expected a degree from 1 to 6")

    def propose(self, context: SearchContext) -> Mapping[str, Any] | None:
        import sympy as sp
        from scipy.optimize import minimize  # type: ignore[import-untyped]

        space = context.space
        dims = [d for d in space.values() if isinstance(d, Integer | Real) and not d.when]
        if len(dims) != len(space) or len(space) > 8:
            return None
        rows = [trial for trial in context.trials if trial.config.keys() == space.keys()][-2048:]
        if context.attempt or len(rows) < len(space) + 2:
            return space.sample(context.seed)
        fit = fit_polynomial(
            [t.config for t in rows],
            [t.scores[0] for t in rows],
            max_degree=self.max_degree,
            ledger=context.ledger,
            solver=self.solver,
        )
        if fit is None:
            return space.sample(context.seed)
        expr = fit.expression
        try:
            gradient = [
                Expression(str(sp.diff(expr.symbolic, sp.Symbol(name, real=True))), expr.variables)
                for name in space
            ]
        except ValueError:
            # A derivative may exceed the limits even when the surrogate fits.
            return None
        subledger = context.ledger.child("symbolic-optimize")

        def objective(point: Any) -> tuple[float, list[float]]:
            subledger.charge(compute_units=len(dims) + 1)
            values = dict(zip(space, map(float, point), strict=True))
            return -expr.evaluate(values), [-item.evaluate(values) for item in gradient]

        best = max(rows, key=lambda trial: trial.scores)
        proposal = minimize(
            objective,
            [best.config[name] for name in space],
            method="L-BFGS-B",
            jac=True,
            bounds=[(d.low, d.high) for d in dims],
            options={"maxiter": 32, "maxfun": 128},
        )
        if not proposal.success:
            return None
        return FrozenMap(
            {
                name: round(float(value)) if isinstance(dim, Integer) else float(value)
                for (name, dim), value in zip(space.items(), proposal.x, strict=True)
            }
        )
