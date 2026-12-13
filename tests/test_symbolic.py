"""Formal checks must retain executable domain guards and independent qualification."""

from dataclasses import replace

import pytest

from librsi import Observation, deserialize_record, serialize_record
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.search import Choice, Integer, Real, SearchContext, Space, search
from librsi.symbolic import (
    Certificate,
    Expression,
    SymbolicRegression,
    fit_polynomial,
    verify,
)


def test_algebraic_reduction_replays_and_executes_a_compatible_revision():
    import sympy
    import z3

    ledger = Ledger(Budget())
    original = Expression("x**2 + 2*x + 1 + y - y", ("x", "y"))
    proposed = original.simplify()
    assert isinstance(proposed.symbolic, sympy.Expr)
    assert proposed.operations < original.operations
    assert proposed.root != original.root
    assert proposed.substitute(x=-2).evaluate({"y": 1}) == 1
    assert Expression("x**2").substitute(x=-2).evaluate({}) == 4
    proof = verify(original, proposed, ledger=ledger, timeout_ms=1000)
    assert proof.status == "verified"
    assert proof.dependencies["timeout_ms"] == 1000
    solver = z3.Solver()
    solver.from_string(proof.smtlib)
    assert solver.check() == z3.unsat
    assert "theorem librsi_equivalence (v_x v_y : ℝ)" in proof.lean()
    saved = deserialize_record(serialize_record(proof.record))
    assert Certificate.replay(saved, ledger=ledger) == proof
    procedure = proof.replacement(ledger=ledger)
    assert procedure.snapshot == saved.target_snapshot
    assert procedure.parent == original.procedure().root
    for x in (-32, 0, 13):
        inputs = {"x": x, "y": 84}
        before = original.procedure().run(inputs, ledger=ledger)
        after = procedure.run(inputs, ledger=ledger)
        assert after == before == {"value": (x + 1) ** 2}
    reduced = proof.reduce_space(Space({"x": Integer(0, 5), "y": Real(4, 8)}))
    assert len(list(reduced.grid())) == 6
    assert reduced["y"] == Choice((4.0,))
    assert ledger.usage["compute_units"] > 0


def test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality():
    original = Expression("(x*x-1)/(x-1)")
    proposed = original.simplify()
    assert proposed.source == "x + 1"
    missing_guard = verify(original, proposed)
    assert missing_guard.status == "counterexample"
    assert float(missing_guard.counterexample["x"]) == 1
    with pytest.raises(ValueError, match="verified"):
        missing_guard.replacement()
    invalid = verify(original, proposed, assumptions=("x > 1", "x < 0"))
    assert invalid.status == "inconsistent"
    with pytest.raises(ValueError, match="verified"):
        invalid.reduce_space(Space({"x": Real(-1, 2)}))
    assert (
        verify(original, proposed, assumptions=("x != 1",), invariants=("value > 0",)).status
        == "counterexample"
    )
    proof = verify(original, proposed, assumptions=("x > 1",), invariants=("value > 0",))
    assert proof.status == "verified"
    with pytest.raises(ValueError, match="unconditional"):
        proof.lean()
    with pytest.raises(ValueError, match="precondition"):
        proof.replacement().run({"x": 1}, ledger=Ledger(Budget()))
    assert proof.replacement().run({"x": 2}, ledger=Ledger(Budget()))["value"] == 3
    assert verify(Expression("x**0"), Expression("1")).status == "verified"
    assert "ring" in verify(Expression("+x--x"), Expression("2*x")).lean()
    assert verify(Expression("x+1"), Expression("x")).status == "counterexample"
    with pytest.raises(ValueError, match="integer polynomials"):
        verify(Expression("x / 2"), Expression("0.5 * x")).lean()


def test_tampered_certificates_never_authorize_a_rewrite():
    e = Expression("x")
    real = verify(e, e)
    with pytest.raises(ValueError, match="requalify"):
        replace(real, after=Expression("x + 3")).replacement()
    with pytest.raises(ValueError, match="requalify"):
        replace(real, smtlib="invalid").replacement()
    with pytest.raises(ValueError, match="symbolic verification"):
        Certificate.replay(Observation(kind="other", value=None))
    with pytest.raises(ValueError, match="signature"):
        real.reduce_space(Space({"y": Real(0, 1)}))
    with pytest.raises(ValueError, match="independent numeric"):
        real.reduce_space(Space({"x": [1, 2]}))
    with pytest.raises(ValueError, match="signature"):
        verify(e, Expression("y", ("y",)))
    with pytest.raises(ValueError, match="comparison"):
        verify(e, e, assumptions=("0 <= x <= 1",))
    with pytest.raises(ValueError, match="timeout"):
        verify(e, e, timeout_ms=0)
    with pytest.raises(ValueError, match="32"):
        verify(e, e, invariants=["value>=0"] * 33)
    with pytest.raises(BudgetExceeded):
        verify(e, e, ledger=Ledger(Budget(compute_units=0)))


@pytest.mark.parametrize(
    "source",
    (
        "x.__class__",
        "open('f')",
        "t",
        "True",
        "1e333",
        "1/0",
        "x % 3",
        "x**-1",
        "x**x",
        "x**9",
        "(x**8)**2",
        "(x+x+x)**8",
        "1" * 40,
    ),
)
def test_restricted_expression_language_rejects_unknown_unbounded_or_undefined_terms(source):
    with pytest.raises(ValueError):
        Expression(source)


def test_closed_signatures_and_bounded_simplification():
    for names in (("x", "x"), ("value",), ("bad.name",), "x", ("for",)):
        with pytest.raises(ValueError, match="input names"):
            Expression("x", names)
    with pytest.raises(ValueError, match="signature"):
        Expression("x").evaluate({})
    with pytest.raises(ValueError, match="unknown"):
        Expression("x").substitute(y=2)
    # A mathematically simpler power outside the executable grammar stays unselected.
    original = Expression("x**8*x**8")
    assert original.simplify() == original


def test_fit_discovers_cross_terms_and_preserves_development_provenance():
    rows = [{"x": i, "y": j} for i in range(3) for j in range(3)]
    targets = [row["x"] * row["y"] - row["y"] / 2 + 2 for row in rows]
    fit = fit_polynomial(rows, targets)
    assert fit.degree == 2
    assert fit.development_rmse == 0
    assert fit.expression.evaluate({"x": 11, "y": -5}) == -50.5
    assert fit.record.value["data_root"] == fit.data_root
    assert fit.record.target_snapshot == fit.expression.procedure().snapshot
    assert verify(fit.expression, Expression("x*y-y/2+2", ("x", "y"))).status == "verified"
    other = fit_polynomial(rows, [v + 1 for v in targets])
    assert other.data_root != fit.data_root
    assert fit_polynomial(rows, targets, max_degree=1).development_rmse > 0
    assert fit_polynomial(rows[:2], targets[:2]) is None
    assert fit_polynomial([{"x": 1}] * 4, [1] * 4) is None
    with pytest.raises(ValueError, match="matching"):
        fit_polynomial(rows, [1])
    with pytest.raises(ValueError, match="consistent"):
        fit_polynomial([{"x": 1}, {"y": 2}], [1, 2])
    with pytest.raises(ValueError, match="tolerance"):
        fit_polynomial(rows, targets, tolerance=-1)
    with pytest.raises(BudgetExceeded):
        fit_polynomial(rows, targets, ledger=Ledger(Budget(compute_units=1)))


@pytest.mark.parametrize("dim, optimum", [(Real(-8, 8), 1.5), (Integer(-8, 8), 2)])
def test_symbolic_surrogate_optimizes_actual_observations_on_a_bounded_ledger(dim, optimum):
    ledger = Ledger(Budget(evaluations=4))
    result = search(
        Space({"x": dim}),
        lambda c: (5 - (c["x"] - optimum) ** 2,),
        ledger=ledger,
        strategies={"algebra": SymbolicRegression()},
        strategy="algebra",
        seed=37,
    )
    assert result.best.config["x"] == pytest.approx(optimum)
    assert ledger.usage["evaluations"] == 4
    assert ledger.usage["compute_units"] > 0
    unsupported = SearchContext(Space({"x": ["a", "b"]}), (), 0, ledger, 1)
    assert SymbolicRegression().propose(unsupported) is None
    with pytest.raises(ValueError, match="degree"):
        SymbolicRegression(max_degree=0)
