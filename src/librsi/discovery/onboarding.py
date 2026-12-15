"""Optional read-only project discovery and immutable host registrations.

Inventory is metadata only. A trusted host independently selects entry points,
interprets regression cases and grants any execution capability.
"""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import os
import re
import stat
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from ..sessions.host import Host
from ..sessions.planning import Plan, Request, plan

if TYPE_CHECKING:
    from .invention import Artifact

_SKIP = re.compile(
    r"(^\.|__pycache__|\.egg-info|^venv$|^node_modules$|^vendor$|^build$|^dist$|"
    r"credential|password|secret|token|private|apikey|api[_-]key|holdout|heldout|labels?|^auth[._-])",
    re.I,
)
_SECRET = re.compile(
    # An ordinary language tokenizer is not a credential declaration. Keep
    # literal token lists and prefixed names such as auth_tokens excluded.
    rb"(?i)(?:password|passphrase|secret|api[_-]?key|credential"
    rb"|(?<=\w)token|token(?!s[ \t]*=[ \t]*\w+(?:\.(?:lower|strip|casefold)\(\))*\.split\())\w*\s*[=:]"
    rb"|-----BEGIN [A-Z ]*PRIVATE KEY|(?:sk[-_]|gh[oprsu]_)[a-zA-Z0-9_-]{16,}"
    rb"|://[^/\s:@]+:[^/\s@]+@"
)
_DATA_SECRET = re.compile(
    rb"(?i)(?:password|passphrase|secret|token|api[_-]?key|credential)\w*['\"]\s*[=:]"
)
_LOCKS = {
    "uv.lock",
    "poetry.lock",
    "requirements.txt",
    "Pipfile.lock",
    "package-lock.json",
    "Cargo.lock",
}
_MAX_FILE = 512 * 1024


def _content_rules() -> tuple[re.Pattern[bytes], re.Pattern[bytes]]:
    return _SECRET, _DATA_SECRET


@dataclass(frozen=True, slots=True, repr=False)
class _Screened:
    """Only previously accepted bytes at the same path can reuse a content check."""

    files: FrozenMap
    rules: tuple[re.Pattern[bytes], re.Pattern[bytes]]

    def accepts(self, path: str, data: bytes) -> bool:
        expected = self.files.get(path)
        return (
            expected is not None
            and self.rules == _content_rules()
            and hashlib.sha256(data).hexdigest() == expected
        )


@dataclass(frozen=True)
class Inspection:
    files: FrozenMap
    entry_points: tuple[str, ...]
    components: tuple[str, ...]
    tests: tuple[str, ...]
    evaluations: tuple[str, ...]
    locks: tuple[str, ...]
    resources: tuple[str, ...]
    questions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap({"schema": "discovery.inventory.v1", **vars(self)}).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True)
class DiscoveryTarget:
    """Trusted operator binding. Export is pure and receives only the selected configuration."""

    host: Host
    inspection: Inspection | None = None
    exporter: Callable[[Mapping[str, Any], str], Artifact] | None = field(default=None, repr=False)
    recheck: Callable[[], None] | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if type(self.host) is not Host or self.host.discovery is None:
            raise TypeError("register a host with a discovery grant")
        if (
            self.inspection
            and self.host.discovery.dependencies.get("project") != self.inspection.root
        ):
            raise ValueError("inspection must be bound to the host project dependency")


def _read(fd: int, name: str, path: str, screened: _Screened | None) -> bytes | None:
    # Resolve only a basename relative to a directory descriptor. O_NONBLOCK
    # prevents a replacement FIFO from stalling the read before fstat.
    if not stat.S_ISREG(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
        return None
    child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(child, "rb") as stream:
        info = os.fstat(child)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _MAX_FILE:
            return None
        data = stream.read(_MAX_FILE + 1)
    if len(data) > _MAX_FILE:
        return None
    if screened is not None and screened.accepts(path, data):
        return data
    if _SECRET.search(data) or (not name.endswith(".py") and _DATA_SECRET.search(data)):
        return None
    return data


def _inventory(
    path: str | Path, exclude: Sequence[str] = (), *, screened: _Screened | None = None
) -> dict[str, bytes]:
    """Read only bounded allowlisted paths. Never traverse links or load Python packages."""
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("supply an authorized local project directory, without symlinks")
    if not hasattr(os, "fwalk") or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("project inspection requires descriptor-relative file access")
    if isinstance(exclude, str):
        raise TypeError("supply a sequence of relative exclusion patterns")
    entries: dict[str, bytes] = {}
    budget = 16 * 1024 * 1024
    remaining = 4096
    for root, dirs, names, fd in os.fwalk(path, follow_symlinks=False):
        relative = Path(root).relative_to(path)
        remaining -= len(names) + len(dirs)
        if remaining < 0 or len(relative.parts) > 32:
            raise ValueError("select a smaller project or exclude unrelated directories")

        def allowed(name: str, base: Path = relative) -> bool:
            return not _SKIP.search(name) and not any(
                fnmatch.fnmatch((base / name).as_posix(), p) for p in exclude
            )

        dirs[:] = sorted(name for name in dirs if allowed(name))
        for name in sorted(names):
            if not allowed(name) or not (
                name.endswith(".py")
                or name in _LOCKS
                or name == "pyproject.toml"
                or re.search(r"[-_.]v\d+([._]\d+)*\.(?:csv|json|txt)$", name)
            ):
                continue
            key = (relative / name).as_posix()
            data = _read(fd, name, key, screened)
            if data is not None:
                budget -= len(data)
                if budget < 0:
                    raise ValueError("project exceeds the 16 MiB inspection budget")
                entries[key] = data
    return entries


def _inspect(entries: Mapping[str, bytes]) -> Inspection:
    tests, evaluations, locks, resources = [], [], [], []
    components: set[str] = set()
    declarations: set[str] = set()
    errors = []
    for path, data in entries.items():
        p = Path(path)
        if p.name in _LOCKS:
            locks.append(path)
        elif p.name == "pyproject.toml":
            if p.parent != Path("."):
                continue
            try:
                config = tomllib.loads(data.decode("utf-8"))
                scripts = config.get("project", {}).get("scripts", {})
                if not isinstance(scripts, dict):
                    raise ValueError
                for value in scripts.values():
                    if not isinstance(value, str) or not re.fullmatch(r"[\w.]+:\w+", value):
                        raise ValueError
                    declarations.add(value)
            except (ValueError, AttributeError, RecursionError):
                errors.append("Which entry point replaces the unresolved project script metadata?")
        elif p.name.startswith("test_") or p.name.endswith("_test.py") or "tests" in p.parts:
            tests.append(path)
        elif p.stem.startswith(("eval", "benchmark")) or "evaluations" in p.parts:
            evaluations.append(path)
        elif p.suffix != ".py":
            resources.append(path)
        else:
            try:
                tree = ast.parse(data.decode("utf-8"), filename=path)
            except (ValueError, SyntaxError, RecursionError):
                errors.append(f"Which compatible parser or host can inspect {path}?")
                continue
            parts = p.with_suffix("").parts
            if parts[0] == "src" and len(parts) > 1:
                parts = parts[1:]
            module = ".".join(parts).removesuffix(".__init__")
            for node in tree.body:
                if isinstance(
                    node, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and not node.name.startswith("_"):
                    components.add(f"{module}:{node.name}")
    known = declarations or {
        k for k in components if k.split(":")[-1] in {"main", "run", "solve", "predict", "respond"}
    }
    if not known and len(components) == 1:
        known = components
    if len(known) != 1 or not known <= components:
        errors.append("Which module:function is the authorized application entry point?")
    if not (tests or evaluations):
        errors.append(
            "Which trusted tests or independent reference measure the requested behavior?"
        )
    return Inspection(
        FrozenMap({p: hashlib.sha256(data).hexdigest() for p, data in entries.items()}),
        tuple(sorted(known)),
        tuple(sorted(components)),
        tuple(tests),
        tuple(evaluations),
        tuple(locks),
        tuple(resources),
        tuple(dict.fromkeys(errors)),
    )


def inspect_project(path: str | Path, *, exclude: Sequence[str] = ()) -> Inspection:
    """Produce a deterministic draft without importing the project or loading test labels."""
    return _inspect(_inventory(path, exclude))


def blueprint(host: Host, request: Request) -> Plan:
    """Resolve all five inputs through the session's immutable plan and registration."""
    return plan(host, request)
