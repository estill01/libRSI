"""Check a local libRSI wheel in isolated Linux x86-64 Python environments.

Place this script, pins/ and a copy of tools/check_install.py in a scratch directory.
The default never fetches dependencies. Pass --fetch explicitly for a fresh install.
Set PYTHON312, PYTHON313 and PYTHON314 if the interpreters are not on PATH.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PROFILES = (
    ("minimum", "3.12", "minimum"),
    ("minimum313", "3.13", "minimum"),
    ("minimum314", "3.14", "minimum"),
    ("middle", "3.12", "middle"),
    ("alternate", "3.12", "alternate"),
)
COMPUTE = """
import json
import sys
from importlib.metadata import requires, version
from packaging.requirements import Requirement
from packaging.version import Version
import networkx as nx
from librsi.resources import Budget, Ledger
from librsi.search import Integer, search
base = [Requirement(row) for row in requires("librsi") if Requirement(row).marker is None]
floors = []
for requirement in base:
    lower = [Version(spec.version) for spec in requirement.specifier if spec.operator == ">="]
    if len(lower) != 1:
        raise ValueError(f"Expected a single inclusive lower bound for {requirement.name}")
    if Version(version(requirement.name)) == lower[0]:
        floors.append(requirement.name)
if len(base) != 10 or (sys.argv[1] == "minimum" and len(floors) != len(base)):
    raise ValueError("Direct minima differ from wheel metadata")
result = search(
    {"x": Integer(0, 10)}, lambda c: (-(c["x"] - 3) ** 2,),
    strategy="scipy", ledger=Ledger(Budget(evaluations=4)), max_trials=4,
)
trials = [t.config["x"] for t in result.trials]
graph = nx.DiGraph()
graph.add_edges_from([(1, 2), (2, 3)])
order = list(nx.topological_sort(graph))
if trials != [5, 10, 0, 3] or result.best is None or result.best.config["x"] != 3 or order != [1, 2, 3]:
    raise ValueError("Unexpected quadratic optimizer or DAG result")
print(json.dumps({"direct_at_minimum": len(floors), "quadratic_trials": trials, "topological_order": order}))
"""


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(*cmd: str | Path) -> str:
    return subprocess.run(
        cmd, check=True, text=True, stdout=subprocess.PIPE, cwd=ROOT
    ).stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--checker", type=Path, default=ROOT / "check_install.py")
    parser.add_argument("--sha256", help="Require this candidate wheel checksum")
    parser.add_argument(
        "--fetch", action="store_true", help="Allow hashed PyPI wheel downloads"
    )
    args = parser.parse_args()
    wheel, checker = args.wheel.resolve(strict=True), args.checker.resolve(strict=True)
    checksum = sha(wheel)
    if args.sha256 and checksum != args.sha256:
        raise ValueError("Wheel digest mismatch")
    if not wheel.name.lower().startswith("librsi-") or wheel.suffix != ".whl":
        raise ValueError("Expected a local libRSI wheel")
    for name in ("tmp", "home", "cache"):
        (ROOT / name).mkdir(exist_ok=True)
    os.environ.update(
        HOME=str(ROOT / "home"),
        TMPDIR=str(ROOT / "tmp"),
        UV_CACHE_DIR=str(ROOT / "cache"),
        UV_NO_CONFIG="1",
        UV_PYTHON_DOWNLOADS="never",
        UV_LINK_MODE="copy",
        UV_DEFAULT_INDEX="https://pypi.org/simple",
        UV_OFFLINE="0" if args.fetch else "1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
    )
    pins = {
        p: ROOT / "pins" / f"{p}.txt"
        for p in ("common", "minimum", "middle", "alternate")
    }
    receipt = {
        "wheel": wheel.name,
        "wheel_sha256": checksum,
        "checker_sha256": sha(checker),
        "helper_sha256": sha(Path(__file__)),
        "uv": command("uv", "--version"),
        "pins_sha256": {name: sha(path) for name, path in pins.items()},
        "installation": "hash-checked wheels only",
        "results": [],
    }
    with (
        ZipFile(wheel) as archive,
        tempfile.TemporaryDirectory(dir=ROOT / "tmp") as scratch,
    ):
        candidate = Path(scratch) / "candidate.txt"
        candidate.write_text(f"librsi @ {wheel.as_uri()} --hash=sha256:{checksum}\n")
        package = {
            k: archive.read(k)
            for k in archive.namelist()
            if k.startswith("librsi/") and not k.endswith("/")
        }
        if not package:
            raise ValueError("Missing package in wheel")
        for name, minor, profile in PROFILES:
            env = ROOT / name
            py = env / "bin" / "python"
            if env.is_symlink():
                raise ValueError("Use a dedicated scratch directory")
            if not env.exists():
                executable = os.environ.get(
                    "PYTHON" + minor.replace(".", ""), "python" + minor
                )
                command("uv", "venv", "--offline", "--python", executable, env)
            if not (env / "pyvenv.cfg").is_file():
                raise ValueError("Missing virtual environment")
            details = json.loads(
                command(
                    py,
                    "-I",
                    "-B",
                    "-c",
                    "import json,platform,sys,sysconfig; print(json.dumps([platform.python_implementation(),platform.python_version(),sysconfig.get_platform(),sys.prefix,sysconfig.get_paths()['purelib']]))",
                )
            )
            impl, python, platform, prefix, site = details
            if (
                impl != "CPython"
                or not python.startswith(minor + ".")
                or Path(prefix).resolve() != env
                or not Path(site).resolve().is_relative_to(env)
            ):
                raise ValueError(f"Expected isolated CPython {minor}")
            install = (
                "uv",
                "pip",
                "install",
                "--python",
                py,
                "--require-hashes",
                "--only-binary",
                ":all:",
            )
            command(*install, "-r", pins["common"], "-r", pins[profile])
            command(
                *install,
                "--offline",
                "--no-deps",
                "--reinstall-package",
                "librsi",
                "-r",
                candidate,
            )
            command("uv", "pip", "check", "--python", py, "--offline")
            freeze = command(
                "uv", "pip", "freeze", "--python", py, "--offline"
            ).splitlines()
            expected = {
                line.split()[0]
                for path in (pins["common"], pins[profile])
                for line in path.read_text().splitlines()
            }
            if {
                line for line in freeze if not line.startswith("librsi @ ")
            } != expected or len(freeze) != len(expected) + 1:
                raise ValueError("Unexpected third-party version or distribution")
            if any(
                (Path(site) / k).read_bytes() != data for k, data in package.items()
            ):
                raise ValueError("Installed files differ from candidate wheel")
            check = json.loads(command(py, "-I", "-B", checker))
            check.pop("import_seconds")
            if check["verified_members"] != len(package):
                raise ValueError("Wheel or installed file count mismatch")
            probe = json.loads(command(py, "-I", "-B", "-c", COMPUTE, profile))
            receipt["results"].append(
                dict(
                    resolution=profile,
                    python=python,
                    platform=platform,
                    checked_packages=len(freeze),
                    dependency_check="passed",
                    **check,
                    **probe,
                )
            )
    if sha(wheel) != checksum:
        raise ValueError("Wheel changed during verification")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
