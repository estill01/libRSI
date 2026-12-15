# Symbolic discovery and checked substitution

Run `python examples/symbolic_rewrite.py` after installation. The example fits
an unknown polynomial on nine development points. It asks Z3 whether any
real input falsifies the rewrite, uses the resulting procedures on 64 new
integer inputs, and alternates the measurement order six times.

On one Linux CPython 3.12 run this recovered `(x + 1)**2` from observations
of `x*x + 2*x + 1`. All 64 outputs agreed. The counts of arithmetic operations
were four and two. Median process CPU time per validation input was 38.8 µs
and 34.0 µs, including the procedure and resource ledger. A small local timing
difference does not establish a speedup on another workload. The example
returns a proposal without applying it.

## Inspect and check a rewrite

```python
from librsi.resources import Budget, Ledger
from librsi.symbolic import Certificate, Expression, verify

budget = Ledger(Budget(compute_units=500))
original = Expression("(x*x-1)/(x-1)")
candidate = original.simplify()
unchecked = verify(original, candidate, ledger=budget)
assert unchecked.status == "counterexample"
print(unchecked.counterexample)  # the original is undefined at x = 1

proof = verify(
    original, candidate, assumptions=("x > 1",),
    invariants=("value > 0",), ledger=budget,
)
replayed = Certificate.replay(proof.record, ledger=budget)
revision = replayed.replacement(ledger=budget)
assert revision.run({"x": 3}, ledger=budget)["value"] == 4
```

A host must supply the intended domain. Narrowing that domain changes the
contract. The replacement retains the checked preconditions, output
invariants and parent revision. Verification checks that the assumptions
have at least one model, both expressions are defined, the results agree and
the declared output conditions hold. The statuses are `verified`,
`counterexample`, `inconsistent` and `unknown`. A timeout or inconsistent
assumption set cannot qualify a change.

The bounded expression language supports finite literals, up to eight
declared variables, parentheses, unary signs, addition, subtraction,
multiplication, division and powers with literal exponents from zero through
eight. It uses the same bounded AST as executable procedures. Comparisons
are single predicates. The name `value` denotes the result in a postcondition.
`Expression.symbolic` is the corresponding SymPy object.
`expr.substitute(x=-2)` fixes a variable and shortens the signature.

The solver models arithmetic over exact reals with decimal literals interpreted
as rationals. Python execution still has rounding, finite range and magnitude
checks. Always measure the candidate on independent data in the actual
execution environment. Verify deployment constraints and obtain normal
application authorization before activation.

## Proof records and interoperability

`Certificate.record` is an ordinary immutable `Observation` referencing both
procedure snapshots. It contains the original source, conditions, SymPy and
Z3 versions, solver timeout, outcome, witness and SMT-LIB query. Save and
load it with `serialize_record` and `deserialize_record`. Replay reconstructs
the query from bounded terms and checks the full record. It never evaluates
stored solver commands. Requalify when a solver dependency changes.

The `smtlib` field can be checked with an external SMT solver. Lean export
replays the certificate and accepts unconditional polynomial identities
written with integer literals. Assumptions, invariants, decimal literals
and division are rejected. The guarded example above needs its original
domain, so use an unconditional rewrite for Lean.

```python
from pathlib import Path
from librsi.symbolic import Expression, verify

original = Expression("x**2 + 2*x + 1 + y - y", ("x", "y"))
proof = verify(original, original.simplify())
Path("Rewrite.lean").write_text(proof.lean(library="core"), encoding="utf-8")
```

Run `lean Rewrite.lean` with a standalone Lean 4 compiler. The core export
imports only `Init` and proves the identity for any `R : Type` with a
`Lean.Grind.CommRing R` instance. Lean 4.21.0 marks its `grind` tactic
experimental. The default `proof.lean()` targets the reals with Mathlib's
`ring` tactic. To check that version, write its output to `Rewrite.lean`
in a Mathlib project and run `lake env lean Rewrite.lean`.

Lean is optional. Export returns source code only. Passing `ledger=budget`
to `lean` charges the solver replay. Run the external compiler separately
and check its result before relying on the theorem. A tactic can fail even
for a valid identity.

To repeat the core compiler checks from the repository, set `LIBRSI_LEAN`
to the absolute path of a trusted standalone Lean 4 binary. Run
`python -m pytest -q tests/test_audit_symbolic_lean.py`. Without the variable,
the two compiler tests skip. With Lean 4.21.0 they checked the square above,
`x^0 - (-x)^2 = 1 - x*x` and `(-2)^3 + 1 = -7`. Each proof was also used at
`Int` and checked for unexpected axioms.
Changing the coefficient of `x` from two to three caused Lean to reject
the proof. These checks cover the core export only.

## Use the result in search

`proof.reduce_space(space)` fixes dimensions absent from the proved replacement
and all its conditions to one allowed value. Use it only if the expression
is the complete objective and there are no additional constraints or
objectives involving those dimensions. The method requires independent,
numeric dimensions and preserves the full input signature.

```python
from librsi.resources import Budget, Ledger
from librsi.search import Real, search
from librsi.symbolic import SymbolicRegression

search_result = search(
    {"x": Real(-8, 8)},
    lambda row: (5 - (row["x"] - 1.5)**2,),
    ledger=Ledger(Budget(evaluations=4)),
    strategy="polynomial",
    strategies={"polynomial": SymbolicRegression()},
    seed=37,
)
print(search_result.best)
```

The strategy uses only development observations of the first score. It fits
full-rank polynomial bases with scikit-learn, rationalizes coefficients and
evaluates the resulting executable program. It then differentiates with
SymPy and uses SciPy's bounded optimizer to choose the next actual trial.
Use `fit_polynomial` separately to inspect a development fit and its data root.
The maximum degree is six with at most 64 terms and 2,048 rows. An
unidentifiable or unrepresentable fit can return `None`. A fit measures
training error. It grants no evidence of generalization.
