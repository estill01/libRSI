"""Resolve public data by pinned package version. Keep raw inputs out of study exports."""

from __future__ import annotations

import ast
import csv
import gzip
import hashlib
import importlib.metadata as metadata
import json
import math
import re
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from librsi.identity import digest

from .protocol import DOMAINS, INPUTS, REFERENCE, assignment, freeze

type Records = dict[str, Any]


@dataclass(frozen=True)
class Source:
    records: Records
    strata: dict[str, list[str]]
    root: str
    shared: Any = None

    def panels(self, domain: str, seed: int = REFERENCE) -> dict[str, list[str]]:
        return assignment(DOMAINS[domain], self.strata, seed)


def _version(name: str, version: str) -> Path:
    package = metadata.distribution(name)
    if package.version != version:
        raise ValueError(f"study requires {name}=={version}")
    return Path(str(package.locate_file("")))


def _single(name: str, records: Records, shared: Any = None) -> Source:
    return Source(records, {name: list(records)}, digest([records, shared]), shared)


def retrieval() -> Source:
    _version("scipy", "1.18.1")
    import scipy.special as functions  # type: ignore[import-untyped]

    documentation = {}
    references = {}
    for key in sorted(functions.__all__):
        fn = getattr(functions, key)
        if key.startswith("_") or not callable(fn) or not fn.__doc__:
            continue
        text, _, after = fn.__doc__.partition("See Also")
        # Index descriptions, without human cross-links or code examples.
        text = re.split(r"\n\s*(?:Parameters|Examples|Notes)\s*\n", text)[0]
        documentation[key] = re.sub(r"\s+", " ", text).strip()
        section = re.split(r"\n\s*[A-Z][A-Za-z ]+\n\s*-{3,}", after)[0]
        links = re.findall(
            r":func:`(?:scipy\.special\.)?(\w+)`|^\s*([a-zA-Z0-9_]+)\s*:", section, re.M
        )
        references[key] = {a or b for a, b in links} - {key}
    records = {
        name: sorted(matches & documentation.keys())
        for name, matches in references.items()
        if matches & documentation.keys()
    }
    return _single("scipy.special", records, documentation)


def topics() -> dict[str, str]:
    """Use the published subject headings independently of relevance judgments."""
    _version("scipy", "1.18.1")
    import scipy.special as functions

    result = {}
    lines = (functions.__doc__ or "").splitlines()
    heading = ""
    for i, line in enumerate(lines):
        if i and re.fullmatch("-{3,}", line):
            heading = lines[i - 1].strip()
        match = re.fullmatch(r"\s+(\w+)\s+--\s+.+", line)
        if match and heading:
            result[match.group(1)] = heading
    return result


def _calls(file: Path) -> list[tuple[str, str, str]]:
    """Masked first-order method calls from real Python. No source is executed."""
    rows = []
    for node in ast.walk(ast.parse(file.read_bytes())):
        if (
            not isinstance(node, ast.Call)
            or not isinstance(node.func, ast.Attribute)
            or not isinstance(node.func.value, ast.Name)
        ):
            continue
        # Withhold the exact attribute token. Arguments supply context, stripped
        # of string literals and comments. Repeated snippets form one task.
        mask = node.func.attr
        args = [*node.args, *node.keywords]
        argument_types = " ".join(type(arg).__name__ for arg in args)
        words = " ".join(
            child.id for arg in args for child in ast.walk(arg) if isinstance(child, ast.Name)
        )
        syntax = f"{node.func.value.id} ( {argument_types} )"
        rows.append((syntax, words[:240], mask))
    return sorted(set(rows))


def llm() -> Source:
    root = _version("scikit-learn", "1.10.0") / "sklearn"
    records = {}
    seen = set()
    for path in sorted(root.rglob("test_*.py")):
        # Reserve a whole file as a source cluster and retain each context
        # only once globally, even where copies occur in other tests.
        rows = []
        for syntax, words, label in _calls(path):
            if (syntax, words) not in seen:
                rows.append((syntax, words, label))
                seen.add((syntax, words))
        if rows:
            records[path.relative_to(root).as_posix()] = rows
    return _single("sklearn-executable-completion", records)


def kernels() -> Source:
    root = _version("numpy", "2.5.5") / "numpy/_core/tests/data"
    records: Records = {}
    seen = set()
    for op in ("log1p", "expm1", "sin", "tanh"):
        with (root / f"umath-validation-set-{op}.csv").open(encoding="utf8") as stream:
            for row in csv.reader(stream):
                if not row or row[0] != "np.float64":
                    continue
                value, expected = [
                    struct.unpack(">d", int(s, 16).to_bytes(8, "big"))[0] for s in row[1:3]
                ]
                if value in seen or not (0 < abs(value) < 0.5) or not math.isfinite(expected):
                    continue
                records[op + ":" + row[1]] = (op, value, expected, int(row[3]))
                seen.add(value)
    return _single("numpy-validation", records)


def software() -> Source:
    root = _version("packaging", "26.4") / "packaging"
    values = json.loads((INPUTS / "names.json").read_bytes())
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*.py"))}
    return _single("packaging", {v: v for v in values}, hashes)


def operations() -> Source:
    raw = json.loads(gzip.decompress((INPUTS / "jobshop.json.gz").read_bytes()))
    return _single(
        "public-job-shops",
        {
            n: r
            for n, r in raw.items()
            if len(r["duration_matrix"]) * len(r["duration_matrix"][0]) <= 480
        },
    )


def _entities(data: Any) -> Records:
    entities: Records = {}
    for features, label in zip(data.data, data.target, strict=True):
        row = features.tolist()
        entities.setdefault(digest(row), (row, int(label)))
    return entities


def predictive() -> Source:
    _version("scikit-learn", "1.10.0")
    from sklearn.datasets import load_breast_cancer, load_wine  # type: ignore[import-untyped]

    groups = {"wine": _entities(load_wine()), "diagnostic": _entities(load_breast_cancer())}
    records = {k: (name, *row) for name, rows in groups.items() for k, row in rows.items()}
    return Source(records, {k: list(v) for k, v in groups.items()}, digest(records))


def streams() -> Source:
    _version("scikit-learn", "1.10.0")
    from sklearn.datasets import load_digits

    images = _entities(load_digits())
    keys = sorted(images)
    streams = [keys[i : i + 6] for i in range(0, len(keys) - 5, 6)]
    return _single("uci-digits", {digest(group): [images[k] for k in group] for group in streams})


LOADERS = {
    "retrieval": retrieval,
    "llm": llm,
    "math": kernels,
    "software": software,
    "operations": operations,
    "ml": predictive,
    "self": streams,
}


def register(seed: int = REFERENCE, original: Mapping[str, Any] | None = None) -> dict[str, Any]:
    result = {}
    for name, load in LOADERS.items():
        source = load()
        result[name] = freeze(
            DOMAINS[name],
            source.panels(name, seed),
            inputs=source.root,
            seed=seed,
            original=None if original is None else original[name]["root"],
        )
    return result
