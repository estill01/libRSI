"""Recheck only the revised ranking, frequency and cost mechanisms in an installed wheel."""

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
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SELECTION = HERE / "ranking-selection.json"
FIXTURES = {
    "pyproject.toml",
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/test_reuse_decision.py",
}
type Row = dict[str, Any]


def helper(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if not spec or not spec.loader:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def selection() -> list[str]:
    nodes: list[str] = json.loads(SELECTION.read_bytes())
    require(
        len(nodes) == len(set(nodes)) == 27
        and all(n.startswith("tests/test_") and "::test_" in n for n in nodes),
        "invalid selection",
    )
    return nodes


def inputs() -> set[str]:
    return FIXTURES | {n.partition("::")[0] for n in selection()}


def command() -> list[str]:
    return [
        *helper("observe").BASE_ARGS,
        *dict.fromkeys(node.partition("[")[0] for node in selection()),
    ]


def validate(doc: Row) -> None:
    build = helper("candidate")
    target = build.CURRENT
    observer = helper("observe")
    require(
        doc["schema"] == "librsi.ranking-tests/v1"
        and doc["revision"] == target.revision
        and doc["archive"] == target.source
        and doc["wheel"] == target.digests[build.WHEEL]
        and doc["selection"] == build.sha(SELECTION)
        and doc["runner"] == build.sha(Path(__file__))
        and doc["observer"] == build.sha(HERE / "observe.py"),
        "unrecognized ranking inputs",
    )
    require(
        doc["collected"] == selection()
        and set(selection()) == doc["tests"].keys()
        and doc["command"] == command()
        and doc["environment"] == observer.FLAGS,
        "changed collection or command",
    )
    package = {
        name: value
        for name, value in build.reviewed(target)["inputs"].items()
        if observer.package(name)
    }
    require(
        package.items() <= doc["inputs"].items()
        and set(doc["inputs"]) == package.keys() | inputs(),
        "wrong package or test files",
    )
    require(
        type(doc["exit"]) is int
        and doc["exit"] == 0
        and doc["modules"] > 0
        and "pytest" in doc["dependencies"],
        "unsuccessful test process",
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
            "incomplete passing phases",
        )


def read_report(root: Path, path: Path, pin: str) -> Row:
    build = helper("candidate")
    require(build.sha(path) == pin, "unreviewed ranking observations")
    doc = json.loads(path.read_bytes(), object_pairs_hook=helper("observe").unique)
    validate(doc)
    return dict(
        revision=doc["revision"],
        wheel=doc["wheel"],
        python=doc["python"],
        receipt=str(path.relative_to(root)),
        sha256=pin,
        changes=build.changed(root, doc["inputs"]),
        cases=doc["collected"],
        tests=dict(Counter(n.partition("[")[0] for n in doc["collected"])),
        started=doc["started"],
    )


def observe(source: Path, wheel: Path, output: Path) -> None:
    build = helper("candidate")
    target = build.CURRENT
    observer = helper("observe")
    require(
        not output.exists()
        and sys.prefix != sys.base_prefix
        and build.sha(source) == target.source
        and build.sha(wheel) == target.digests[build.WHEEL],
        "require the registered inputs, wheel and a new output",
    )
    files = build.read_tar(source, git=True, target=target)
    hashes = {k: v for k, v in files.items() if observer.package(k) or k in inputs()}
    require(inputs() <= hashes.keys(), "missing test files")
    base = observer.installed(wheel, hashes)
    for key in ("PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        os.environ.pop(key, None)
    os.environ.update(observer.FLAGS)
    import pytest

    recorder = observer.Capture()

    def collect(session: Any) -> None:
        recorder.nodes = [item.nodeid for item in session.items]
        if recorder.nodes != selection():
            raise pytest.UsageError(f"unexpected selection {recorder.nodes}")
        recorder.phases = {node: [] for node in recorder.nodes}

    recorder.pytest_collection_finish = collect
    args = command()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        with tarfile.open(source) as tree:
            for name in inputs():
                tree.extract(tree.getmember(name), root, filter="data")
        previous = Path.cwd()
        saved = sys.path.copy()
        os.chdir(root)
        sys.path.insert(0, d)
        try:
            started = observer.now()
            status = int(pytest.main(args.copy(), plugins=[recorder]))
            finished = observer.now()
            count = observer.origins(base)
            require(all(build.sha(root / k) == hashes[k] for k in inputs()), "fixture changed")
        finally:
            sys.path[:] = saved
            os.chdir(previous)
    doc = dict(
        schema="librsi.ranking-tests/v1",
        revision=target.revision,
        archive=target.source,
        wheel=build.sha(wheel),
        python=platform.python_version(),
        system=platform.system(),
        architecture=platform.machine(),
        runner=build.sha(Path(__file__)),
        selection=build.sha(SELECTION),
        observer=build.sha(HERE / "observe.py"),
        started=started,
        finished=finished,
        exit=status,
        environment=observer.FLAGS,
        command=args,
        collected=recorder.nodes,
        tests=recorder.phases,
        modules=count,
        inputs=hashes,
        dependencies={p.metadata["Name"]: p.version for p in importlib.metadata.distributions()},
    )
    with output.open("x") as sink:
        json.dump(doc, sink, sort_keys=True, indent=2)
        sink.write("\n")
    validate(doc)
    print(build.sha(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode or not __debug__:
        parser.error("use python -IB")
    observe(options.source.resolve(), options.wheel.resolve(), options.output.resolve())
