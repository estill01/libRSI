"""A bounded arithmetic grammar for generated procedures and their conditions.

Only the enumerated nodes have semantics. Neither Python objects nor the
interpreter's namespace are reachable through this grammar.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import Any

type Scalar = int | float | bool

_BINARY: dict[type, Callable[..., Scalar]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


def _round(x: Scalar, digits: int = 0) -> Scalar:
    # Integer round with an unbounded negative precision can allocate a giant power of ten.
    if type(digits) is not int or abs(digits) > 128:
        raise ValueError("round precision exceeds limit")
    return round(x, digits)


_FUNCTIONS: dict[str, Callable[..., Scalar]] = {
    "min": min,
    "max": max,
    "abs": abs,
    "sqrt": math.sqrt,
    "log": math.log,
    "round": _round,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
}


def _bounded(x: Any) -> Scalar:
    if (
        type(x) not in (int, float, bool)
        or (type(x) is int and x.bit_length() > 256)
        or not math.isfinite(x)
    ):
        raise ValueError("expressions require bounded numbers")
    return x


type _Operation = Callable[[Mapping[str, Any]], Scalar]


def _parse(source: str) -> ast.expr:
    """Return a size-checked AST for both arithmetic and symbolic analysis."""
    if not isinstance(source, str) or not 0 < len(source) <= 1024:
        raise ValueError("expected a short arithmetic expression")
    try:
        tree = ast.parse(source, mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid arithmetic expression") from exc
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("expression exceeds node limit")
    return tree.body


@lru_cache(maxsize=256)
def _prepare(source: str) -> tuple[_Operation, frozenset[str]]:
    """Check every branch before returning a bounded calculation."""
    names: set[str] = set()

    def bind(node: ast.expr) -> _Operation:
        if isinstance(node, ast.Constant):
            value = _bounded(node.value)
            return lambda variables: value
        if isinstance(node, ast.Name):
            key = node.id
            names.add(key)
            return lambda variables: _bounded(variables[key])
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            operand = bind(node.operand)
            return (lambda v: -operand(v)) if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if (
                isinstance(node.right, ast.Constant)
                and type(node.right.value) is int
                and 0 <= node.right.value <= 8
            ):
                exponent = node.right.value
                base = bind(node.left)
                return lambda v: _bounded(base(v) ** exponent)
            raise ValueError("powers require integer literals from 0 to 8")
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            operation = _BINARY[type(node.op)]
            left, right = bind(node.left), bind(node.right)
            return lambda v: _bounded(operation(left(v), right(v)))
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _BINARY:
            comparison = _BINARY[type(node.ops[0])]
            left, right = bind(node.left), bind(node.comparators[0])
            return lambda v: comparison(left(v), right(v))
        if isinstance(node, ast.IfExp):
            condition, yes, no = bind(node.test), bind(node.body), bind(node.orelse)
            return lambda v: yes(v) if condition(v) else no(v)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCTIONS
            and not node.keywords
        ):
            function = _FUNCTIONS[node.func.id]
            operands = tuple(bind(arg) for arg in node.args)
            return lambda v: _bounded(function(*(operand(v) for operand in operands)))
        raise ValueError("unsupported arithmetic syntax")

    calculation = bind(_parse(source))
    return calculation, frozenset(names)


def validate_expression(source: str, variables: Mapping[str, Any]) -> _Operation:
    if not isinstance(variables, Mapping):
        raise ValueError("expression variables require named values")
    calculation, names = _prepare(source)
    if not names <= variables.keys():
        raise ValueError("unknown arithmetic variable")
    return calculation


def arithmetic(source: str, variables: Mapping[str, Any]) -> Scalar:
    """Interpret at most 128 syntax nodes, with a magnitude check at each node."""
    try:
        return validate_expression(source, variables)(variables)
    except (ArithmeticError, TypeError) as exc:
        raise ValueError("invalid arithmetic operation") from exc
