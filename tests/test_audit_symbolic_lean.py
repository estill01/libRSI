"""Check the exported statement and optionally submit it to a standalone Lean compiler."""

import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.symbolic import Certificate, Expression, verify


def _square() -> Certificate:
    original = Expression("x**2 + 2*x + 1 + y - y", ("x", "y"))
    return verify(original, original.simplify())


def test_lean_export_preserves_the_checked_ast_and_charges_replay():
    proof = verify(Expression("+x + 0 # by sorry"), Expression("x"))
    ledger = Ledger(Budget(compute_units=3))
    assert proof.lean(ledger=ledger) == (
        "import Mathlib\n\n"
        "theorem librsi_equivalence (v_x : ℝ) : (((v_x) + 0) : ℝ) = v_x := by\n"
        "  ring\n"
    )
    assert ledger.usage["compute_units"] == 3
    with pytest.raises(BudgetExceeded):
        proof.lean(library="core", ledger=ledger)
    assert proof.lean(library="core") == (
        "import Init\n\n"
        "theorem librsi_equivalence {R : Type} [Lean.Grind.CommRing R] (v_x : R)"
        " : (((v_x) + 0) : R) = v_x := by\n"
        "  grind [Lean.Grind.Semiring.pow_zero, Lean.Grind.Semiring.pow_one]\n"
    )
    with pytest.raises(ValueError, match="Lean library"):
        proof.lean(library="custom")  # type: ignore[arg-type]


def test_lean_export_rejects_forged_proofs_and_a_counterexample_with_a_witness():
    proof = _square()
    wrong = Expression("x**2 + 3*x + 1 + y - y", ("x", "y"))
    disproved = verify(wrong, proof.after)
    assert disproved.status == "counterexample"
    witness = {key: float(value) for key, value in disproved.counterexample.items()}
    assert wrong.evaluate(witness) != proof.after.evaluate(witness)
    with pytest.raises(ValueError, match="verified"):
        disproved.lean(library="core")
    with pytest.raises(ValueError, match="requalify"):
        replace(proof, before=wrong).lean(library="core")
    with pytest.raises(ValueError, match="requalify"):
        replace(proof, smtlib="(assert false)").lean(library="core")


def test_lean_core_refuses_to_drop_conditions_or_round_coefficients():
    expr = Expression("x**2")
    for proof in (
        verify(expr, expr, assumptions=("x > 0",)),
        verify(expr, expr, invariants=("value >= 0",)),
    ):
        assert proof.status == "verified"
        with pytest.raises(ValueError, match="unconditional"):
            proof.lean(library="core")
    for source in ("x / 1", "1.0 * x", "0.5 * x + 0.5 * x"):
        proof = verify(Expression(source), Expression("x"))
        assert proof.status == "verified"
        with pytest.raises(ValueError, match="integer polynomials"):
            proof.lean(library="core")


@pytest.fixture
def lean_binary() -> Path:
    configured = os.environ.get("LIBRSI_LEAN")
    if not configured:
        pytest.skip("set LIBRSI_LEAN to an installed standalone Lean 4 compiler")
    return Path(configured).resolve(strict=True)


def _check(binary: Path, folder: Path, source: str) -> subprocess.CompletedProcess[str]:
    path = folder / "Rewrite.lean"
    path.write_text(source, encoding="utf-8")
    return subprocess.run(
        [str(binary), "-j1", path.name],
        cwd=folder,
        env={"HOME": str(folder), "PATH": os.defpath},
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=20,
        check=False,
    )


def test_lean_kernel_checks_export_and_independent_integer_specializations(lean_binary, tmp_path):
    # Handwritten uses check that the exporter proved the intended statements.
    cases = [
        (
            _square(),
            "example (x y : Int) : x ^ 2 + 2 * x + 1 + y - y = (x + 1) ^ 2"
            " := librsi_equivalence x y",
        ),
        (
            verify(Expression("x**0 - (-x)**2"), Expression("1 - x*x")),
            "example (x : Int) : x ^ 0 - (-x) ^ 2 = 1 - x * x := librsi_equivalence x",
        ),
        (
            verify(Expression("(-2)**3 + 1", ()), Expression("-7", ())),
            "example : (-2 : Int) ^ 3 + 1 = -7 := librsi_equivalence (R := Int)",
        ),
    ]
    for proof, specialization in cases:
        source = proof.lean(library="core")
        result = _check(
            lean_binary,
            tmp_path,
            f"{source}\n{specialization}\n#print axioms librsi_equivalence\n",
        )
        output = result.stdout + result.stderr
        assert result.returncode == 0, output
        axioms = re.search(r"'librsi_equivalence' depends on axioms: \[([^\]]*)\]", output)
        assert axioms is not None, output
        assert set(axioms[1].split(", ")) <= {"propext", "Classical.choice", "Quot.sound"}


def test_lean_rejects_a_changed_coefficient_in_the_proof_itself(lean_binary, tmp_path):
    source = _square().lean(library="core")
    assert source.count("(2 * v_x)") == 1
    changed = source.replace("(2 * v_x)", "(3 * v_x)")
    result = _check(lean_binary, tmp_path, changed)
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "`grind` failed" in output, output
