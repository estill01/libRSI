"""Retain an exact blind response before invoking an existing local T-14 comparator."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.audit.compatibility import packet, subgroup
from docs.implementation.audit.compatibility.reference import canonical

ROOT = Path(__file__).resolve().parents[4]
PROTOCOLS = {"scoped": packet, "subgroup": subgroup}


def _private(directory: Path) -> Path:
    directory = directory.resolve()
    if directory.is_relative_to(ROOT):
        raise ValueError("Keep external reviews outside the public checkout")
    return directory


def _read(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular review file")
    with path.open("rb") as stream:
        value = stream.read(packet.MAX_REPLY + 1)
    if len(value) > packet.MAX_REPLY:
        raise ValueError("Review file exceeds 4 MiB")
    return value


def _write(path: Path, data: bytes) -> None:
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def retain(
    kind: str, sent: Path, reply: Path, directory: Path, assessment: Path | None = None
) -> str:
    """Do not parse, normalize or score a reply until its original bytes have been retained."""
    output = _private(directory)
    files = {"packet.zip": _read(sent), "reply.json": _read(reply)}
    if files["packet.zip"] != PROTOCOLS[kind].packet():
        raise ValueError("Check the exact packet revision sent for review")
    if assessment is not None:
        files["assessment"] = _read(assessment)
    manifest = canonical(dict(kind=kind, files={k: packet.digest(v) for k, v in files.items()}))
    output.mkdir(mode=0o700)
    for name, raw in files.items():
        _write(output / name, raw)
    _write(output / "receipt.json", manifest)
    return packet.digest(manifest)


def compare(directory: Path, expected: str) -> dict[str, Any]:
    """Verify the caller's independently retained digest before reading any answers."""
    root = _private(directory)
    manifest = _read(root / "receipt.json")
    if packet.digest(manifest) != expected:
        raise ValueError("Different review receipt")
    record = json.loads(manifest, object_pairs_hook=packet.unique)
    protocol = PROTOCOLS[record["kind"]]
    names = set(record["files"])
    if names not in ({"packet.zip", "reply.json"}, {"packet.zip", "reply.json", "assessment"}):
        raise ValueError("Unexpected review inputs")
    blobs = {name: _read(root / name) for name in names}
    if any(packet.digest(raw) != record["files"][name] for name, raw in blobs.items()):
        raise ValueError("Retained review input changed")
    if blobs["packet.zip"] != protocol.packet():
        raise ValueError("Use the comparator for the original packet")
    result = protocol.review(blobs["reply.json"])
    return dict(
        **result,
        receipt_sha256=expected,
        assessment_received="assessment" in names,
        independence_verified=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    freeze = actions.add_parser("retain")
    freeze.add_argument("kind", choices=PROTOCOLS)
    freeze.add_argument("sent", type=Path)
    freeze.add_argument("reply", type=Path)
    freeze.add_argument("directory", type=Path)
    freeze.add_argument("--assessment", type=Path)
    score = actions.add_parser("compare")
    score.add_argument("directory", type=Path)
    score.add_argument("expected", help="Receipt SHA-256 recorded at intake")
    args = parser.parse_args()
    if args.action == "retain":
        print(retain(args.kind, args.sent, args.reply, args.directory, args.assessment))
        return
    result = compare(args.directory, args.expected)
    output = args.directory / "comparison.json"
    data = canonical(result)
    if output.exists():
        if output.is_symlink() or output.read_bytes() != data:
            parser.error("An earlier comparison differs. Preserve it for review.")
    else:
        _write(output, data)
    differences = len(result["comparison"]["differences"])
    print(f"{differences} differing fields. Review comparison.json privately. T-14 stays external.")
    if differences:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
