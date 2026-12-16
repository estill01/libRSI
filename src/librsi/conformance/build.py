"""Local build identities for independently pinned consumers.

The owner supplies trusted pins. A matching installation neither approves a
provider nor establishes the behavior of its service. Never fetch an artifact.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path

import librsi


@dataclass(frozen=True, slots=True)
class Build:
    version: str
    files: int
    python_files: int
    package_sha256: str
    python_sha256: str
    portable_sha256: str


def _digest(files: dict[str, str]) -> str:
    """Hash the compact, sorted map of relative POSIX filenames to file SHA-256."""
    return hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _contents(directory: Path) -> dict[str, str]:
    files = {}
    for path in directory.rglob("*"):
        relative = path.relative_to(directory)
        if path.is_symlink():
            raise ValueError("expected a regular package tree")
        if "__pycache__" in relative.parts and path.suffix in (".pyc", ".pyo"):
            continue
        if path.is_file():
            with path.open("rb") as stream:
                files[relative.as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def _describe(files: dict[str, str]) -> Build:
    sources = {k: v for k, v in files.items() if k.endswith(".py")}
    evaluator = {
        k.removeprefix("exchange/portable/"): v
        for k, v in sources.items()
        if k.startswith("exchange/portable/") and k.count("/") == 2
    }
    if "__init__.py" not in sources or "__init__.py" not in evaluator:
        raise ValueError("incomplete package or evaluator")
    return Build(
        librsi.__version__,
        len(files),
        len(sources),
        _digest(files),
        _digest(sources),
        _digest(evaluator),
    )


def identify() -> Build:
    """Describe the imported package, including a development checkout."""
    return _describe(_contents(Path(librsi.__file__).parent))


def verify_installation(
    wheel: Path, *, wheel_sha256: str, python_sha256: str, portable_sha256: str | None = None
) -> Build:
    """Require the owner's wheel AND full Python pins, then compare every package file.

    Run from a clean, non-editable environment. This compares the librsi/
    payload, not dependency versions, interpreter integrity or process memory.
    """
    for value in (
        wheel_sha256,
        python_sha256,
        *(() if portable_sha256 is None else (portable_sha256,)),
    ):
        if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
            raise ValueError("supply lowercase owner SHA-256 values")
    package = Path(librsi.__file__).resolve().parent
    dist = metadata.distribution("librsi")
    if (
        not package.is_relative_to(Path(sys.prefix).resolve())
        or Path(str(dist.locate_file("librsi"))).resolve() != package
        or dist.version != librsi.__version__
    ):
        raise ValueError("use a clean non-editable installation")
    with wheel.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != wheel_sha256:
            raise ValueError("unapproved wheel")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            expected = {}
            for entry in archive.infolist():
                if not entry.filename.startswith("librsi/") or entry.is_dir():
                    continue
                name = entry.filename.removeprefix("librsi/")
                if name in expected:
                    raise ValueError("duplicate package file")
                expected[name] = hashlib.sha256(archive.read(entry)).hexdigest()
    actual = _contents(package)
    if actual != expected:
        raise ValueError("installed payload differs from the approved wheel")
    result = _describe(actual)
    if result.python_sha256 != python_sha256:
        raise ValueError("unapproved Python sources")
    if portable_sha256 is not None and result.portable_sha256 != portable_sha256:
        raise ValueError("unapproved portable evaluator")
    return result


if __name__ == "__main__":
    print(json.dumps(asdict(identify()), sort_keys=True))
