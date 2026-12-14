"""Check release evidence consistency in a temporary copy of the measured inputs."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

KIT = Path(__file__).resolve().parent
DOC = Path("docs/implementation")


def staged_copy(source: Path, stage: Path):
    names = {line.split("  ", 1)[1] for line in (KIT / "inputs.sha256").read_text().splitlines()}
    names.update(
        (DOC / name).as_posix()
        for name in ("program.json", "program.html", "program.md", "discovery-verification.md")
    )
    names.update(
        p.relative_to(source).as_posix()
        for p in (source / DOC / "discovery").iterdir()
        if p.is_file()
    )
    for name in sorted(names):
        src = source / name
        if src.is_symlink() or not src.is_file() or not src.resolve().is_relative_to(source):
            raise ValueError(f"Missing or unexpected inventory entry {name}")
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def check(stage: Path, expected: str | None = None, *, render=False):
    args = ["render.py", "--check"] if render else ["discovery_evidence.py", "check"]
    result = subprocess.run(
        [sys.executable, "-IB", str(DOC / args[0]), args[1]],
        cwd=stage,
        check=False,
        capture_output=True,
        text=True,
    )
    if expected is None:
        result.check_returncode()
        return
    last = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else ""
    if result.returncode == 0 or expected not in last:
        raise ValueError(f"Expected {expected!r} but got exit {result.returncode}, {last}")
    print("Correctly rejected", last)


def controls(stage: Path):
    check(stage)
    check(stage, render=True)
    path = stage / DOC / "program.json"
    original = path.read_bytes()

    def update(identifier, key, value):
        program = json.loads(original)
        task = next(x for x in program["tasks"] if x["id"] == identifier)
        if task[key] == value:
            raise ValueError("Expected a change")
        task[key] = value
        path.write_text(json.dumps(program, ensure_ascii=False, indent=2) + "\n")

    try:
        update("DSC-077", "acceptance", "A plan alone is enough.")
        check(stage, "Changed acceptance for DSC-077", render=True)
        update("E2E-009", "status", "verified")
        check(stage, "Changed historical register or evidence", render=True)
        update("DSC-090", "executed_nodes", ["tests/test_dsc_release.py::unmeasured"])
        check(stage, "changed execution record for DSC-090")
    finally:
        path.write_bytes(original)
    study = stage / "docs/benchmarks/discovery/retrieval.json.gz"
    outside = stage / "held-out-observations.gz"
    study.rename(outside)
    try:
        check(stage, "stale evidence for ['docs/benchmarks/discovery/retrieval.json.gz']")
    finally:
        outside.rename(study)
    receipt = stage / DOC / "discovery" / "full.xml.gz"
    saved = receipt.read_bytes()
    try:
        receipt.write_bytes(saved[:-1])
        check(stage, "invalid or changed qualification artifact full.xml.gz")
    finally:
        receipt.write_bytes(saved)
    check(stage)
    check(stage, render=True)
    print("All five inconsistencies detected. Restored records passed.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    args = p.parse_args()
    with TemporaryDirectory(prefix="librsi-evidence-") as work:
        stage = Path(work)
        staged_copy(args.source.resolve(), stage)
        controls(stage)


if __name__ == "__main__":
    main()
