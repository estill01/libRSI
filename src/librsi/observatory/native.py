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
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._native_records import project
from .contracts import Document, require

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
_UNAVAILABLE = (
    "An existing journal is busy, unavailable, too large or incompatible. "
    "Retry after the writer commits or select a consistent standalone snapshot."
)
_UNSAFE = "A linked or inaccessible location was skipped. Select a regular local directory."
_LIMIT = "Discovery is limited. Select a narrower workspace to see more journals."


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
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= _MAX_BYTES:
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
        yield db
    # Do not publish a torn or superseded projection. Reopen at the next poll.
    if _signature(path) != signature:
        raise ValueError(_UNAVAILABLE)


@dataclass(frozen=True, slots=True)
class _Journal:
    path: Path
    key: str
    signature: tuple[int, ...]
    steps: int

    @property
    def kind(self) -> str:
        return _DATABASES[self.path.name]

    @property
    def id(self) -> str:
        token = hashlib.sha256(os.fsencode(self.path) + b"\0" + self.key.encode()).hexdigest()
        return "native-" + token[:32]

    def summary(self) -> dict[str, Any]:
        revision = hashlib.sha256(repr((self.id, self.signature)).encode()).hexdigest()
        return {
            "id": self.id,
            "title": f"{self.kind.title()} · {self.id[-8:]}",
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

    def __init__(self, root: Path) -> None:
        self._root = Path(root).absolute()
        if ".." in self._root.parts:
            raise ValueError(_UNSAFE)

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

    def _catalog(self) -> tuple[list[_Journal], set[str]]:
        journals: list[_Journal] = []
        issues: set[str] = set()
        for index, profile in enumerate(self._profiles(issues)):
            if index == _MAX_PROFILES:
                issues.add(_LIMIT)
                break
            for filename in _DATABASES:
                path = profile / filename
                try:
                    rows = _index(path, _MAX_JOURNALS + 1 - len(journals))
                except FileNotFoundError:
                    continue
                except (OSError, sqlite3.Error, ValueError, OverflowError):
                    issues.add(_UNAVAILABLE)
                    continue
                journals.extend(rows)
                if len(journals) > _MAX_JOURNALS:
                    issues.add(_LIMIT)
                    return journals[:_MAX_JOURNALS], issues
        return journals, issues

    def view(self) -> dict[str, Any]:
        """Return opaque poll handles. Full record validation occurs on read."""
        journals, issues = self._catalog()
        return {
            "journals": [item.summary() for item in journals],
            "issues": sorted(issues),
            "limited": _LIMIT in issues,
        }

    def read(self, id: str, *, through: int | None = None) -> Document:
        """Validate one consistent snapshot, then expose only the selected prefix."""
        if isinstance(id, str) and re.fullmatch("native-[0-9a-f]{32}", id):
            for item in self._catalog()[0]:
                if item.id == id:
                    try:
                        with _reader(item.path, item.signature) as db:
                            details = project(db, item.kind, item.key)
                        return _prefix({**item.summary(), **details}, through)
                    except Exception:
                        # Parsing failures may contain private input, paths or keys.
                        break
        raise ValueError(_UNAVAILABLE)
