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
from typing import Any, NamedTuple
from zipfile import ZipFile

type Row = dict[str, Any]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REVISION = "267148e610e7f9244bcbe1c519ed44dd69e2e427"
SOURCE = "dcd349a26759023abb94557b774d9b036335776fad32b67f5285a232ba0458b8"
WHEEL = "librsi-0.3.0-py3-none-any.whl"
SDIST = "librsi-0.3.0.tar.gz"
DIGESTS = {
    WHEEL: "6b29aebde438052bf0491a630ffb2346b729459987664f127316e24234da188e",
    SDIST: "4bbd6dafbfea408a22bfec29c39551c889dd585eae29379aa78d190b7abab0b2",
}
RECEIPT = HERE / "evidence/build-267148e.json"
PIN = "c547cf4d5ad185cd5ff96f6c3d71e919277699ec126acea91431386c618042dd"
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


class Target(NamedTuple):
    revision: str
    source: str
    digests: dict[str, str]
    members: int
    files: int
    receipt: Path
    pin: str


# Keep the original Python defaults for callers checking historical observations.
PREVIOUS = Target(REVISION, SOURCE, DIGESTS, 365, 902, RECEIPT, PIN)
# The pinned ranking runner uses this historical name for its own candidate.
CURRENT = Target(
    "c5d26605f8cd8fe6e29583e8fcfc829fe052d2c6",
    "eda39dd6cefbe8c98d97ed619254a8cc20924e969a78e6de77dfa4cf66bc4597",
    {
        WHEEL: "61508691a677fa928ecdcf11b9fb00df838a0f690519bb8c8268ce6bc3f3a49f",
        SDIST: "588c642ef81f23739cf20ee6a939413b4e5cf99e80a29e61bf6c7ababd8bc968",
    },
    366,
    903,
    HERE / "evidence/build-c5d2660.json",
    "a59cda8feed863613da01e69f9da6a5a7f31094fcbbbd2a298e39b3dda6b1870",
)

ROUTING = Target(
    "deea5f98106de96dcb836ead30ddfb41552be548",
    "a39ac7785a66de9c7f613c29eee6af03a836b356da38a0e04683d206e541c183",
    {
        WHEEL: "6ce55aade7979386535f82f5b2a0872455751c04a1666979737c8e9b56ea4260",
        SDIST: "21f3fc319972b9103e5d693fe3d258935205cd533ed4bd26b67cdf6f296bf64a",
    },
    371,
    911,
    HERE / "evidence/build-deea5f9.json",
    "ea4b65a6569d594989fc14a3c161e5933dd6fa72b90320b98d73b478dc1e8612",
)


FOLLOWUP = Target(
    "bab6faedf4b6448391ebf2ae77cec086270d63a3",
    "530ada1944c32c9b3d5716879659251f37934b7ecde81e654c29ca2c53fe49d5",
    {
        WHEEL: "8231a43ef45c29c1840ad98ba4fcee77c2479e262a4374418b04a3c137381d03",
        SDIST: "9ed5edd72f92a5e6042192b59ce13368d7517c60ce8085bbd6ac05606e98ebb1",
    },
    376,
    917,
    HERE / "evidence/build-bab6fae.json",
    "e1513978a387230535a9272e8e2b9aaac54febde3ac74d7443f74df9ec78372a",
)

ACCOUNTING = Target(
    "3239f2614018182f8032aa145992b4bcbf6b7982",
    "aedd414bf0fcf81f329ececf9028fdcb399fd0232fd5f9997917b6b8c81d299b",
    {
        WHEEL: "5c9d203b412a2465bbc8e87ef4e33f8396884fc00ff3aa7b4c1e0dd9fcc5cd7a",
        SDIST: "833a728518fd299536bfff243ec0464ebd50fb48e349fabd16dee98ba2b5eea5",
    },
    377,
    918,
    HERE / "evidence/build-3239f26.json",
    "e7590a247703041c880039ab0fcbcbcb26503fbe154fd5b7973c987564860683",
)

AUTHORITY = Target(
    "eabcdef439f733fcb7e424c4932bfd2c517e53c9",
    "7030d587df5f1714387fd161c23f206cac2e107334b2ad9d44a991e432248edc",
    {
        WHEEL: "c76ce1e9beea731ee3ceb6cabebfdce03c27a152cd6b7cb38edd4ebb95c374ab",
        SDIST: "7c5d6a50c7796a5ea263360ddd8ad6b11093beb88e2c20e7e5dd7eebcc381146",
    },
    380,
    923,
    HERE / "evidence/build-eabcdef.json",
    "ac429e19cf8466d166c2d7b8662cfaf2c50925badd96069a84efba5e626bba8d",
)

PILOT = Target(
    "61d620666ed77c308a66e9cdc9d18ee8f746b415",
    "ed78aaa14ba9eb398b8c8c8f47bffc774a1c71e48b752070a2d06fd1b2db60e4",
    {
        WHEEL: "83c65ae2b985f05c28a99cdc1a6340d2fc6017cdfdee8f423d16cd1105092de8",
        SDIST: "c3013273e45650cddee44043be96e67f83277fecaba3305685729d7219b57e32",
    },
    384,
    928,
    HERE / "evidence/build-61d6206.json",
    "ef60795717dedd30852b269931d0fa49b49089f5e329986d4ba691b8100dc3d6",
)
PRECHECK = Target(
    "54fa99a7fd239ea3c279640fcfbd6226973ec822",
    "3beedc174db6ae1a287f19899edcc2aa51011e908ba63893681ffa5702be0fd5",
    {
        WHEEL: "7c3ef855b9d08e804e7e98ba79f3fe065e193b360c8b7ffc15c18dafe05d66aa",
        SDIST: "cd0dfc51479088ded2286d3aa6342712814af4fbf9703b301299a77eb15a6c56",
    },
    393,
    943,
    HERE / "evidence/build-54fa99a.json",
    "e962b43db6ecb63850f836a5fba55c79adf7cac99500c12c8735dfb3782c8ef2",
)
CONSUMER = Target(
    "2eea04e3e46f42a4838828dcdbeb04268aa2ac4e",
    "6a9ab24c23874fba339a599c2d9c9524976b1a450861fd432f52f0470cbf23f5",
    {
        WHEEL: "883411582e42204ff36ab85fd1976ff52bddda740146912fae4eca21e4ed7084",
        SDIST: "14714c13a825f754a36a84eebbfd88ad8bb854993cc14e3e3a13fb35535d999c",
    },
    393,
    943,
    HERE / "evidence/build-2eea04e.json",
    "6ad9ea6f8bef1deb21b81d811f571bbd771629b70389889236b7d7b82218175f",
)
LATEST = Target(
    "b28c087355bfdea63191ea71e8339bf346f10fd7",
    "91001f5897f85f5ffa1c764a9e35a8ff48b8db042ba729d7f17668173a9fbb65",
    {
        WHEEL: "3b75baa737b568c4d1db32f525c4b2eae84e2658543436c18b75a7b643c78741",
        SDIST: "a721ce032d12be9f0a3b8c348c8f3048238d0bb70078ba057603be5ce5249505",
    },
    393,
    943,
    HERE / "evidence/build-b28c087.json",
    "08a7215309e102164e2b98338ec33fdbb592977d72c3fac8c9e84f78df277eea",
)
TARGETS = {
    item.revision[:7]: item
    for item in (
        LATEST,
        CONSUMER,
        PRECHECK,
        PILOT,
        AUTHORITY,
        ACCOUNTING,
        FOLLOWUP,
        ROUTING,
        CURRENT,
        PREVIOUS,
    )
}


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


def read_tar(
    path: Path, *, prefix: str = "", git: bool = False, target: Target = PREVIOUS
) -> dict[str, str]:
    """Index regular files in local build output. Never extract or follow links."""
    inventory: dict[str, str] = {}
    with tarfile.open(path) as archive:
        if git:
            require(
                archive.pax_headers.get("comment") == target.revision, "different archive revision"
            )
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


def artifacts(directory: Path, target: Target = PREVIOUS) -> dict[str, str]:
    values = {
        path.name: sha(path) for path in directory.iterdir() if path.suffix in {".whl", ".gz"}
    }
    require(values == target.digests, "unexpected or changed distribution")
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


def assemble(directory: Path, target: Target = PREVIOUS) -> Row:
    require(
        (directory / "head").read_text().strip() == target.revision
        and sha(directory / "source.tar") == target.source,
        "different source snapshot",
    )
    source = read_tar(directory / "source.tar", git=True, target=target)
    dist = directory / "dist"
    hashes = artifacts(dist, target)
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
            artifacts(root / "dist", target) == json.loads((root / "audit.json").read_bytes()),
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
                rebuilt=artifacts(root / "dist", target),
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
        revision=target.revision,
        archive=target.source,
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


def validate(record: Row, target: Target = PREVIOUS) -> None:
    require(
        record["schema"] == "librsi.build/v1"
        and record["archive"] == target.source
        and record["revision"] == target.revision
        and record["license"] == "MIT",
        "wrong candidate",
    )
    require(
        record["artifacts"] == target.digests
        and len(record["builds"]) == 2
        and all(
            b["direct_wheel"] == target.digests[WHEEL] and b["rebuilt"] == target.digests
            for b in record["builds"]
        ),
        "build disagreement",
    )
    inputs = record["inputs"]
    files = {k: v for k, v in inputs.items() if k not in (AUDIT, NORMALIZER)}
    require(
        set(record["generated"]) == GENERATED
        and record["members"] == sum(k.startswith("src/librsi/") for k in files) == target.members
        and record["source_files"] == len(files) == target.files
        and record["sdist_files"] == len(files) + len(GENERATED)
        and fingerprint({**files, **record["generated"]}) == record["payload"],
        "incomplete payload",
    )
    require(
        datetime.fromisoformat(record["ended"]) >= datetime.fromisoformat(record["started"]),
        "build times",
    )


def reviewed(target: Target = PREVIOUS) -> Row:
    raw = target.receipt.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == target.pin, "unreviewed build receipt")
    record: Row = json.loads(raw)
    validate(record, target)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assemble", type=Path)
    parser.add_argument("--dist", type=Path, help="also verify a rebuilt or copied pair")
    parser.add_argument("--build", choices=TARGETS, default=LATEST.revision[:7])
    parser.add_argument(
        "--receipt-only",
        action="store_true",
        help="check historical records without comparing working files",
    )
    args = parser.parse_args()
    target = TARGETS[args.build]
    if args.assemble:
        row = assemble(args.assemble, target)
        validate(row, target)
        print(json.dumps(row, sort_keys=True, indent=2))
        return
    row = reviewed(target)
    edits = changed(ROOT, row["inputs"])
    if not args.receipt_only:
        require(not edits, f"changed build inputs: {edits}")
    if args.dist:
        artifacts(args.dist, target)
    print(
        f"Verified build receipt for {target.revision}. "
        f"{len(edits)} of {len(row['inputs'])} inputs differ from this checkout."
    )
    if args.dist:
        print("Both artifacts match the reviewed build.")


if __name__ == "__main__":
    main()
