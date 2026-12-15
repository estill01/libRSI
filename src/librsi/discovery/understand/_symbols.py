"""Index lexical bindings without importing, evaluating or compiling the project."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath

type Function = ast.FunctionDef | ast.AsyncFunctionDef
type Link = tuple[str, str]  # Module and exported name. An empty name denotes the module.


def _module(path: str) -> str | None:
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if len(parts) > 1 and parts[0] == "src":
        parts.pop(0)
    if len(parts) > 1 and parts[-1] == "__init__":
        parts.pop()
    if any(not part.isidentifier() or len(part) > 128 for part in parts):
        return None
    return ".".join(parts)


def names(node: ast.expr) -> tuple[str, ...]:
    """Match bare names and attribute chains only. Never follow a computed receiver."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute) and len(parts) < 12:
        parts.append(node.attr)
        node = node.value
    return (node.id, *reversed(parts)) if isinstance(node, ast.Name) else ()


def _owner(package: str, node: ast.ImportFrom) -> str | None:
    if not node.level:
        return node.module
    parts = package.split(".") if package else []
    if len(parts) < node.level:
        return None
    parts = parts[: len(parts) - node.level + 1]
    if node.module:
        parts.append(node.module)
    return ".".join(parts)


@dataclass
class Scope(ast.NodeVisitor):
    """Ambiguous bindings stay unresolved regardless of their ordering in the file."""

    module: str
    package: str
    body: list[ast.stmt]
    args: ast.arguments | None = None
    bindings: dict[str, Link | None] = field(default_factory=dict)
    rebound: set[str] = field(default_factory=set)
    declared: set[str] = field(default_factory=set)
    qualified: dict[str, tuple[str, ...]] = field(default_factory=dict)
    wildcard: bool = False
    _direct: set[ast.stmt] = field(init=False)

    def __post_init__(self) -> None:
        self._direct = set(self.body)
        if self.args:
            for item in ast.iter_child_nodes(self.args):
                if isinstance(item, ast.arg):
                    self.bind(item.arg)
        for node in self.body:
            self.visit(node)

    def bind(self, key: str, link: Link | None = None) -> None:
        if key in self.bindings:
            self.rebound.add(key)
            link = None
        self.bindings[key] = link

    def reference(self, name: str, attrs: tuple[str, ...]) -> tuple[Link, tuple[str, ...]] | None:
        link = self.bindings.get(name)
        if not link or self.wildcard:
            return None
        # "import pkg.child" exposes pkg.child. "import pkg" alone need not.
        if (suffix := self.qualified.get(name)) and attrs[: len(suffix)] == suffix:
            return (".".join((name, *suffix)), ""), attrs[len(suffix) :]
        return link, attrs

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            target = alias.name if alias.asname else name
            self.bind(name, (target, "") if node in self._direct else None)
            if not alias.asname and "." in alias.name:
                self.qualified[name] = tuple(alias.name.split(".")[1:])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = _owner(self.package, node)
        for alias in node.names:
            if alias.name == "*":
                self.wildcard = True
            else:
                link = (module, alias.name) if module and node in self._direct else None
                self.bind(alias.asname or alias.name, link)

    def _define(self, node: Function | ast.ClassDef) -> None:
        # A conditional or nested definition is not a known top-level reference.
        link = (self.module, node.name) if node in self._direct and self.args is None else None
        if link:
            self.declared.add(node.name)
        self.bind(node.name, link)

    visit_FunctionDef = _define
    visit_AsyncFunctionDef = _define
    visit_ClassDef = _define

    def visit_Lambda(self, node: ast.Lambda) -> None:
        pass

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)) and (chain := names(node)):
            self.bind(chain[0])
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self.bind(node.name)
        self.generic_visit(node)

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        if node.name:
            self.bind(node.name)
        self.generic_visit(node)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        if node.name:
            self.bind(node.name)

    def visit_MatchMapping(self, node: ast.MatchMapping) -> None:
        if node.rest:
            self.bind(node.rest)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in {
            "exec",
            "globals",
            "locals",
            "setattr",
            "delattr",
        }:
            self.wildcard = True
        self.generic_visit(node)


@dataclass
class Module:
    name: str
    path: str
    tree: ast.Module
    scope: Scope = field(init=False)

    def __post_init__(self) -> None:
        package = self.name if self.path.endswith("/__init__.py") else self.name.rpartition(".")[0]
        self.scope = Scope(self.name, package, self.tree.body)


@dataclass
class Definition:
    module: Module
    node: Function
    owner: str = ""
    scope: Scope = field(init=False)

    def __post_init__(self) -> None:
        self.scope = Scope(
            self.module.name, self.module.scope.package, self.node.body, self.node.args
        )

    @property
    def identifier(self) -> str:
        prefix = self.owner + "." if self.owner else ""
        return f"{self.module.name}:{prefix}{self.node.name}"

    @property
    def test(self) -> bool:
        path = PurePosixPath(self.module.path)
        return (
            path.name.startswith("test_") or path.name.endswith("_test.py") or "tests" in path.parts
        )

    @property
    def benchmark(self) -> bool:
        path = PurePosixPath(self.module.path)
        return (
            path.stem.startswith(("bench_", "benchmark_"))
            or path.stem in {"bench", "benchmark"}
            or len(path.parts) == 1
            and path.stem.startswith("eval")
            or bool({"benchmarks", "evaluations", "bench"} & set(path.parts))
            or self.node.name.startswith(("bench_", "benchmark_"))
            or self.test
            and any(arg.arg == "benchmark" for arg in self.node.args.args)
        )

    def builtin(self, name: str) -> bool:
        return all(
            not scope.wildcard and name not in scope.bindings
            for scope in (self.scope, self.module.scope)
        )


def _definitions(module: Module) -> Iterable[Definition]:
    for node in module.tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield Definition(module, node)
        elif isinstance(node, ast.ClassDef):
            for member in node.body:
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                    yield Definition(module, member, node.name)


@dataclass
class Index:
    modules: dict[str, Module] = field(default_factory=dict)
    functions: dict[str, Definition] = field(default_factory=dict)
    questions: list[str] = field(default_factory=list)
    ambiguous: set[str] = field(default_factory=set)

    @classmethod
    def build(cls, entries: Mapping[str, bytes]) -> Index:
        index = cls()
        paths: dict[str, list[str]] = defaultdict(list)
        for path in sorted(entries):
            if not path.endswith(".py"):
                continue
            import_name = _module(path)
            if import_name is None:
                index.questions.append("Which importable name identifies the skipped Python file?")
                continue
            paths[import_name].append(path)
        remaining = 1_000_000
        for name, sources in sorted(paths.items()):
            parts = name.split(".")
            parents = [".".join(parts[:n]) for n in range(1, len(parts))]
            if len(sources) != 1 or any(
                parent in index.ambiguous
                or parent in index.modules
                and not index.modules[parent].path.endswith("/__init__.py")
                for parent in parents
            ):
                index.ambiguous.add(name)
                index.questions.append(f"Which source owns the ambiguous module {name}?")
                continue
            path = sources[0]
            try:
                tree = ast.parse(entries[path].decode("utf-8"), filename=path)
                remaining -= sum(1 for _ in ast.walk(tree))
                if remaining < 0:
                    raise OverflowError("project exceeds the analysis budget")
                module = Module(name, path, tree)
                definitions = list(_definitions(module))
            except (ValueError, SyntaxError, RecursionError):
                index.questions.append(f"Which parser or host can inspect {path}?")
                index.ambiguous.add(name)
                continue
            except OverflowError as exc:
                raise ValueError("exclude files to stay within the Python analysis budget") from exc
            index.modules[name] = module
            for item in definitions:
                key = item.identifier
                # The same ID may be repeated at thousands of call sites.
                if len(key.encode("utf-8")) > 384:
                    raise ValueError("select components with identifiers up to 384 UTF-8 bytes")
                export = item.owner or item.node.name
                if (
                    key in index.functions
                    or key in index.ambiguous
                    or module.scope.bindings.get(export) != (name, export)
                ):
                    index.ambiguous.add(key)
                    index.functions.pop(key, None)
                    index.questions.append(f"Which implementation owns the rebound name {key}?")
                    continue
                if len(index.functions) >= 8192:
                    raise ValueError("select a smaller project with at most 8192 functions")
                index.functions[key] = item
        return index

    def resolve(self, reference: Link, attrs: tuple[str, ...] = ()) -> str | None:
        """Follow only static imports and re-exports, with bounded cycles and no guessing."""
        module, name = reference
        for _ in range(16):
            source = self.modules.get(module)
            if module in self.ambiguous or (source and source.scope.wildcard):
                return None
            allow_child = bool(name)
            if not name:
                if not attrs:
                    return None
                name, *rest = attrs
                attrs = tuple(rest)
            key = f"{module}:{name}"
            if key in self.ambiguous:
                return None
            if source and name in source.scope.bindings:
                link = source.scope.bindings[name]
                if link is None:
                    return None
                if link == (module, name):
                    target = ".".join((key, *attrs))
                    if (
                        attrs
                        and f"{module}.{name}" in self.modules
                        and name not in source.scope.declared
                    ):
                        module, name = f"{module}.{name}", ""
                        continue
                    return target if target in self.functions else None
                if ref := source.scope.reference(name, attrs):
                    (module, name), attrs = ref
                else:
                    return None
            elif allow_child:
                # Also handle a namespace package and "from package import submodule".
                module, name = f"{module}.{name}", ""
            else:
                return None
        return None

    def call(self, item: Definition, expression: ast.expr) -> str | None:
        chain = names(expression)
        if not chain or item.scope.wildcard:
            return None
        name, *attrs = chain
        if name in ("self", "cls") and item.owner and len(attrs) == 1:
            parameters = item.node.args
            positional = parameters.posonlyargs or parameters.args
            if (
                not positional
                or positional[0].arg != name
                or name in item.scope.rebound
                or any(
                    names(decorator) == ("staticmethod",) for decorator in item.node.decorator_list
                )
            ):
                return None
            return self.resolve((item.module.name, item.owner), tuple(attrs))
        for scope in (item.scope, item.module.scope):
            if scope.wildcard:
                break
            if name in scope.bindings:
                ref = scope.reference(name, tuple(attrs))
                return self.resolve(*ref) if ref else None
        return None
