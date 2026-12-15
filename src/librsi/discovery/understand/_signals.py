"""Static call sites and measurement hypotheses. No observed costs are inferred."""

from __future__ import annotations

import ast
from collections import ChainMap, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ...identity import FrozenMap
from ._services import Methods, instance_calls, service_methods
from ._symbols import Definition, Index, names

# Scores order the investigation queue only. All units are suggested measurements.
_SIGNALS = {
    "serial-await": (
        6,
        "awaits",
        "Each iteration awaits completion. Measure bounded concurrent batches if order permits.",
    ),
    "loop-io": (
        6,
        "operations",
        "A possible I/O operation runs inside a loop. Count requests before trying a batch API.",
    ),
    "nested-loop": (
        5,
        "iterations",
        "One iteration contains another. Count inner visits and test an index for repeated lookups.",
    ),
    "nested-call": (
        5,
        "iterations",
        "The loop calls a component that iterates. Measure visits across both functions.",
    ),
    "sort-extremum": (
        5,
        "comparisons",
        "Only one end of a full sort is selected. Compare a single scan, preserving empty inputs and ties.",
    ),
    "sort-prefix": (
        4,
        "comparisons",
        "Only the beginning of a sorted result is used. Compare a bounded selection for small prefixes.",
    ),
    "loop-sort": (
        5,
        "sorts",
        "A sort occurs inside a loop. Check whether successive iterations can reuse order.",
    ),
    "full-sort": (
        2,
        "comparisons",
        "A full sort orders the input. Measure its share of total work before changing it.",
    ),
    "repeated-call": (
        4,
        "calls",
        "The same calculation appears with matching arguments. Check purity and intervening mutations before reuse.",
    ),
    "materialized-reduction": (
        3,
        "items",
        "A reduction consumes a newly built list. Measure peak storage using a streaming reduction.",
    ),
    "loop-membership": (
        3,
        "lookups",
        "A membership test runs inside a loop. Check container type and lookup cost before indexing.",
    ),
}
_IO = frozenset(
    {
        "read",
        "readlines",
        "read_text",
        "read_bytes",
        "write",
        "write_bytes",
        "write_text",
        "fetch",
        "fetchone",
        "send",
        "request",
        "execute",
        "recv",
        "download",
        "upload",
    }
)
_REUSABLE = frozenset({"abs", "min", "max", "len", "sum", "round", "sorted", "all", "any"})
_BUILTINS = _REUSABLE | {
    "bool",
    "dict",
    "enumerate",
    "filter",
    "float",
    "int",
    "isinstance",
    "list",
    "map",
    "next",
    "open",
    "print",
    "range",
    "reversed",
    "set",
    "str",
    "tuple",
    "zip",
}


@dataclass(frozen=True)
class Site:
    line: int
    column: int
    callee: str | None
    kind: str
    depth: int


def _extremum(index: ast.expr) -> bool:
    if isinstance(index, ast.Constant):
        return type(index.value) is int and index.value == 0
    return (
        isinstance(index, ast.UnaryOp)
        and isinstance(index.op, ast.USub)
        and isinstance(index.operand, ast.Constant)
        and type(index.operand.value) is int
        and index.operand.value == 1
    )


def _calculation(fn: Definition) -> bool:
    # A compact arithmetic helper is a candidate for measurement. Operator overloads
    # can have effects, so even these calls cannot be assumed safe to eliminate.
    if len(fn.node.body) != 1 or fn.node.decorator_list:
        return False
    statement = fn.node.body[0]
    return isinstance(statement, ast.Return) and all(
        isinstance(
            n,
            ast.Return
            | ast.Name
            | ast.Constant
            | ast.BinOp
            | ast.UnaryOp
            | ast.operator
            | ast.unaryop
            | ast.Load,
        )
        for n in ast.walk(statement)
    )


class Analysis(ast.NodeVisitor):
    def __init__(self, index: Index, item: Definition, calculations: set[str], methods: Methods):
        self.item = item
        self.index = index
        self.calculations = calculations
        self.depth = 0
        self.loops = 0
        self.assertions = 0
        self.sites: list[Site] = []
        self.hints: dict[str, list[int]] = defaultdict(list)
        self._sorts: set[ast.Call] = set()
        # Each key is a possible earlier call. Its list contains just the
        # sites that have not yet contributed to a repetition on any path.
        self._previous: ChainMap[str, list[int]] = ChainMap()
        self._instances = instance_calls(index, item, methods)
        for statement in item.node.body:
            self.visit(statement)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        pass  # A nested declaration is not executed by the outer function.

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        pass

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        pass

    def visit_Lambda(self, node: ast.Lambda) -> None:
        pass

    def visit_Assert(self, node: ast.Assert) -> None:
        self.assertions += 1
        self.generic_visit(node)

    def _branches(self, test: ast.expr, left: Sequence[ast.AST], right: Sequence[ast.AST]) -> None:
        self.visit(test)
        # Each arm can repeat the test or earlier calls, but not the other
        # arm. Keep only local additions to avoid copying the whole history.
        before = self._previous
        continuing = []
        for arm in (left, right):
            self._previous = before.new_child()
            for node in arm:
                self.visit(node)
            if arm and not isinstance(arm[-1], ast.Return | ast.Raise | ast.Break | ast.Continue):
                continuing.append(self._previous.maps[0])
        self._previous = before
        for additions in continuing:
            for key, lines in additions.items():
                self._previous.maps[0].setdefault(key, []).extend(lines)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self._branches(node.test, (node.body,), (node.orelse,))

    def visit_If(self, node: ast.If) -> None:
        self._branches(node.test, node.body, node.orelse)

    def _enter(self, line: int) -> None:
        if self.depth:
            self.hints["nested-loop"].append(line)
        self.depth += 1
        self.loops += 1

    def _loop(self, node: ast.For | ast.AsyncFor | ast.While) -> None:
        if not isinstance(node, ast.While):
            self.visit(node.iter)
        self._enter(node.lineno)
        if isinstance(node, ast.While):
            self.visit(node.test)
        for statement in node.body:
            self.visit(statement)
        self.depth -= 1
        for statement in node.orelse:
            self.visit(statement)

    visit_For = _loop
    visit_AsyncFor = _loop
    visit_While = _loop

    def _comprehension(
        self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
    ) -> None:
        for generator in node.generators:
            self.visit(generator.iter)
            self._enter(generator.target.lineno)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.depth -= len(node.generators)

    visit_ListComp = _comprehension
    visit_SetComp = _comprehension
    visit_DictComp = _comprehension
    visit_GeneratorExp = _comprehension

    def visit_Compare(self, node: ast.Compare) -> None:
        if self.depth and any(isinstance(op, ast.In | ast.NotIn) for op in node.ops):
            self.hints["loop-membership"].append(node.lineno)
        self.generic_visit(node)

    def visit_Await(self, node: ast.Await) -> None:
        if self.depth:
            self.hints["serial-await"].append(node.lineno)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if (
            isinstance(node.value, ast.Call)
            and names(node.value.func) == ("sorted",)
            and self.item.builtin("sorted")
        ):
            if _extremum(node.slice):
                self.hints["sort-extremum"].append(node.lineno)
                self._sorts.add(node.value)
            elif (
                isinstance(node.slice, ast.Slice) and node.slice.lower is None and node.slice.upper
            ):
                self.hints["sort-prefix"].append(node.lineno)
                self._sorts.add(node.value)
        self.generic_visit(node)

    def _similar(self, node: ast.Call) -> None:
        if (
            node.keywords
            or not node.args
            or not all(isinstance(arg, ast.Name) for arg in node.args)
        ):
            return
        key = ast.dump(node)
        pending = self._previous.get(key)
        if pending is None:
            self._previous[key] = [node.lineno]
            return
        # A site before a fork can match calls in both arms. Count it once
        # and keep the empty list as evidence that a prior call is possible.
        self.hints["repeated-call"].extend(pending)
        pending.clear()
        self.hints["repeated-call"].append(node.lineno)

    def visit_Call(self, node: ast.Call) -> None:
        chain = names(node.func)
        builtin = (
            chain[0]
            if len(chain) == 1 and chain[0] in _BUILTINS and self.item.builtin(chain[0])
            else None
        )
        target = self.index.call(self.item, node.func)
        kind = "direct" if target else "unresolved"
        if target is None and node in self._instances:
            target, kind = self._instances[node], "instance"
        if (
            self.item.benchmark
            and target is None
            and chain in {("benchmark",), ("benchmark", "pedantic")}
            and node.args
            and (hook := self.index.call(self.item, node.args[0]))
        ):
            target, kind = hook, "benchmark"
        if builtin is None:
            self.sites.append(Site(node.lineno, node.col_offset, target, kind, self.depth))
        if builtin == "sorted" or isinstance(node.func, ast.Attribute) and node.func.attr == "sort":
            if self.depth:
                self.hints["loop-sort"].append(node.lineno)
            elif node not in self._sorts:
                self.hints["full-sort"].append(node.lineno)
        if builtin in _REUSABLE or target in self.calculations:
            self._similar(node)
        if (
            builtin in {"min", "max", "sum", "any", "all"}
            and node.args
            and isinstance(node.args[0], ast.ListComp)
        ):
            self.hints["materialized-reduction"].append(node.lineno)
        if self.depth and (
            builtin == "open" or isinstance(node.func, ast.Attribute) and node.func.attr in _IO
        ):
            self.hints["loop-io"].append(node.lineno)
        self.generic_visit(node)


def analyze(index: Index) -> dict[str, Analysis]:
    calculations = {key for key, fn in index.functions.items() if _calculation(fn)}
    methods = service_methods(index)
    rows = {}
    sites = 0
    for key, fn in index.functions.items():
        try:
            row = Analysis(index, fn, calculations, methods)
        except RecursionError as exc:
            raise ValueError("exclude functions with excessive nesting") from exc
        sites += len(row.sites)
        if sites > 32768:
            raise ValueError("exclude files to stay within the 32768 call site limit")
        rows[key] = row
    for row in rows.values():
        for site in row.sites:
            if site.depth and site.callee and rows[site.callee].loops:
                row.hints["nested-call"].append(site.line)
    return rows


def rank(components: list[FrozenMap], rows: dict[str, Analysis]) -> list[dict[str, Any]]:
    proposals = []
    for component in components:
        key = component["id"]
        hits = {
            "entries": len(component["reachable_from"]),
            "tests": len(component["tested_by"]),
            "benchmarks": len(component["benchmarked_by"]),
        }
        for kind, lines in rows[key].hints.items():
            weight, unit, reason = _SIGNALS[kind]
            score = weight + sum(bool(n) for n in hits.values()) + min(2, len(lines) - 1)
            proposals.append(
                {
                    "component": key,
                    "path": component["path"],
                    "line": min(lines),
                    "kind": kind,
                    "reason": reason,
                    "unit": unit,
                    "score": score,
                    "sites": len(lines),
                    "evidence": hits,
                }
            )
    proposals.sort(key=lambda v: (-v["score"], v["path"], v["line"], v["kind"], v["component"]))
    return proposals
