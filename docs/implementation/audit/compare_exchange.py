"""Repeat the REV-3 installed comparison or verify its retained measurements.

From the repo root, use the same CPython and build/uv versions as the record.
The read-only candidate directory contains head (full Git revision), dist/*.whl
and src/ (the corresponding exported tree). Use a free Linux CPU if possible.

    .venv/bin/python -IB docs/implementation/audit/compare_exchange.py \
        --candidate /path/to/build --cpu 0 --output /tmp/new-comparison.json
    python3 -IB docs/implementation/audit/compare_exchange.py \
        --check docs/implementation/audit/evidence/exchange-times-ecc6adf.json

Checking needs no installation or timing. Add --candidate to also match that
wheel to its exported tree and Git revision. The baseline is rebuilt from the
immutable Discovery commit, then compared byte for byte with its recorded hash.
Both environments use the same hash-locked dependencies. Package downloads may
be needed for setup. All build, install and probe writes stay in private scratch
space, except the new output file. The probe requires no external provider.

Baseline A, candidate A, candidate B and baseline B run serially on one logical
CPU. Each block starts a fresh interpreter and measures five fixtures, once
first and three more times with fresh profiles. Import and environment setup
are outside the probe timers. The improvement timer includes opening its
profile. Each median uses six subsequent measurements per wheel. Pair by
block letter and repetition. Changes describe this shared host only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
BASE = "f8d87c0a8387f072e0ca6f6a54f4683862c65274"
BASE_WHEEL = "86ff423abc80a8d632dbf800ec7e430d574e4631cb7545bd9258907c8185ba07"
PROBE = "718570aa93f13016615c520d9f477c50ad5ce7cceeb11fbfe102b12d1a505e7d"
RUNTIME = "c508abdee7ae594b8f0079ecdb147c7d8790ccde112342c0e110d20cf48cf8a8"
REFERENCE = "c9f9feee234b06249c48cffc7b110cea1366f478bf64d89d7ce978d7c6067798"
ORDER = ("baseline-a", "candidate-a", "candidate-b", "baseline-b")
PRIMARY = (
    "catalog.recipient",
    "library.get",
    "sessions.start",
    "discovery.start",
    "improvement.start",
)
CONTROLS = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
}
type Row = dict[str, Any]


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(record: Row) -> str:
    return sha(json.dumps(record, sort_keys=True, allow_nan=False, separators=(",", ":")).encode())


def pinned(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    require(sha(data) == expected, f"Changed {path.name}")
    return data


def environment(work: Path) -> dict[str, str]:
    return dict(
        os.environ,
        **CONTROLS,
        HOME=str(work / "home"),
        TMPDIR=str(work / "tmp"),
        UV_CACHE_DIR=str(work / "uv-cache"),
        PIP_CACHE_DIR=str(work / "pip-cache"),
        XDG_CACHE_HOME=str(work / "cache"),
        PYTHONDONTWRITEBYTECODE="1",
        UV_LINK_MODE="copy",
        UV_NO_CONFIG="1",
        UV_PYTHON_DOWNLOADS="never",
    )


def wheel(folder: Path) -> Path:
    (path,) = folder.glob("*.whl")
    return path


def identity(path: Path, source: Path, revision: str) -> Row:
    """Require exactly the same Python payload in Git, exported tree and wheel."""
    require(len(revision) == 40 and all(c in "0123456789abcdef" for c in revision), "Bad commit")
    archived = subprocess.check_output(["git", "archive", revision, "src/librsi"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archived)) as tree:
        files = {}
        for member in tree:
            if member.isfile() and member.name.endswith(".py"):
                payload = tree.extractfile(member)
                if payload is None:
                    raise ValueError("Missing archive member")
                files[member.name.removeprefix("src/librsi/")] = sha(payload.read())
    base = source / "src/librsi"
    exported = {p.relative_to(base).as_posix(): sha(p.read_bytes()) for p in base.rglob("*.py")}
    with zipfile.ZipFile(path) as package:
        packaged = {
            n.removeprefix("librsi/"): sha(package.read(n))
            for n in package.namelist()
            if n.startswith("librsi/") and n.endswith(".py")
        }
    require(bool(files) and files == exported == packaged, "Different Python payloads")
    return dict(
        commit=revision,
        wheel_sha256=sha(path.read_bytes()),
        python_files=len(files),
        inputs=sha(json.dumps(files, sort_keys=True).encode()),
    )


def candidate_identity(tree: Path) -> Row:
    pinned(tree / "src/tests/exchange_baseline.py", PROBE)
    return identity(wheel(tree / "dist"), tree / "src", (tree / "head").read_text().strip())


def prepare(work: Path, candidate: Path) -> None:
    for name in ("tmp", "home", "base", "base-wheel", "runs"):
        (work / name).mkdir()
    env = environment(work)

    def command(*args: str | Path, build: bool = False) -> None:
        options = {**env, "SOURCE_DATE_EPOCH": "1797144790"} if build else env
        subprocess.run(args, check=True, env=options, cwd=work, umask=0o022, stdout=sys.stderr)

    archive = work / "discovery.tar"
    command("git", "-C", ROOT, "archive", "--output", archive, BASE)
    command("tar", "-xf", archive, "-C", work / "base")
    command(
        sys.executable,
        "-IB",
        "-m",
        "build",
        "--wheel",
        "--installer",
        "uv",
        "--outdir",
        work / "base-wheel",
        work / "base",
        build=True,
    )
    baseline = wheel(work / "base-wheel")
    pinned(baseline, BASE_WHEEL)
    runtime = work / "base/docs/implementation/discovery/runtime.txt"
    pinned(runtime, RUNTIME)
    candidate_identity(candidate)
    for side, artifact in (("baseline", baseline), ("candidate", wheel(candidate / "dist"))):
        python = work / side / "bin/python"
        command(sys.executable, "-IB", "-m", "venv", "--without-pip", work / side)
        command("uv", "pip", "sync", "--python", python, "--require-hashes", runtime)
        command("uv", "pip", "install", "--offline", "--python", python, "--no-deps", artifact)
        command("uv", "pip", "check", "--python", python)


def measure(work: Path, candidate: Path, cpu: int) -> None:
    def stamp(path: Path) -> None:
        path.write_text(datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ\n"))

    for block in ORDER:
        python = work / block.split("-")[0] / "bin/python"
        stem = work / "runs" / block
        stamp(stem.with_suffix(".start"))
        with stem.with_suffix(".json").open("xb") as sink:
            subprocess.run(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    python,
                    "-IB",
                    candidate / "src/tests/exchange_baseline.py",
                    "--samples",
                    "3",
                ],
                check=True,
                stdout=sink,
                env=environment(work),
                cwd=work,
            )
        stamp(stem.with_suffix(".end"))


def summarize(record: Row) -> Row:
    """Require the historical roster and all functional checks on every timed profile."""
    reference = json.loads(
        pinned(ROOT / "docs/implementation/exchange/evidence/old-a.json", REFERENCE)
    )
    baseline = record["baseline"]
    require(
        baseline["wheel_sha256"] == BASE_WHEEL
        and baseline["commit"] == BASE
        and baseline["inputs"] == reference["inputs"],
        "Discovery wheel identity",
    )
    require(
        record["probe_sha256"] == PROBE
        and record["runtime_sha256"] == RUNTIME
        and record["reference_sha256"] == REFERENCE
        and record["controls"] == CONTROLS,
        "Probe inputs",
    )
    require(
        record["candidate"]["inputs"] != baseline["inputs"]
        and record["candidate"]["wheel_sha256"] != BASE_WHEEL,
        "Identical installed sources",
    )
    warm: dict[str, dict[str, list[Row]]] = defaultdict(dict)
    previous = None
    for block, detail in zip(ORDER, record["blocks"], strict=True):
        name = block.split("-")[0]
        run = detail["result"]
        start, end = map(datetime.fromisoformat, (detail["start"], detail["end"]))
        require(
            detail["block"] == block and end > start and (not previous or previous <= start),
            "Block order",
        )
        previous = end
        require(run["inputs"] == record[name]["inputs"], f"{block} installed sources")
        require(
            (run["python"], run["sqlite"]) == (record["python"], record["sqlite"]),
            "Environment drift",
        )
        require(list(run["runs"]) == list(reference["runs"]), "Probe order")
        for case, expected in reference["runs"].items():
            group = run["runs"][case]
            require(
                group["size"] == expected["size"] and len(group["subsequent"]) == 3, "Fixture size"
            )
            for row in [group["first"], *group["subsequent"]]:
                require(row.keys() == expected["first"].keys(), f"{case} operations")
                check = row["check"]
                historical = expected["first"]["check"]
                require(check.keys() == historical.keys(), f"{case} check fields")
                for field, value in historical.items():
                    if field in ("account_chars", "db_bytes"):
                        require(type(check[field]) is int and check[field] > 0, f"{case} storage")
                    else:
                        require(check[field] == value, f"{case} changed {field}")
                for op in row.keys() - {"check"}:
                    timing = row[op]
                    require(
                        timing.keys() == {"cpu_ms", "wall_ms"}
                        and all(
                            type(v) in (int, float) and 0 < v < math.inf for v in timing.values()
                        ),
                        f"{case}.{op} timing",
                    )
            for op in group["first"].keys() - {"check"}:
                warm[f"{case}.{op}"][block] = [r[op] for r in group["subsequent"]]
    require(len(warm) == 24, "Operation count")
    summary: Row = {}
    for key in sorted(warm):
        pair = warm[key]
        result: Row = dict(primary=key in PRIMARY)
        for metric in ("cpu_ms", "wall_ms"):
            left, right = (
                [r[metric] for suffix in ("a", "b") for r in pair[f"{side}-{suffix}"]]
                for side in ("baseline", "candidate")
            )
            before, after = statistics.median(left), statistics.median(right)
            differences = [b - a for a, b in zip(left, right, strict=True)]
            result[metric] = dict(
                baseline=before,
                candidate=after,
                change_pct=100 * (after / before - 1),
                paired_delta=statistics.median(differences),
                faster_pairs=sum(x < 0 for x in differences),
            )
        summary[key] = result
    return summary


def collect(work: Path, candidate: Path, cpu: int) -> Row:
    """Record each block, including first-use samples and untimed functional checks."""
    probe = """import importlib.metadata as m, json, platform, sqlite3, pathlib, sys, librsi
assert pathlib.Path(librsi.__file__).is_relative_to(sys.prefix)
print(json.dumps(dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
    packages=sorted((d.name,d.version) for d in m.distributions()))))"""
    installs = [
        json.loads(
            subprocess.check_output(
                [work / side / "bin/python", "-IB", "-c", probe], env=environment(work), cwd=work
            )
        )
        for side in ("baseline", "candidate")
    ]
    require(installs[0] == installs[1], "Dependency versions differ")
    pinned(work / "base/docs/implementation/discovery/runtime.txt", RUNTIME)
    blocks = []
    for label in ORDER:
        stem = work / "runs" / label
        blocks.append(
            dict(
                block=label,
                start=stem.with_suffix(".start").read_text().strip(),
                end=stem.with_suffix(".end").read_text().strip(),
                result=json.loads(stem.with_suffix(".json").read_bytes()),
            )
        )
    record = dict(
        baseline=identity(wheel(work / "base-wheel"), work / "base", BASE),
        candidate=candidate_identity(candidate),
        runtime_sha256=RUNTIME,
        probe_sha256=PROBE,
        reference_sha256=REFERENCE,
        logical_cpu=cpu,
        controls=CONTROLS,
        system=platform.system(),
        machine=platform.machine(),
        build=version("build"),
        uv=subprocess.check_output(["uv", "--version"], text=True, env=environment(work)).strip(),
        **installs[0],
        blocks=blocks,
    )
    record["measurements_sha256"] = fingerprint(record)
    record["summary"] = summarize(record)
    return record


def check(record: Row, candidate: Path | None = None) -> None:
    if candidate is not None:
        require(candidate_identity(candidate) == record["candidate"], "Candidate wheel drift")
    require(
        fingerprint(summarize(record)) == fingerprint(record["summary"]),
        "Summary differs from measurements",
    )
    inputs = {k: v for k, v in record.items() if k not in ("summary", "measurements_sha256")}
    require(record["measurements_sha256"] == fingerprint(inputs), "Measurements changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", type=Path, help="Verify a prior record without timing")
    action.add_argument("--output", type=Path, help="Run a new comparison and retain its samples")
    parser.add_argument("--candidate", type=Path, help="Export containing head, src and dist")
    parser.add_argument("--cpu", type=int, help="Linux logical CPU number for taskset")
    args = parser.parse_args()
    if args.check:
        record = json.loads(args.check.read_bytes())
        check(record, args.candidate)
    else:
        if not args.candidate or args.output.exists() or args.cpu not in os.sched_getaffinity(0):
            parser.error("Choose an exported candidate, an unused output and an available CPU")
        candidate = args.candidate.resolve()
        with tempfile.TemporaryDirectory(prefix="librsi-exchange-") as tmp:
            work = Path(tmp)
            prepare(work, candidate)
            measure(work, candidate, args.cpu)
            record = collect(work, candidate, args.cpu)
            check(record, candidate)
            with args.output.open("x", encoding="utf-8") as output:
                json.dump(record, output, indent=2, allow_nan=False)
                output.write("\n")
    print(f"Verified 24 operations across four blocks for {record['candidate']['commit']}")


if __name__ == "__main__":
    main()
