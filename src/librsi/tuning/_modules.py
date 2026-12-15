"""Resolve a bounded set of inspected definitions in already loaded modules."""

from __future__ import annotations
import __future__

import inspect
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import FunctionType, GenericAlias, ModuleType, UnionType
from typing import Any, Literal, get_args

from ..identity import FrozenMap
from ._binding import Fn, parameters
from .project import Project, _Inventory

_LITERAL = type(Literal[1, 2])


def _namespace(module: ModuleType) -> dict[str, Any]:
    # A module subclass (notably a lazy loader) can intercept even __dict__.
    # A plain dictionary lookup must not dispatch equality to a foreign key.
    if type(module) is not ModuleType:
        raise TypeError("supply already loaded plain Python modules")
    namespace = vars(module)
    if any(type(k) is not str for k in namespace):
        raise ValueError("expected plain string names in a loaded module")
    return namespace


def _plain_dict(value: Any) -> bool:
    return type(value) is dict and all(type(k) is str for k in value)


def _plain_signature(fn: FunctionType) -> bool:
    # Inspect must never follow a wrapper, parse a custom text signature,
    # or call a user-supplied annotation provider while listing a module.
    metadata = fn.__dict__
    if not _plain_dict(metadata) or not _plain_dict(fn.__kwdefaults__):
        return False
    if fn.__defaults__ is not None and type(fn.__defaults__) is not tuple:
        return False
    if {"__wrapped__", "__signature__", "__text_signature__"}.intersection(metadata):
        return False
    if inspect.iscoroutinefunction(fn):
        return False
    future = bool(fn.__code__.co_flags & __future__.annotations.compiler_flag)
    if sys.version_info >= (3, 14) and (annotate := fn.__annotate__) is not None:
        if not (
            type(annotate) is FunctionType
            and annotate.__globals__ is fn.__globals__
            and type(annotate.__code__.co_name) is str
            and type(annotate.__code__.co_filename) is str
            and annotate.__code__.co_name == "__annotate__"
            and annotate.__code__.co_posonlyargcount == 1
            and annotate.__code__.co_argcount == 1
            and annotate.__code__.co_filename == fn.__code__.co_filename
            and annotate.__code__.co_firstlineno == fn.__code__.co_firstlineno
        ):
            return False
        # Without the future, signature() requests compiler strings. Reading
        # __annotations__ here could execute the application's expressions.
        if not future:
            return True
    annotations = fn.__annotations__
    if not _plain_dict(annotations):
        return False
    for key, value in annotations.items():
        if sys.version_info < (3, 14) and key not in (fn.__kwdefaults__ or {}):
            continue
        # A replacement dictionary without a compiler provider falls back
        # to repr() in Format.STRING. Even list[opaque] can call host code.
        if (
            sys.version_info >= (3, 14)
            and not future
            and type(value) is not str
            and type(value) is not _LITERAL
            and not any(value is t for t in (None, int, bool, float, str, bytes, tuple, list, dict))
        ):
            return False
        if value is not None and not any(
            type(value) is t for t in (str, type, GenericAlias, UnionType, _LITERAL)
        ):
            return False
        if type(value) is _LITERAL and any(
            item is not None and not any(type(item) is t for t in (int, str, bool))
            for item in get_args(value)
        ):
            return False
    return True


@dataclass(frozen=True, slots=True, repr=False)
class Member:
    module: ModuleType
    module_name: str
    filename: str | None
    component: str
    symbol: str

    def read(self, namespace: dict[str, Any]) -> FunctionType | None:
        fn = namespace.get(self.symbol)
        if (
            type(fn) is FunctionType
            and fn.__globals__ is namespace
            and type(fn.__module__) is str
            and fn.__module__ == self.module_name
            and type(fn.__name__) is str
            and type(fn.__qualname__) is str
            and type(fn.__code__.co_name) is str
            and type(fn.__code__.co_qualname) is str
            and type(fn.__code__.co_filename) is str
            and fn.__name__ == fn.__qualname__ == self.symbol
        ):
            return fn
        return None

    def check(self, fn: Fn, namespace: dict[str, Any]) -> None:
        name, filename = namespace.get("__name__"), namespace.get("__file__")
        current = self.read(namespace)
        if (
            type(name) is not str
            or name != self.module_name
            or type(filename) is not type(self.filename)
            or filename != self.filename
            or current is None
            or current is not fn
            or not _plain_signature(current)
        ):
            raise ValueError("a selected module binding changed since inspection")


def _skip(row: FrozenMap, fn: FunctionType | None, source: str) -> str | None:
    if row["kind"] != "function":
        return "method"
    if row["decorated"]:
        return "decorated"
    if row["async"]:
        return "asynchronous"
    if fn is None:
        return "unavailable-binding"
    if fn.__code__.co_filename != source or fn.__code__.co_firstlineno != row["line"]:
        return "unverified-source-or-defaults"
    flags = fn.__code__.co_flags
    if flags & (inspect.CO_GENERATOR | inspect.CO_ASYNC_GENERATOR | inspect.CO_COROUTINE):
        return "generator-or-coroutine"
    if flags & (inspect.CO_VARARGS | inspect.CO_VARKEYWORDS):
        return "variable-signature"
    if not fn.__code__.co_kwonlyargcount or fn.__kwdefaults__ is None:
        return "no-literal-controls"
    if not _plain_signature(fn):
        return "unsupported-signature"
    return None


def members(
    project: Project,
    modules: Sequence[ModuleType],
    menus: Mapping[Fn, Any],
    skipped: dict[str, str],
) -> dict[Fn, Member]:
    """Look up inspected names only. Ignore imported functions, aliases and dynamic exports."""
    if (type(modules) is not tuple and type(modules) is not list) or not 1 <= len(modules) <= 64:
        raise ValueError("supply a list or tuple of one to 64 loaded modules")
    paths: dict[str, list[FrozenMap]] = {}
    module_paths = {}
    for row in project.application.components:
        path = str(project.directory / row["path"])
        paths.setdefault(path, []).append(row)
        module_paths[row["id"].partition(":")[0]] = path
    selected: dict[Fn, Member] = {}
    seen = set()
    for module in modules:
        namespace = _namespace(module)
        name = namespace.get("__name__")
        filename = namespace.get("__file__")
        if (
            type(name) is not str
            or not name
            or (filename is not None and type(filename) is not str)
        ):
            raise ValueError("use a loaded module with a plain name and source filename")
        # A trusted in-memory module can lack __file__. In that case require
        # the exact inspected module name. Project._match still verifies the
        # absolute code location, contents and defaults of each candidate.
        source = filename if filename is not None else module_paths.get(name)
        if source is None or source not in paths:
            raise ValueError("each module must identify inspected Python application code")
        if source in seen:
            raise ValueError("select each inspected module only once")
        seen.add(source)
        for row in paths[source]:
            component = row["id"]
            symbol = component.partition(":")[2]
            member = Member(module, name, filename, component, symbol)
            fn = member.read(namespace)
            if reason := _skip(row, fn, source):
                skipped[component] = reason
                continue
            assert fn is not None
            if fn not in menus and not parameters(fn):
                skipped[component] = "no-literal-controls"
                continue
            selected[fn] = member
            if len(selected) > 64:
                raise ValueError("more than 64 candidate functions, narrow modules or use allow")
    return selected


@dataclass(frozen=True, slots=True)
class ModuleProject(Project):
    """Keep namespace checks on every existing project freshness boundary."""

    original: Project = field(repr=False)
    selected: tuple[tuple[Fn, Member], ...] = field(repr=False)

    @classmethod
    def bind_members(
        cls, project: Project, owners: Mapping[Fn, Member], functions: Mapping[str, Fn]
    ) -> ModuleProject:
        return cls(
            project.directory,
            project.application,
            project.exclude,
            project,
            tuple((fn, owners[fn]) for fn in functions.values()),
        )

    def check_members(self) -> None:
        checked: dict[int, dict[str, Any]] = {}
        for fn, member in self.selected:
            key = id(member.module)
            if key not in checked:
                checked[key] = _namespace(member.module)
            member.check(fn, checked[key])

    def guard_for(self, function: Fn) -> Callable[[], None]:
        """Check just this entry at dispatch, without another project or namespace scan."""
        owner = next(member for fn, member in self.selected if fn is function)

        def check() -> None:
            if type(owner.module) is not ModuleType:
                raise ValueError("a selected module binding changed since inspection")
            owner.check(function, vars(owner.module))

        return check

    def _current(self) -> _Inventory:
        self.check_members()
        return self.original._current()
