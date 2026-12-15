"""Normalize a trusted static setuptools sdist. No extraction, build or network.

See docs/reproducible-builds.md for the accepted shape and verification recipe.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import tarfile
import tempfile
import tomllib
import zlib
from email import policy
from email.parser import BytesHeaderParser
from pathlib import Path

from packaging.utils import canonicalize_name, parse_sdist_filename
from packaging.version import Version

# Bounded to comfortably accommodate this project's public source distribution.
_LIMIT = 128 * 1024 * 1024
_PAX = {"path", "mtime", "ctime", "atime", "uid", "gid", "uname", "gname"}
type Entries = dict[str, tuple[int, bytes | None]]


def _identity(name: str, version: str) -> str:
    project = canonicalize_name(name, validate=True).replace("-", "_")
    return f"{project}-{Version(version)}"


def _validate_metadata(entries: Entries, root: str) -> None:
    def required(name: str) -> bytes:
        item = entries.get(f"{root}/{name}")
        if item is None or not item[1]:
            raise ValueError(f"Missing {name}")
        return item[1]

    project = tomllib.loads(required("pyproject.toml").decode("utf-8"))
    build = project.get("build-system")
    settings = project.get("project")
    if not isinstance(build, dict) or build.get("build-backend") != "setuptools.build_meta":
        raise ValueError("Expected setuptools.build_meta")
    if not isinstance(settings, dict) or not all(
        isinstance(settings.get(k), str) for k in ("name", "version")
    ):
        raise ValueError("Expected a static project name and version")
    if _identity(settings["name"], settings["version"]) != root:
        raise ValueError("pyproject.toml identity differs from the filename")
    required("PKG-INFO")
    for name, (_, data) in entries.items():
        if name != f"{root}/PKG-INFO" and not name.endswith(".egg-info/PKG-INFO"):
            continue
        headers = BytesHeaderParser(policy=policy.default).parsebytes(data or b"")
        if headers.defects or any(
            len(headers.get_all(key, [])) != 1 for key in ("Metadata-Version", "Name", "Version")
        ):
            raise ValueError(f"Invalid metadata headers in {name}")
        if headers["Metadata-Version"] not in {"2.2", "2.3", "2.4", "2.5"}:
            raise ValueError(f"Unsupported metadata version in {name}")
        if _identity(headers["Name"], headers["Version"]) != root:
            raise ValueError(f"Package identity differs in {name}")


def _read(compressed: bytes, root: str) -> Entries:
    with gzip.GzipFile(fileobj=io.BytesIO(compressed), mode="rb") as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("Uncompressed archive exceeds 128 MiB")
    entries: Entries = {}
    seen: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for item in archive:
            name = item.name
            parts = name.split("/")
            if (
                parts[0] != root
                or len(name) > 1024
                or len(entries) >= 10_000
                or any(
                    not re.fullmatch(r"[\w.!+-]+", part, flags=re.ASCII)
                    or part.endswith(".")
                    or re.fullmatch(r"(?i)(?:aux|con|nul|prn|com[1-9]|lpt[1-9])(?:\..*)?", part)
                    for part in parts
                )
                or name.lower() in seen
            ):
                raise ValueError(f"Unexpected or duplicate archive path {name!r}")
            seen.add(name.lower())
            if (
                item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE)
                or item.linkname
                or item.sparse is not None
                or item.mode & 0o7000
                or not item.pax_headers.keys() <= _PAX
                or not 0 <= item.size <= _LIMIT
                or (item.isdir() and item.size)
            ):
                raise ValueError(f"Unsupported member {name!r}")
            if item.isdir():
                entries[name] = (0o755, None)
            else:
                payload = archive.extractfile(item)
                if payload is None:
                    raise ValueError(f"Missing file data for {name!r}")
                entries[name] = (0o755 if item.mode & 0o100 else 0o644, payload.read())
        tail = data[archive.offset :]
        if len(tail) < 1024 or len(data) % 512 or tail.strip(b"\0"):
            raise ValueError("Expected a single complete tar archive")
    for name in entries:
        parent = name.rpartition("/")[0]
        if parent and (parent not in entries or entries[parent][1] is not None):
            raise ValueError(f"Missing directory {parent!r}")
    _validate_metadata(entries, root)
    return entries


def normalize(source: Path, out_dir: Path, *, epoch: int) -> dict[str, int | str]:
    """Write a new archive atomically, preserving every regular file's bytes."""
    if type(epoch) is not int or not 0 <= epoch < 2**32:
        raise ValueError("Epoch must be an unsigned 32-bit integer")
    name, version = parse_sdist_filename(source.name)
    root = _identity(name, str(version))
    if source.name != root + ".tar.gz":
        raise ValueError("Expected a normalized PEP 625 .tar.gz filename")
    if source.resolve().parent == out_dir.resolve():
        raise ValueError("Use a separate output directory")
    target = out_dir / source.name
    if target.exists():
        raise FileExistsError(target)
    with source.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("Compressed archive exceeds 128 MiB")
    entries = _read(raw, root)
    out_dir.mkdir(parents=True, exist_ok=True)
    inventory = hashlib.sha256()
    count = 0
    with tempfile.NamedTemporaryFile(dir=out_dir) as staged:
        with (
            gzip.GzipFile(
                filename="", fileobj=staged, mode="wb", mtime=epoch, compresslevel=9
            ) as gz,
            tarfile.open(fileobj=gz, mode="w:", format=tarfile.PAX_FORMAT) as archive,
        ):
            for path, (mode, body) in sorted(entries.items()):
                info = tarfile.TarInfo(path)
                info.mode, info.mtime = mode, epoch
                if body is None:
                    info.type = tarfile.DIRTYPE
                    archive.addfile(info)
                else:
                    info.size = len(body)
                    archive.addfile(info, io.BytesIO(body))
                    digest = hashlib.sha256(body).hexdigest()
                    inventory.update(f"{digest}  {path[len(root) + 1 :]}\n".encode())
                    count += 1
        staged.seek(0)
        output = hashlib.file_digest(staged, "sha256").hexdigest()
        os.link(staged.name, target)  # Publish only a complete file, never replace one.
    return dict(
        filename=target.name,
        epoch=epoch,
        files=count,
        payload_sha256=inventory.hexdigest(),
        input_sha256=hashlib.sha256(raw).hexdigest(),
        output_sha256=output,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--epoch", help="seconds since 1970 UTC, defaults to SOURCE_DATE_EPOCH")
    args = parser.parse_args()
    choices = [v for v in (args.epoch, os.getenv("SOURCE_DATE_EPOCH")) if v is not None]
    if not choices or any(not re.fullmatch(r"[0-9]{1,10}", v) for v in choices):
        parser.error("Set an integer SOURCE_DATE_EPOCH or --epoch")
    if len(set(map(int, choices))) > 1:
        parser.error("Conflicting SOURCE_DATE_EPOCH and --epoch values")
    try:
        result = normalize(args.source, args.out_dir, epoch=int(choices[0]))
    except (ValueError, OSError, EOFError, tarfile.TarError, zlib.error) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
