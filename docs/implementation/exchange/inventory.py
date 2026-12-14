"""Identify the tested source independent of Git and generated review outputs."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUTS = (
    ".gitattributes",
    ".github/workflows",
    ".gitignore",
    "AGENTS.md",
    "CHANGELOG.md",
    "LICENSE",
    "MANIFEST.in",
    "README.md",
    "benchmarks",
    "deploy",
    "docs",
    "examples",
    "pyproject.toml",
    "skills",
    "src",
    "tests",
    "tools",
    "uv.lock",
)


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory() -> dict[str, str]:
    """Hash working inputs including original receipts, excluding the follow-up record."""
    result = {}
    for name in INPUTS:
        folder = ROOT / name
        if not folder.exists():
            raise ValueError(f"Missing required input {name}")
        paths = folder.rglob("*") if folder.is_dir() else [folder]
        for path in paths:
            relative = path.relative_to(ROOT)
            if (
                path.is_relative_to(HERE)
                or any(
                    part == "__pycache__" or part.startswith(".") or part.endswith(".egg-info")
                    for part in relative.parts[1:]
                )
                or path.suffix in {".pyc", ".pyo"}
            ):
                continue
            if path.is_symlink() or path.resolve() != path:
                raise ValueError(f"Linked qualification input {relative}")
            if path.is_file():
                result[relative.as_posix()] = sha(path)
    return result


def snapshot() -> bytes:
    return "".join(f"{value}  {key}\n" for key, value in sorted(inventory().items())).encode()


if __name__ == "__main__":
    sys.stdout.buffer.write(snapshot())
