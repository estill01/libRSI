"""Check the installed candidate's build receipt without importing the product.

--assemble accepts a trusted directory produced by rebuild.sh. A fresh rebuild
must match the wheel and normalized sdist. Timestamps and upstream tar metadata
are observations of that run. The retained receipt pins the first observation.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as meta
import json
import platform
import subprocess
import tarfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any
from zipfile import ZipFile

type Row = dict[str, Any]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REVISION = "22ee97920a222a16f22cd59336da5c565dc84d2d"
SOURCE = "594606b529221d6b5244087ab62f6c52ff5ee6720a7fb76217c60c720adc6200"
WHEEL = "librsi-0.3.0-py3-none-any.whl"
SDIST = "librsi-0.3.0.tar.gz"
DIGESTS = {
    WHEEL: "c7b1290fcb90817d876c6ce9d2f0f1c9f7ca42450fdab7156c6c280a0d731fbc",
    SDIST: "2811202da1f11e976b54216e8a3b1ae19b9bf0a43a9d7f13598a384872758328",
}
RECEIPT = HERE / "evidence/build-22ee979.json"
PIN = "4a4bb22d99158d07dc676155c56878affb0ceae52071f5f983c43883e49e3b14"
GENERATED = {
    "PKG-INFO",
    "setup.cfg",
    *(
        "src/libRSI.egg-info/" + file
        for file in (
            "PKG-INFO",
            "SOURCES.txt",
            "dependency_links.txt",
            "entry_points.txt",
            "requires.txt",
            "top_level.txt",
        )
    ),
}
AUDIT = "tests/block26_release_audit.py"
NORMALIZER = "tools/reproducible_sdist.py"


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(values: dict[str, str]) -> str:
    return hashlib.sha256(
        "".join(f"{value}  {key}\n" for key, value in sorted(values.items())).encode()
    ).hexdigest()


def read_tar(path: Path, *, prefix: str = "", git: bool = False) -> dict[str, str]:
    """Index regular files in local build output. Never extract or follow links."""
    inventory: dict[str, str] = {}
    with tarfile.open(path) as archive:
        if git:
            require(archive.pax_headers.get("comment") == REVISION, "different archive revision")
        for obj in archive:
            if obj.isdir():
                continue
            key = obj.name.removeprefix(prefix)
            require(
                obj.name.startswith(prefix)
                and obj.isfile()
                and key not in inventory
                and key
                and all(part not in ("", ".", "..") for part in key.split("/")),
                f"unexpected archive member {obj.name}",
            )
            body = archive.extractfile(obj)
            if body is None:
                raise ValueError("missing archive bytes")
            with body:
                digest = hashlib.sha256()
                while chunk := body.read(256 * 1024):
                    digest.update(chunk)
                inventory[key] = digest.hexdigest()
    return inventory


def artifacts(directory: Path) -> dict[str, str]:
    values = {
        path.name: sha(path) for path in directory.iterdir() if path.suffix in {".whl", ".gz"}
    }
    require(values == DIGESTS, "unexpected or changed distribution")
    return values


def check_payload(
    sdist: dict[str, str], files: dict[str, str], wheel: dict[str, str]
) -> dict[str, str]:
    require(set(sdist) - set(files) == GENERATED, "unexpected generated files")
    entries = {k: v for k, v in sdist.items() if k not in GENERATED}
    require(entries == {k: files[k] for k in entries}, "sdist differs from source")
    package = {k: v for k, v in files.items() if k.startswith("src/librsi/")}
    require(
        package and package == wheel and package.items() <= entries.items(),
        "wheel differs from source",
    )
    return entries


def assemble(directory: Path) -> Row:
    require(
        (directory / "head").read_text().strip() == REVISION
        and sha(directory / "source.tar") == SOURCE,
        "different source snapshot",
    )
    source = read_tar(directory / "source.tar", git=True)
    dist = directory / "dist"
    hashes = artifacts(dist)
    meta_reports = []
    epoch = int((directory / "epoch").read_text())
    entries = read_tar(dist / SDIST, prefix="librsi-0.3.0/")
    payload = fingerprint(entries)
    with ZipFile(dist / WHEEL) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "duplicate wheel entry")
        wheel = {
            "src/" + k: hashlib.sha256(z.read(k)).hexdigest()
            for k in z.namelist()
            if k.startswith("librsi/")
        }
    shipped = check_payload(entries, source, wheel)
    inputs = {**shipped, AUDIT: source[AUDIT], NORMALIZER: source[NORMALIZER]}
    require(not changed(directory / "src", inputs), "edited build inputs")
    for stage in ("first", "second"):
        root = directory / stage
        require(
            artifacts(root / "dist") == json.loads((root / "audit.json").read_bytes()),
            "MIT audit receipt mismatch",
        )
        raw = root / "raw"
        require(sha(raw / WHEEL) == hashes[WHEEL], "direct wheel differs")
        expected = dict(
            epoch=epoch,
            filename=SDIST,
            files=len(entries),
            payload_sha256=payload,
            input_sha256=sha(raw / SDIST),
            output_sha256=hashes[SDIST],
        )
        require(
            json.loads((root / "normalized.json").read_bytes()) == expected
            and read_tar(raw / SDIST, prefix="librsi-0.3.0/") == entries,
            "normalization mismatch",
        )
        meta_reports.append(
            dict(
                raw_sdist=expected["input_sha256"],
                direct_wheel=sha(raw / WHEEL),
                rebuilt=artifacts(root / "dist"),
            )
        )
    env = dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        build=meta.version("build"),
        zlib=zlib.ZLIB_RUNTIME_VERSION,
        uv=subprocess.check_output(["uv", "--version"], text=True).strip(),
        git=subprocess.check_output(["git", "--version"], text=True).strip(),
    )
    return dict(
        schema="librsi.build/v1",
        revision=REVISION,
        archive=SOURCE,
        environment=env,
        epoch=epoch,
        umask="022",
        license="MIT",
        started=(directory / "started").read_text().strip(),
        ended=(directory / "ended").read_text().strip(),
        artifacts=hashes,
        builds=meta_reports,
        members=len(wheel),
        sdist_files=len(entries),
        source_files=len(shipped),
        generated={k: entries[k] for k in sorted(GENERATED)},
        payload=payload,
        inputs=inputs,
    )


def changed(root: Path, inputs: dict[str, str]) -> list[str]:
    return sorted(
        k for k, digest in inputs.items() if not (root / k).is_file() or sha(root / k) != digest
    )


def validate(record: Row) -> None:
    require(
        record["schema"] == "librsi.build/v1"
        and record["archive"] == SOURCE
        and record["revision"] == REVISION
        and record["license"] == "MIT",
        "wrong candidate",
    )
    require(
        record["artifacts"] == DIGESTS
        and len(record["builds"]) == 2
        and all(
            b["direct_wheel"] == DIGESTS[WHEEL] and b["rebuilt"] == DIGESTS
            for b in record["builds"]
        ),
        "build disagreement",
    )
    inputs = record["inputs"]
    files = {k: v for k, v in inputs.items() if k not in (AUDIT, NORMALIZER)}
    require(
        set(record["generated"]) == GENERATED
        and record["members"] == sum(k.startswith("src/librsi/") for k in files) == 365
        and record["source_files"] == len(files) == 902
        and record["sdist_files"] == len(files) + len(GENERATED)
        and fingerprint({**files, **record["generated"]}) == record["payload"],
        "incomplete payload",
    )
    require(
        datetime.fromisoformat(record["ended"]) >= datetime.fromisoformat(record["started"]),
        "build times",
    )


def reviewed() -> Row:
    raw = RECEIPT.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PIN, "unreviewed build receipt")
    record: Row = json.loads(raw)
    validate(record)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assemble", type=Path)
    parser.add_argument("--dist", type=Path, help="also verify a rebuilt or copied pair")
    args = parser.parse_args()
    if args.assemble:
        row = assemble(args.assemble)
        validate(row)
        print(json.dumps(row, sort_keys=True, indent=2))
        return
    row = reviewed()
    edits = changed(ROOT, row["inputs"])
    require(not edits, f"changed build inputs: {edits}")
    if args.dist:
        artifacts(args.dist)
    print(f"Verified {REVISION} and {len(row['inputs'])} build inputs")
    if args.dist:
        print("Both artifacts match the reviewed build.")


if __name__ == "__main__":
    main()
