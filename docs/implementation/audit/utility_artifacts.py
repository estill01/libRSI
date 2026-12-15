"""Reconstruct the pinned utility wheels offline from installed files (R-25).

Run with python -ISB. This script reads the installer as data, uses only the
standard library, and keeps all file contents and reconstructed archives in RAM.
"""

from __future__ import annotations

import ast
import base64
import csv
import hashlib
import io
import json
import re
import sys
import sysconfig
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple
from urllib.parse import unquote, urlsplit

INSTALLER = Path(__file__).resolve().parents[3] / "tools/install_ci_utilities.py"
PACKAGES = ("codex-app-server-client", "embedded-service-contract", "runtime-manifest")


class VerificationError(ValueError):
    """A diagnostic safe to report without installed locations or private members."""


def require(condition: object, message: str) -> None:
    if not condition:
        raise VerificationError(message)


class Pins(NamedTuple):
    revision: str
    checksums: dict[str, str]
    generator: str
    version: str


def read_pins(source: bytes) -> Pins:
    """Accept exactly one literal pin for each input in the reviewed installer."""
    tree = ast.parse(source)

    def assignment(name: str) -> ast.expr:
        values = [
            node.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ]
        require(len(values) == 1, f"expected one {name} assignment")
        return values[0]

    def version(pattern: str) -> str:
        matches = [
            match.group(1)
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and (match := re.fullmatch(pattern, node.value))
        ]
        require(len(matches) == 1, "missing or ambiguous version pin")
        return matches[0]

    revision = ast.literal_eval(assignment("REVISION"))
    node = assignment("CHECKSUMS")
    require(isinstance(node, ast.Dict) and len(node.keys) == len(PACKAGES), "wrong pin count")
    pins = ast.literal_eval(node)
    require(
        isinstance(revision, str) and re.fullmatch("[a-f0-9]{40}", revision), "invalid revision"
    )
    require(
        set(pins) == set(PACKAGES)
        and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in pins.values()),
        "invalid utility names or SHA-256 pins",
    )
    backend = version(r"hatchling==([0-9]+\.[0-9]+\.[0-9]+)\n")
    wheel = version(r"-([0-9]+\.[0-9]+\.[0-9]+)-py3-none-any\.whl")
    return Pins(revision, pins, f"hatchling {backend}", wheel)


def _checksum(data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    return "sha256=" + digest.decode("ascii")


def _bytecode(name: str, package: str) -> bool:
    path = PurePosixPath(name)
    return (
        name.startswith(f"{package}/")
        and name == path.as_posix()
        and ".." not in path.parts
        and path.parent.name == "__pycache__"
        and path.suffix == ".pyc"
    )


def installed_files(site: Path, package: str, metadata: str) -> dict[str, bytes]:
    """Enumerate files from the two known directories. Never open a path from RECORD."""
    files: dict[str, bytes] = {}
    pending = [site / package, site / metadata]
    while pending:
        path = pending.pop()
        require(not path.is_symlink(), "linked installation member")
        if path.is_dir():
            pending.extend(path.iterdir())
            continue
        require(path.is_file(), "missing or non-regular installation member")
        name = path.relative_to(site).as_posix()
        if not _bytecode(name, package):
            files[name] = path.read_bytes()

    record = f"{metadata}/RECORD"
    require(record in files, "missing RECORD")
    seen: set[str] = set()
    for row in csv.reader(io.StringIO(files[record].decode("utf-8")), strict=True):
        require(len(row) == 3, "invalid RECORD row")
        name, checksum, size = row
        if _bytecode(name, package):
            require(not checksum and not size, "unexpected bytecode hash in RECORD")
            continue
        require(name not in seen and name in files, "duplicate or missing RECORD member")
        seen.add(name)
        if name == record:
            require(not checksum and not size, "invalid RECORD self-reference")
        else:
            require(
                size == str(len(files[name])) and checksum == _checksum(files[name]),
                "installed file differs from RECORD",
            )
    require(seen == files.keys(), "unrecorded installation member")
    return files


def reconstruct(files: dict[str, bytes], package: str, metadata: str) -> tuple[str, int]:
    """Recreate the reproducible pure-Python layout used by these three wheels."""
    names = sorted(
        (name for name in files if name.startswith(f"{package}/")),
        key=lambda name: (str(PurePosixPath(name).parent), name),
    )
    names.extend((f"{metadata}/METADATA", f"{metadata}/WHEEL"))
    generated = {f"{metadata}/{n}" for n in ("INSTALLER", "REQUESTED", "direct_url.json", "RECORD")}
    require(set(names) == files.keys() - generated, "unexpected wheel member inventory")
    record = f"{metadata}/RECORD"
    rows = [f"{name},{_checksum(files[name])},{len(files[name])}\n" for name in names]
    rows.append(f"{record},,\n")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in [*names, record]:
            entry = zipfile.ZipInfo(name, date_time=(2020, 2, 2, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o644 if name.startswith(f"{metadata}/") else 0o100644) << 16
            data = "".join(rows).encode() if name == record else files[name]
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return hashlib.sha256(buffer.getbuffer()).hexdigest(), buffer.tell()


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate installation receipt field")
    return data


def check_wheel(site: Path, name: str, pins: Pins) -> dict[str, Any]:
    package = name.replace("-", "_")
    filename = f"{package}-{pins.version}-py3-none-any.whl"
    metadata = f"{package}-{pins.version}.dist-info"
    expected = pins.checksums[name]
    require(
        [p.name for p in site.glob(f"{package}-*.dist-info")] == [metadata],
        "missing or ambiguous distribution version",
    )
    files = installed_files(site, package, metadata)
    receipt = json.loads(files[f"{metadata}/direct_url.json"], object_pairs_hook=_unique)
    require(isinstance(receipt["url"], str), "invalid installation receipt URL")
    url = urlsplit(receipt["url"])
    archive = receipt["archive_info"]
    require(
        url.scheme == "file"
        and PurePosixPath(unquote(url.path)).name == filename
        and archive["hashes"]["sha256"] == expected
        and ("hash" not in archive or archive["hash"] == f"sha256={expected}"),
        "installation receipt differs from the wheel pin",
    )
    require(
        f"Generator: {pins.generator}" in files[f"{metadata}/WHEEL"].decode().splitlines(),
        "different wheel generator",
    )
    digest, size = reconstruct(files, package, metadata)
    require(digest == expected, "reconstructed wheel differs from its SHA-256 pin")
    return {
        "name": filename,
        "sha256": digest,
        "bytes": size,
        "verified_payload_files": 2 + sum(k.startswith(f"{package}/") for k in files),
    }


def verify(site: Path, installer: Path = INSTALLER) -> dict[str, Any]:
    """Check all three distributions and emit only public identifiers and totals."""
    try:
        pins = read_pins(installer.read_bytes())
    except (OSError, SyntaxError, TypeError, ValueError):
        raise VerificationError("missing or invalid utility installer pins") from None
    wheels = []
    for name in PACKAGES:
        try:
            wheels.append(check_wheel(site, name, pins))
        except VerificationError as exc:
            raise VerificationError(f"{name} - {exc}") from None
        except (OSError, KeyError, TypeError, ValueError, csv.Error):
            raise VerificationError(f"{name} - missing or malformed installation input") from None
    return {
        "schema": "librsi.utility-artifacts/v1",
        "generator": pins.generator,
        "revision_pin": pins.revision,
        "revision_checked": False,
        "source_rebuilt": False,
        "ci_run": False,
        "reconstructed_wheels": wheels,
    }


def main() -> int:
    # Before Python 3.14, -S suppresses virtual environment prefix discovery.
    prefix = Path(sys.executable).parent.parent
    if not (prefix / "pyvenv.cfg").is_file():
        prefix = Path(sys.prefix)
    site = Path(sysconfig.get_path("purelib", vars={"base": str(prefix)}))
    try:
        report = verify(site)
    except VerificationError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
