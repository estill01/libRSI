"""Conservative call graph edges from plain, locally constructed Python objects."""

from __future__ import annotations

import ast
from collections import Counter

from ._cases import _accepts
from ._symbols import Definition, Index, names

# A method ID maps to the constructor that needs to accept the initial call.
type Methods = dict[str, Definition | None]


def _simple_class(node: ast.ClassDef) -> bool:
    if node.bases or node.keywords or node.decorator_list or node.type_params:
        return False
    methods = set()
    written = set()
    for member in node.body:
        if isinstance(member, ast.Pass) or (
            isinstance(member, ast.Expr) and isinstance(member.value, ast.Constant)
        ):
            continue
        if not isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
            return False
        positional = member.args.posonlyargs or member.args.args
        if (
            member.decorator_list
            or not positional
            or positional[0].arg != "self"
            or member.name in methods
            or member.name.startswith("__")
            and member.name != "__init__"
            or member.name == "__init__"
            and isinstance(member, ast.AsyncFunctionDef)
        ):
            return False
        methods.add(member.name)
        # Do not trust method lookup if the instance escapes, an attribute
        # shadows a method or a class can intercept ordinary dispatch.
        for statement in member.body:
            for child in ast.walk(statement):
                if isinstance(child, ast.Attribute):
                    if child.attr.startswith("__"):
                        return False
                    if isinstance(child.ctx, ast.Store | ast.Del):
                        written.add(child.attr)
                if isinstance(child, ast.Name) and child.id in {"exec", "eval", "locals", "vars"}:
                    return False
                if not isinstance(child, ast.Attribute) and any(
                    isinstance(arg, ast.Name) and arg.id == "self"
                    for arg in ast.iter_child_nodes(child)
                ):
                    return False
    return methods.isdisjoint(written)


def service_methods(index: Index) -> Methods:
    """Index each class once, even if many callers construct it."""
    result: Methods = {}
    for module in index.modules.values():
        for node in module.tree.body:
            if not isinstance(node, ast.ClassDef) or not _simple_class(node):
                continue
            prefix = f"{module.name}:{node.name}."
            init = index.functions.get(prefix + "__init__")
            for member in node.body:
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                    key = prefix + member.name
                    if key in index.functions and member.name != "__init__":
                        result[key] = init
    return result


def _bound(fn: Definition, call: ast.Call) -> bool:
    # Check an ordinary method's positional receiver without changing the
    # parsed call, executing a descriptor or evaluating any argument.
    return (
        len(call.args) + len(call.keywords) <= 32
        and not any(isinstance(arg, ast.Starred) for arg in call.args)
        and _accepts(
            fn,
            ast.Call(func=call.func, args=[ast.Constant(None), *call.args], keywords=call.keywords),
        )
    )


def _resolve(
    index: Index, item: Definition, methods: Methods, init: ast.Call, method: str, call: ast.Call
) -> str | None:
    chain = names(init.func)
    if not chain or chain[0] in item.scope.bindings or sum(map(len, chain)) > 384:
        return None
    ref = item.module.scope.reference(chain[0], (*chain[1:], method))
    target = index.resolve(*ref) if ref else None
    if not target or target not in methods or not _bound(index.functions[target], call):
        return None
    constructor = methods[target]
    if constructor is None:
        return None if init.args or init.keywords else target
    return target if _bound(constructor, init) else None


def instance_calls(index: Index, item: Definition, methods: Methods) -> dict[ast.Call, str]:
    """Follow single assignments in the outer function body and inline constructions."""
    # A generic function or its enclosing class can capture the name of
    # a type parameter instead of the same-named class in the module.
    if (
        not methods
        or item.scope.wildcard
        or item.module.scope.wildcard
        or item.node.type_params
        or item.owner
        and item.identifier not in methods
    ):
        return {}
    assignments: dict[str, ast.Call] = {}
    uses: Counter[str] = Counter()
    possible: dict[ast.Call, tuple[str | None, str]] = {}
    prefix = True
    for position, statement in enumerate(item.node.body):
        if position == 0 and ast.get_docstring(item.node, clean=False) is not None:
            continue  # A docstring can precede the guard clauses.
        # Either the caller exits here or all later construction is still
        # unconditional. Inspect the guard for hazards but infer no receiver
        # from a conditional expression or statement inside the guard itself.
        prefix = (
            prefix
            and isinstance(statement, ast.If)
            and not statement.orelse
            and len(statement.body) == 1
            and isinstance(statement.body[0], ast.Return | ast.Raise)
        )
        for node in ast.walk(statement):
            if prefix and node is statement:
                continue
            if isinstance(
                node,
                ast.Global
                | ast.Nonlocal
                | ast.NamedExpr
                | ast.FunctionDef
                | ast.AsyncFunctionDef
                | ast.ClassDef
                | ast.Lambda
                | ast.If
                | ast.IfExp
                | ast.BoolOp
                | ast.Match
                | ast.Try
                | ast.TryStar
                | ast.GeneratorExp,
            ):
                return {}
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node.id in {"eval", "vars", "getattr", "hasattr"}:
                    return {}
                uses[node.id] += 1
            if prefix or not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            receiver = node.func.value
            local = receiver.id if isinstance(receiver, ast.Name) else None
            init = assignments.get(local) if local else receiver
            if isinstance(init, ast.Call) and (
                target := _resolve(index, item, methods, init, node.func.attr, node)
            ):
                possible[node] = local, target
                if local:
                    uses[local] -= 1
        # An assignment cannot supply a receiver for its own initializer.
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            name = statement.targets[0]
        elif isinstance(statement, ast.AnnAssign):
            name = statement.target
        else:
            continue
        if (
            isinstance(name, ast.Name)
            and name.id not in item.scope.rebound
            and name.id not in {"self", "cls"}
            and isinstance(statement.value, ast.Call)
        ):
            assignments[name.id] = statement.value
    # A bare reference can alias or mutate the instance. Any unrecognized
    # use removes every tentative edge for this local.
    return {
        call: target for call, (local, target) in possible.items() if not local or not uses[local]
    }
