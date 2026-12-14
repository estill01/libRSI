"""Compare static Python imports of the two reviewed source inventories.

Report direct internal modules only. An import inside a function is deferred.
An import in a class body may run on import. Conditional imports are possible
edges. TYPE_CHECKING imports are excluded. The graph does not add interpreter
package initialization, callbacks or reflective imports.
"""

from __future__ import annotations

import ast
import hashlib
import json
import runpy
import zipfile
from collections import Counter
from importlib.util import resolve_name
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
type Graph = dict[str, set[str]]
type Row = dict[str, Any]


def module(path: str) -> str:
    return path.removeprefix("src/").removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def area(name: str) -> str:
    return (
        name.split(".")[1]
        if "." in name and (ROOT / "src/librsi" / name.split(".")[1]).is_dir()
        else "top level"
    )


class Imports(ast.NodeVisitor):
    def __init__(self, name: str, package: str, known: set[str]):
        self.name = name
        self.package = package
        self.known = known
        self.local = False
        self.eager: set[str] = set()
        self.deferred: set[str] = set()

    def add(self, target: str) -> None:
        if target in self.known and target != self.name:
            (self.deferred if self.local else self.eager).add(target)

    def visit_Import(self, node: ast.Import) -> None:
        for obj in node.names:
            self.add(obj.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        path = resolve_name("." * node.level + (node.module or ""), self.package)
        for obj in node.names:
            child = path + "." + obj.name
            self.add(child if child in self.known else path)

    def visit_If(self, node: ast.If) -> None:
        if ast.unparse(node.test) in ("TYPE_CHECKING", "typing.TYPE_CHECKING"):
            for stmt in node.orelse:
                self.visit(stmt)
            return
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        saved = self.local
        self.local = True
        self.generic_visit(node)
        self.local = saved

    visit_AsyncFunctionDef = visit_FunctionDef


def cycles(edges: Graph) -> list[list[str]]:
    """Strongly connected components containing more than one module."""
    reverse: Graph = {node: set() for node in edges}
    for source, targets in edges.items():
        for target in targets:
            reverse[target].add(source)
    seen: set[str] = set()
    order: list[str] = []

    def finish(name: str) -> None:
        if name in seen:
            return
        seen.add(name)
        for target in edges[name]:
            finish(target)
        order.append(name)

    for root in sorted(edges):
        finish(root)
    seen.clear()
    result = []
    for root in reversed(order):
        todo = [root]
        members = []
        while todo:
            target = todo.pop()
            if target not in seen:
                seen.add(target)
                todo.extend(reverse[target])
                members.append(target)
        if len(members) > 1:
            result.append(sorted(members))
    return sorted(result, key=lambda group: (-len(group), group))


def graph(manifest: dict[str, str], originals: zipfile.ZipFile | None = None) -> Row:
    paths = {module(k): k for k in manifest if k.startswith("src/librsi/") and k.endswith(".py")}
    known = set(paths)
    old = set(originals.namelist()) if originals else set()
    eager: Graph = {}
    edges: Graph = {}
    areas = {name: area(name) for name in known}
    regions: dict[str, Row] = {}
    sources: dict[str, Row] = {}
    for name, path in sorted(paths.items()):
        data = originals.read(path) if originals and path in old else (ROOT / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest[path]:
            raise ValueError(f"Wrong input {path}")
        package = name if path.endswith("/__init__.py") else name.rsplit(".", 1)[0]
        walker = Imports(name, package, known)
        walker.visit(ast.parse(data, filename=path))
        eager[name] = walker.eager
        edges[name] = walker.eager | walker.deferred
        section = areas[name]
        group = regions.setdefault(
            section, dict(modules=0, lines=0, imports=Counter(), imported_by=Counter())
        )
        group["modules"] += 1
        count = len(data.splitlines())
        group["lines"] += count
        sources[name] = dict(
            path=path,
            lines=count,
            area=section,
            imports=sorted(walker.eager),
            deferred=sorted(walker.deferred - walker.eager),
            users=[],
        )
    for source, targets in edges.items():
        a = areas[source]
        for target in sorted(targets):
            b = areas[target]
            sources[target]["users"].append(source)
            if a != b:
                regions[a]["imports"][b] += 1
                regions[b]["imported_by"][a] += 1
    return dict(
        modules=len(known),
        areas=regions,
        lines=sum(k["lines"] for k in sources.values()),
        possible=sum(map(len, edges.values())),
        eager=sum(map(len, eager.values())),
        eager_cycles=cycles(eager),
        all_cycles=cycles(edges),
        sources=sources,
    )


def compare(archive: dict[str, str], live: dict[str, str], delta: Path) -> Row:
    with zipfile.ZipFile(delta) as originals:
        before = graph(archive, originals)
    current = graph(live)
    return dict(previous={k: v for k, v in before.items() if k != "sources"}, current=current)


if __name__ == "__main__":
    past = runpy.run_path(str(HERE.parent / "verify_predecessor.py"))
    inputs = runpy.run_path(str(HERE / "inventory.py"))["inventory"]()
    print(json.dumps(compare(past["inventory"](), inputs, past["DELTA"]), indent=2, sort_keys=True))
