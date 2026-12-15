"""Pack the original application observations in one deterministic compressed record."""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent.parent
SCRIPTS = (
    "routing/overhead.md",
    "routing/overhead.py",
    "routing/collect.py",
    "install-bases.sh",
    "scheduling/history.py",
    "scheduling/pair_consumer.py",
    "observe.py",
)
VERSIONS = ("312", "313", "314")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def content(files: Row) -> dict[str, bytes]:
    original = {
        "serving.ndjson": b"".join(
            (
                json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
            ).encode()
            for row in files["events"]
        )
    }
    for tag in VERSIONS:
        for name in ("pair", "check"):
            obj = files[name][tag]
            original[f"routing/{name}_{tag}.json"] = (
                json.dumps(obj, sort_keys=True, allow_nan=False) + "\n"
            ).encode()
    return original


def pack(tree: Path) -> bytes:
    revision = (tree / "head").read_text().strip()
    files: Row = {
        "events": [json.loads(line) for line in (tree / "serving.ndjson").read_bytes().splitlines()]
    }
    for key in ("check", "pair"):
        files[key] = {
            tag: json.loads((tree / f"routing/{key}_{tag}.json").read_bytes()) for tag in VERSIONS
        }
    original = content(files)
    if any((tree / name).read_bytes() != raw for name, raw in original.items()):
        raise ValueError("lossy observation encoding")
    scripts = {name: sha((HERE / name).read_bytes()) for name in SCRIPTS}
    if any(
        sha((tree / "src/docs/implementation/audit" / name).read_bytes()) != value
        for name, value in scripts.items()
    ):
        raise ValueError("changed collection procedure")
    row = dict(
        schema="librsi.audit.serving/v1",
        revision=revision,
        scripts=scripts,
        sha256={k: sha(v) for k, v in original.items()},
        files=files,
    )
    raw = (json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    return gzip.compress(raw, mtime=0, compresslevel=9)


if __name__ == "__main__":
    out = pack(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("xb") as stream:
        stream.write(out)
    print(sha(out))
