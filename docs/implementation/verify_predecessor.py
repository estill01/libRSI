"""Recheck the DSC release without attributing its results to the working tree.

The delta contains only changed original inputs. The two manifests and generated
views stay pinned here, separately from any successor inventory. This works
from the source tree without Git history, application imports or new trials.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = "docs/implementation/"
RECEIPTS = DOCS + "discovery/"
DELTA = ROOT / DOCS / "discovery-originals.zip"
SUPPLEMENT = ROOT / DOCS / "audit" / "retained.zip"
HANDOFF = "8919e81422b6f4dd9977494f37b575a74ad1d16ef34ed94366fed564361897c5"
ARCHIVE_PATH = "libRSI-discovery-implementation/libRSI/"
PINS = {
    RECEIPTS + "inputs.sha256": "8a6a875035d10caa6d843878be575da0084b736933d5fcf0221c652493fc2c65",
    RECEIPTS
    + "qualification.json": "6cc8a8e901a8f4931208448ed138d1f6d00f889fce1f2acbb5481fdbd92812fb",
    RECEIPTS
    + "previous-design.xml.gz": "ccc7750244832238ca0d3b6485166860af7ef6d8664baa289624261e24e587c0",
    RECEIPTS
    + "previous-ext2.xml.gz": "7cf6898301c05a5c07e71033ecb521435f28988b6b2de9f6b65c2716f70178b4",
    DOCS + "program.json": "306865346a3d6a7c4974c28232252e8a99f3ca3e94316e9404fd214a9e67bb42",
    DOCS + "program.md": "5b81473486ecf54b35d96370d349ea1e8a7730bb05a8f5a71a32c03baca2d9b9",
    DOCS + "program.html": "dc98505f242921fc0ff601ebbebe5b4dbd5ef8efaf4fdc24576b4755c71fd424",
    DOCS
    + "discovery-verification.md": "401af9dfe737b29298aa86b21622cdf35d0e93f545b32324015d8602ad66ee27",
}


def _checked(data: bytes, expected: str, name: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed historical bytes for {name}")
    return data


def inventory() -> dict[str, str]:
    """Read paths and checksums only from the two immutable release records."""
    inputs = RECEIPTS + "inputs.sha256"
    report = RECEIPTS + "qualification.json"
    manifest = _checked((ROOT / inputs).read_bytes(), PINS[inputs], inputs)
    record = json.loads(_checked((ROOT / report).read_bytes(), PINS[report], report))
    files = {
        name: h for h, name in (line.split("  ", 1) for line in manifest.decode().splitlines())
    }
    files.update({RECEIPTS + name: h for name, h in record["files"].items()})
    return {**files, **PINS}


def _immutable(name: str) -> bool:
    return (
        name.startswith(("docs/benchmarks/", "tests/fixtures/", DOCS))
        and name != DOCS + "README.md"
    )


def _live(name: str) -> bytes | None:
    path = ROOT / name
    if path.resolve() != path:
        raise ValueError(f"Linked release input {name}")
    return path.read_bytes() if path.is_file() else None


def refresh(source: Path, files: dict[str, str]) -> None:
    """Build a deterministic delta from the original handoff. Never update a pin."""
    output = io.BytesIO()
    target = SUPPLEMENT if DELTA.is_file() else DELTA
    existing: set[str] = set()
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != HANDOFF:
            raise ValueError("Expected the original libRSI discovery implementation archive")
        if target == SUPPLEMENT:
            with zipfile.ZipFile(DELTA) as originals:
                for name in originals.namelist():
                    if name not in files or _immutable(name) or name in existing:
                        raise ValueError("Unexpected original input in the source delta")
                    _checked(originals.read(name), files[name], name)
                    existing.add(name)
        with zipfile.ZipFile(stream) as handoff, zipfile.ZipFile(output, "w") as delta:
            for name, expected in sorted(files.items()):
                if name in existing:
                    continue
                live = _live(name)
                if live is not None and hashlib.sha256(live).hexdigest() == expected:
                    continue
                if _immutable(name):
                    raise ValueError(f"Restore the original evidence for {name}")
                data = _checked(handoff.read(ARCHIVE_PATH + name), expected, name)
                delta.writestr(
                    zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
                )
    data = output.getvalue()
    if target.exists() and target.read_bytes() == data:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        pending = Path(directory) / target.name
        pending.write_bytes(data)
        pending.replace(target)


def reconstruct(destination: Path, files: dict[str, str], delta: Path) -> int:
    """Copy only manifest members after verifying each payload. Never extract ZIP paths."""
    with ExitStack() as stack:
        # Never rewrite the exact delta used to qualify Exchange. Successors can
        # supply additional originals, subject to the very same manifest pins.
        sources = [delta]
        if delta == DELTA and SUPPLEMENT.exists():
            sources.append(SUPPLEMENT)
        paths: dict[str, zipfile.ZipFile] = {}
        for source in sources:
            archive = stack.enter_context(zipfile.ZipFile(source))
            for name in archive.namelist():
                if name not in files or name in paths or _immutable(name):
                    raise ValueError("Unexpected original input in the source delta")
                paths[name] = archive
        for name, expected in files.items():
            data = paths[name].read(name) if name in paths else _live(name)
            if data is None:
                raise ValueError(f"Missing original input {name}")
            _checked(data, expected, name)
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(data)
    return len(paths)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh", type=Path, help="rebuild the delta from the original handoff ZIP"
    )
    parser.add_argument(
        "--outcomes", action="store_true", help="also recheck both stored scorecards using SciPy"
    )
    args = parser.parse_args()
    files = inventory()
    if args.refresh:
        refresh(args.refresh, files)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        count = reconstruct(root, files, DELTA)
        print(
            f"Historical DSC release only. Recovered {count} of {len(files)} files from the delta.",
            flush=True,
        )
        commands: list[tuple[str, ...]] = [
            ("render.py", "--check"),
            ("discovery_evidence.py", "check"),
        ]
        if args.outcomes:
            commands.extend(
                [
                    ("verify_discovery_outcomes.py",),
                    ("verify_discovery_outcomes.py", "--public-regression"),
                ]
            )
        for script, *flags in commands:
            subprocess.run([sys.executable, "-IB", DOCS + script, *flags], check=True, cwd=root)
        print("Verified the restored DSC release. The successor requires separate qualification.")


if __name__ == "__main__":
    main()
