"""Run the two pinned getting-started guides with the installed development wheel."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import platform
import re
import runpy
import subprocess
import sys
import tempfile
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1]
BUILD = HERE / "evidence/build-b28c087.json"
PIN = "08a7215309e102164e2b98338ec33fdbb592977d72c3fac8c9e84f78df277eea"
type Row = dict[str, Any]


def check(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def checked_build() -> Row:
    raw = BUILD.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == PIN, "different build receipt")
    return dict(json.loads(raw))


def installed(inputs: dict[str, str]) -> int:
    module = importlib.util.find_spec("librsi")
    if not module or not module.origin:
        raise ImportError("install the reviewed wheel first")
    package = Path(module.origin).resolve().parent
    check(package.is_relative_to(Path(sys.prefix).resolve()), "unexpected package location")
    observed = {
        "src/" + p.relative_to(package.parent).as_posix(): hashlib.sha256(
            p.read_bytes()
        ).hexdigest()
        for p in package.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    check(
        observed == {k: v for k, v in inputs.items() if k.startswith("src/librsi/")},
        "different installed package",
    )
    return len(observed)


def examples(docs: Path, pins: dict[str, str]) -> tuple[bytes, bytes, bytes]:
    """Check the complete guides before writing any executable file."""

    def read(name: str) -> list[bytes]:
        raw = (docs / name).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == pins["docs/" + name], f"changed guide {name}")
        return re.findall(rb"^```python\n(.*?)^```$", raw, re.MULTILINE | re.DOTALL)

    orders, replay = read("tuning-modules.md")
    (explicit,) = read("tuning.md")
    return orders, replay, explicit


def outcome(scope: Row, name: str, metric: str, groups: int, maximum: int) -> Row:
    trial, answer = scope["trial"], scope[name]
    check(not trial.available and trial.run() is answer, "expected completed trial replay")
    plan, result = trial.plan, answer.result
    check(plan["groups"] == groups and plan["maximum_calls"] == maximum, "different plan")
    usage = result.resource_usage
    check(0 < usage["compute_units"] <= maximum, "trial charge outside plan")
    check(
        usage["cost_usd"] == usage["model_calls"] == usage["tokens"] == 0,
        "unexpected provider work",
    )
    choice = dict(trial.choice())
    active = dict(answer.fallback)
    check(choice == dict(answer.config or active), "unexpected resolution")
    check((answer.config is not None) == (result.disposition == "qualified"), "inconsistent advice")
    check(tuple(plan["objective"]["minimize"]) == (metric,), "different objective")
    return dict(
        decision=result.disposition,
        metric=metric,
        splits=dict(plan["splits"]),
        choice=choice,
        original=active,
        maximum_calls=maximum,
        charged=dict(usage),
    )


def exercise(folder: Path, inputs: dict[str, str]) -> Row:
    orders, replay, explicit = examples(DOCS, inputs)
    (folder / "orders.py").write_bytes(orders)
    command = [sys.executable, "-IB", "-m", "librsi", "inspect", ".", "--workspace"]
    raw = subprocess.check_output(command, cwd=folder, timeout=60)
    app = json.loads(raw)["map"]["application"]
    target = "orders:highest"
    check(
        any(
            edge["caller"] == "orders:replay" and edge["callee"] == target for edge in app["calls"]
        ),
        "static link missing",
    )
    # Only the application belongs in the inspected directory.
    runner = folder.parent / "run.py"
    runner.write_bytes(replay)
    check("orders" not in sys.modules, "orders is already loaded")
    sys.path.insert(0, str(folder))
    try:
        with redirect_stdout(io.StringIO()):
            scope = runpy.run_path(str(runner))
        check(
            Path(scope["orders"].__file__).resolve() == folder / "orders.py",
            "unexpected orders module",
        )
        check(scope["ranking"].lead.component == target, "wrong target")
        automatic = outcome(scope, "answer", "elapsed_ns", 6, 36)
        fn = scope["orders"].highest
        check(
            fn.__kwdefaults__ == automatic["original"] == {"method": "sort"}, "unexpected default"
        )
        for index, values in enumerate(([7], [-7, 5, 5], [-9, -2, -3]), 80):
            check(fn(index, values, **automatic["choice"]) == max(values), "wrong maximum")
    finally:
        sys.path.remove(str(folder))
        sys.modules.pop("orders", None)
    runner.write_bytes(explicit)
    with redirect_stdout(io.StringIO()):
        scope = runpy.run_path(str(runner))
    known = outcome(scope, "report", "bytes", 10, 32)
    encode = scope["encode"]
    check(
        encode.__kwdefaults__ == known["original"] == {"level": 0}, "unexpected compression default"
    )
    check(
        known["decision"] == "qualified" and known["choice"]["level"] in {1, 6, 9},
        "compression advice",
    )
    for value in (b"", bytes(range(256)), b"\x00open\n" * 37):
        check(zlib.decompress(encode(value, **known["choice"])) == value, "failed to decode")
    return dict(target=target, automatic=automatic, explicit=known)


def main() -> None:
    if (
        not sys.flags.isolated
        or not sys.dont_write_bytecode
        or not __debug__
        or sys.prefix == sys.base_prefix
    ):
        sys.exit("use python -IB in a fresh virtual environment with the reviewed wheel")
    receipt = checked_build()
    files = installed(receipt["inputs"])
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch).resolve() / "project"
        folder.mkdir()
        observations = exercise(folder, receipt["inputs"])
    print(
        json.dumps(
            dict(
                revision=receipt["revision"],
                python=platform.python_version(),
                zlib=zlib.ZLIB_RUNTIME_VERSION,
                files=files,
                **observations,
            ),
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
