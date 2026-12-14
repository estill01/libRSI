"""Verify a local recommendation in a new disposable copy, then test restoration."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..identity import digest
from .handoff import open_handoff
from .onboarding import _inspect, _inventory
from .project import Project, read_project


def reproduce(
    bundle: Mapping[str, Any],
    source: str | Path,
    destination: str | Path,
    *,
    expected_root: str,
    undo: bool = False,
    exclude: Sequence[str] = (),
) -> dict[str, Any]:
    """Create a fresh copy of admitted project files only. Never alter the source."""
    src, dst = Path(source).resolve(), Path(destination).absolute()
    if src == dst.resolve() or src in dst.resolve().parents or dst.exists():
        raise ValueError("choose a new disposable destination outside the source directory")
    artifact = open_handoff(bundle, expected_root=expected_root)
    if artifact.kind != "code" or len(artifact.candidate) != 1:
        raise ValueError("use the registered adapter for this candidate type")
    from .isolation import IsolatedPython

    path = next(iter(artifact.candidate))
    entries = _inventory(src, exclude)
    if path not in entries:
        raise ValueError("missing registered source file")
    data = {path: entries[path].decode()}
    before = {**entries, path: artifact.baseline[path].encode()}
    inspection = _inspect(before)
    pins = {"project": inspection.root, "runtime": digest(IsolatedPython().dependencies)}
    operation = artifact.undo if undo else artifact.apply
    result = operation(
        data,
        environment="seccomp-python-v1",
        goal=bundle["goal_root"],
        source_root=inspection.root,
        dependencies=pins,
    )
    # Re-derive the exact authorized rewrite on the consumer's copy. A
    # manifest alone is never execution permission for arbitrary project code.
    expected = artifact.baseline if undo else artifact.candidate
    if digest(result) != digest(expected):
        raise ValueError("inconsistent restoration snapshot")
    dst.mkdir(mode=0o700, parents=True)
    for name, raw in before.items():
        output = dst / name
        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with output.open("xb") as f:
            f.write(raw)
    project = read_project(dst)
    if not isinstance(project, Project) or project.candidate != artifact.candidate[path]:
        raise ValueError("unsupported source or code transformation")
    if digest({"selector": project.algorithm}) != bundle["artifact_root"]:
        raise ValueError("wrong recommended selector")
    verification = []
    for group in project.cohorts.all:
        original = project._rows(project.baseline, group)
        candidate = project._rows(project.candidate, group)
        if not all(row["behavior"] for row in candidate):
            raise ValueError("consumer regression failed")
        savings = sum(
            a["comparisons"] - b["comparisons"] for a, b in zip(original, candidate, strict=True)
        )
        if group is not project.cohorts.development and savings <= 0:
            raise ValueError("consumer did not reproduce a comparison reduction")
        verification.append({"group": group.name, "cases": len(original), "saved": savings})
    if not undo:
        (dst / path).write_bytes(result[path].encode())
    actual = _inventory(dst)
    changed = {path: actual[path].decode()}
    if digest(changed) != digest(result) or actual != {**before, path: result[path].encode()}:
        raise ValueError("disposable copy differs from the requested revision")
    return {
        "status": "restored" if undo else "verified",
        "root": digest(changed),
        "source_root": _inspect(actual).root,
        "checks": verification,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("verify", "undo"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--root", required=True)
    parser.add_argument("--exclude", action="append", default=[])
    args = parser.parse_args()
    document = json.loads(args.bundle.read_bytes())
    print(
        json.dumps(
            reproduce(
                document,
                args.source,
                args.destination,
                expected_root=args.root,
                undo=args.operation == "undo",
                exclude=args.exclude,
            )
        )
    )


if __name__ == "__main__":
    main()
