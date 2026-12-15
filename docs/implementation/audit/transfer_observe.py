"""Record one exact installed check for each public transfer requirement.

Use the wheel consumer from observations.md and the pinned Git archive.
Only copied test inputs are on its import path. No application source tree.
The independent hosts and reviewers required by T-13 through T-15 are external.
"""

from __future__ import annotations

import argparse
import importlib.metadata as meta
import importlib.util
import json
import os
import platform
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SELECTION = HERE / "transfer-selection.json"
type Row = dict[str, Any]


def helper(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if not spec or not spec.loader:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(value: object, reason: str) -> None:
    if not value:
        raise ValueError(reason)


def selection() -> dict[str, str]:
    checks: dict[str, str] = json.loads(SELECTION.read_bytes())
    require(
        list(checks) == [f"T-{i:02d}" for i in range(1, 21)] and len(set(checks.values())) == 20,
        "one function per transfer task",
    )
    refs = json.loads((HERE / "reviews/transfer.json").read_bytes())
    require(all(node in refs[k]["tests"] for k, node in checks.items()), "wrong criterion")
    return checks


def validate(record: Row) -> None:
    build = helper("candidate")
    observer = helper("observe")
    checks = selection()
    require(
        record["schema"] == "librsi.transfer-tests/v1"
        and record["mapping"] == checks
        and record["archive"] == build.SOURCE
        and record["wheel"] == build.DIGESTS[build.WHEEL]
        and record["revision"] == build.REVISION
        and record["helper"] == build.sha(Path(__file__))
        and record["selection"] == build.sha(SELECTION)
        and record["observer"] == build.sha(HERE / "observe.py"),
        "different transfer inputs",
    )
    require(
        record["environment"] == observer.FLAGS
        and record["command"] == [*observer.BASE_ARGS, *checks.values()]
        and type(record["exit"]) is int
        and record["exit"] == 0
        and record["modules"] > 0,
        "different command or failed run",
    )
    require(
        set(record["collected"]) == record["tests"].keys() == set(checks.values())
        and len(record["collected"]) == 20,
        "different test nodes",
    )
    for node in record["collected"]:
        rows = record["tests"][node]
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
        require(node.partition("::")[0] in record["inputs"], "missing test digest")


def read_report(root: Path, path: Path, pin: str) -> Row:
    build = helper("candidate")
    require(build.sha(path) == pin, "unreviewed transfer receipt")
    record = json.loads(path.read_bytes(), object_pairs_hook=helper("observe").unique)
    validate(record)
    return dict(
        revision=record["revision"],
        wheel=record["wheel"],
        receipt=str(path.relative_to(root)),
        sha256=pin,
        changes=build.changed(root, record["inputs"]),
        cases=record["collected"],
        python=record["python"],
        tests=dict.fromkeys(record["collected"], 1),
        started=record["started"],
    )


def observe(archive: Path, wheel: Path, target: Path) -> None:
    build = helper("candidate")
    observer = helper("observe")
    require(
        not target.exists() and sys.prefix != sys.base_prefix,
        "use a clean output and a wheel installation",
    )
    require(
        build.sha(archive) == build.SOURCE and build.sha(wheel) == build.DIGESTS[build.WHEEL],
        "unreviewed artifacts",
    )
    names = build.read_tar(archive, git=True)
    inputs = {k: v for k, v in names.items() if observer.package(k)}
    base = observer.installed(wheel, inputs)
    checks = selection()
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH"):
        os.environ.pop(name, None)
    os.environ.update(observer.FLAGS)
    import pytest

    capture = observer.Capture()

    def collect(session: Any) -> None:
        capture.nodes = [item.nodeid for item in session.items]
        if len(capture.nodes) != 20 or set(capture.nodes) != set(checks.values()):
            raise pytest.UsageError(f"Unexpected collection: {capture.nodes}")
        capture.phases = {node: [] for node in capture.nodes}

    capture.pytest_collection_finish = collect
    command = [*observer.BASE_ARGS, *checks.values()]
    dependencies = {d.metadata["Name"]: d.version for d in meta.distributions()}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with tarfile.open(archive) as tree:
            tree.extractall(
                root,
                members=(
                    m
                    for m in tree
                    if m.isfile()
                    and (
                        m.name.startswith(("tests/", "docs/", "benchmarks/", "examples/"))
                        # The independent reader checks the installed module's bytes
                        # against this one reference file. Never add src to sys.path.
                        or m.name
                        in {"pyproject.toml", "uv.lock", "src/librsi/exchange/portable/scoped.py"}
                    )
                ),
                filter="data",
            )
        previous = Path.cwd()
        saved = sys.path.copy()
        os.chdir(root)
        sys.path.insert(0, str(root))
        opened: set[str] = set()

        def track(event: str, args: tuple[Any, ...]) -> None:
            if event != "open" or not isinstance(args[0], str):
                return
            name = args[0]
            if name.startswith(str(root) + os.sep):
                name = name[len(str(root)) + 1 :]
            if name in names:
                opened.add(name)

        # A one-shot isolated interpreter. Also include imported file paths, even
        # if the runtime satisfied a read through an internal file descriptor.
        sys.addaudithook(track)
        try:
            start = observer.now()
            status = int(pytest.main(command.copy(), plugins=[capture]))
            finish = observer.now()
            modules = observer.origins(base)
            require(all(Path(p).resolve() != root / "src" for p in sys.path), "source tree on path")
            for mod in sys.modules.copy().values():
                origin = getattr(mod, "__file__", None)
                if isinstance(origin, str) and origin.startswith(str(root) + os.sep):
                    opened.add(Path(origin).relative_to(root).as_posix())
            for key in sorted(opened):
                if not (root / key).is_file() and status:
                    continue
                require(build.sha(root / key) == names[key], f"changed fixture {key}")
                inputs[key] = names[key]
        finally:
            sys.path[:] = saved
            os.chdir(previous)
    record = dict(
        schema="librsi.transfer-tests/v1",
        mapping=checks,
        selection=build.sha(SELECTION),
        archive=build.SOURCE,
        wheel=build.sha(wheel),
        revision=build.REVISION,
        observer=build.sha(HERE / "observe.py"),
        helper=build.sha(Path(__file__)),
        python=platform.python_version(),
        system=platform.system(),
        architecture=platform.machine(),
        dependencies=dependencies,
        modules=modules,
        inputs=inputs,
        started=start,
        finished=finish,
        command=command,
        environment=observer.FLAGS,
        collected=capture.nodes,
        tests=capture.phases,
        exit=status,
    )
    with target.open("x") as sink:
        json.dump(record, sink, indent=2, sort_keys=True)
        sink.write("\n")
    validate(record)
    print(build.sha(target))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode or not __debug__:
        parser.error("use python -IB")
    observe(args.source.resolve(), args.wheel.resolve(), args.output.resolve())
