"""Link an authorized host function to one inspected project without loading its code."""

from __future__ import annotations

import ast
import hashlib
import inspect
import marshal
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType

from ..discovery.onboarding import _inventory
from ..discovery.understand import ApplicationMap, literal_examples, understand
from ._binding import Fn
from ._cases import Case


def _defaults_match(text: str, function: Fn) -> bool:
    """Defaults live in the module code, outside the function bytecode."""
    for node in ast.parse(text).body:
        if (
            isinstance(node, ast.FunctionDef)
            and node.lineno == function.__code__.co_firstlineno
            and node.name == function.__code__.co_name
        ):
            positional = tuple(ast.literal_eval(expr) for expr in node.args.defaults)
            named = {
                arg.arg: ast.literal_eval(expr)
                for arg, expr in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
                if expr is not None
            }
            actual = (function.__defaults__ or (), function.__kwdefaults__ or {})
            return marshal.dumps((positional, named), 2) == marshal.dumps(actual, 2)
    return False


@dataclass(frozen=True, slots=True)
class Project:
    """A local, bounded source snapshot. The host registers an already loaded callable."""

    directory: Path = field(repr=False)
    application: ApplicationMap = field(repr=False)
    exclude: tuple[str, ...] = field(repr=False)

    @classmethod
    def inspect(cls, directory: str | Path, *, exclude: Sequence[str] = ()) -> Project:
        if isinstance(exclude, str):
            raise TypeError("supply a sequence of exclusion patterns")
        path = Path(directory).absolute()
        patterns = tuple(exclude)
        return cls(path, understand(path, exclude=patterns), patterns)

    def _current(self) -> dict[str, bytes]:
        if any(p.is_symlink() for p in self.directory.parents):
            raise ValueError("project path changed since inspection")
        entries = _inventory(self.directory, self.exclude)
        if {
            k: hashlib.sha256(v).hexdigest() for k, v in entries.items()
        } != self.application.inspection.files:
            raise ValueError("project changed since inspection")
        return entries

    def check(self) -> None:
        """Refuse a stale result on reopen or before a local decision."""
        self._current()

    def _match(self, function: Fn, entries: dict[str, bytes]) -> str:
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
                text = entries[row["path"]].decode("utf-8-sig")
                module = compile(text, str(filename), "exec", dont_inherit=True)
                defaults = _defaults_match(text, function)
        except (SyntaxError, ValueError, RecursionError, TypeError):
            raise ValueError("could not verify the loaded function against this source") from None
        if not defaults or not any(
            isinstance(item, CodeType) and marshal.dumps(item, 2) == marshal.dumps(code, 2)
            for item in module.co_consts
        ):
            raise ValueError("loaded function differs from inspected source")
        return str(row["id"])

    def bind(self, function: Fn) -> tuple[str, tuple[Case, ...]]:
        """Match the supplied function, its source bytes and the independent inventory."""
        name = self._match(function, self._current())
        fixtures = literal_examples(
            self.directory, name, expected_root=self.application.root, exclude=self.exclude
        )
        return name, tuple(
            Case.call(args, kwargs, expected=answer) for args, kwargs, answer in fixtures
        )
