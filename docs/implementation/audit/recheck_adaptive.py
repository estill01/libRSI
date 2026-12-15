"""Recover two historical 272-item releases. No network or checkout writes.

See adaptive-history.md for the handoff, Git objects and offline build commands.
No benchmark, deployment, coverage or current software qualification is implied.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
BASE = "993129b2a8d4509939cfa59d1d2c75cb25275ce8"
INTEGRATED = "8d0c0ab87867e1f2ef6771af6d8874c66f26814d"
HANDOFF = "e32d6e0bc1732cada680233e98d7f7267351a8a876e086eff11c7e0c837b1923"
INPUTS = "7dbb86551dc4b81db7065b26a136f84c38866fd97f8c572b36fd29f1102f5ff8"
TREE = "4e2a2bb5ba8af5f94a773943b64fcea1f2a052f004e1f62dcbb293977d703db6"
REGISTER = "18b306a09acea59683e609f4007d18d48d60623c9839c048cc174b276ac695e0"
EARLIER = "7c8b9d8c897e1e7e9d81f2649d2775004305aabece58e6362768a1ea48bd1019"
LATER = "46031837b0c3dfa2fbd8b1c4686ee4e836e24d9048970b5848187be8dcec94e2"
STUDIES = "d54b90d6c702c3f37b94a0eed4723044cafb4ecf5b4fe45463a2e17243a93027"
WHEEL = "librsi-0.3.0-py3-none-any.whl"
SDIST = "librsi-0.3.0.tar.gz"
ADP_WHEEL = "828da9284b5e63cdce42fb158fc19f6ce469723f17a223561901729386d26708"
ADP_SDIST = "ad26b3ec22208eec2a32bde1b55f2f163d2555648e05b944b57d5a45d310682c"
# This is a new check on two independent builds of the restored files. The
# historical log gives only an archive checksum and a count, not this digest.
REBUILT_FILES = "f6004ba33300a974e540c3c2c1f695c3f5ea43fb85c78e524f809b63b124b412"
DOCS = "docs/implementation/"
type Files = dict[str, bytes]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check(condition: bool, name: str) -> None:
    if not condition:
        raise ValueError(f"Unexpected historical evidence for {name}")


def inventory(files: Files) -> str:
    return sha("".join(f"{sha(data)}  {name}\n" for name, data in sorted(files.items())).encode())


def _manifest(data: bytes) -> dict[str, str]:
    lines = data.decode().splitlines()
    entries = {name: h for h, name in (line.split("  ", 1) for line in lines)}
    _check(len(entries) == len(lines), "duplicate manifest path")
    return entries


def _prefix(older: dict[str, Any], newer: dict[str, Any]) -> None:
    # Type changes such as true -> 1 must fail even though Python compares them equal.
    previous = older["tasks"], older["blocks"]
    prefix = (
        newer["tasks"][: len(older["tasks"])],
        {k: newer["blocks"].get(k) for k in older["blocks"]},
    )
    _check(
        json.dumps(prefix, sort_keys=True) == json.dumps(previous, sort_keys=True),
        "preserved register",
    )


def _studies(root: Path) -> dict[str, int]:
    folders = {
        "qualification": ("report.md", "summary.json", "trials.json.gz", "workers.json"),
        "session-policies": ("runs.json.gz", "summary.json"),
        "exploration": ("blocks.jsonl.gz", "design.json", "summary.json"),
        "contextual": ("protocol.json", "runs.jsonl.gz", "summary.json"),
        "contextual/followup": ("protocol.json", "runs.jsonl.gz", "summary.json"),
    }
    files = {
        f"{folder}/{n}": (root / folder / n).read_bytes()
        for folder, names in folders.items()
        for n in names
    }
    _check(inventory(files) == STUDIES, "15 retained study files")
    counts = {}
    for folder, names in folders.items():
        raw = files[f"{folder}/" + next(n for n in names if n.endswith(".gz"))]
        if folder in ("qualification", "session-policies"):
            data = json.loads(gzip.decompress(raw))
            counts[folder] = len(data["rows" if folder == "qualification" else "runs"])
        else:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                counts[folder] = sum(
                    len(json.loads(line)["arms" if folder == "exploration" else "runs"])
                    for line in stream
                )
    _check(tuple(counts.values()) == (1344, 768, 5440, 12480, 2048), "archived run counts")
    return counts


def retained(root: Path = ROOT) -> dict[str, Any]:
    """Verify immutable records in the checkout. Do not apply old code hashes to new code."""
    history = root / "_dev/history"
    before = (history / "252-items.json").read_bytes()
    register = (history / "272-items.json").read_bytes()
    _check(
        sha(before) == "3fdd454a0b73236e56f77619a6ca6d899c22bf853ef79cc60c749ebb5f89e5e1",
        "252 tasks",
    )
    _check(
        sha(register) == REGISTER and (history / "libRSI-tasks.json").read_bytes() == register,
        "272 tasks",
    )
    program = json.loads(register)
    _prefix(json.loads(before), program)
    _prefix(program, json.loads((root / DOCS / "program.json").read_bytes()))
    for name, expected in (("272-items.html", EARLIER), ("libRSI-implementation.html", LATER)):
        html = (history / name).read_bytes()
        _check(sha(html) == expected, name)
        body = html.split(b'<script id="register" type="application/json">', 1)[1].split(
            b"</script>", 1
        )[0]
        _check(json.loads(body) == program, name)
    manifest = (root / DOCS / "adaptive-final.sha256").read_bytes()
    _check(sha(manifest) == INPUTS and len(_manifest(manifest)) == 478, "adaptive manifest")
    _check(
        all(t["verified_inputs_sha256"] == INPUTS for t in program["tasks"][252:]),
        "adaptive task pins",
    )
    deps = {k: b["depends_on"] for k, b in program["blocks"].items()}
    levels: dict[str, int] = {}
    for key in TopologicalSorter(deps).static_order():
        levels[key] = 1 + max((levels[p] for p in deps[key]), default=0)
    return dict(
        tasks=len(program["tasks"]),
        blocks=len(deps),
        waves=max(levels.values()),
        edges=sum(map(len, deps.values())),
        register=REGISTER,
        earlier_html=EARLIER,
        integrated_html=LATER,
        runs=_studies(root / "docs/benchmarks"),
    )


def _archive(commit: str) -> Files:
    raw = subprocess.check_output(
        ["git", "--no-replace-objects", "archive", "--format=tar", commit],
        cwd=ROOT,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}  # type: ignore[union-attr]


def _blob(data: bytes | None) -> bytes:
    if data is None:
        return b"0" * 40
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest().encode()


def _text(before: bytes, diff: bytes) -> bytes:
    """Read only the simple LF text hunks in the pinned adaptive patch."""
    lines = before.splitlines(keepends=True)
    cursor = 0
    out = bytearray()
    hunks = re.split(rb"(?m)^@@ -(\d+)[^\n]*\n", diff)[1:]
    for number, body in zip(hunks[::2], hunks[1::2], strict=True):
        start = max(0, int(number) - 1)
        _check(cursor <= start <= len(lines), "hunk order")
        out.extend(b"".join(lines[cursor:start]))
        cursor = start
        for line in body.splitlines(keepends=True):
            _check(line[:1] in (b" ", b"+", b"-"), "patch encoding")
            if line[:1] != b"+":
                _check(cursor < len(lines) and lines[cursor] == line[1:], "patch context")
                cursor += 1
            if line[:1] != b"-":
                out.extend(line[1:])
    return bytes(out) + b"".join(lines[cursor:])


def _adaptive(patch: bytes, integrated: Files) -> Files:
    files = _archive(BASE)
    changes = re.split(rb"(?m)^diff --git ", patch)[1:]
    _check(len(changes) == 323, "adaptive patch count")
    for change in changes:
        m = re.match(
            rb"a/(.+) b/\1\n(?:new file mode \d+\n|deleted file mode \d+\n)?index ([a-f0-9]{40})\.\.([a-f0-9]{40})",
            change,
        )
        if not m:
            raise ValueError("Unexpected adaptive patch header")
        name, old, new = m[1].decode(), m[2], m[3]
        _check(_blob(files.get(name)) == old, name)
        # Many final blobs, including every binary, survived integration intact.
        # Recover the rest from the prior patch without executing a patch utility.
        if new == b"0" * 40:
            del files[name]
        elif _blob(integrated.get(name)) == new:
            files[name] = integrated[name]
        else:
            files[name] = _text(files.get(name, b""), change)
        _check(_blob(files.get(name)) == new, name)
    _check(len(files) == 620 and inventory(files) == TREE, "reconstructed 620-file tree")
    manifest = files[DOCS + "adaptive-final.sha256"]
    _check(sha(manifest) == INPUTS, "adaptive inventory")
    for name, expected in _manifest(manifest).items():
        _check(sha(files[name]) == expected, name)
    return files


def _write(root: Path, files: Files) -> None:
    root.mkdir(mode=0o700)
    for name, data in files.items():
        _check(not Path(name).is_absolute() and ".." not in Path(name).parts, name)
        path = root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
        path.chmod(0o600)


def _packages(wheel: bytes, archive: bytes, files: Files, *, adaptive: bool) -> dict[str, Any]:
    wheel_sha, archive_sha = sha(wheel), sha(archive)
    _check(
        wheel_sha
        == (
            ADP_WHEEL
            if adaptive
            else "7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9"
        ),
        "wheel",
    )
    with zipfile.ZipFile(io.BytesIO(wheel)) as z:
        package = {n: z.read(n) for n in z.namelist() if n.startswith("librsi/")}
    modules = {
        n.removeprefix("src/"): data
        for n, data in files.items()
        if n.startswith("src/librsi/") and n.endswith(".py")
    }
    _check(
        len(modules) == 252 and modules == {n: b for n, b in package.items() if n.endswith(".py")},
        "wheel modules",
    )
    _check(all(files["src/" + n] == data for n, data in package.items()), "wheel data")
    body: Files = {}
    remaining = 32 * 1024 * 1024
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for item in tar:
            if item.isdir():
                continue
            remaining -= item.size
            prefix, _, name = item.name.partition("/")
            _check(
                prefix == "librsi-0.3.0"
                and item.isfile()
                and name not in body
                and remaining >= 0
                and item.size < 16 * 1024 * 1024
                and len(body) < 512,
                item.name,
            )
            body[name] = tar.extractfile(item).read()  # type: ignore[union-attr]
    content = inventory(body)
    expected = (
        ADP_SDIST
        if adaptive
        else "b4e8a4b54a3574164540592d84ece1863940f1f37449f8170a7f3d7f334027f3"
    )
    if adaptive and archive_sha != expected:
        _check(content == REBUILT_FILES, "rebuilt source member inventory")
    else:
        _check(archive_sha == expected, "source archive")
    shared = body.keys() & files.keys()
    _check(
        len(shared) == (413 if adaptive else 415) and all(body[n] == files[n] for n in shared),
        "source payload",
    )
    return dict(
        wheel=wheel_sha,
        modules=len(modules),
        sdist=archive_sha,
        expected_sdist=expected,
        sdist_identical=archive_sha == expected,
        member_digest=content,
        source_matches=len(shared),
        files=len(body),
    )


def _consumer(directory: Path, files: Files, outputs: Files) -> dict[str, Any]:
    site = directory / "lib/python3.12/site-packages"
    installed = {
        p.relative_to(site).as_posix(): p.read_bytes()
        for p in (site / "librsi").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    expected = {n[4:]: b for n, b in files.items() if n.startswith("src/librsi/")}
    _check(installed == expected, "installed package contents")
    for name, raw in outputs.items():
        _check((directory / name).read_bytes() == raw, name)
    return dict(installed_files=len(installed), examples={n: sha(b) for n, b in outputs.items()})


def recover(
    handoff: Path,
    *,
    restore: Path | None = None,
    dist: Path | None = None,
    consumer: Path | None = None,
) -> dict[str, Any]:
    """Only the pinned handoff and restored renderer run in temporary directories."""
    with handoff.open("rb") as stream:
        _check(hashlib.file_digest(stream, "sha256").hexdigest() == HANDOFF, "handoff ZIP")
        with zipfile.ZipFile(stream) as z:
            sums = _manifest(z.read("SHA256SUMS"))
            _check(
                len(sums) == 135
                and set(z.namelist()) == sums.keys() | {"SHA256SUMS", "START-HERE.txt"},
                "handoff inventory",
            )
            for name, expected in sums.items():
                _check(sha(z.read(name)) == expected, name)
            integrated = _archive(INTEGRATED)
            previous = _adaptive(z.read("evidence/previous-272.patch"), integrated)
            studies = {
                n.removeprefix("docs/benchmarks/"): z.read(n)
                for n in sums
                if n.startswith("docs/benchmarks/")
            }
            _check(inventory(studies) == STUDIES, "bundled study files")
            for n in (
                *("docs/benchmarks/" + k for k in studies),
                DOCS + "program.json",
                DOCS + "adaptive-final.sha256",
            ):
                _check(z.read(n) == previous[n] == integrated[n], n)
            _check(
                sha(previous[DOCS + "program.json"]) == REGISTER
                and sha(z.read("libRSI-implementation.html")) == LATER,
                "bundled register and dashboard",
            )
            packages = _packages(z.read(WHEEL), z.read(SDIST), integrated, adaptive=False)
            script = z.read("evidence/dashboard.py")
            _check(
                sha(script) == "6d686179fd8bfb9ab054d3cb327507f27c9f65d89001078f90ddfc6c77793c88",
                "bundled renderer",
            )
            for pin in (ADP_WHEEL, ADP_SDIST):
                _check(
                    pin.encode() in z.read("evidence/adp-final-build.log")
                    and pin.encode() in previous[DOCS + "adaptive-verification.md"],
                    "adaptive release log",
                )
            outputs = {n: z.read("evidence/" + n) for n in ("buffer.json", "reuse.json")}
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        target = restore or scratch / "adaptive"
        _write(target, previous)
        subprocess.run(
            [sys.executable, "-IB", DOCS + "render.py", "--check"], cwd=target, check=True
        )
        # The supplied dashboard.py is for the later integration. It requires
        # separate session receipts absent in the original adaptive release.
        inputs = {
            n: b
            for n, b in integrated.items()
            if n
            in (
                "pyproject.toml",
                DOCS + "program.json",
                DOCS + "session-integrated.json",
                DOCS + "session-outcomes.json",
            )
            or n.startswith("docs/benchmarks/")
            and n.endswith("/summary.json")
        }
        _write(scratch / "later", {**inputs, "dashboard.py": script})
        subprocess.run(
            [sys.executable, "-IB", "dashboard.py", "--output", "result.html"],
            cwd=scratch / "later",
            check=True,
            stdout=subprocess.PIPE,
        )
        _check(
            sha((scratch / "later/result.html").read_bytes()) == LATER,
            "regenerated integrated HTML",
        )
    result: dict[str, Any] = dict(
        handoff=HANDOFF,
        checksums=len(sums),
        adaptive_tree=TREE,
        manifest=INPUTS,
        regenerated_html=LATER,
        integrated_package=packages,
    )
    if dist is not None:
        result["adaptive_rebuild"] = _packages(
            (dist / WHEEL).read_bytes(), (dist / SDIST).read_bytes(), previous, adaptive=True
        )
    if consumer is not None:
        result["adaptive_consumer"] = _consumer(consumer, previous, outputs)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument(
        "--restore", type=Path, help="create the original adaptive tree in a new directory"
    )
    parser.add_argument(
        "--dist", type=Path, help="compare a local rebuild of the adaptive wheel and sdist"
    )
    parser.add_argument(
        "--consumer", type=Path, help="check a CPython 3.12 venv and captured example outputs"
    )
    parser.add_argument(
        "--strict-sdist",
        action="store_true",
        help="also require the original compressed archive digest",
    )
    args = parser.parse_args()
    if args.strict_sdist and not args.dist:
        parser.error("--strict-sdist requires --dist")
    if not args.handoff and (args.restore or args.dist or args.consumer):
        parser.error("--restore, --dist and --consumer require --handoff")
    result = {"retained": retained()}
    if args.handoff:
        result["history"] = recover(
            args.handoff, restore=args.restore, dist=args.dist, consumer=args.consumer
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.strict_sdist and not result["history"]["adaptive_rebuild"]["sdist_identical"]:
        raise SystemExit(
            "The compressed source archive differs from the original adaptive release."
        )


if __name__ == "__main__":
    main()
