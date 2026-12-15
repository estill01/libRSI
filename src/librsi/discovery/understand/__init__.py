"""Read-only static mapping of Python applications, workloads and measurement leads."""

from __future__ import annotations

import ast
import re
import tomllib
import warnings
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...identity import FrozenMap, digest
from ..onboarding import Inspection, _inspect, _inventory
from ._cases import Cases, Example
from ._signals import Analysis, analyze, rank
from ._symbols import Definition, Index, Module, names

__all__ = ["ApplicationMap", "understand", "literal_examples"]

type Rows = tuple[FrozenMap, ...]


@dataclass(frozen=True, slots=True)
class ApplicationMap:
    """An immutable static description. Its digest binds the inspected file inventory."""

    inspection: Inspection = field(repr=False)
    entry_points: tuple[str, ...]
    components: Rows
    calls: Rows
    scripts: Rows
    tests: Rows
    benchmarks: Rows
    cases: Rows
    opportunities: Rows
    questions: tuple[str, ...]
    limits: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "discovery.application-map.v1",
            "inspection_root": self.inspection.root,
            "entry_points": list(self.entry_points),
            "components": [row.to_dict() for row in self.components],
            "calls": [row.to_dict() for row in self.calls],
            "scripts": [row.to_dict() for row in self.scripts],
            "tests": [row.to_dict() for row in self.tests],
            "benchmarks": [row.to_dict() for row in self.benchmarks],
            "cases": [row.to_dict() for row in self.cases],
            "opportunities": [row.to_dict() for row in self.opportunities],
            "questions": list(self.questions),
            "limits": list(self.limits),
        }

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def _location(item: Definition) -> dict[str, Any]:
    return {
        "id": item.identifier,
        "path": item.module.path,
        "line": item.node.lineno,
        "async": isinstance(item.node, ast.AsyncFunctionDef),
    }


def _framework(item: Definition) -> bool:
    for decorator in item.node.decorator_list:
        if isinstance(decorator, ast.Call):
            parts = names(decorator.func)
            if len(parts) >= 2 and (
                parts[-1] in {"route", "api_route", "command"}
                or parts[0] in {"app", "router", "api", "blueprint"}
                and parts[-1] in {"get", "post", "put", "delete", "patch"}
            ):
                return True
    return False


def _guarded(module: Module, index: Index) -> set[str]:
    """Recognize ordinary Python script guards, including async main wrappers."""
    targets = set()
    for block in module.tree.body:
        if not isinstance(block, ast.If):
            continue
        test = block.test
        if not (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__"
        ):
            continue
        for statement in block.body:
            if isinstance(statement, ast.Expr):
                expression = statement.value
            elif isinstance(statement, ast.Raise) and statement.exc:
                expression = statement.exc
            else:
                continue
            if not isinstance(expression, ast.Call):
                continue
            if names(expression.func) in {("asyncio", "run"), ("SystemExit",), ("sys", "exit")}:
                if not expression.args or not isinstance(expression.args[0], ast.Call):
                    continue
                expression = expression.args[0]
            chain = names(expression.func)
            if chain and (ref := module.scope.reference(chain[0], chain[1:])):
                target = index.resolve(*ref)
                if target:
                    targets.add(target)
    return targets


def _scripts(index: Index, data: bytes, components: set[str]) -> tuple[Rows, tuple[str, ...]]:
    scripts: list[FrozenMap] = []
    entries = set()
    try:
        document = tomllib.loads(data.decode("utf-8"))
        project = document.get("project", {})
        groups = {
            "project.scripts": project.get("scripts", {}),
            "project.gui-scripts": project.get("gui-scripts", {}),
            "tool.poetry.scripts": document.get("tool", {}).get("poetry", {}).get("scripts", {}),
        }
        if not all(isinstance(group, dict) for group in groups.values()):
            raise ValueError
    except (ValueError, RecursionError, AttributeError):
        groups = {}
        index.questions.append("Which script declarations replace the unreadable project metadata?")
    for group, declarations in groups.items():
        if len(scripts) + len(declarations) > 4096:
            raise ValueError("limit the project to 4096 script declarations")
        for name, value in sorted(declarations.items()):
            if not re.fullmatch(r"[A-Za-z0-9_][\w.-]{0,127}", name):
                index.questions.append(
                    "Which named script replaces the invalid script declaration?"
                )
                continue
            if isinstance(value, dict) and group == "tool.poetry.scripts":
                value = value.get("callable")
            target = None
            if isinstance(value, str) and re.fullmatch(r"[\w.]+:\w+", value):
                module_name, member = value.split(":")
                candidate = index.resolve((module_name, member))
                if candidate in components:
                    target = candidate
                    entries.add(candidate)
            if target is None:
                index.questions.append(f"Which local function implements the script {name}?")
            scripts.append(
                FrozenMap(
                    {
                        "name": name,
                        "group": group,
                        "path": "pyproject.toml",
                        "target": target,
                    }
                )
            )
    for module in index.modules.values():
        entries.update(_guarded(module, index) & components)
    entries.update(key for key in components if _framework(index.functions[key]))
    if not entries and not scripts:
        public = {
            key
            for key in components
            if not index.functions[key].owner and not index.functions[key].node.name.startswith("_")
        }
        entries.update(
            key
            for key in public
            if index.functions[key].node.name in {"main", "run", "predict", "respond", "solve"}
        )
        if not entries and len(public) == 1:
            entries.update(public)
    if len(entries) != 1:
        index.questions.append("Which application entry point and workload should be measured?")
    return tuple(scripts), tuple(sorted(entries))


def _timing(item: Definition) -> str | None:
    units = set()
    for node in ast.walk(item.node):
        if not isinstance(node, ast.Call) or not (chain := names(node.func)):
            continue
        name = chain[0]
        scope = item.scope if name in item.scope.bindings else item.module.scope
        link = scope.bindings.get(name)
        if link is None or link[0] != "time":
            continue
        clock = link[1] or (chain[1] if len(chain) == 2 else "")
        if clock in {"perf_counter", "process_time", "monotonic"}:
            units.add("seconds")
        if clock in {"perf_counter_ns", "process_time_ns", "monotonic_ns"}:
            units.add("nanoseconds")
    return units.pop() if len(units) == 1 else None


class _Graph:
    """Bound transitive evidence even for recursive and densely connected suites."""

    def __init__(self, rows: Mapping[str, Analysis]):
        self.adjacent: dict[str, set[str]] = defaultdict(set)
        self.calls = []
        self.remaining = 65536
        self.partial = False
        for caller, row in rows.items():
            for site in sorted(row.sites, key=lambda s: (s.line, s.column)):
                if site.callee:
                    self.adjacent[caller].add(site.callee)
                self.calls.append(
                    FrozenMap(
                        {
                            "caller": caller,
                            "callee": site.callee,
                            "kind": site.kind,
                            "path": row.item.module.path,
                            "line": site.line,
                            "column": site.column,
                            "loop_depth": site.depth,
                        }
                    )
                )

    def reach(self, source: str) -> set[str]:
        queue = deque([(source, 0)])
        seen = {source}
        while queue:
            current, depth = queue.popleft()
            for target in sorted(self.adjacent[current]):
                if target in seen:
                    continue
                if depth >= 12:
                    self.partial = True
                    continue
                if len(seen) >= 512 or not self.remaining:
                    self.partial = True
                    return seen
                self.remaining -= 1
                seen.add(target)
                queue.append((target, depth + 1))
        return seen


def _describe(
    index: Index, inspection: Inspection, metadata: bytes
) -> tuple[ApplicationMap, Cases]:
    rows = analyze(index)
    graph = _Graph(rows)
    code = {key for key, row in rows.items() if not row.item.test and not row.item.benchmark}
    scripts, entries = _scripts(index, metadata, code)
    cases = Cases()
    tests, benchmarks = [], []
    tested: dict[str, list[str]] = defaultdict(list)
    benchmarked: dict[str, list[str]] = defaultdict(list)
    accessed: dict[str, list[str]] = defaultdict(list)
    for entry in entries:
        for target in graph.reach(entry) & code:
            accessed[target].append(entry)
    for key, row in rows.items():
        item = row.item
        test = item.test and item.node.name.startswith("test_")
        benchmark = item.benchmark and not item.node.name.startswith("_")
        if not test and not benchmark:
            continue
        targets = sorted(graph.reach(key) & code)
        record = {
            **_location(item),
            "direct": sorted(graph.adjacent[key] & code),
            "targets": targets,
        }
        if test:
            cases.add(index, item)
            tests.append(FrozenMap({**record, "assertions": row.assertions}))
            for target in targets:
                tested[target].append(key)
        if benchmark:
            benchmarks.append(FrozenMap({**record, "unit": _timing(item)}))
            for target in targets:
                benchmarked[target].append(key)
    if not tested and not benchmarked:
        index.questions.append("Which trusted test or benchmark exercises the target?")
    for target in sorted(cases.conflicts):
        index.questions.append(
            f"Which expected result resolves the conflicting cases for {target}?"
        )
    components = []
    for key in sorted(code):
        item = index.functions[key]
        components.append(
            FrozenMap(
                {
                    **_location(item),
                    "kind": "method" if item.owner else "function",
                    "decorated": bool(item.node.decorator_list),
                    "tested_by": tested[key],
                    "benchmarked_by": benchmarked[key],
                    "reachable_from": accessed[key],
                    "calls": sorted(graph.adjacent[key] & code),
                    "loops": rows[key].loops,
                }
            )
        )
    opportunities = rank(components, rows)
    limits = [
        "Static links describe possible calls. They do not establish execution or test coverage.",
        "Priorities suggest measurements. Workload frequency, costs and savings remain unknown.",
    ]
    if graph.partial:
        limits.append("The bounded traversal omitted some transitive links.")
    if len(opportunities) > 128:
        limits.append("Only the first 128 ranked opportunities are shown.")
    result = ApplicationMap(
        inspection=inspection,
        entry_points=entries,
        components=tuple(components),
        calls=tuple(graph.calls),
        scripts=scripts,
        tests=tuple(tests),
        benchmarks=tuple(benchmarks),
        cases=tuple(case for case in cases.rows if case["target"] not in cases.conflicts),
        opportunities=tuple(
            FrozenMap({"rank": position, **proposal})
            for position, proposal in enumerate(opportunities[:128], 1)
        ),
        questions=tuple(dict.fromkeys(index.questions)),
        limits=tuple(limits),
    )
    return result, cases


def _scan(path: str | Path, exclude: Sequence[str]) -> tuple[ApplicationMap, Cases]:
    directory = Path(path).absolute()
    if any(ancestor.is_symlink() for ancestor in directory.parents):
        raise ValueError("supply a project path without symlinks")
    return _scan_entries(_inventory(directory, exclude))


def _scan_entries(entries: Mapping[str, bytes]) -> tuple[ApplicationMap, Cases]:
    """Build the map and local examples from one screened inventory."""
    if any(not path.isprintable() or len(path.encode("utf-8")) > 512 for path in entries):
        raise ValueError("exclude files with unprintable or oversized relative paths")
    # Python can include a line of application source in a parser warning.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        warnings.simplefilter("ignore", DeprecationWarning)
        inspection = _inspect(entries)
        index = Index.build(entries)
    return _describe(index, inspection, entries.get("pyproject.toml", b""))


def understand(path: str | Path, *, exclude: Sequence[str] = ()) -> ApplicationMap:
    """Map a local Python project without importing it or disclosing literal examples."""
    return _scan(path, exclude)[0]


def literal_examples(
    path: str | Path, component: str, *, expected_root: str, exclude: Sequence[str] = ()
) -> tuple[Example, ...]:
    """Explicit local read. Never include these test values in shared map projections."""
    application, cases = _scan(path, exclude)
    if application.root != expected_root:
        raise ValueError("application map changed since inspection")
    if not any(item["id"] == component for item in application.components):
        raise ValueError("unknown or ambiguous application component")
    if component in cases.conflicts:
        raise ValueError("the same input has conflicting expected results")
    return tuple(cases.examples.get(component, {}).values())
