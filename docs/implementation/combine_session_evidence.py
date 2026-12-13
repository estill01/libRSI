"""Recreate the version-filtered branch coverage report from the handoff.

Run from the checkout with the evidence directory and a new output database.
Each module uses exactly one data source. Never mix arcs across code revisions.
"""

import hashlib
import sys
from collections import Counter
from pathlib import Path

from coverage import CoverageData

ROOT = Path(__file__).resolve().parents[2]
RECORDED = Path("/workspace/libRSI")


def manifest(name: str) -> dict[str, str]:
    contents = (ROOT / "docs/implementation" / name).read_text()
    rows = (row.split("  ", 1) for row in contents.splitlines())
    return {p: h for h, p in rows if p.startswith("src/librsi/") and p.endswith(".py")}


def combine(directory: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(output)
    current = manifest("session-integrated.sha256")
    modules = {p.relative_to(ROOT).as_posix() for p in (ROOT / "src/librsi").rglob("*.py")}
    if current.keys() != modules:
        raise ValueError("module inventory drift")
    for name, expected in current.items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"changed module {name}")

    selected: dict[str, tuple[str, list[tuple[int, int]]]] = {}
    for label, inputs in (
        ("ext-verified", "session-final"),
        ("adp", "adaptive-final"),
        ("ext2-import", "session-screen"),
        ("ext2", "session-screen"),
        ("design", "session-integrated"),
    ):
        source = manifest(inputs + ".sha256")
        file = directory / f"librsi-{label}.coverage"
        if not file.is_file():
            raise FileNotFoundError(file)
        data = CoverageData(basename=str(file))
        data.read()
        if not data.has_arcs():
            raise ValueError(f"no branch evidence in {file}")
        for path in sorted(data.measured_files()):
            name = Path(path).relative_to(RECORDED).as_posix()
            if label == "ext2-import" and name != "src/librsi/autonomous/__init__.py":
                continue
            if name not in source or name not in current:
                raise ValueError(f"missing manifest entry for {name}")
            if current[name] == source[name]:
                selected[name] = label, data.arcs(path) or []
    if selected.keys() != modules:
        raise ValueError(f"missing current measurements for {modules - selected.keys()}")
    result = CoverageData(basename=str(output))
    result.add_arcs({str(ROOT / name): arcs for name, (_, arcs) in selected.items()})
    # Coverage omits empty arc lists on insertion. Keep the measured
    # but unexecuted entry points in the denominator with zero coverage.
    for name, (_, arcs) in selected.items():
        if not arcs:
            result.touch_file(str(ROOT / name))
    if result.measured_files() != {str(ROOT / name) for name in modules}:
        raise ValueError("incomplete coverage export")
    result.write()
    print(f"Measured {len(modules)} modules")
    for label, count in sorted(Counter(label for label, _ in selected.values()).items()):
        print(f"{label} {count}")


if __name__ == "__main__":
    combine(*map(Path, sys.argv[1:]))
