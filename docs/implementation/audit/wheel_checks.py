"""Observe a declared list of cases outside the checkout with an installed wheel."""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
import tarfile
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent


def helper(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if not spec or not spec.loader:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = helper("candidate")
observe = helper("observe")


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def manifest(path: Path) -> tuple[list[str], set[str]]:
    selection = json.loads(path.read_bytes(), object_pairs_hook=observe.unique)
    tests = selection["tests"]
    require(
        tests
        and len(tests) == len(set(tests))
        and all(name.startswith("tests/test_") and ".py::test_" in name for name in tests),
        "expected distinct test cases",
    )
    files = set(selection["fixtures"]) | {name.partition("::")[0] for name in tests}
    require(
        all(
            not Path(name).is_absolute()
            and not name.startswith("src/")
            and ".." not in Path(name).parts
            for name in files
        ),
        "fixture paths must be local",
    )
    return tests, files


def validate(doc: Row, target: Any, path: Path) -> None:
    tests, fixtures = manifest(path)
    runners = {build.sha(Path(__file__))}
    if target.revision == build.ROUTING.revision:
        # This pinned observation used the collector at 9c76cb14971d, before
        # build selection moved to the registry. It can only apply to this wheel.
        runners.add("a2e35ffc62b5ec45b1153b92e73bfa5f9a838cc303a7c8b9cfd342cca3e0e681")
    require(
        doc["schema"] == "librsi.installed-selection/v1"
        and doc["revision"] == target.revision
        and doc["archive"] == target.source
        and doc["wheel"] == target.digests[build.WHEEL]
        and doc["runner"] in runners
        and doc["observer"] == build.sha(HERE / "observe.py")
        and doc["selection"] == build.sha(path),
        "wrong selection or distribution",
    )
    packages = {
        name: value
        for name, value in build.reviewed(target)["inputs"].items()
        if observe.package(name)
    }
    require(
        doc["inputs"].keys() == packages.keys() | fixtures
        and packages.items() <= doc["inputs"].items(),
        "different installation or missing fixture",
    )
    require(
        doc["command"] == [*observe.BASE_ARGS, *tests]
        and doc["environment"] == observe.FLAGS
        and doc["collected"] == tests
        and doc["tests"].keys() == set(tests),
        "different tests or options",
    )
    require(
        type(doc["exit"]) is int
        and doc["exit"] == 0
        and doc["modules"] > 0
        and datetime.fromisoformat(doc["started"]) <= datetime.fromisoformat(doc["finished"])
        and {"pytest", "librsi"} <= {k.lower() for k in doc["dependencies"]},
        "incomplete execution",
    )
    for rows in doc["tests"].values():
        require(
            [r["phase"] for r in rows] == ["setup", "call", "teardown"]
            and all(
                r["outcome"] == "passed"
                and r["expected_failure"] is False
                and type(r["nanoseconds"]) is int
                and r["nanoseconds"] >= 0
                for r in rows
            ),
            "missing passing phase",
        )


def read_report(root: Path, path: Path, pin: str, target: Any, selection: Path) -> Row:
    require(build.sha(path) == pin, "unreviewed observation")
    doc = json.loads(path.read_bytes(), object_pairs_hook=observe.unique)
    validate(doc, target, selection)
    return dict(
        revision=target.revision,
        wheel=doc["wheel"],
        python=doc["python"],
        receipt=str(path.relative_to(root)),
        sha256=pin,
        started=doc["started"],
        changes=build.changed(root, doc["inputs"]),
        cases=doc["collected"],
        tests=dict(Counter(n.partition("[")[0] for n in doc["collected"])),
    )


def collect(tree: Path, selection: Path, output: Path) -> None:
    source = tree / "source.tar"
    wheel = tree / "dist" / build.WHEEL
    target = next(
        (
            candidate
            for candidate in build.TARGETS.values()
            if candidate.revision == (tree / "head").read_text().strip()
        ),
        None,
    )
    if target is None:
        raise ValueError("unknown build")
    require(
        sys.prefix != sys.base_prefix
        and build.sha(source) == target.source
        and build.sha(wheel) == target.digests[build.WHEEL]
        and not output.exists(),
        "require a registered export, installation and fresh output",
    )
    tests, fixtures = manifest(selection)
    hashes = build.read_tar(source, git=True, target=target)
    expected = {k: h for k, h in hashes.items() if observe.package(k) or k in fixtures}
    require(fixtures <= expected.keys(), "missing test files")
    base = observe.installed(wheel, expected)
    for key in ("PYTHONPATH", "PYTEST_PLUGINS", "PYTEST_ADDOPTS"):
        os.environ.pop(key, None)
    os.environ.update(observe.FLAGS)
    import pytest

    capture = observe.Capture()

    def check(session: Any) -> None:
        capture.nodes = [item.nodeid for item in session.items]
        if capture.nodes != tests:
            raise pytest.UsageError(f"different selection {capture.nodes}")
        capture.phases = {k: [] for k in tests}

    capture.pytest_collection_finish = check
    args = [*observe.BASE_ARGS, *tests]
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        with tarfile.open(source) as archive:
            for filename in sorted(fixtures):
                archive.extract(archive.getmember(filename), root, filter="data")
        saved, previous = sys.path.copy(), Path.cwd()
        try:
            os.chdir(temp)
            sys.path.insert(0, temp)
            start = observe.now()
            code = int(pytest.main(args.copy(), plugins=[capture]))
            end = observe.now()
            modules = observe.origins(base)
            require(
                all(build.sha(root / name) == expected[name] for name in fixtures),
                "changed fixture",
            )
        finally:
            sys.path[:] = saved
            os.chdir(previous)
    doc = dict(
        schema="librsi.installed-selection/v1",
        revision=target.revision,
        archive=target.source,
        wheel=build.sha(wheel),
        python=platform.python_version(),
        system=platform.system(),
        architecture=platform.machine(),
        runner=build.sha(Path(__file__)),
        selection=build.sha(selection),
        observer=build.sha(HERE / "observe.py"),
        started=start,
        finished=end,
        exit=code,
        environment=observe.FLAGS,
        command=args,
        collected=capture.nodes,
        tests=capture.phases,
        modules=modules,
        inputs=expected,
        dependencies={p.metadata["Name"]: p.version for p in importlib.metadata.distributions()},
    )
    with output.open("x") as sink:
        json.dump(doc, sink, sort_keys=True, indent=2)
        sink.write("\n")
    validate(doc, target, selection)
    print(build.sha(output))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    cli.add_argument("selection", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    collect(args.tree.resolve(), args.selection.resolve(), args.output.resolve())
