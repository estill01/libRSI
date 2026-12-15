# Choosing a computational implementation

Reviewed on 2026-12-15 against the public source at `4102a5c` and the changes
described below. The review covers the ten base computational dependencies,
their use in `src/librsi` and custom implementations of the same kinds of work.
It excludes transport, storage, serialization, examples and benchmark-only
algorithms. It considers runtime imports, including literal `import_module`
calls, and operations built with the standard library. A dependency being
installed says little about where it runs.

## What a host can change

Choose the implementation per call or per investigation. A host supplies
trusted code. It remains responsible for its execution environment and any
additional external calls. The library controls how returned proposals enter
the investigation. The [contract tests](https://github.com/estill01/libRSI/blob/main/tests/test_audit_computation.py)
run offline.

| Distribution | Uses in the reviewed source | Host choice and invariant |
| --- | --- | --- |
| NumPy | `evaluators._fit`, `search.space.Real.grid`, `search.strategies.Quadratic` and a rank check in `symbolic.discovery` | Supply a `LinearSolver` for proxy fitting or use a `Strategy` with its own points. The built-in grid keeps its original endpoints. Polynomial rank is checked independently of the replacement fitter. |
| SciPy | `comparison.paired`, `experimental.statistics`, `search.strategies.Quadratic` and `symbolic.discovery.SymbolicRegression` | Choose a different strategy to replace bounded minimization. Student quantiles and power calculations belong to declared statistical methods. Changing a replayed method requires a new version. |
| scikit-learn | `symbolic.discovery.fit_polynomial` constructs polynomial features and fits linear coefficients | Pass a `LinearSolver` to this function or to `SymbolicRegression`. Degree, term count, rank, executable grammar and measured residual remain library checks. |
| SymPy | `symbolic.algebra.Expression` and `symbolic.discovery` construct expressions, propose simplifications and compute gradients | Supply `Expression.simplify(rewrite=...)` for a rewrite, or use another strategy for a surrogate. An `Expression` still uses SymPy for its exact representation. A host procedure can use a different representation. |
| z3-solver | `search.strategies.ConstraintStrategy` proposes integer points. `symbolic.verification` checks real arithmetic | Replace the proposer via `Strategy`. An alternative proof system can use a separately named `discovery.bounds.Scope` and `CheckedBound` checker for its own bounds. A built-in equivalence certificate still requires its recorded solver and replay. |
| NetworkX | No production import. The test compares search-space generations with NetworkX | Precompute graph candidates with any library. Supply their named dimensions or procedure stages through the host contract. Ordering, port checks and cycle rejection stay local. |
| jaz-lang | `reasoning.jaz.driver` runs the exploration loop | Replace `JAZBackend` via `ReasoningBackend`, `JAZProposer` via `Strategy`, or just the inference callback via `Model`. An external stage can replace a whole program. |
| DSPy | `reasoning.dspy.program` loads the prediction engine | `DSPyBackend`, `DSPyProposer` and a versioned procedure use those same three interfaces. The request, inputs and lineage survive a change of backend. |
| GEPA | `reasoning.dspy.optimization` runs reflective optimization | Use another `Strategy` in place of `GEPAProposer`, or supply a different reflection model and development evaluator. The engine always scores the issued point. Nested evaluations count separately. |
| Optuna | `search.strategies.Bayesian` reconstructs a TPE study from earlier trials | Choose another registered `Strategy` using the same `SearchContext`. Configuration validity, exclusions, charging and score validation belong to the coordinator. |

For example, a host can use SciPy's least-squares solver in place of either
built-in development fitter. A wrapper converts tuples to the solver's array
type and converts its answer back to Python numbers.

```python
import numpy as np
from scipy.linalg import lstsq

from librsi.fitting import Design, LinearSolver, Vector
from librsi.symbolic import fit_polynomial


def solve(matrix: Design, targets: Vector) -> Vector:
    coefficients, *_ = lstsq(np.asarray(matrix), np.asarray(targets))
    return tuple(map(float, coefficients))


solver = LinearSolver("lab-lstsq-v1", solve)
fit = fit_polynomial([{"x": 0}, {"x": 1}, {"x": 2}], [1, 3, 5], solver=solver)
assert fit is not None and fit.expression.evaluate({"x": 3}) == 7
assert fit.record.value["solver"] == solver.identity
```

Use the same `solver=` argument on `librsi.evaluators.develop_evaluator`.
The first column is one. Subsequent columns hold the selected signals in
sorted order, or polynomial monomials by degree and then variable order.
The callback sees immutable numeric development rows and targets. It returns
one finite coefficient per column. A fit consumes the usual charge before
dispatch. A bad answer stops that fit before validation or qualification.
The solver identity appears in the proxy name and development exposure, or
in the optional field on the polynomial observation. Omitting the argument
retains the centered NumPy or scikit-learn fit and the existing record shape.

When binding a qualified custom fit to a [calibrated
evaluator](experimental-design.md), preserve the report's `solver_identity`.
The development seal binds that identity to the plan, references and incumbent.
The registered fitting exposure must agree. An older custom fit without that
binding needs a new, independently qualified report. A proxy can guide search
during development. Final application scoring still uses the direct evaluator.

`fit_scorer` and `ScorerPreparation` in `librsi.sessions.studies` accept the same `solver=`
argument. Reopen a saved preparation with the same versioned solver identity.
A restart restores the registered fit without invoking the solver again.
Revise that identity whenever the solver implementation or settings change.

A rewrite has a simpler interface. For example,
`expression.simplify(rewrite=lambda source, names: names[0] + " + 1")` supplies
one proposal using the first declared variable. The library parses it against
the original signature and compares operation counts. For `(x*x-1)/(x-1)`,
the proposed `x + 1` changes the domain at 1. Independent verification rejects
that unconditional replacement.

For search, register a new versioned name in
`search(..., strategies={"policy-v2": method}, strategy="policy-v2")`.
Include solver and model revisions in the strategy or problem identity when
they affect the result. Checkpoints record names, input identities and
observations. They cannot identify a changed Python callback left under an
old name. For a whole executable stage use a dependency-pinned
[procedure and environment](computational-procedures.md). The declared
inputs, capabilities and output checks still apply.

## Decisions on custom algorithms

The table groups related implementations by the calculation being reviewed.
A comparison marked **measured** has a concrete numerical or behavioral
check. Other entries give the design reason for the choice. Those decisions
do not establish comparative accuracy on other workloads.

| Local calculation | Mature alternative and decision |
| --- | --- |
| `comparison.paired._legacy_multiplier`, `comparison.statistics.mean_interval` | **Measured.** SciPy supplies version 2 Student quantiles. Keep the version 1 inversion for byte-identical archived records. The independent interval matches `scipy.stats.sem` on a nonconstant sample and retains its caller-specified multiplier and single-sample rule. |
| `comparison.paired._interval`, `experimental.statistics`, `sessions._estimation.Estimator` | **Measured for the quantile.** NumPy's inverted-CDF quantile matches the declared p95. Keep integer ranks, paired clusters, the seeded whole-cluster bootstrap and bounded Hoeffding intervals. SciPy's default bootstrap uses different interval and resampling conventions. Use SciPy noncentral distributions for power and integer bisection for the smallest admissible sample. |
| `experimental.design.BayesianDesign`, `epistemics.LinearEvidenceAggregator` | **Measured for entropy.** The binary information gain agrees with `scipy.stats.entropy`. Keep the two-outcome formula, cost ranking and one-use evidence families. Belief updates use declared relationship weights and thresholds. Supply an `EvidenceAggregator` to change that policy. |
| `evaluators` and `symbolic.discovery` | **Measured.** Standard-library linear regression can replace NumPy on a one-signal study. A SciPy solver receives the same cross-term basis as scikit-learn and produces the same rationalized expression on nine development rows. Keep separate calibration, nuisance checks and independent qualification. |
| `sessions.forecast._fit` and `discovery.ceilings` | **Measured.** The fixed-rate exponential fit agrees with SciPy nonnegative least squares on a known curve. Keep the scalar projection and finite rate grid. They avoid starting-point sensitivity of a nonlinear fit and explicitly withhold an ultimate level at a bound. Retain chronological validation. |
| `search.records.pareto`, `discovery.economics._frontier` | **Measured for scores.** Optuna's nondominated trials agree on six points including duplicate maxima. Keep trial order, tied alternatives and operation without a live study. Economic frontiers also need eligibility, conversion and preference checks. |
| `search.space.Space`, `discovery._architecture.Graph`, `discovery.tracing.Trace`, `exchange.portable._language` | **Measured for search.** Use standard-library `graphlib.TopologicalSorter` for dependency order. NetworkX agrees on ready generations. Preserve sorted names within each search generation, validation of unknown parents and canonical types. See the timing check below. |
| `search.strategies`, `search.portfolio`, `strategy_memory`, `contextual`, `recursion` | Use Optuna for TPE and SciPy for bounded minimization. Retain seeded conditional grid, crossover, local and hybrid proposals for exact ask/tell replay, pending exclusions and previously measured trials. A TPE study alone does not account for recursive costs or shared task support. Use another strategy to compare those decisions empirically. |
| `resources.allocation`, `sessions.policies`, `discovery.economics`, `discovery.preferences` | SciPy linear programming would require one fully specified scalar utility. Keep discrete affordability, horizon and risk constraints, explicit preference questions and abstention when units cannot be converted. Exact decimal invoice arithmetic stays outside optimization. |
| `components`, `discovery.diagnosis`, `discovery.invention`, `lifecycle.components` | Use bounded standard-library combinations and matched interventions. A generic scikit-learn feature ranking cannot supply a measured intervention, a missing joint cell or a causal contrast. Keep unsupported interactions explicit. |
| `discovery._routing_policy.learn_router`, `exchange.conditions._fit`, `autonomous.adaptation` | A scikit-learn decision stump or nearest-neighbor model is a possible challenger. Keep the finite rule search and contextual support checks. The router charges split and dispatch costs, scores a fallback on missing features and checks that features were available at decision time. |
| `discovery._policy._clusters`, `discovery._principles._components` | NetworkX connected components could compute the partition. Retain streaming union and path compression over normalized evidence identities. Shared marks need one representative each and avoid materializing all pairwise edges. Family names and source identifiers have separate meanings. |
| `discovery.retrieval`, `discovery.knowledge`, `discovery.library`, `discovery.understand._signals` | A scikit-learn text vectorizer could supply similarity via `semantic_similarity`. Preserve explicit token and shape overlap, exact dependency filtering, source links and inspectable static signals for callers without a trained corpus. |
| `discovery.calibration`, `discovery.source_value`, `exchange.scoring`, `exchange.recipient` | Compare probabilistic forecasts against observed outcomes and measured recipient utility. A generic scikit-learn calibration curve cannot establish temporal separation, matching, attributable cost or independent support. Retain those checks alongside the score. |
| `representations.expressions`, `symbolic.algebra`, `symbolic.verification`, `discovery.bounds` | Use SymPy for algebra and Z3 for bounded equivalence checks. Retain the restricted arithmetic parser, exact decimal checks, denominator guards and explicit checker identities. Generic algebraic simplification can erase undefined points. |
| `reasoning.jaz`, `reasoning.dspy`, `representations.procedure` | Use the installed JAZ, DSPy and GEPA engines for exploration, prediction and optimization. Keep typed commands, grants, accounting and replay under host control. The same scoring test swaps the three program proposers, three library strategies and a local strategy. |

## Bounded ordering check

On Linux x86-64 with CPython 3.12.14, constructing a 512-node chain used
131,328 pending-node checks in the old traversal. The sorter inserts 512
nodes and 511 edges, then consumes each ready node once. Five samples of
two constructions each gave the following median milliseconds per call.
All six configuration roots agreed. This is a local measurement of
construction only. It gives no bound on enumerating a parameter grid.

| Dimensions | Independent before | Independent after | Chain before | Chain after |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 0.039 | 0.012 | 0.746 | 0.359 |
| 128 | 0.145 | 0.044 | 8.807 | 1.466 |
| 512 | 0.641 | 0.189 | 127.718 | 5.703 |

To repeat, run the following against each source tree. The earlier tree is
`4102a5c`. Keep imports and fixture creation outside the timed call.

```python
from statistics import median
from timeit import repeat

from librsi.search import Choice, Space

for n in (32, 128, 512):
    for depth in (1, n):
        dims = {
            f"x{i}": Choice((0,), when={f"x{i-1}": 0} if i % depth else {})
            for i in reversed(range(n))
        }
        samples = repeat(lambda: Space(dims), number=2, repeat=5)
        print(n, depth, Space(dims).root[:12], round(median(samples) * 500, 3))
```

The [focused tests](https://github.com/estill01/libRSI/blob/main/tests/test_audit_computation.py) check substitution
and reference calculations. The [paired interval regression](https://github.com/estill01/libRSI/blob/main/tests/test_paired_comparison.py)
separately checks historical Student replay. Run them against a checkout with
the computational dependencies installed.

```bash
PYTHONPATH=src LITELLM_LOCAL_MODEL_COST_MAP=True python -m pytest -q \
  tests/test_audit_computation.py \
  tests/test_paired_comparison.py::test_student_v1_preserves_old_bytes_while_scipy_has_matching_inference
```
