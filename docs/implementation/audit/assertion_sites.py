"""Locate static checks without importing tests, inferring coverage or claiming execution.

Only syntactic checks in the named body count. Ordinary helper calls, fixtures,
decorators and unused nested definitions are outside the scan. Known scenario
wrappers and direct asyncio.run calls have an explicit, checked link to their
helper. Branches, mocks and dynamic binding still require human review.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from itertools import groupby
from pathlib import Path
from typing import TypedDict


class Site(TypedDict):
    path: str
    ranges: list[list[int]]
    counts: dict[str, int]
    caveats: list[str]


type Symbols = dict[str, ast.stmt | str | None]
type Function = ast.FunctionDef | ast.AsyncFunctionDef
_WRAPPERS = {
    "tests/test_dsc_scenarios.py::test_dsc_078_project": "project",
    "tests/test_dsc_scenarios.py::test_dsc_079_math": "math",
}


def _symbols(body: list[ast.stmt]) -> Symbols:
    """Keep direct declarations and absolute imports. Reject ambiguous bindings."""
    names: Symbols = {}

    def bind(name: str, value: ast.stmt | str | None) -> None:
        names[name] = None if name in names else value

    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            bind(node.name, node)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bind(
                    alias.asname or alias.name.split(".")[0],
                    alias.name if "." not in alias.name else None,
                )
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level + f"{node.module}."
            for alias in node.names:
                bind(alias.asname or alias.name, prefix + alias.name)
        elif isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Delete):
            for target in ast.walk(node):
                if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store | ast.Del):
                    bind(target.id, None)
    return names


def _module(root: Path, path: str) -> Symbols:
    file = root / path
    if (
        not path.startswith("tests/")
        or not path.endswith(".py")
        or not file.is_relative_to(root)
        or file.resolve() != file
        or not file.is_file()
    ):
        raise ValueError(f"Unknown test file {path}")
    try:
        return _symbols(ast.parse(file.read_bytes(), filename=path).body)
    except SyntaxError as error:
        raise ValueError(f"Invalid test file {path}") from error


def _function(symbols: Symbols, name: str, ref: str) -> Function:
    owner, sep, method = name.replace("::", ".").rpartition(".")
    if sep:
        cls = symbols.get(owner)
        symbols = _symbols(cls.body) if isinstance(cls, ast.ClassDef) else {}
    node = symbols.get(method)
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        raise ValueError(f"Missing or ambiguous function for {ref}")
    return node


def _body(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Skip nested definitions, literal dead branches and obvious early exits."""
    for node in body:
        if isinstance(node, ast.Return | ast.Raise | ast.Break | ast.Continue):
            break
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        if isinstance(node, ast.If) and isinstance(node.test, ast.Constant):
            yield from _body(node.body if node.test.value else node.orelse)
            continue
        if (
            isinstance(node, ast.While)
            and isinstance(node.test, ast.Constant)
            and not node.test.value
        ):
            yield from _body(node.orelse)
            continue
        yield node
        yield from _body(getattr(node, "body", []))
        if isinstance(node, ast.Try | ast.TryStar):
            for handler in node.handlers:
                yield from _body(handler.body)
        if isinstance(node, ast.Match):
            for case in node.cases:
                yield from _body(case.body)
        yield from _body(getattr(node, "orelse", []))
        yield from _body(getattr(node, "finalbody", []))


def _one_fixture(fn: Function) -> bool:
    args = fn.args
    return [a.arg for a in args.posonlyargs + args.args] == ["tmp_path"] and not (
        args.vararg or args.kwarg or args.kwonlyargs or args.defaults
    )


def _wrapper(
    root: Path, ref: str, symbols: Symbols, fn: Function
) -> tuple[str, Symbols, Function, str]:
    tag = _WRAPPERS[ref]
    target = f"tests.dsc_{tag}.exercise"
    alias = f"exercise_{tag}"
    path = f"tests/dsc_{tag}.py"
    expected = ast.parse(f"{alias}(tmp_path)").body[0]
    if (
        symbols.get(alias) != target
        or not _one_fixture(fn)
        or len(fn.body) != 1
        or ast.dump(fn.body[0]) != ast.dump(expected)
    ):
        raise ValueError(f"Unverified helper call for {ref}")
    helper = _module(root, path)
    exercise = _function(helper, "exercise", ref)
    if (
        not isinstance(exercise, ast.FunctionDef)
        or exercise.decorator_list
        or not _one_fixture(exercise)
        or any(isinstance(n, ast.Yield | ast.YieldFrom) for n in ast.walk(exercise))
    ):
        raise ValueError(f"Unverified helper for {ref}")
    return path, helper, exercise, f"Line {fn.body[0].lineno} delegates the checks to {target}."


def _local_async(fn: Function, symbols: Symbols) -> ast.AsyncFunctionDef | None:
    """Match only a local zero-argument coroutine immediately passed to asyncio.run."""
    if (
        not isinstance(fn, ast.FunctionDef)
        or len(fn.body) != 2
        or symbols.get("asyncio") != "asyncio"
        or any(isinstance(a, ast.arg) and a.arg == "asyncio" for a in ast.walk(fn.args))
    ):
        return None
    helper, call = fn.body
    if (
        not isinstance(helper, ast.AsyncFunctionDef)
        or helper.name == "asyncio"
        or helper.decorator_list
        or helper.type_params
        or any(isinstance(a, ast.arg) for a in ast.walk(helper.args))
        or any(isinstance(n, ast.Yield | ast.YieldFrom) for n in ast.walk(helper))
    ):
        return None
    expected = ast.parse(f"asyncio.run({helper.name}())").body[0]
    return helper if ast.dump(call) == ast.dump(expected) else None


def _call(expr: ast.expr, symbols: Symbols, *, manager: bool) -> str | None:
    if not isinstance(expr, ast.Call):
        return None
    func = expr.func
    name = None
    if isinstance(func, ast.Name):
        name = symbols.get(func.id)
    elif isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name) and symbols.get(func.value.id) == "pytest":
            name = f"pytest.{func.attr}"
        elif re.fullmatch(r"assert(?:[A-Z]|_)\w*", func.attr):
            if (
                func.attr
                in {"assertRaises", "assertWarns", "assertRaisesRegex", "assertWarnsRegex"}
                and not manager
                and len(expr.args) < (3 if func.attr.endswith("Regex") else 2)
            ):
                return None
            return "method"
    if (name == "pytest.raises" and (manager or len(expr.args) >= 2)) or (
        name == "pytest.RaisesGroup" and manager
    ):
        return "raises"
    if name == "pytest.warns" and (manager or len(expr.args) >= 2):
        return "warns"
    if name == "pytest.deprecated_call" and (manager or expr.args):
        return "warns"
    return None


def _suspicious(test: ast.expr) -> bool:
    if isinstance(test, ast.Tuple) or not any(
        isinstance(n, ast.Name | ast.Call) for n in ast.walk(test)
    ):
        return True
    # Preserve repeated calls that may be checking deterministic results.
    return (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq | ast.Is)
        and isinstance(test.left, ast.Name)
        and isinstance(test.comparators[0], ast.Name)
        and test.left.id == test.comparators[0].id
    )


def _scan(path: str, ref: str, symbols: Symbols, fn: Function, caveats: list[str]) -> Site:
    counts = dict.fromkeys(("assert", "raises", "warns", "method"), 0)
    ranges: list[list[int]] = []

    def add(kind: str, node: ast.stmt | ast.expr) -> None:
        counts[kind] += 1
        start, end = node.lineno, node.end_lineno or node.lineno
        if ranges and start <= ranges[-1][1] + 1:
            ranges[-1][1] = max(ranges[-1][1], end)
        else:
            ranges.append([start, end])

    for node in _body(fn.body):
        if isinstance(node, ast.Assert):
            if _suspicious(node.test):
                caveats.append(f"Excluded a suspicious assertion on line {node.lineno}.")
            else:
                add("assert", node)
        elif isinstance(node, ast.With | ast.AsyncWith):
            if all(
                isinstance(s, ast.Pass)
                or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
                for s in node.body
            ):
                continue
            for item in node.items:
                if kind := _call(item.context_expr, symbols, manager=True):
                    add(kind, item.context_expr)
        elif (
            isinstance(node, ast.Expr | ast.Assign | ast.AnnAssign)
            and node.value
            and (kind := _call(node.value, symbols, manager=False))
        ):
            add(kind, node.value)
    if not ranges:
        raise ValueError(f"No direct static checks for {ref} in {path}")
    if counts["method"]:
        caveats.append("Assertion methods are identified by name only.")
    return Site(path=path, ranges=ranges, counts=counts, caveats=caveats)


def inspect(root: Path, refs: Iterable[str]) -> dict[str, Site]:
    """Return merged inclusive check-line ranges. Re-read each test file on every scan."""
    root = root.resolve()
    result: dict[str, Site] = {}
    for path, group in groupby(sorted(set(refs)), lambda ref: ref.partition("::")[0]):
        symbols = _module(root, path)
        for ref in group:
            name = ref.partition("::")[2]
            if not name.replace("::", ".").split(".")[-1].startswith("test_"):
                raise ValueError(f"Expected a named test for {ref}")
            fn = _function(symbols, name, ref)
            if ref in _WRAPPERS:
                helper, bindings, exercise, note = _wrapper(root, ref, symbols, fn)
                result[ref] = _scan(helper, ref, bindings, exercise, [note])
            elif coroutine := _local_async(fn, symbols):
                note = f"Line {fn.body[-1].lineno} calls asyncio.run on {coroutine.name}()."
                result[ref] = _scan(path, ref, symbols, coroutine, [note])
            else:
                result[ref] = _scan(path, ref, symbols, fn, [])
    return result
