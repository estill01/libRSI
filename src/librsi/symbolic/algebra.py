"""Bounded arithmetic shared by exact algebra, solver checks and executable targets."""

from __future__ import annotations

import ast
import keyword
import math
import operator
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from ..identity import digest
from ..representations import Procedure, arithmetic
from ..representations.expressions import _parse

_ARITHMETIC = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_COMPARISONS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _number(value: Any) -> int | float:
    if type(value) not in (int, float) or abs(value) > 10**30 or not math.isfinite(value):
        raise ValueError("expected a bounded finite real value")
    return value


def _exact_tree(source: str) -> ast.expr:
    """Keep the solver, SymPy and substituted expressions on the same decimals."""
    tree = _parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) is float:
            # Python has already rounded the token. The arithmetic translators
            # and ast.unparse both use the shortest spelling of the resulting
            # float. Refuse to prove a different rational from the one written.
            token = ast.get_source_segment(source, node)
            try:
                if token is not None and Decimal(token) == Decimal(str(_number(node.value))):
                    continue
            except InvalidOperation:
                pass
            raise ValueError("decimal literal loses precision, use a ratio of integers")
    return tree


def _variables(names: Sequence[str]) -> tuple[str, ...]:
    if (
        isinstance(names, str)
        or len(names) > 8
        or any(
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name)
            or keyword.iskeyword(name)
            or name in ("value", "expressions")
            for name in names
        )
        or len(set(names)) != len(names)
    ):
        raise ValueError("expected up to eight distinct symbolic input names")
    return tuple(names)


def _expansion(node: ast.expr) -> tuple[int, int]:
    """Bound the size of expanded numerator/denominator polynomials before CAS work."""
    if isinstance(node, ast.UnaryOp):
        return _expansion(node.operand)
    if not isinstance(node, ast.BinOp):
        return (1, 1)
    a, b = _expansion(node.left)
    c, d = _expansion(node.right)
    if isinstance(node.op, ast.Pow):
        if (
            not isinstance(node.right, ast.Constant)
            or type(node.right.value) is not int
            or not 0 <= node.right.value <= 8
        ):
            raise ValueError("power must be a bounded nonnegative integer literal")
        size = (a**node.right.value, b**node.right.value)
    elif isinstance(node.op, ast.Mult):
        size = (a * c, b * d)
    elif isinstance(node.op, ast.Div):
        size = (a * d, b * c)
    else:
        size = (a * d + b * c, b * d)
    if max(size) > 4096:
        raise ValueError("symbolic expansion exceeds term limit")
    return size


def _term(
    node: ast.expr,
    symbols: Mapping[str, Any],
    constant: Callable[[str], Any],
    guards: list[Any],
    *,
    power: int = 1,
) -> Any:
    """Interpret a bounded AST. Never pass user-supplied text to a CAS parser."""
    if isinstance(node, ast.Constant):
        return constant(str(_number(node.value)))
    if isinstance(node, ast.Name) and node.id in symbols:
        return symbols[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd | ast.USub):
        operand = _term(node.operand, symbols, constant, guards, power=power)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            if (
                not isinstance(node.right, ast.Constant)
                or type(node.right.value) is not int
                or not 0 <= node.right.value <= 8
                or power * node.right.value > 8
            ):
                raise ValueError("power must be a bounded nonnegative integer literal")
            exponent = node.right.value
            base = _term(node.left, symbols, constant, guards, power=power * max(exponent, 1))
            return constant("1") if exponent == 0 else base**exponent
        if type(node.op) in _ARITHMETIC:
            left = _term(node.left, symbols, constant, guards, power=power)
            right = _term(node.right, symbols, constant, guards, power=power)
            if isinstance(node.op, ast.Div):
                # Keep this condition even if a solver simplifies the quotient.
                guards.append(right != 0)
            return _ARITHMETIC[type(node.op)](left, right)
    raise ValueError("unsupported symbolic expression or undeclared variable")


def _condition(
    source: str, symbols: Mapping[str, Any], constant: Callable[[str], Any]
) -> list[Any]:
    node = _exact_tree(source)
    if (
        not isinstance(node, ast.Compare)
        or len(node.ops) != 1
        or type(node.ops[0]) not in _COMPARISONS
    ):
        raise ValueError("verification conditions require a single comparison")
    _expansion(node.left)
    _expansion(node.comparators[0])
    guards: list[Any] = []
    left = _term(node.left, symbols, constant, guards)
    right = _term(node.comparators[0], symbols, constant, guards)
    return [*guards, _COMPARISONS[type(node.ops[0])](left, right)]


@dataclass(frozen=True)
class Expression:
    """A numeric function with a closed, ordered signature and a bounded syntax tree."""

    source: str
    variables: tuple[str, ...] = ("x",)

    symbolic: Any = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        import sympy as sp  # type: ignore[import-untyped]

        object.__setattr__(self, "variables", _variables(self.variables))
        node = _exact_tree(self.source)
        _expansion(node)
        inputs = {name: sp.Symbol(name, real=True) for name in self.variables}
        guards: list[Any] = []
        expr = _term(node, inputs, sp.Rational, guards)
        if not all(guards):
            raise ValueError("undefined symbolic expression")
        object.__setattr__(self, "symbolic", expr)

    @property
    def operations(self) -> int:
        return sum(
            isinstance(node, ast.BinOp | ast.UnaryOp) for node in ast.walk(_parse(self.source))
        )

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "variables": list(self.variables)}

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def evaluate(self, values: Mapping[str, float]) -> float:
        if set(values) != set(self.variables):
            raise ValueError("symbolic inputs differ from the declared signature")
        return float(arithmetic(self.source, {k: _number(v) for k, v in values.items()}))

    def procedure(
        self,
        *,
        name: str = "symbolic",
        assumptions: tuple[str, ...] = (),
        invariants: tuple[str, ...] = (),
    ) -> Procedure:
        """Use postconditions for predicates on the output named 'value'."""
        return Procedure(
            name,
            "symbolic-expression",
            "expression",
            dict.fromkeys(self.variables, "number"),
            {"value": "number"},
            config={"expressions": {"value": self.source}},
            preconditions=assumptions,
            postconditions=invariants,
            compute_units=max(1, self.operations),
        )

    def substitute(self, **bindings: float) -> Expression:
        """Partially evaluate named inputs without cancelling denominator guards."""
        if not bindings.keys() <= set(self.variables):
            raise ValueError("unknown substitution variable")

        class Bind(ast.NodeTransformer):
            def visit_Name(self, node: ast.Name) -> ast.expr:
                if node.id in bindings:
                    return _parse(str(_number(bindings[node.id])))
                return node

        tree = Bind().visit(_parse(self.source))
        return Expression(
            ast.unparse(tree), tuple(name for name in self.variables if name not in bindings)
        )

    def simplify(
        self, *, rewrite: Callable[[str, tuple[str, ...]], str] | None = None
    ) -> Expression:
        """Propose a lower-operation implementation. Proof and qualification are separate.

        A host rewrite receives only the source and ordered signature. Its
        proposal must pass the same grammar and signature checks as the original.
        """
        candidates = [self]
        if rewrite is not None:
            candidates.append(Expression(rewrite(self.source, self.variables), self.variables))
        else:
            import sympy as sp

            expr = self.symbolic
            forms = [expr, sp.cancel(expr), sp.factor(expr)]
            if expr.free_symbols and expr.is_polynomial():
                forms.append(sp.horner(expr))
            for form in forms:
                try:
                    candidates.append(Expression(str(form), self.variables))
                except ValueError:
                    # A rearrangement can exceed the executable grammar's size or power limit.
                    continue
        return min(candidates, key=lambda e: (e.operations, len(e.source), e.source))
