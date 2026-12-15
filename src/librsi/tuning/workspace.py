"""Read-only discovery of local measurement boundaries across a mixed workspace."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import stat
import tomllib
import warnings
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import Any

from ..discovery.onboarding import _DATA_SECRET, _SECRET, _SKIP, _inspect
from ..discovery.understand import ApplicationMap, _describe
from ..discovery.understand._symbols import Index
from ..identity import FrozenMap, digest
from .activity import Activity, Opportunity

_MANIFESTS = {"package.json": "node", "Cargo.toml": "cargo", "go.mod": "go"}
_BUILD = ("target", "coverage", "out", "generated")
_MAX_ENTRIES = 16_384
_MAX_BYTES = 4 * 1024 * 1024
_MAX_MANIFESTS = 128
_MAX_FILE = 256 * 1024
_MAX_TARGETS = 1024
_PYTHON_BYTES = 16 * 1024 * 1024
_WORD = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,95}")
_DIR = re.compile(r"@?[A-Za-z0-9_][A-Za-z0-9._-]{0,95}")
_ADVICE = {
    "entry": "Measure representative requests separately from startup and check output parity.",
    "test": "Compare setup and test time on the same cases. Preserve assertions and failures.",
    "benchmark": "Repeat a fixed workload with the same warmup and verify the result.",
    "script": "Measure the complete task first, then time its most expensive stages separately.",
    "module": "Split the aggregate by operation before choosing a change to the module.",
    "library": "Measure one public operation with representative inputs and a known answer.",
}
_TOO_LARGE = "Only part of the workspace fit the scan limits. Select a subdirectory or exclude unrelated trees."
_OMITTED = "Some project files were unreadable, malformed, sensitive, linked or outside the supported formats."
type Rows = tuple[FrozenMap, ...]
type Declaration = tuple[str, str, str]


def _trackable(name: str) -> bool:
    return len(name) <= 256 and name.isprintable()


@dataclass(frozen=True, slots=True)
class Workspace:
    """A local Python map plus non-Python declarations, without executable commands."""

    application: ApplicationMap | None
    projects: Rows
    targets: Rows
    questions: tuple[str, ...]
    limits: tuple[str, ...]

    @property
    def opportunities(self) -> Rows:
        python = self.application.opportunities if self.application else ()
        return python + tuple(
            FrozenMap(
                {
                    "component": target["id"],
                    "path": target["path"],
                    "kind": target["kind"],
                    "unit": "nanoseconds",
                    "reason": _ADVICE[target["kind"]],
                }
            )
            for target in self.targets
        )

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "tuning.workspace.v1",
            "application": self.application.to_dict() if self.application else None,
            "projects": [item.to_dict() for item in self.projects],
            "targets": [item.to_dict() for item in self.targets],
            "opportunities": [item.to_dict() for item in self.opportunities],
            "questions": list(self.questions),
            "limits": list(self.limits),
        }

    def rank(
        self, activity: Activity, *, focus: str = "auto", minimum_calls: int = 3
    ) -> tuple[Opportunity, ...]:
        """Rank only discovered names. Other observed work still counts toward total shares."""
        rows = self.targets + (self.application.components if self.application else ())
        return activity.rank(
            application=self,
            focus=focus,
            minimum_calls=minimum_calls,
            components=tuple(row["id"] for row in rows if _trackable(row["id"])),
        )


@contextmanager
def _directory(path: Path, parent: int | None = None) -> Iterator[int]:
    """Open each ancestor without following links, then stay relative to that descriptor."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.parts[0], flags, dir_fd=parent)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@dataclass
class _Files:
    allowance: int
    per_file: int
    count: int
    files: dict[PurePosixPath, bytes] = field(default_factory=dict)
    attempts: int = 0
    exceeded: bool = False
    omitted: bool = False

    def read(self, directory: int, file: PurePosixPath) -> None:
        if self.attempts >= self.count or not self.allowance:
            self.exceeded = True
            return
        self.attempts += 1
        # Check before opening and again on the actual descriptor. A changed
        # file or a replacement FIFO must not bypass the read budget.
        before = os.stat(file.name, dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            self.omitted = True
            return
        fd = os.open(file.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb", buffering=0) as stream:
            start = os.fstat(fd)
            if (
                not stat.S_ISREG(start.st_mode)
                or start.st_nlink != 1
                or not os.path.samestat(before, start)
            ):
                self.omitted = True
                return
            if start.st_size > min(self.per_file, self.allowance):
                self.exceeded = True
                return
            data = stream.read(start.st_size)
            self.allowance -= len(data)
            end = os.fstat(fd)
        if (
            len(data) != start.st_size
            or end.st_nlink != 1
            or (end.st_size, end.st_mtime_ns) != (start.st_size, start.st_mtime_ns)
            or _SECRET.search(data)
            or _DATA_SECRET.search(data)
        ):
            self.omitted = True
            return
        self.files[file] = data


@dataclass
class _Inventory:
    exclude: tuple[str, ...]
    metadata: _Files
    sources: _Files | None
    remaining: int
    limits: set[str] = field(default_factory=set)
    modules: set[PurePosixPath] = field(default_factory=set)
    go_files: set[tuple[PurePosixPath, str]] = field(default_factory=set)

    def collect(self, fd: int, base: PurePosixPath) -> None:
        if len(base.parts) > 24 or self.remaining <= 0:
            self.limits.add(_TOO_LARGE)
            return
        with os.scandir(fd) as entries:
            batch = list(islice(entries, self.remaining + 1))
        self.remaining -= len(batch)
        if self.remaining < 0:
            # Never choose a filesystem-order prefix within an oversized directory.
            self.limits.add(_TOO_LARGE)
            return
        children = []
        for entry in sorted(batch, key=lambda e: e.name):
            name = entry.name
            file = base / name
            if name == "go.mod":
                self.modules.add(base)  # An excluded nested module is still a boundary.
            if (
                _SKIP.search(name)
                or _SECRET.search(os.fsencode(name))
                or name in _BUILD
                or any(fnmatch.fnmatchcase(str(file), p) for p in self.exclude)
            ):
                continue
            try:
                if name in _MANIFESTS:
                    self.metadata.read(fd, file)
                elif entry.is_dir(follow_symlinks=False):
                    if _DIR.fullmatch(name) and len(str(file)) <= 144:
                        children.append(name)
                    else:
                        self.limits.add(
                            "Some directory names were too long or outside the supported character set."
                        )
                elif entry.is_file(follow_symlinks=False):
                    if self.sources and (name.endswith(".py") or name == "pyproject.toml"):
                        if name.isprintable() and len(str(file).encode()) <= 512:
                            self.sources.read(fd, file)
                        else:
                            self.limits.add(_OMITTED)
                    elif (name == "main.go" or name.endswith("_test.go")) and entry.stat(
                        follow_symlinks=False
                    ).st_nlink == 1:
                        self.go_files.add((base, "entry" if name == "main.go" else "test"))
            except OSError:
                self.limits.add(_OMITTED)
        for name in children:
            if self.remaining <= 0:
                self.limits.add(_TOO_LARGE)
                return
            try:
                with _directory(Path(name), fd) as child:
                    self.collect(child, base / name)
            except OSError:
                self.limits.add("Some subdirectories could not be inspected.")


def _label(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not _WORD.fullmatch(value)
        or _SKIP.search(value)
        or _SECRET.search(value.encode())
    ):
        raise ValueError("unsupported name")
    return value


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(items)
    if len(items) != len(result):
        raise ValueError("ambiguous package metadata")
    return result


def _invalid_number(value: str) -> None:
    raise ValueError("unsupported JSON number")


def _local(value: Any) -> bool:
    # Check the declaration only. Never resolve or open the supplied location.
    return (
        isinstance(value, str)
        and 0 < len(value) <= 256
        and all(
            _DIR.fullmatch(part) and not _SKIP.search(part)
            for part in value.removeprefix("./").split("/")
        )
    )


def _node(text: str) -> tuple[str | None, list[Declaration]]:
    doc = json.loads(text, object_pairs_hook=_pairs, parse_constant=_invalid_number)
    name = doc.get("name")
    if name is not None:
        if isinstance(name, str) and name.startswith("@") and name.count("/") == 1:
            scope, local = name[1:].split("/")
            _label(scope)
            _label(local)
        else:
            _label(name)
    targets: list[Declaration] = []
    if _local(doc.get("main")):
        targets.append(("main", "entry", "main"))
    bins = doc.get("bin", {})
    if isinstance(bins, str):
        bins = {name.rsplit("/", 1)[-1]: bins} if name else {}
    for label, location in bins.items():
        if _local(location):
            targets.append((f"bin:{_label(label)}", "entry", label))
    for key, body in doc.get("scripts", {}).items():
        prefix = key.partition(":")[0]
        if not isinstance(body, str) or not body.strip() or len(key) > 96:
            continue
        if prefix in {"test", "tests"}:
            kind = "test"
        elif prefix in {"bench", "benchmark", "benchmarks"}:
            kind = "benchmark"
        elif prefix in {"start", "dev", "serve"}:
            kind = "entry"
        elif prefix in {"check", "lint", "build"}:
            kind = "script"
        else:
            continue
        if all(
            _WORD.fullmatch(p) and not _SKIP.search(p) for p in key.split(":")
        ) and not _SECRET.search(key.encode()):
            targets.append((f"script:{key}", kind, key))
    if not targets and name:
        targets.append(("package", "module", name))
    return name, targets


def _cargo(text: str) -> tuple[str | None, list[Declaration]]:
    doc = tomllib.loads(text)
    if "package" not in doc and isinstance(doc.get("workspace"), dict):
        return None, []
    name = _label(doc["package"]["name"])
    targets: list[Declaration] = []
    if "lib" in doc:
        if "path" in doc["lib"] and not _local(doc["lib"]["path"]):
            raise ValueError("unsupported library path")
        lib = _label(doc["lib"].get("name", name.replace("-", "_")))
        targets.append((f"lib:{lib}", "library", lib))
    for section, kind in (("bin", "entry"), ("test", "test"), ("bench", "benchmark")):
        declarations = doc.get(section, [])
        if not isinstance(declarations, list):
            raise ValueError("expected Cargo target tables")
        for item in declarations:
            if "path" in item and not _local(item["path"]):
                raise ValueError("unsupported target path")
            label = _label(item["name"])
            targets.append((f"{section}:{label}", kind, label))
    return name, targets or [("package", "module", name)]


def _go(text: str) -> tuple[str, list[Declaration]]:
    # Only the simple, unquoted module directive is supported. Do not expose
    # the repository host or other private path components.
    lines = [re.split(r"(?:^|\s)//", line, maxsplit=1)[0].strip() for line in text.splitlines()]
    directives = [line for line in lines if re.match(r"^module\b", line)]
    if len(directives) != 1 or not re.fullmatch(r"module[ \t]+[A-Za-z0-9._/-]+", directives[0]):
        raise ValueError("expected one module directive")
    parts = directives[0].split()[1].split("/")
    for part in parts:
        _label(part)
    return parts[-1], [("module", "module", parts[-1])]


def _projects(inventory: _Inventory) -> tuple[Rows, Rows]:
    hints: dict[PurePosixPath, list[Declaration]] = {}
    for folder, kind in sorted(inventory.go_files):
        for base in (folder, *folder.parents):
            if base in inventory.modules:
                label = str(folder.relative_to(base))
                hints.setdefault(base, []).append((f"{kind}:{label}", kind, label))
                break
    projects = []
    targets: list[FrozenMap] = []
    for path, data in sorted(inventory.metadata.files.items()):
        ecosystem = _MANIFESTS[path.name]
        key = f"{ecosystem}:{path.parent}"
        try:
            text = data.decode("utf-8")
            if ecosystem == "node":
                name, declarations = _node(text)
            elif ecosystem == "cargo":
                name, declarations = _cargo(text)
            else:
                name, declarations = _go(text)
                declarations.extend(hints.get(path.parent, ()))
            if len({suffix for suffix, *_ in declarations}) != len(declarations):
                raise ValueError("ambiguous targets")
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            inventory.limits.add(_OMITTED)
            continue
        projects.append(
            FrozenMap(
                {
                    "id": key,
                    "kind": ecosystem,
                    "name": name,
                    "path": str(path),
                    "revision": hashlib.sha256(data).hexdigest(),
                }
            )
        )
        for suffix, kind, label in sorted(declarations):
            component = f"{key}:{suffix}"
            if len(targets) == _MAX_TARGETS or not _trackable(component):
                inventory.limits.add(_TOO_LARGE)
                continue
            targets.append(
                FrozenMap(
                    {
                        "id": component,
                        "project": key,
                        "kind": kind,
                        "name": label,
                        "path": str(path),
                    }
                )
            )
    return tuple(projects), tuple(targets)


def _application(inventory: _Inventory) -> ApplicationMap | None:
    """Use the existing Python analyzer over only the descriptor-approved snapshot."""
    if inventory.sources is None:
        inventory.limits.add("Python source mapping was disabled.")
        return None
    if not inventory.sources.attempts:
        return None
    entries = {str(path): data for path, data in inventory.sources.files.items()}
    try:
        if inventory.remaining < 0 or inventory.sources.exceeded:
            raise ValueError("workspace too large")
        if not any(name.endswith(".py") for name in entries):
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            inspection = _inspect(entries)
            index = Index.build(entries)
        return _describe(index, inspection, entries.get("pyproject.toml", b""))[0]
    except (ValueError, TypeError, SyntaxError, RecursionError, OverflowError):
        inventory.limits.add(
            "The Python map was omitted. Check access and try a smaller Python project."
        )
        return None


def workspace(
    path: str | Path,
    *,
    exclude: Sequence[str] = (),
    python: bool = True,
) -> Workspace:
    """Inspect local manifests and optionally Python code without loading the application.

    Foreign targets are operation labels, never command lines. Select a narrower
    root or exclude unrelated directories when limits report an incomplete map.
    """
    if type(python) is not bool:
        raise TypeError("declare whether to include the Python map")
    if (
        isinstance(exclude, str)
        or not isinstance(exclude, Sequence)
        or len(exclude) > 128
        or any(not isinstance(pattern, str) or not 0 < len(pattern) <= 512 for pattern in exclude)
    ):
        raise ValueError("supply up to 128 relative exclusion patterns")
    if (
        not all(hasattr(os, key) for key in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"))
        or os.scandir not in os.supports_fd
    ):
        raise OSError("workspace inspection requires descriptor-relative file access")
    root = Path(path).absolute()
    if ".." in root.parts:
        raise ValueError("supply a project path without parent traversal")
    inventory = _Inventory(
        tuple(exclude),
        _Files(_MAX_BYTES, _MAX_FILE, _MAX_MANIFESTS),
        _Files(_PYTHON_BYTES, 512 * 1024, 4096) if python else None,
        _MAX_ENTRIES,
    )
    try:
        with _directory(root) as fd:
            inventory.collect(fd, PurePosixPath("."))
    except OSError:
        raise ValueError("supply a readable local project directory without symlinks") from None
    if inventory.metadata.exceeded:
        inventory.limits.add(_TOO_LARGE)
    if inventory.metadata.omitted or (inventory.sources and inventory.sources.omitted):
        inventory.limits.add(_OMITTED)
    projects, targets = _projects(inventory)
    application = _application(inventory)
    questions = list(application.questions if application else ())
    limits = list(application.limits if application else ())
    if application:
        limits.append(
            "The Python projection excludes lockfiles and data. Its identity can differ from a standalone application map."
        )
        if any(not _trackable(row["id"]) for row in application.components):
            limits.append(
                "Some Python IDs exceed Activity's limit of 256 printable characters and cannot be ranked."
            )
    if projects:
        limits.append(
            "Manifest targets are declarations. Commands, actual execution, coverage and savings are unverified."
        )
        if any(item["kind"] == "go" for item in projects):
            limits.append(
                "Go entry and test hints use filenames only. Package contents and build constraints were not checked."
            )
    if targets:
        questions.append(
            "Which target names match your measured operations and representative workload?"
        )
    if not targets and not (application and application.components):
        questions.append("Which smaller project or explicit host operation should be measured?")
    return Workspace(
        application, projects, targets, tuple(questions), (*limits, *sorted(inventory.limits))
    )
