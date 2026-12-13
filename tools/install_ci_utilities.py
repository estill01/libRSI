"""Build and verify the private CI inputs before installing them for tests."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

REVISION = "a5659745a7cbcbb002b5f06051f6ed9826f721a7"
REPOSITORY = "https://github.com/estill01/utils.git"
CHECKSUMS = {
    "codex-app-server-client": "1e9dc5b9c7f2edb9676b5a47eb2c9b96498f1b429acec474cd26702fe8e3fdb9",
    "embedded-service-contract": "2b36d7307c08cd6d7d95bfb86d4a240b6ab2a69de5b2c61bf75a54507c7ea18d",
    "runtime-manifest": "f2e601d542272187998296f09d33b2235002d108fe07c0b3c89a678ea1d010ac",
}


def install(directory: Path) -> None:
    source = directory / "utils"
    dist = directory / "wheels"
    run = subprocess.check_call
    run(["git", "init", "--quiet", source])
    run(["git", "fetch", "--depth=1", REPOSITORY, REVISION], cwd=source)
    run(["git", "checkout", "--detach", REVISION], cwd=source)
    if (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
        != REVISION
    ):
        raise SystemExit("Unexpected shared utility revision")

    # Hatchling writes its own version into the WHEEL metadata.
    constraints = directory / "build-constraints.txt"
    constraints.write_text("hatchling==1.32.0\n", encoding="utf-8")
    expected: dict[str, str] = {}
    for package, checksum in CHECKSUMS.items():
        run(
            [
                sys.executable,
                "-m",
                "build",
                "--wheel",
                "--dependency-constraints-txt",
                constraints,
                "--outdir",
                dist,
                source / "packages" / package,
            ]
        )
        expected[package.replace("-", "_") + "-0.1.0-py3-none-any.whl"] = checksum
    wheels = sorted(dist.glob("*.whl"))
    observed = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in wheels}
    if observed != expected:
        raise SystemExit(f"Shared utility artifacts differ: {observed}")
    run([sys.executable, "-m", "pip", "install", "--no-deps", "--force-reinstall", *wheels])


if __name__ == "__main__":
    with TemporaryDirectory(prefix="librsi-ci-") as temp:
        install(Path(temp))
