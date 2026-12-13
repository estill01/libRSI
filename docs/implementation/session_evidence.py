"""Match every B17–B24 check to passing test results without rewriting program history."""

import argparse
import hashlib
import json
import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measured(xml: Path) -> set[str]:
    tests = set()
    for row in ET.parse(xml).iter("testcase"):
        if any(row.find(key) is not None for key in ("failure", "error", "skipped")):
            raise ValueError(f"unsuccessful outcome for {row.attrib['name']}")
        name = row.attrib["classname"].replace(".", "/") + ".py::" + row.attrib["name"]
        if name in tests:
            raise ValueError(f"duplicate result for {name}")
        tests.add(name)
    if not tests:
        raise ValueError(f"empty run {xml}")
    return tests


def matches(node: str, selector: str) -> bool:
    return node == selector or node.startswith((selector + "::", selector + "["))


def record(directory: Path) -> dict:
    program = json.loads((HERE / "program.json").read_bytes())
    fragment = json.loads((HERE / "libRSI-extension.json").read_bytes())
    if (
        sha(HERE / "program.json")
        != "18b306a09acea59683e609f4007d18d48d60623c9839c048cc174b276ac695e0"
    ):
        raise ValueError("this evidence belongs to the original 272-item register")
    inventories = {}
    inputs = {}
    for lane, revision in [("ext2", "screen"), ("design", "integrated")]:
        filename = HERE / f"session-{revision}.sha256"
        inputs[lane] = sha(filename)
        inventories[lane] = {
            p: h for h, p in (line.split("  ", 1) for line in filename.read_text().splitlines())
        }
    for name, expected in inventories["design"].items():
        if sha(ROOT / name) != expected:
            raise ValueError(f"input drift in {name}")
    sources = {lane: directory / f"librsi-{lane}.xml" for lane in inputs}
    passed = {lane: measured(xml) for lane, xml in sources.items()}
    nodes = {node: lane for lane, results in passed.items() for node in results}
    for node, lane in nodes.items():
        test = node.split("::")[0]
        if inventories[lane][test] != inventories["design"][test]:
            raise ValueError(f"unverified change to {test}")
    tasks = {}
    registered = {t["id"]: t for t in program["tasks"]}
    for t in fragment["tasks"]:
        key = t["id"]
        item = registered[key]
        selectors = [s for s in shlex.split(item["verify"]) if s.startswith("tests/")]
        selected = {}
        for selector in selectors:
            found = {name: lane for name, lane in sorted(nodes.items()) if matches(name, selector)}
            if not found:
                raise ValueError(f"missing {key} acceptance evidence for {selector}")
            selected.update(found)
        proposed = t["verify"].split("::")[-1]
        if not any(matches(name.split("::")[-1], proposed) for name in selected):
            raise ValueError(f"missing supplied acceptance node for {key}")
        tasks[key] = {"block": t["block"], "verify": item["verify"], "passed": selected}
    return {
        "baseline": program["baseline"],
        "reconciled": program["reconciled"],
        "program_sha256": sha(HERE / "program.json"),
        "addendum_sha256": sha(HERE / "libRSI-implementation-addendum.md"),
        "requirements_sha256": sha(HERE / "libRSI-extension.json"),
        "installed_outcomes_sha256": sha(HERE / "session-outcomes.json"),
        "checks": {
            lane: {
                "passed": len(passed[lane]),
                "inputs_sha256": inputs[lane],
                "junit_sha256": sha(sources[lane]),
            }
            for lane in inputs
        },
        "distinct_tests": len(nodes),
        "tasks": tasks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = record(args.evidence)
    document = json.dumps(result, sort_keys=True, indent=2) + "\n"
    target = HERE / "session-integrated.json"
    if args.check:
        if target.read_text() != document:
            raise ValueError("the recorded task evidence does not match the measurements")
    else:
        target.write_text(document)
    print(
        f"{len(result['tasks'])} tasks matched, {result['distinct_tests']} distinct passing tests"
    )
