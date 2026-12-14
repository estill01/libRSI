"""Build the registry-only zip application from the exact qualified wheel.

No installer changes or partial installation of the libRSI distribution. This
command bundles the whole pure-Python payload and launches only the registry.
Use a separate virtual environment with the generated server dependencies.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PYZ = "librsi-exchange.pyz"
REQ = "requirements.txt"
WHEEL = "librsi-0.3.0-py3-none-any.whl"
MAIN = b'''"""Run the libRSI Exchange server and its local administrative commands."""
import sys

if sys.version_info[:2] not in ((3, 12), (3, 13), (3, 14)):
    raise SystemExit("Use Python 3.12, 3.13 or 3.14.")
from librsi.exchange.__main__ import main

raise SystemExit(main())
'''


def dependencies() -> bytes:
    """Export the Linux server closure from the locked candidate's uv.lock.

    All packages in this particular closure have a single locked version.
    The one guarded typing-extensions edge is also required unconditionally.
    Refuse to make an implicit policy choice for a future different lock.
    """
    locked = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    pending = ["uvicorn", "fastapi"]
    result: dict[str, str] = {}
    while pending:
        name = pending.pop()
        if name in result:
            continue
        (package,) = (row for row in locked if row["name"] == name)
        for link in package.get("dependencies", []):
            if set(link) != {"name"} and link != {
                "name": "typing-extensions",
                "marker": "python_full_version < '3.13'",
            }:
                raise ValueError(f"Review the new conditional dependency {link}")
            pending.append(link["name"])
        assets = [package["sdist"], *package["wheels"]]
        hashes = sorted({item["hash"] for item in assets})
        if not hashes or not all(re.fullmatch("sha256:[0-9a-f]{64}", item) for item in hashes):
            raise ValueError(f"Invalid artifacts for {name}")
        result[name] = " \\\n    ".join(
            [name + "==" + package["version"], *["--hash=" + item for item in hashes]]
        )
    if len(result) != 14:
        raise ValueError("Review the changed server environment")
    return "".join(result[k] + "\n" for k in sorted(result)).encode()


def expected() -> dict[str, bytes]:
    """Read only public library inputs and their license."""
    entries = {"__main__.py": MAIN, "LICENSE": (ROOT / "LICENSE").read_bytes()}
    for line in (HERE / "evidence/inputs.sha256").read_text().splitlines():
        digest, relative = line.split("  ", 1)
        if not relative.startswith("src/librsi/"):
            continue
        payload = (ROOT / relative).read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError(f"Source changed {relative}")
        entries[relative[4:]] = payload
    return entries


def package(wheel: Path) -> bytes:
    builds = json.loads((HERE / "evidence/builds.json").read_bytes())
    contents = wheel.read_bytes()
    if hashlib.sha256(contents).hexdigest() != builds["first"][WHEEL]:
        raise ValueError("Use the Exchange candidate wheel")
    members = {"__main__.py": MAIN}
    with zipfile.ZipFile(io.BytesIO(contents)) as archive:
        for path in archive.namelist():
            if path.startswith("librsi/"):
                members[path] = archive.read(path)
            elif path.endswith(".dist-info/licenses/LICENSE"):
                members["LICENSE"] = archive.read(path)
    if members != expected():
        raise ValueError("Wheel differs from the checkout")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as target:
        for path, data in sorted(members.items()):
            info = zipfile.ZipInfo(path, (2026, 12, 13, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            target.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return output.getvalue()


def support() -> dict[str, bytes]:
    service = "deploy/exchange/librsi-exchange.service"
    extras = {
        file: (ROOT / file).read_bytes()
        for file in (
            "LICENSE",
            "docs/exchange.md",
            "docs/exchange-operations.md",
            "examples/shared_learning.py",
            service,
        )
    }
    original = b"/opt/librsi/bin/python -IB -m librsi.exchange"
    if extras[service].count(original) != 2:
        raise ValueError("Review the service commands")
    extras["librsi-exchange-server.service"] = extras[service].replace(
        original, b"/opt/librsi/bin/python -IB /opt/librsi/librsi-exchange.pyz"
    )
    extras["README.md"] = (
        (HERE / "server.md")
        .read_bytes()
        .replace(b"../../../examples/", b"examples/")
        .replace(b"../../exchange", b"docs/exchange")
    )
    return extras


def sums(files: dict[str, bytes]) -> bytes:
    return "".join(
        f"{hashlib.sha256(payload).hexdigest()}  {name}\n"
        for name, payload in sorted(files.items())
    ).encode()


def verify(destination: Path) -> dict[str, str]:
    members = expected()
    with zipfile.ZipFile(destination / PYZ) as archive:
        if archive.namelist() != sorted(members):
            raise ValueError("Unexpected file set in the server application")
        for path, data in members.items():
            if archive.read(path) != data:
                raise ValueError(f"Changed member {path}")
    files = {PYZ: (destination / PYZ).read_bytes(), REQ: dependencies(), **support()}
    files["SHA256SUMS"] = sums(files)
    for name, contents in files.items():
        if (destination / name).read_bytes() != contents:
            raise ValueError(f"Unexpected server content {name}")
    return {k: hashlib.sha256(v).hexdigest() for k, v in sorted(files.items())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "destination", type=Path, help="New output directory or existing server kit"
    )
    parser.add_argument("--build", type=Path, help="Qualified wheel used to produce a new kit")
    options = parser.parse_args()
    folder = options.destination
    if options.build:
        kit = {PYZ: package(options.build), REQ: dependencies(), **support()}
        kit["SHA256SUMS"] = sums(kit)
        folder.mkdir()
        for name, body in kit.items():
            output = folder / name
            output.parent.mkdir(exist_ok=True, parents=True)
            output.write_bytes(body)
    print(json.dumps(verify(folder), indent=2))
