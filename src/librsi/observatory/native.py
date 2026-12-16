"""Read-only discovery and polling of explicitly selected libRSI workspaces.

Only Native's constructor takes a path. The browser can select a public handle
from the current directory inventory but cannot provide a filename or key.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import stat
from collections import Counter, OrderedDict
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any

from ..identity import digest as identity_digest
from ._native_records import project
from .contracts import Document, digest, label, require

_DATABASES = {
    "investigations.sqlite": "investigation",
    "sessions.sqlite": "session",
    "runtime.sqlite": "runtime",
    "runtime.sqlite3": "runtime",
}
_INDEX = {
    "investigation": "SELECT id, 1 FROM runs ORDER BY rowid DESC LIMIT ?",
    "session": """SELECT id, (SELECT count(*) FROM session_receipts WHERE session=id)+1
                  FROM session_accounts ORDER BY rowid DESC LIMIT ?""",
    "runtime": """SELECT run_id, sequence+1 FROM runtime_runs
                  LEFT JOIN runtime_current USING (run_id)
                  ORDER BY runtime_runs.rowid DESC LIMIT ?""",
}
_MAX_JOURNALS = 100
_MAX_PROFILES = 64
_MAX_ENTRIES = 512
_MAX_BYTES = 64 * 1024**2
# A runtime contains many independent projections. Only its indexed lookups
# have a separate stored and expanded selection bound before reconstruction.
_RUNTIME_FILE_BYTES = 1024**3
_PROFILE_LIMIT = 4 * 1024**2
_UNAVAILABLE = (
    "An existing journal is busy, unavailable, too large or incompatible. "
    "Retry after the writer commits or select a consistent standalone snapshot."
)
_UNSAFE = "A linked or inaccessible location was skipped. Select a regular local directory."
_LIMIT = "Partial index. A directory, profile or journal limit was reached. A saved learning pass can still open by its handle within an indexed profile."
_UNORDERED = "Some learning passes have no unique readable sequence. Pending work comes first, then ordered passes. Unordered entries may be older or newer."
_ORDER_FILES = 256
_ORDER_BYTES = 256 * 1024


def _directory(path: Path) -> bool:
    """Never use resolve() to silently follow a linked workspace or profile."""
    try:
        for part in (*reversed(path.parents), path):
            if not stat.S_ISDIR(part.lstat().st_mode):
                raise ValueError(_UNSAFE)
        return True
    except FileNotFoundError:
        return False


def _signature(path: Path) -> tuple[int, ...]:
    if not _directory(path.parent):
        raise ValueError(_UNAVAILABLE)
    info = path.lstat()
    limit = _RUNTIME_FILE_BYTES if _DATABASES.get(path.name) == "runtime" else _MAX_BYTES
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= limit:
        raise ValueError(_UNAVAILABLE)
    # Immutable readers do not consult SQLite sidecars. Never publish an
    # older base file while a writer may have committed to a separate WAL.
    for suffix in ("-journal", "-wal", "-shm"):
        try:
            path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        raise ValueError(_UNAVAILABLE)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def _reader(path: Path, signature: tuple[int, ...]) -> Iterator[sqlite3.Connection]:
    """Open one bounded read without sidecar creation, recovery or migration."""
    if _signature(path) != signature:
        raise ValueError(_UNAVAILABLE)
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
        db.row_factory = sqlite3.Row
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8 * 1024**2)
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        # Bound SQL work even for malformed or incompatible source schemas.
        remaining = 2_000

        def progress() -> int:
            nonlocal remaining
            remaining -= 1
            return int(remaining <= 0)

        db.set_progress_handler(progress, 1_000)
        db.execute("BEGIN")
        if db.execute(
            """SELECT 1 FROM sqlite_master
               WHERE type='view' OR upper(sql) LIKE 'CREATE VIRTUAL TABLE%' LIMIT 1"""
        ).fetchone():
            raise ValueError(_UNAVAILABLE)
        if signature[2] > _MAX_BYTES:
            # Larger sources must be actual owned runtime schemas with the
            # expected primary keys. No temporary index over the host file.
            from ..runtime.sqlite_schema import validate_runtime_schema

            db.execute("PRAGMA automatic_index=OFF")
            validate_runtime_schema(db)
        yield db
    # Do not publish a torn or superseded projection. Reopen at the next poll.
    if _signature(path) != signature:
        raise ValueError(_UNAVAILABLE)


def _public_id(path: Path, key: str) -> str:
    token = hashlib.sha256(os.fsencode(path) + b"\0" + key.encode()).hexdigest()
    return "native-" + token[:32]


def _content(path: Path, limit: int) -> tuple[bytes, tuple[int, ...]]:
    """Refuse aliases, unbounded expansion and in-progress changes."""
    version = _signature(path)
    require(version[2] <= limit, _UNAVAILABLE)
    with open(
        path, "rb", opener=lambda p, flags: os.open(p, flags | getattr(os, "O_NOFOLLOW", 0))
    ) as f:
        opened = os.fstat(f.fileno())
        require((opened.st_dev, opened.st_ino) == version[:2], _UNAVAILABLE)
        raw = f.read(version[2] + 1)
    require(len(raw) == version[2] and _signature(path) == version, _UNAVAILABLE)
    return raw, version


@dataclass(frozen=True, slots=True)
class _Journal:
    path: Path
    key: str
    signature: tuple[int, ...]
    steps: int | None
    binding: tuple[int, ...] | None = None

    @property
    def kind(self) -> str:
        return "learning" if self.binding else _DATABASES[self.path.name]

    @property
    def id(self) -> str:
        path = self.path.with_name("profile.json") if self.binding else self.path
        return _public_id(path, self.key)

    def summary(self) -> dict[str, Any]:
        identity = (self.id, self.signature)
        revision = hashlib.sha256(
            repr((identity, self.binding) if self.binding else identity).encode()
        ).hexdigest()
        label = "AdaptiveLoop" if self.binding else self.kind.title()
        return {
            "id": self.id,
            "title": f"{label} · {self.id[-8:]}",
            "kind": self.kind,
            "state": "available",
            "steps": self.steps,
            "revision": revision,
        }


def _index(path: Path, limit: int) -> list[_Journal]:
    signature = _signature(path)
    with _reader(path, signature) as db:
        rows = []
        for key, steps in db.execute(_INDEX[_DATABASES[path.name]], (limit,)):
            if (
                not isinstance(key, str)
                or not key
                or len(key) > 4096
                or type(steps) is not int
                or steps <= 0
            ):
                raise ValueError(_UNAVAILABLE)
            rows.append(_Journal(path, key, signature, steps))
        return rows


type _OrderCache = OrderedDict[str, tuple[int, Path, tuple[int, ...]]]


class _PassOrder:
    """Bound work per inventory, even across profiles and invalid inputs."""

    def __init__(self, cache: _OrderCache, issues: set[str]) -> None:
        self.cache = cache
        self.issues = issues
        self.remaining = _ORDER_FILES

    def arrange(
        self, path: Path, sig: tuple[int, ...], state: Document, keys: list[str]
    ) -> list[str]:
        from ._learning_reader import PassReader

        if len(keys) < 2:
            return keys
        positions: dict[str, int] = {}
        # Use the same protected input path as a selected pass. No decisions,
        # dependent artifacts, runtime rows or labels are loaded for sorting.
        with _reader(path / "runtime.sqlite", sig) as db:
            touched: list[tuple[Path, tuple[int, ...]]] = []

            def read(source: Path, limit: int) -> bytes:
                data, version = _content(source, limit)
                touched.append((source, version))
                return data

            reader = PassReader(db, state, path, read)
            for key in keys:
                if not self.remaining:
                    self.issues.update((_LIMIT, _UNORDERED))
                    break
                self.remaining -= 1
                try:
                    # A binding includes the absolute URI and content digest.
                    # Keep the position and file generation, never a host record.
                    token = digest(
                        [
                            os.fsencode(path).hex(),
                            state["profile_id"],
                            key,
                            state["passes"][key]["input"],
                        ]
                    )
                    if token in self.cache:
                        number, source, version = self.cache[token]
                        if _signature(source) == version:
                            positions[key] = number
                            self.cache.move_to_end(token)
                            continue
                        del self.cache[token]
                    touched.clear()
                    reader.remaining = _ORDER_BYTES
                    number = reader.inputs(key).value.get("sequence")
                    if type(number) is not int or number <= 0:
                        self.issues.add(_UNORDERED)
                        continue
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    IndexError,
                    OverflowError,
                    RecursionError,
                ):
                    self.issues.add(_UNORDERED)
                    continue
                positions[key] = number
                if len(self.cache) >= _ORDER_FILES:
                    self.cache.popitem(last=False)
                self.cache[token] = (number, *touched[0])
        counts = Counter(positions.values())
        if len(positions) != len(counts):
            self.issues.add(_UNORDERED)

        # Preserve deterministic input order only among the unknown entries.
        def rank(key: str) -> int:
            pos = positions.get(key, 0)
            return -pos if counts[pos] == 1 else 0

        return sorted(keys, key=rank)


def _passes(path: Path, limit: int, order: _PassOrder, lookup: str | None) -> list[_Journal]:
    """The logical order belongs to the input, never the spelling of the ID."""
    db = path / "runtime.sqlite"
    sig = _signature(db)
    bindings = path / "profile.json"
    content, version = _content(bindings, _PROFILE_LIMIT)
    from ._learning_reader import profile

    state = profile(content)
    keys = list(state["passes"])
    if lookup is not None:
        # Resolving a saved handle never needs another pass's input. Keep
        # the usual catalog slots for other journal kinds and profiles.
        for key in keys:
            if _public_id(bindings, key) == lookup:
                return [_Journal(db, key, sig, None, version)]
    else:
        pending = state["pending_pass"]
        if pending is not None:
            keys.remove(pending)
        keys = order.arrange(path, sig, state, keys)
        if pending is not None:
            keys.insert(0, pending)
        require(_signature(bindings) == version, _UNAVAILABLE)
    return [_Journal(db, k, sig, None, version) for k in keys[:limit]]


def _learning(
    db: sqlite3.Connection, item: _Journal
) -> tuple[Document, dict[Path, tuple[int, ...]]]:
    from ._learning_reader import PassReader, profile
    from ._native_learning import learning

    bindings = item.path.with_name("profile.json")
    content, version = _content(bindings, _PROFILE_LIMIT)
    require(version == item.binding, _UNAVAILABLE)
    touched: dict[Path, tuple[int, ...]] = {bindings: version}

    def read(path: Path, limit: int) -> bytes:
        data, sig = _content(path, limit)
        require(touched.setdefault(path, sig) == sig, _UNAVAILABLE)
        return data

    def link(kind: str, key: str) -> str:
        return _public_id(item.path if kind == "runtime" else bindings, key)

    reader = PassReader(db, profile(content), item.path.parent, read)
    view = learning(reader, item.key, link)
    require(all(_signature(path) == sig for path, sig in touched.items()), _UNAVAILABLE)
    return view, touched


def _prefix(details: Document, through: int | None) -> Document:
    total = details["steps"]
    position = total if through is None else through
    require(type(position) is int and 0 < position <= total, "Invalid replay position")
    details["seq"] = position
    if position < total:
        events = details["events"][:position]
        last = events[-1]
        details.update(
            events=events,
            state=last["state"],
            usage=last["usage"],
            limitation=last["limitation"],
            next_step=last["next_step"],
            baseline="",
            observed="",
            verified="",
            approved="",
            active="",
        )
        # Grants can change after a reservation. Only the account checkpoint
        # records session caps. Runtime and investigation budgets are fixed.
        if details["kind"] == "session":
            details["limits"] = {}
    return details


class Native:
    """Discover committed journals under one trusted, operator-selected local root."""

    def __init__(self, root: Path, *, labels: Mapping[str, str] | None = None) -> None:
        """Optional operator-approved captions, keyed by journal handle or record root.

        Supply only descriptions the operator intends to publish in local reports.
        No watched document or browser can register these captions.
        """
        self._labels: dict[str, str] = {}
        if labels is not None:
            require(isinstance(labels, Mapping) and len(labels) <= 4096, "Invalid caption map")
            for key, value in labels.items():
                require(
                    isinstance(key, str)
                    and re.fullmatch("(?:native-[a-f0-9]{32}|[a-f0-9]{64})", key),
                    "Use a native handle or semantic root",
                )
                self._labels[key] = label(value, maximum=160, required=True)
        self._label_revision = digest(self._labels)
        self._root = Path(root).absolute()
        if ".." in self._root.parts:
            raise ValueError(_UNSAFE)

        # Keep at most four aggregate projections. Never keep host records,
        # database connections or filesystem authority across reads.
        self._recent: OrderedDict[_Journal, tuple[Document, dict[Path, tuple[int, ...]]]] = (
            OrderedDict()
        )
        self._gate = RLock()
        self._inventory_gate = RLock()
        self._pass_positions: _OrderCache = OrderedDict()

    def _learning(self, db: sqlite3.Connection, item: _Journal) -> Document:
        with self._gate:
            if cached := self._recent.get(item):
                display, touched = cached
                if all(_signature(path) == sig for path, sig in touched.items()):
                    self._recent.move_to_end(item)
                    return deepcopy(display)
                del self._recent[item]
            display, files = _learning(db, item)
            if len(self._recent) == 4:
                self._recent.popitem(last=False)
            self._recent[item] = (deepcopy(display), files)
            return display

    def _profiles(self, issues: set[str]) -> Iterator[Path]:
        # Conventional directories first, then named service profiles. Never
        # recurse into unrelated project files, imports or arbitrary subtrees.
        roots = []
        for base in (self._root, self._root / ".librsi"):
            try:
                if _directory(base):
                    roots.append(base)
                    yield base
            except (OSError, ValueError):
                issues.add(_UNSAFE)
        for base in roots:
            for group in ("sessions", "discovery", "autonomous", "runs", ""):
                directory = base / group
                try:
                    if not _directory(directory):
                        continue
                    with os.scandir(directory) as entries:
                        for index, entry in enumerate(entries):
                            if index == _MAX_ENTRIES:
                                issues.add(_LIMIT)
                                break
                            if re.fullmatch(r"[0-9a-f]{64}", entry.name):
                                profile = directory / entry.name
                                if group == "runs":
                                    profile = profile / "native"
                                try:
                                    if _directory(profile):
                                        yield profile
                                except (OSError, ValueError):
                                    issues.add(_UNSAFE)
                except (OSError, ValueError):
                    issues.add(_UNSAFE)

    def _catalog(self, lookup: str | None = None) -> tuple[list[_Journal], set[str]]:
        journals: list[_Journal] = []
        issues: set[str] = set()
        order = _PassOrder(self._pass_positions, issues)
        for index, profile in enumerate(self._profiles(issues)):
            if index == _MAX_PROFILES:
                issues.add(_LIMIT)
                break
            for filename in ("profile.json", *_DATABASES):
                path = profile / filename
                try:
                    limit = _MAX_JOURNALS + 1 - len(journals)
                    rows = (
                        _passes(profile, limit, order, lookup)
                        if filename == "profile.json"
                        else _index(path, limit)
                    )
                except FileNotFoundError:
                    continue
                except (
                    OSError,
                    sqlite3.Error,
                    ValueError,
                    OverflowError,
                    KeyError,
                    TypeError,
                    RecursionError,
                ):
                    issues.add(_UNAVAILABLE)
                    continue
                journals.extend(rows)
                if len(journals) > _MAX_JOURNALS:
                    issues.add(_LIMIT)
                    return journals[:_MAX_JOURNALS], issues
        return journals, issues

    def _summary(self, item: _Journal) -> Document:
        info = item.summary()
        if self._labels:
            info["title"] = self._labels.get(item.id, info["title"])
            info["revision"] = digest((info["revision"], self._label_revision))
        return info

    def _captions(self, view: Document) -> Document:
        """Resolve explicit labels only for roots already visible at this step."""
        if self._labels:
            for event in view["events"]:
                evidence = event["evidence"]
                labels = {
                    key.removesuffix("_root"): self._labels[root]
                    for key, root in evidence.items()
                    if key.endswith("_root") and isinstance(root, str) and root in self._labels
                }
                # The hypothesis and experiment identities in a checked
                # investigation belong to one visible transition. Never
                # infer a title from a later branch roster or an input.
                branch = evidence.get("branch") if view["kind"] == "runtime" else None
                if branch:
                    for name in ("hypothesis", "experiment"):
                        if (root := branch.get(name + "_root")) in self._labels:
                            labels[name] = self._labels[root]
                if labels:
                    event["captions"] = labels
        return view

    def view(self) -> dict[str, Any]:
        """Return opaque poll handles. Full record validation occurs on read."""
        with self._inventory_gate:
            journals, issues = self._catalog()
        return {
            "journals": [self._summary(item) for item in journals],
            "issues": sorted(issues),
            "limited": _LIMIT in issues,
        }

    def read(self, id: str, *, through: int | None = None) -> Document:
        """Validate one consistent snapshot, then expose only the selected prefix."""
        if isinstance(id, str) and re.fullmatch("native-[0-9a-f]{32}", id):
            for item in self._catalog(id)[0]:
                if item.id == id:
                    try:
                        with _reader(item.path, item.signature) as db:
                            details = (
                                self._learning(db, item)
                                if item.binding
                                else project(db, item.kind, item.key)
                            )
                        view = _prefix({**self._summary(item), **details}, through)
                        if item.kind == "investigation":
                            decision = view["events"][-1]["evidence"].get("decision", {})
                            if decision.get("native_root"):
                                # A reference to the expected companion, never a file lookup.
                                # A reader must match the learning result before following it.
                                profile = (
                                    item.path.parent
                                    / "runs"
                                    / identity_digest(item.key)
                                    / "native"
                                    / "profile.json"
                                )
                                decision["learning_journal"] = _public_id(profile, item.key)
                        return self._captions(view)
                    except Exception:
                        # Parsing failures may contain private input, paths or keys.
                        break
        raise ValueError(_UNAVAILABLE)
