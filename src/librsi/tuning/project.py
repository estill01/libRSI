"""Link an authorized host function to one inspected project without loading its code."""

from __future__ import annotations

import ast
import hashlib
import inspect
import marshal
import warnings
from asyncio import current_task
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from threading import get_ident
from types import CodeType

from ..discovery.onboarding import _content_rules, _inventory, _Screened
from ..discovery.understand import (
    ApplicationMap,
    Example,
    _scan_entries,
    literal_examples,
    understand,
)
from ._binding import Fn
from ._cases import Case

type _Module = dict[tuple[int, str], tuple[CodeType, ast.arguments]]


def _compile_module(data: bytes, filename: Path) -> _Module:
    """Index top-level definitions without importing or executing the module."""
    text = data.decode("utf-8-sig")
    declarations = {
        (node.lineno, node.name): node.args
        for node in ast.parse(text, filename=str(filename)).body
        if isinstance(node, ast.FunctionDef)
    }
    module = compile(text, str(filename), "exec", dont_inherit=True)
    return {
        key: (item, declarations[key])
        for item in module.co_consts
        if isinstance(item, CodeType)
        and (key := (item.co_firstlineno, item.co_name)) in declarations
    }


@dataclass(slots=True, repr=False)
class _Inventory:
    """Only one verified inventory can share its module index."""

    files: dict[str, bytes]
    modules: dict[Path, _Module] = field(default_factory=dict, init=False)


def _task() -> object:
    try:
        return current_task()
    except RuntimeError:  # Ordinary synchronous callers have no running event loop.
        return None


@dataclass(slots=True, repr=False)
class _Bindings:
    owner: Project
    inventory: _Inventory
    panels: dict[str, tuple[Example, ...] | None]
    thread: int = field(default_factory=get_ident)
    task: object = field(default_factory=_task)
    bound: dict[str, Fn] = field(default_factory=dict)


_active: ContextVar[dict[int, _Bindings] | None] = ContextVar("project_bindings", default=None)


def _defaults_match(args: ast.arguments, function: Fn) -> bool:
    """Defaults live in the module code, outside the function bytecode."""
    positional = tuple(ast.literal_eval(expr) for expr in args.defaults)
    named = {
        arg.arg: ast.literal_eval(expr)
        for arg, expr in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        if expr is not None
    }
    actual = (function.__defaults__ or (), function.__kwdefaults__ or {})
    return marshal.dumps((positional, named), 2) == marshal.dumps(actual, 2)


@dataclass(frozen=True, slots=True)
class Project:
    """A local, bounded source snapshot. The host registers an already loaded callable."""

    directory: Path = field(repr=False)
    application: ApplicationMap = field(repr=False)
    exclude: tuple[str, ...] = field(repr=False)
    _screened: _Screened | None = field(default=None, init=False, repr=False, compare=False)

    @classmethod
    def inspect(cls, directory: str | Path, *, exclude: Sequence[str] = ()) -> Project:
        if isinstance(exclude, str):
            raise TypeError("supply a sequence of exclusion patterns")
        path = Path(directory).absolute()
        patterns = tuple(exclude)
        rules = _content_rules()
        project = cls(path, understand(path, exclude=patterns), patterns)
        # A supplied or replaced ApplicationMap alone cannot attest that the
        # content checks ran. Only an actual inspection can seed this snapshot.
        if rules == _content_rules():
            screened = _Screened(project.application.inspection.files, rules)
            object.__setattr__(project, "_screened", screened)
        return project

    def _current(self) -> _Inventory:
        if any(p.is_symlink() for p in self.directory.parents):
            raise ValueError("project path changed since inspection")
        entries = _inventory(self.directory, self.exclude, screened=self._screened)
        if {
            k: hashlib.sha256(v).hexdigest() for k, v in entries.items()
        } != self.application.inspection.files:
            raise ValueError("project changed since inspection")
        return _Inventory(entries)

    def check(self) -> None:
        """Refuse a stale result on reopen or before a local decision."""
        self._current()

    @contextmanager
    def _binding_phase(self, names: Collection[str]) -> Iterator[None]:
        """Share one analysis for a synchronous batch of approved bindings.

        Never span an application replay or trial. An ordinary check always
        reads from disk, including checks made inside this scope.
        """
        inventory = self._current()
        application, cases = _scan_entries(inventory.files)
        if application.root != self.application.root:
            raise ValueError("application map changed since inspection")
        panels = {
            name: None if name in cases.conflicts else tuple(cases.examples.get(name, {}).values())
            for name in names
        }
        del application, cases
        phase = _Bindings(self, inventory, panels)
        local = {id(self): phase}
        token = _active.set(local)
        try:
            yield
        finally:
            # ContextVar.reset alone cannot disarm a copied context.
            local.clear()
            _active.reset(token)
        # Only a successful phase can hand off windows or comparisons.
        self.check()
        for name, function in phase.bound.items():
            if self._match(function, inventory)[0] != name:
                raise ValueError("a selected implementation changed during binding")

    def _bindings(self) -> _Bindings | None:
        local = _active.get()
        phase = local.get(id(self)) if local else None
        if (
            phase is not None
            and phase.owner is self
            and phase.thread == get_ident()
            and phase.task is _task()
        ):
            return phase
        return None

    def _binding_inventory(self, name: str, substitutes: Mapping[str, Fn]) -> _Inventory:
        """Verify substitutes against the same files as their selected incumbent."""
        phase = self._bindings()
        if phase is not None and name in phase.panels:
            phase.bound.update(substitutes)
            return phase.inventory
        return self._current()

    def _match(self, function: Fn, entries: _Inventory) -> tuple[str, ast.arguments]:
        """Resolve a callable in a single inspected snapshot without reading test inputs."""
        if not inspect.isfunction(function):
            raise TypeError("bind a plain synchronous module-level function")
        code = function.__code__
        filename = Path(code.co_filename)
        matches = [
            c
            for c in self.application.components
            if filename == self.directory / c["path"]
            and code.co_firstlineno == c["line"]
            and c["kind"] == "function"
            and not c["decorated"]
            and not c["async"]
            and c["id"].split(":")[-1] == code.co_qualname
        ]
        if len(matches) != 1:
            raise ValueError("supply the exact inspected, undecorated module-level function")
        row = matches[0]
        # Recompile the approved UTF-8 source for bytecode comparison only. Do
        # not evaluate defaults, decorators, annotations or module statements.
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                if filename not in entries.modules:
                    entries.modules[filename] = _compile_module(
                        entries.files[row["path"]], filename
                    )
                declaration = entries.modules[filename].get((code.co_firstlineno, code.co_name))
                defaults = declaration is not None and _defaults_match(declaration[1], function)
        except (SyntaxError, ValueError, RecursionError, TypeError):
            raise ValueError("could not verify the loaded function against this source") from None
        if (
            declaration is None
            or not defaults
            or marshal.dumps(declaration[0], 2) != marshal.dumps(code, 2)
        ):
            raise ValueError("loaded function differs from inspected source")
        return str(row["id"]), declaration[1]

    def bind(self, function: Fn) -> tuple[str, tuple[Case, ...]]:
        """Match the supplied function, its source bytes and the independent inventory."""
        phase = self._bindings()
        if phase is not None:
            name, _ = self._match(function, phase.inventory)
            if name in phase.panels:
                # Each selected component gets exactly one panel. Rebinding
                # must never reuse mutable test data handed to a caller.
                panel = phase.panels.pop(name)
                if panel is None:
                    raise ValueError("the same input has conflicting expected results")
                phase.bound[name] = function
                return name, tuple(Case.call(a, kw, expected=y) for a, kw, y in panel)
        name, _ = self._match(function, self._current())
        fixtures = literal_examples(
            self.directory, name, expected_root=self.application.root, exclude=self.exclude
        )
        return name, tuple(
            Case.call(args, kwargs, expected=answer) for args, kwargs, answer in fixtures
        )
