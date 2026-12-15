"""Recognize a small, data-only subset of direct regression assertions."""

from __future__ import annotations

import ast
import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from ...identity import FrozenMap
from ..onboarding import _DATA_SECRET, _SECRET
from ._symbols import Definition, Index

type Example = tuple[tuple[Any, ...], dict[str, Any], Any]


def _literal(node: ast.expr, depth: int = 0) -> Any:
    if depth > 12:
        raise ValueError
    if isinstance(node, ast.Constant):
        value = node.value
        if value is None or type(value) is bool:
            return value
        if type(value) is int and value.bit_length() <= 256:
            return value
        if type(value) is float and math.isfinite(value):
            return value
        if type(value) is str:
            encoded = value.encode("utf-8")
            if (
                len(encoded) <= 4096
                and not _SECRET.search(encoded)
                and not _DATA_SECRET.search(encoded)
            ):
                return value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub | ast.UAdd)
        and isinstance(node.operand, ast.Constant)
    ):
        number = _literal(node.operand, depth + 1)
        if type(number) in (int, float):
            return -number if isinstance(node.op, ast.USub) else number
    if isinstance(node, ast.List | ast.Tuple) and len(node.elts) <= 4096:
        items = [_literal(element, depth + 1) for element in node.elts]
        return tuple(items) if isinstance(node, ast.Tuple) else items
    if isinstance(node, ast.Dict) and len(node.keys) <= 128:
        result = {}
        for key, item in zip(node.keys, node.values, strict=True):
            name = _literal(key, depth + 1) if key else None
            if (
                not isinstance(name, str)
                or name in result
                or _DATA_SECRET.search((name + '":').encode())
            ):
                raise ValueError
            result[name] = _literal(item, depth + 1)
        return result
    raise ValueError


def _accepts(fn: Definition, call: ast.Call) -> bool:
    """Check argument binding using the syntax only, including positional-only fields."""
    args = fn.node.args
    if len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs) > 512:
        return False
    names = [arg.arg for arg in ast.iter_child_nodes(args) if isinstance(arg, ast.arg)]
    if len(names) != len(set(names)):
        return False
    positional = [a.arg for a in (*args.posonlyargs, *args.args)]
    supplied = len(call.args)
    if supplied > len(positional) and not args.vararg:
        return False
    positional_only = {a.arg for a in args.posonlyargs}
    ordinary = {a.arg for a in args.args}
    optional = {a.arg for a in args.kwonlyargs}
    required = set(positional[: len(positional) - len(args.defaults)])
    required.update(
        item.arg
        for item, default in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        if default is None
    )
    known = set(positional[:supplied])
    for keyword in call.keywords:
        key = keyword.arg
        if (
            key is None
            or key in positional_only
            or key in known
            or (key not in ordinary | optional and not args.kwarg)
        ):
            return False
        known.add(key)
    return required <= known


def _direct(statement: ast.Assert) -> tuple[ast.Call, bool, ast.expr] | None:
    comparison = statement.test
    if (
        not isinstance(comparison, ast.Compare)
        or len(comparison.ops) != 1
        or not isinstance(comparison.ops[0], ast.Eq)
    ):
        return None
    left, right = comparison.left, comparison.comparators[0]
    for expression, value in ((left, right), (right, left)):
        awaited = isinstance(expression, ast.Await)
        invocation = expression.value if isinstance(expression, ast.Await) else expression
        if isinstance(invocation, ast.Call):
            return invocation, awaited, value
    return None


def _examples(index: Index, test: Definition) -> Iterator[tuple[str, int, Example]]:
    node = test.node
    if node.decorator_list or test.owner or any(ast.iter_child_nodes(node.args)):
        return
    assertions: list[ast.Assert] = []
    for statement in node.body:
        if isinstance(statement, ast.Import | ast.ImportFrom):
            if assertions:
                return
            continue
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
            continue
        if not isinstance(statement, ast.Assert):
            return
        assertions.append(statement)
    for statement in assertions:
        pair = _direct(statement)
        if pair is None:
            continue
        call, awaited, expected = pair
        target = index.call(test, call.func)
        if not target or len(call.args) + len(call.keywords) > 32:
            continue
        component = index.functions[target]
        if (
            component.test
            or component.benchmark
            or component.owner
            or component.node.decorator_list
            or isinstance(component.node, ast.AsyncFunctionDef) != awaited
            or (awaited and not isinstance(node, ast.AsyncFunctionDef))
            or not _accepts(component, call)
            or sum(1 for _ in ast.walk(statement)) > 8192
        ):
            continue
        try:
            inputs = tuple(_literal(arg) for arg in call.args)
            options = {kw.arg: _literal(kw.value) for kw in call.keywords if kw.arg is not None}
            answer = _literal(expected)
        except ValueError:
            continue
        yield target, call.lineno, (inputs, options, answer)


def _input_key(fn: Definition, inputs: tuple[Any, ...], options: dict[str, Any]) -> str:
    """Normalize named arguments while preserving order of *args and **kwargs."""
    args = fn.node.args
    positional = [a.arg for a in (*args.posonlyargs, *args.args)]
    parameters = set(positional).union(a.arg for a in args.kwonlyargs)
    values = dict(zip(positional, inputs, strict=False))
    extra = {}
    for name, value in options.items():
        if name in parameters:
            values[name] = value
        else:
            extra[name] = value
    # repr is only applied to bounded built-in literals. Preserve tuple versus
    # list distinctions, nested dictionary order, numeric types and signed zero.
    return repr((sorted(values.items()), inputs[len(positional) :], extra))


@dataclass
class Cases:
    """Keep values process-local. The public description lists types and locations only."""

    rows: list[FrozenMap] = field(default_factory=list)
    examples: dict[str, dict[str, Example]] = field(default_factory=dict, repr=False)
    conflicts: set[str] = field(default_factory=set)

    def add(self, index: Index, test: Definition) -> None:
        for target, line, example in _examples(index, test):
            inputs, options, expected = example
            key = _input_key(index.functions[target], inputs, options)
            existing = self.examples.setdefault(target, {})
            if key in existing:
                if repr(existing[key][2]) != repr(expected):
                    self.conflicts.add(target)
                continue
            if len(self.rows) >= 4096:
                raise ValueError("exclude tests to stay within the 4096 literal case limit")
            existing[key] = example
            self.rows.append(
                FrozenMap(
                    {
                        "target": target,
                        "test": test.identifier,
                        "path": test.module.path,
                        "line": line,
                        "args": [type(value).__name__ for value in inputs],
                        "kwargs": len(options),
                        "expected": type(expected).__name__,
                    }
                )
            )
