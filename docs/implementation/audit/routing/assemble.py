"""Bind one isolated collection to the prepared export. No application imports."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

type Row = dict[str, Any]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = "a39ac7785a66de9c7f613c29eee6af03a836b356da38a0e04683d206e541c183"
COMMIT = "deea5f98106de96dcb836ead30ddfb41552be548"
WHEEL = "6ce55aade7979386535f82f5b2a0872455751c04a1666979737c8e9b56ea4260"
VERSIONS = {"312": "3.12.14", "313": "3.13.5", "314": "3.14.10"}
DOCUMENTS = ("base", "check", "history", "orders")
STAMPS = ("start", "finish")
PROTOCOL = "docs/implementation/audit/routing/protocol.md"
COLLECTOR = "docs/implementation/audit/routing/collect.py"
PROGRAM = "examples/stockroom/run.py"
SCRIPTS = (
    PROTOCOL,
    COLLECTOR,
    PROGRAM,
    "docs/implementation/audit/scheduling/history.py",
    "docs/implementation/audit/observe.py",
    "tools/check_install.py",
)
DRIVER = "docs/implementation/audit/routing/run.sh"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def unique(items: list[tuple[str, Any]]) -> Row:
    row = dict(items)
    require(len(row) == len(items), "repeated input key")
    return row


def files(run: Row) -> dict[str, bytes]:
    """Recover every byte of the six original files, including final newlines."""
    return {
        **{
            k: (json.dumps(run[k], sort_keys=True, allow_nan=False) + "\n").encode()
            for k in DOCUMENTS
        },
        **{k: (run[k] + "\n").encode("ascii") for k in STAMPS},
    }


def assemble(tree: Path) -> Row:
    require(
        (tree / "head").read_text().strip() == COMMIT
        and sha((tree / "source.tar").read_bytes()) == SOURCE,
        "wrong export",
    )
    (wheel,) = (tree / "dist").glob("*.whl")
    require(sha(wheel.read_bytes()) == WHEEL, "different wheel")
    work = tree / "routing"
    scripts = {k: sha((tree / "src" / k).read_bytes()) for k in SCRIPTS}
    scripts[DRIVER] = sha((ROOT / DRIVER).read_bytes())
    runs = {}
    for tag in VERSIONS:
        raw = {k: (work / f"{k}_{tag}.json").read_bytes() for k in DOCUMENTS}
        run = {k: json.loads(value, object_pairs_hook=unique) for k, value in raw.items()}
        for key in STAMPS:
            raw[key] = (work / f"{key}_{tag}").read_bytes()
            run[key] = raw[key].decode("ascii").rstrip("\n")
        require(files(run) == raw, "unsupported file encoding")
        runs[tag] = {**run, "hashes": {k: sha(value) for k, value in raw.items()}}
    return dict(
        schema="librsi.study.serving/v1",
        revision=COMMIT,
        source=SOURCE,
        wheel=WHEEL,
        scripts=scripts,
        runs=runs,
    )


if __name__ == "__main__":
    print(json.dumps(assemble(Path(sys.argv[1])), indent=2, allow_nan=False, sort_keys=True))
