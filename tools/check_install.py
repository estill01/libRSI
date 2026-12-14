"""Inspect an isolated wheel installation and import each computational backend."""

from __future__ import annotations

import base64
import hashlib
import importlib
import importlib.metadata
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

BACKENDS = {
    "jaz-lang": "jaz",
    "dspy": "dspy",
    "gepa": "gepa",
    "numpy": "numpy",
    "scipy": "scipy",
    "optuna": "optuna",
    "sympy": "sympy",
    "z3-solver": "z3",
    "networkx": "networkx",
    "scikit-learn": "sklearn",
}


def installed_files() -> int:
    """Validate installed Python and data files against wheel RECORD entries."""
    dist = importlib.metadata.distribution("libRSI")
    package = Path(str(dist.locate_file("librsi"))).resolve()
    expected = set()
    for member in dist.files or ():
        if not member.parts or member.parts[0] != "librsi" or "__pycache__" in member.parts:
            continue
        path = Path(member.locate()).resolve()
        if not path.is_relative_to(package) or not member.hash or member.hash.mode != "sha256":
            raise ValueError(f"Unverifiable installed member {member}")
        checksum = base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest())
        if checksum.decode().rstrip("=") != member.hash.value:
            raise ValueError(f"Installed member differs from wheel {member}")
        expected.add(path)
    actual = {p for p in package.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    if not expected or actual != expected:
        raise ValueError("Unexpected or missing installed package files")
    return len(expected)


def main() -> None:
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    start = perf_counter()
    import librsi

    elapsed = perf_counter() - start
    if not Path(librsi.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise SystemExit(f"Expected a wheel in the isolated environment, got {librsi.__file__}")
    loaded = set(sys.modules).intersection(
        {*BACKENDS.values(), "openai", "fastapi", "mcp", "uvicorn", "litellm"}
    )
    if loaded:
        raise SystemExit(f"Root import eagerly loaded backends: {sorted(loaded)}")
    from importlib.resources import files

    from librsi.exchange import Registry

    assets = files("librsi.exchange").joinpath("static")
    for name in ("app.css", "app.js", "index.html"):
        if not assets.joinpath(name).read_bytes():
            raise SystemExit(f"Missing registry interface asset {name}")
    with TemporaryDirectory() as exchange:
        store = Registry.create(Path(exchange) / "registry.sqlite", name="Installation check")
        reader = store.grant("reader", organization="local", role="reader")
        if store.info.visibility != "private" or store.connect(reader).browse().total:
            raise SystemExit("Expected an empty private exchange")
        store.verify_log()
    if {"fastapi", "uvicorn"} & sys.modules.keys():
        raise SystemExit("Embedded exchange imported the optional server")
    versions = {}
    for distribution, module in BACKENDS.items():
        importlib.import_module(module)
        versions[distribution] = importlib.metadata.version(distribution)
    from librsi.autonomous import RSI, Budget, Objective, Target

    with TemporaryDirectory() as profile:
        target = Target("wheel", {"k": 0}, {"k": [0, 1, 2]})
        result = RSI.open(profile).improve(
            target=target,
            objective=Objective(minimize="loss"),
            evaluator=lambda config, x: abs(config["k"] - 1) + x,
            development_cases=[1, 2],
            qualification_cases=[3, 4],
            budget=Budget(evaluations=5, model_calls=0),
            search="grid",
        )
        reopened = RSI.open(profile)
        if (
            result.disposition != "qualified"
            or result.best_candidate != {"k": 1}
            or reopened.active(target) != target.initial
            or reopened.history() != (result.to_dict(),)
        ):
            raise SystemExit("Installed recommendation or its persisted history failed")
    print(
        json.dumps(
            {
                "backend_versions": versions,
                "verified_members": installed_files(),
                "exchange": "private, 3 web assets, embedded",
                "import_seconds": elapsed,
                "recommendation": result.disposition,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
