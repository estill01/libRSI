"""Check real arithmetic substitutions and retain replayable verification conditions."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.metadata import version
from typing import Any, Literal

from ..identity import FrozenMap
from ..records import Observation
from ..representations import Procedure
from ..representations.expressions import _parse
from ..resources import Ledger
from ..search import Choice, Integer, Real, Space
from .algebra import Expression, _condition, _term


@dataclass(frozen=True)
class Certificate:
    """Solver result over exact reals. Recomputed before any protected substitution."""

    before: Expression
    after: Expression
    assumptions: tuple[str, ...]
    invariants: tuple[str, ...]
    status: str
    counterexample: FrozenMap
    smtlib: str
    dependencies: FrozenMap

    def _target(self, expr: Expression) -> Procedure:
        return expr.procedure(assumptions=self.assumptions, invariants=self.invariants)

    @property
    def record(self) -> Observation:
        original = self._target(self.before)
        return Observation(
            kind="symbolic.verification.v1",
            target_snapshot=original.substitute(self._target(self.after)).snapshot,
            source_refs=(original.snapshot.ref,),
            value={
                "before": self.before.to_dict(),
                "after": self.after.to_dict(),
                "assumptions": self.assumptions,
                "invariants": self.invariants,
                "status": self.status,
                "counterexample": self.counterexample,
                "smtlib": self.smtlib,
                "dependencies": self.dependencies,
            },
        )

    @classmethod
    def replay(cls, record: Observation, *, ledger: Ledger | None = None) -> Certificate:
        """Reconstruct trusted solver inputs from bounded expressions, never raw SMT text."""
        if record.kind != "symbolic.verification.v1":
            raise ValueError("expected a symbolic verification observation")
        data = record.value
        actual = verify(
            Expression(**data["before"]),
            Expression(**data["after"]),
            assumptions=data["assumptions"],
            invariants=data["invariants"],
            timeout_ms=data["dependencies"]["timeout_ms"],
            ledger=ledger,
        )
        if actual.record != record:
            raise ValueError("certificate or solver dependencies changed, requalify the rewrite")
        return actual

    def _require_proof(self, ledger: Ledger | None) -> None:
        if (
            self.status != "verified"
            or Certificate.replay(self.record, ledger=ledger).status != "verified"
        ):
            raise ValueError("a verified substitution is required")

    def replacement(self, *, ledger: Ledger | None = None) -> Procedure:
        """Return a versioned proposal under the proved conditions, never activation."""
        self._require_proof(ledger)
        return self._target(self.before).substitute(self._target(self.after))

    def reduce_space(self, space: Space, *, ledger: Ledger | None = None) -> Space:
        """Freeze inputs eliminated by a proved transformation of the sole objective."""
        self._require_proof(ledger)
        if set(space) != set(self.before.variables):
            raise ValueError("space must match the symbolic signature")
        needed = {
            node.id
            for source in (self.after.source, *self.assumptions, *self.invariants)
            for node in ast.walk(_parse(source))
            if isinstance(node, ast.Name)
        }
        reduced = {}
        for name, dim in space.items():
            if not isinstance(dim, Real | Integer) or dim.when:
                raise ValueError("reduction requires independent numeric dimensions")
            reduced[name] = dim if name in needed else Choice((dim.low,))
        return Space(reduced)

    def lean(
        self,
        *,
        library: Literal["mathlib", "core"] = "mathlib",
        ledger: Ledger | None = None,
    ) -> str:
        """Replay and export an unconditional integer-polynomial identity for Lean 4.

        Mathlib targets the reals. Core targets any Lean.Grind.CommRing in Type.
        The optional ledger covers replay. Run Lean separately to check the proof.
        """
        if library == "mathlib":
            module, domain, parameters, tactic = "Mathlib", "ℝ", "", "ring"
        elif library == "core":
            module, domain = "Init", "R"
            parameters = " {R : Type} [Lean.Grind.CommRing R]"
            # Lean 4.21's bare grind can leave a variable raised to zero unreduced.
            tactic = "grind [Lean.Grind.Semiring.pow_zero, Lean.Grind.Semiring.pow_one]"
        else:
            raise ValueError("Lean library must be 'mathlib' or 'core'")

        self._require_proof(ledger)
        if self.assumptions or self.invariants:
            raise ValueError("Lean export requires an unconditional equality")

        def polynomial(node: ast.expr) -> str:
            if isinstance(node, ast.Name):
                return "v_" + node.id
            if isinstance(node, ast.Constant) and type(node.value) is int:
                return str(node.value)
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
                sign = "-" if isinstance(node.op, ast.USub) else ""
                return f"({sign}{polynomial(node.operand)})"
            if isinstance(node, ast.BinOp) and isinstance(
                node.op, ast.Add | ast.Sub | ast.Mult | ast.Pow
            ):
                op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Pow: "^"}[type(node.op)]
                return f"({polynomial(node.left)} {op} {polynomial(node.right)})"
            raise ValueError("Lean export requires integer polynomials")

        args = " ".join("v_" + name for name in self.before.variables)
        binder = f" ({args} : {domain})" if args else ""
        left, right = (polynomial(_parse(item.source)) for item in (self.before, self.after))
        return (
            f"import {module}\n\n"
            f"theorem librsi_equivalence{parameters}{binder} : ({left} : {domain}) = {right} := by\n"
            f"  {tactic}\n"
        )


def verify(
    before: Expression,
    after: Expression,
    *,
    assumptions: Sequence[str] = (),
    invariants: Sequence[str] = (),
    ledger: Ledger | None = None,
    timeout_ms: int = 2000,
) -> Certificate:
    """Check satisfiable assumptions, definedness, equality and every output invariant."""
    import z3  # type: ignore[import-untyped]

    if before.variables != after.variables:
        raise ValueError("a rewrite must preserve the input signature")
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 60_000:
        raise ValueError("solver timeout must be between 1 and 60000 milliseconds")
    assumptions, invariants = tuple(assumptions), tuple(invariants)
    if len(assumptions) + len(invariants) > 32:
        raise ValueError("at most 32 verification conditions are supported")
    if ledger is not None:
        ledger = ledger.child("symbolic-proof")
        ledger.charge(compute_units=before.operations + after.operations + 1)
    # Independent contexts also isolate parallel worker calls.
    ctx = z3.Context()
    symbols = {name: z3.Real("v_" + name, ctx=ctx) for name in before.variables}

    def constant(value: str) -> Any:
        return z3.RealVal(value, ctx=ctx)

    solver = z3.SolverFor("QF_NRA", ctx=ctx)
    solver.set(timeout=timeout_ms)
    for source in assumptions:
        solver.add(*_condition(source, symbols, constant))
    consistency = solver.check()
    guards: list[Any] = []
    left = _term(_parse(before.source), symbols, constant, guards)
    right = _term(_parse(after.source), symbols, constant, guards)
    for source in invariants:
        guards.extend(_condition(source, {**symbols, "value": right}, constant))
    solver.add(z3.Not(z3.And(left == right, *guards)))
    script = solver.to_smt2()
    counterexample = {}
    if consistency == z3.unsat:
        status = "inconsistent"
    else:
        verdict = solver.check() if consistency == z3.sat else z3.unknown
        status = "unknown"
        if verdict == z3.unsat:
            status = "verified"
        elif verdict == z3.sat:
            status = "counterexample"
            model = solver.model()
            counterexample = {
                k: model.eval(v, model_completion=True).sexpr() for k, v in symbols.items()
            }
    if ledger is not None:
        ledger.check()
    return Certificate(
        before,
        after,
        tuple(assumptions),
        tuple(invariants),
        status,
        FrozenMap(counterexample),
        script,
        FrozenMap(
            {
                "arithmetic": "real-rational-v1",
                "timeout_ms": timeout_ms,
                "sympy": version("sympy"),
                "z3-solver": version("z3-solver"),
            }
        ),
    )
