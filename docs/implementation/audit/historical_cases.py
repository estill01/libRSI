"""Read the historical JUnit archives without importing the application or running tests."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
PRIOR = ROOT / "docs/implementation"
PINS = {
    "session-integrated.json": "ffd390e1b706c7f31a73ac364ebe57d88735242152927e1ca8a0bf6e7ad826f4",
    "session-recheck.md": "7e1d900d4765a118b754ddd3e4c062a917da54491b667ca43350a9950c3de3a9",
    "discovery/previous-ext2.xml.gz": "7cf6898301c05a5c07e71033ecb521435f28988b6b2de9f6b65c2716f70178b4",
    "discovery/previous-design.xml.gz": "ccc7750244832238ca0d3b6485166860af7ef6d8664baa289624261e24e587c0",
    "discovery/qualification.json": "6cc8a8e901a8f4931208448ed138d1f6d00f889fce1f2acbb5481fdbd92812fb",
    "exchange/qualification.json": "0eacb0e5f41d178560c34ce3b9af84e9494bc2031517b65896e94c39d63b1fb0",
}
# This collector imports the named function unchanged from the reviewed file.
DEFINITION = "tests/dsc_learning_scenario.py::test_dsc_080_learning"
COLLECTOR = "tests/test_dsc_scenarios.py::test_dsc_080_learning"
WRAPPER = "88b08413e7311e5b85f86ad89e3db6eb5f56c03ff38b1cb4725ba298bcba5ae2"
OUTCOMES = {"failure": "failed", "error": "error", "skipped": "skipped"}
STATUSES = ("passed", "failed", "error", "skipped")
type Row = dict[str, Any]
type Index = dict[str, Row]


def _require(check: bool, why: str) -> None:
    if not check:
        raise ValueError(why)


def _checked(data: bytes, pin: str, path: str) -> bytes:
    _require(hashlib.sha256(data).hexdigest() == pin, f"Historical digest mismatch for {path}")
    return data


def _read(name: str, pin: str | None = None) -> bytes:
    return _checked((PRIOR / name).read_bytes(), pin or PINS[name], name)


def _receipts() -> Iterator[tuple[str, Row, bytes]]:
    """Use each run's own input inventory, including the two earlier session reports."""
    prior = "session-integrated.json"
    record = json.loads(_read(prior))
    commands = _read("session-recheck.md").decode().splitlines()
    for key, version, line, end in (
        ("ext2", "screen", 164, 173),
        ("design", "integrated", 178, 189),
    ):
        name = f"discovery/previous-{key}"
        yield (
            name,
            dict(
                record["checks"][key],
                receipt=f"{prior}#/checks/{key}",
                base=record["baseline"],
                reconciled=record["reconciled"],
                manifest=f"session-{version}.sha256",
                command="\n".join(commands[line - 1 : end]),
                command_source=f"session-recheck.md#L{line}-L{end}",
                python="3.14.10" if key == "ext2" else None,
            ),
            _read(name + ".xml.gz"),
        )

    for area, group in (("discovery", "checks"), ("exchange", "tests")):
        receipt = f"{area}/qualification.json"
        record = json.loads(_read(receipt))
        files = record["files"]
        for key, check in record[group].items():
            if area == "discovery" and "test_reports" not in check:
                continue
            xml = key + ".xml.gz"
            manifest = "inputs.sha256"
            log = key + ".log.gz"
            if area == "discovery":
                check = {**check, **check["test_reports"][xml], "revision": record["revision"]}
            else:
                xml = "evidence/" + xml
                manifest = "evidence/" + check["inputs"]
                log = check["log"]
                check = {**check, "base": record["base"]}
            _require(files[manifest] == check["inputs_sha256"], f"Wrong inputs for {key}")
            _read(f"{area}/{log}", files[log])
            ref = f"{receipt}#/{group}/{key}"
            yield (
                f"{area}/{key}",
                dict(
                    check,
                    receipt=ref,
                    command_source=ref + "/command",
                    log=f"{area}/{log}",
                    manifest=f"{area}/{manifest}",
                    junit=f"{area}/{xml}",
                ),
                _read(f"{area}/{xml}", files[xml]),
            )


def _cases(xml: bytes) -> tuple[str, dict[str, str]]:
    """Require one observation per exact pytest node. Retain class and parameter identity."""
    (suite,) = ET.fromstring(xml).iter("testsuite")
    started = datetime.fromisoformat(suite.attrib["timestamp"])
    _require(started.tzinfo is not None, "Unqualified JUnit timestamp")
    nodes = {}
    for case in suite.iter("testcase"):
        parts = case.attrib["classname"].split(".")
        _require(parts[0] == "tests" and all(part.isidentifier() for part in parts), "Bad class")
        split = next((i for i, k in enumerate(parts) if k.startswith("test_")), None)
        if split is None:
            raise ValueError("Missing test module")
        path = "/".join(parts[: split + 1]) + ".py"
        name = case.attrib["name"]
        base, mark, tail = name.partition("[")
        _require(base.isidentifier() and (not mark or tail.endswith("]")), f"Bad case {name}")
        node = "::".join([path, *parts[split + 1 :], name])
        _require(
            all(
                child.tag in OUTCOMES or child.tag in ("properties", "system-out", "system-err")
                for child in case
            ),
            f"Unknown JUnit result for {node}",
        )
        flags = [OUTCOMES[child.tag] for child in case if child.tag in OUTCOMES]
        _require(node not in nodes and len(flags) <= 1, f"Ambiguous JUnit case {node}")
        nodes[node] = flags[0] if flags else "passed"
    counts = Counter(nodes.values())
    expected = dict(
        tests=len(nodes),
        failures=counts["failed"],
        errors=counts["error"],
        skipped=counts["skipped"],
    )
    _require(all(suite.get(k) == str(v) for k, v in expected.items()), "JUnit totals disagree")
    return started.isoformat(), nodes


def _archives() -> tuple[Index, dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    runs: Index = {}
    snapshots: dict[str, dict[str, str]] = {}
    inputs: dict[str, dict[str, str]] = {}
    results: dict[str, dict[str, str]] = {}
    for name, check, compressed in _receipts():
        xml = _checked(gzip.decompress(compressed), check["junit_sha256"], name)
        started, nodes = _cases(xml)
        counts = Counter(nodes.values())
        failed = sorted(node for node, status in nodes.items() if status == "failed")
        skipped = sorted(node for node, status in nodes.items() if status == "skipped")
        _require(
            counts["passed"] == check["passed"]
            and not counts["error"]
            and failed == sorted(check.get("failed", []))
            and skipped == sorted(check.get("skipped", []))
            and check.get("exit_code", 0) == int(bool(failed)),
            f"Receipt and JUnit disagree for {name}",
        )
        manifest = check["manifest"]
        if manifest not in snapshots:
            lines = _read(manifest, check["inputs_sha256"]).decode().splitlines()
            snapshots[manifest] = {line[66:]: line[:64] for line in lines}
            _require(len(lines) == len(snapshots[manifest]), f"Duplicate input in {manifest}")
        inputs[name] = snapshots[manifest]
        _require(
            all(n.partition("::")[0] in inputs[name] for n in nodes),
            f"Test missing from {manifest}",
        )
        check.setdefault("junit", name + ".xml.gz")
        runs[name] = dict(
            started=started,
            counts={k: counts[k] for k in STATUSES},
            **{
                k: "docs/implementation/" + check[k]
                for k in ("receipt", "manifest", "junit", "log", "command_source")
                if k in check
            },
            **{
                k: check[k]
                for k in (
                    "base",
                    "reconciled",
                    "revision",
                    "command",
                    "inputs_sha256",
                    "junit_sha256",
                    "python",
                    "exit_code",
                )
                if k in check
            },
        )
        results[name] = nodes
    ordered = sorted(runs, key=lambda name: (datetime.fromisoformat(runs[name]["started"]), name))
    return {k: runs[k] for k in ordered}, results, inputs


def _live(path: str) -> str | None:
    file = ROOT / path
    _require(file.is_relative_to(ROOT) and file.resolve() == file, f"Invalid direct input {path}")
    return hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None


def _match(paths: set[str], live: dict[str, str | None], snapshot: dict[str, str]) -> Row:
    unknown = {p for p in paths if not live[p] or p not in snapshot}
    changed = {p for p in paths - unknown if snapshot[p] != live[p]}
    status = "changed" if changed else "unknown" if unknown or not paths else "same"
    return dict(match=status, changed=sorted(changed), unknown=sorted(unknown))


def _test(
    ref: str,
    observed: dict[str, dict[str, str]],
    live: dict[str, str | None],
    inputs: dict[str, dict[str, str]],
) -> Row:
    """Summarize the latest single report. Never fill its missing variants from earlier runs."""
    if not observed:
        return dict(run=None, outcome="absent", cases=0, test_match="absent", history={})
    run = next(reversed(observed))
    selected = observed[run]
    outcomes = set(selected.values())
    path = ref.partition("::")[0]
    row = dict(
        run=run,
        outcome=next(iter(outcomes)) if len(outcomes) == 1 else "mixed",
        cases=len(selected),
        test_match=_match({path}, live, inputs[run])["match"],
        history={k: dict(Counter(v.values())) for k, v in observed.items()},
    )
    if any("[" in n for n in selected):
        row["parameters"] = sorted(n.partition("[")[2][:-1] for n in selected if "[" in n)
    if ref == DEFINITION:
        row["collected_as"] = COLLECTOR
    return row


def inspect(items: Index) -> Row:
    """Reconcile historical observations and direct byte matches for criterion references."""
    runs, results, inputs = _archives()
    refs = {t for row in items.values() for t in row.get("tests", [])}
    sources = {k: {s.partition("::")[0] for s in v.get("source", [])} for k, v in items.items()}
    paths = {ref.partition("::")[0] for ref in refs}.union(*sources.values())
    recorded = set().union(*inputs.values())
    live = {path: _live(path) if path in recorded else None for path in sorted(paths)}
    observations: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    exceptions = set()
    totals: Counter[str] = Counter()
    for name in runs:
        totals.update(results[name].values())
        for node, outcome in results[name].items():
            if outcome != "passed":
                exceptions.add(node)
            selector = node.partition("[")[0]
            observations[selector].setdefault(name, {})[node] = outcome
            if selector == COLLECTOR:
                _require(
                    inputs[name][COLLECTOR.partition("::")[0]] == WRAPPER
                    and DEFINITION.partition("::")[0] in inputs[name],
                    "Unverified collector",
                )
                observations[DEFINITION].setdefault(name, {})[node] = outcome
    tests = {t: _test(t, observations[t], live, inputs) for t in sorted(refs)}
    criteria: Index = {}
    source_counts: Counter[str] = Counter()
    for key, item in sorted(items.items()):
        rows = [tests[t] for t in item.get("tests", [])]
        selected = sorted({r["run"] for r in rows if r["run"]})
        matches = {name: _match(sources[key], live, inputs[name]) for name in selected}
        source_status = [matches[r["run"]]["match"] if r["run"] else "absent" for r in rows]
        source_counts.update(source_status)
        criteria[key] = dict(
            references=len(rows),
            recorded=sum(r["run"] is not None for r in rows),
            passed=sum(r["outcome"] == "passed" for r in rows),
            test_same=sum(r["test_match"] == "same" for r in rows),
            source_same=source_status.count("same"),
            both_same=sum(
                r["test_match"] == status == "same"
                for r, status in zip(rows, source_status, strict=True)
            ),
            sources=matches,
        )
    metrics = ("references", "recorded", "passed", "test_same", "source_same", "both_same")
    summary = dict(
        reports=len(runs),
        executions=sum(totals.values()),
        counts={k: totals[k] for k in STATUSES},
        unique_tests=len(tests),
        outcomes=dict(Counter(t["outcome"] for t in tests.values())),
        test_match=dict(Counter(t["test_match"] for t in tests.values())),
        references={k: sum(r[k] for r in criteria.values()) for k in metrics},
        reference_source_match=dict(source_counts),
        criteria=len(items),
        all_references={
            k: sum(0 < r["references"] == r[k] for r in criteria.values()) for k in metrics[1:]
        },
    )
    history = {
        node: {run: results[run][node] for run in runs if node in results[run]}
        for node in sorted(exceptions)
    }
    return dict(summary=summary, runs=runs, tests=tests, items=criteria, exceptions=history)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--details", action="store_true", help="Include each historical observation"
    )
    args = parser.parse_args()
    reviewed: Index = {}
    for path in sorted(Path(__file__).with_name("reviews").glob("*.json")):
        batch = json.loads(path.read_bytes())
        _require(not reviewed.keys() & batch.keys(), f"Duplicate criterion in {path.name}")
        reviewed.update(batch)
    report = inspect(reviewed)
    print(json.dumps(report if args.details else report["summary"], indent=2))
