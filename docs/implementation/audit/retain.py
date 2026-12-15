"""Preserve only the new differences from the independently pinned discovery candidate.

Uses the Git index (including staged changes), never working-tree content.
Run at a commit boundary. The old release delta stays byte-for-byte intact.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import runpy
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BASE = "fddf9a36fc03c46ffd9c5effb2f7273262555e22"
OLD_DELTA = "a504a43ed9a0b20fb74206d53b2d76847ef01613fa761e9f9e8021574189d752"
PAST = runpy.run_path(str(HERE.parent / "verify_predecessor.py"))
ARCHIVE = HERE / "retained.zip"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--no-lazy-fetch", *args], cwd=REPO)


def build() -> bytes:
    files = PAST["inventory"]()
    old = PAST["DELTA"].read_bytes()
    if hashlib.sha256(old).hexdigest() != OLD_DELTA:
        raise ValueError("Restore the earlier Exchange release delta before continuing")
    with zipfile.ZipFile(io.BytesIO(old)) as saved:
        existing = set(saved.namelist())
    changed = git("diff", "--cached", "--no-renames", "--name-only", "-z", BASE).split(b"\0")
    selected = sorted(files.keys() & {s.decode() for s in changed} - existing)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as retained:
        for name in selected:
            if PAST["_immutable"](name):
                raise ValueError(f"Historical evidence is immutable: {name}")
            data = git("show", BASE + ":" + name)
            PAST["_checked"](data, files[name], name)
            retained.writestr(
                zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    expected = build()
    if args.write and (not ARCHIVE.exists() or expected != ARCHIVE.read_bytes()):
        with tempfile.TemporaryDirectory(dir=HERE) as temp:
            path = Path(temp) / ARCHIVE.name
            path.write_bytes(expected)
            path.replace(ARCHIVE)
    if not ARCHIVE.is_file() or ARCHIVE.read_bytes() != expected:
        raise SystemExit("Refresh retained.zip from the staged tree with --write")
    with zipfile.ZipFile(ARCHIVE) as stored:
        print(f"Verified {len(stored.namelist())} retained discovery inputs")


if __name__ == "__main__":
    main()
