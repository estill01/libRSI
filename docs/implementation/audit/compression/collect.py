"""Optional new clock observations. Treat the supplied installation as bytes only."""

import argparse
import base64
import bz2
import gzip
import hashlib
import json
import lzma
import struct
import sys
import time
import zlib
from collections.abc import Iterator
from importlib import import_module
from importlib.metadata import Distribution
from pathlib import Path

ACTIONS = (
    "raw",
    "zstd1",
    "zstd3",
    "zstd9",
    "zstd15",
    "zlib1",
    "zlib6",
    "zlib9",
    "bz25",
    "lzma0",
    "lzma4",
)
cpu = time.process_time_ns
wall = time.perf_counter_ns


def sha(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def samples(site: Path, project: dict) -> Iterator[tuple[dict, bytes]]:
    """Check file membership and the exact aggregate before yielding any samples."""
    prefix = project["project"].replace("-", "_") + "-" + project["version"]
    dist = Distribution.at(site / f"{prefix}.dist-info")
    root = site / project["root"]
    if dist.version != project["version"] or not root.is_dir() or root.is_symlink():
        raise ValueError(f"Missing distribution or package root for {prefix}")
    archive = bytearray()
    count = 0
    for member in sorted(dist.files or (), key=lambda p: p.as_posix().encode()):
        if (
            member.parts[0] != project["root"]
            or member.suffix == ".pyc"
            or "__pycache__" in member.parts
        ):
            continue
        path = site / member
        if ".." in member.parts or path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Invalid file path for {prefix}")
        data = path.read_bytes()
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        if (
            not member.hash
            or member.hash.mode != "sha256"
            or digest != member.hash.value
            or member.size != len(data)
        ):
            raise ValueError(f"Changed RECORD member for {prefix}")
        name = member.as_posix().encode()
        archive.extend(struct.pack(">IQ", len(name), len(data)))
        archive.extend(name)
        archive.extend(data)
        count += 1
    if (
        count != project["files"]
        or len(archive) != project["length"]
        or sha(archive) != project["sha256"]
    ):
        raise ValueError(f"Changed bundle for {prefix}")
    for block in project["blocks"]:
        start = block["offset"]
        sample = bytes(archive[start : start + block["bytes"]])
        if sha(sample) != block["sha256"] or len(set(sample[::64])) != block["unique"]:
            raise ValueError(f"Changed sample for {prefix}")
        yield block, sample


def codec(key: str):
    if sys.version_info < (3, 14):
        raise RuntimeError("The optional timing driver requires Python 3.14 or newer")
    zstd = import_module("compression.zstd")

    if key == "raw":
        return lambda b: b, lambda b: b
    if key.startswith("zstd"):
        return lambda b: zstd.compress(b, level=int(key[4:])), zstd.decompress
    if key.startswith("zlib"):
        return lambda b: zlib.compress(b, int(key[4:])), zlib.decompress
    if key == "bz25":
        return lambda b: bz2.compress(b, compresslevel=int(key[3:])), bz2.decompress
    if key.startswith("lzma"):
        return lambda b: lzma.compress(b, preset=int(key[4:])), lzma.decompress
    raise ValueError(key)


def read_cost(decode, payload: bytes, source: bytes) -> int:
    start = cpu()
    if decode(payload) != source:
        raise ValueError("Round trip changed bytes")
    return cpu() - start


def collect(site: Path, output: Path) -> None:
    record = gzip.decompress(Path(__file__).with_name("observations.json.gz").read_bytes())
    if sha(record) != "9c6db602cd306a60b599c1e3b55dbbfa85498ed68d7857ee2d846b673e048f85":
        raise ValueError("Changed sample manifest")
    encoders = {k: codec(k) for k in ACTIONS}
    with output.open("x", encoding="utf-8") as out:
        for project in json.loads(record)["projects"]:
            for block, source in samples(site.resolve(), project):
                for rnd in range(3):
                    start = (int(block["sha256"], 16) + 4 * rnd) % len(ACTIONS)
                    for k in ACTIONS[start:] + ACTIONS[:start]:
                        encode, decode = encoders[k]
                        t0 = wall()
                        t = cpu()
                        payload = encode(source)
                        elapsed = cpu() - t
                        verify = read_cost(decode, payload, source)
                        reads = [read_cost(decode, payload, source) for _ in range(4)]
                        duration = wall() - t0
                        row = dict(
                            project=project["project"],
                            id=block["id"],
                            rnd=rnd,
                            key=k,
                            size=len(payload),
                            sha=sha(payload),
                            encode=elapsed,
                            verify=verify,
                            reads=reads,
                            wall=duration,
                        )
                        print(json.dumps(row), file=out, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site_packages", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    collect(args.site_packages, args.output)
