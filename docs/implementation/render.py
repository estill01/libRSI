"""Regenerate the implementation view from the work and evidence register."""

import ast
import hashlib
import json
import re
import runpy
import sys
import tomllib
from collections import Counter
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INVENTORY = dict(
    DEP=8,
    REP=10,
    JAZ=12,
    DSP=12,
    SRC=12,
    MAS=15,
    EVA=14,
    EXP=16,
    KNW=14,
    LIF=14,
    ECO=12,
    RSI=14,
    SYM=10,
    DST=12,
    API=10,
    BEN=12,
    AUD=12,
    E2E=11,
    EXT=32,
    ADP=20,
    DSC=90,
)


HANDOFF = {
    "libRSI-extension.json": "14d15acaf737f23a4fd8e91dd42a0ef35c38bc153efbc51cb95905ae333da6c4",
    "libRSI-implementation-addendum.md": "8f23db50dac2f0585b0afdb91b177351f56092003b3946562c6c5cb9468b3f97",
}


def validate_addendum(data: dict) -> None:
    """Protect supplied requirements independently of mutable task status and evidence."""
    for filename, expected in HANDOFF.items():
        if hashlib.sha256((HERE / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed session specification source {filename}")
    fragment = json.loads((HERE / "libRSI-extension.json").read_text())
    if fragment["schema"] != data["schema"] or fragment["inventory_delta"] != {
        "EXT": INVENTORY["EXT"]
    }:
        raise ValueError("Session register schema or inventory changed")
    for block, definition in fragment["blocks"].items():
        if data["blocks"].get(block) != definition:
            raise ValueError("Changed dependency or name for " + block)
    # The integration moved some tests to their subsystem's file. Keep the
    # supplied node names, proposed paths, and all substantive criteria.
    actual = {t["id"]: t for t in data["tasks"] if t["id"].startswith("EXT-")}
    if len(actual) != sum(t["id"].startswith("EXT-") for t in data["tasks"]) or actual.keys() != {
        task["id"] for task in fragment["tasks"]
    }:
        raise ValueError("Missing, duplicate, or unrecognized session work item")
    for supplied in fragment["tasks"]:
        key = supplied["id"]
        task = actual[key]
        for field in (
            "block",
            "owner",
            "priority",
            "feature",
            "objective",
            "existing",
            "depends_on",
            "acceptance",
        ):
            if supplied[field] != task[field]:
                raise ValueError(f"Changed {field} for {key}")
        if task.get("integration_references") != supplied["changes"]:
            raise ValueError("Lost implementation references for " + key)
        if not set(supplied["limitations"]) <= set(task["limitations"]):
            raise ValueError("Lost qualification limit for " + key)
        if supplied["verify"].split("::")[-1] not in re.findall(r"::(test_\w+)", task["verify"]):
            raise ValueError("Missing proposed acceptance check for " + key)


def link(path: str) -> str:
    return f"[{Path(path).name}](../../{path})"


DISCOVERY = {
    "libRSI-discovery-extension.json": "294b9de5c4a4618fc9cfd8fa9b0fcf602ed8629e114271125fa1263fd3c046a0",
    "libRSI-discovery-plan.md": "97a9598683c82805aed373a03af3931dc91073e919ea781cac879f6e3be06fd3",
    "libRSI-discovery-tracker.html": "722061e0b0c9110cdf6a970aa1c11f6e8932bb4c32af3d6cfba1dccdc3868ce0",
}
PREVIOUS_TASKS = "798bbd480c01b853c02b869a874fca565264a3c315c9c023102c6fc17397b399"
PREVIOUS_BLOCKS = "217c4ba5b271a010f0f8cf8b571bd427742dd443c49b7931e89fa090a665fe94"
PREVIOUS_PROGRAM = "18b306a09acea59683e609f4007d18d48d60623c9839c048cc174b276ac695e0"


def canonical(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def validate_discovery(data: dict) -> None:
    """Check the append-only boundary before consulting mutable execution records."""
    prefix = data["tasks"][:272]
    previous = {f"B{i}": data["blocks"][f"B{i}"] for i in range(34)}
    old = {**data, "blocks": previous, "tasks": prefix}
    raw = (json.dumps(old, indent=2, ensure_ascii=False) + "\n").encode()
    if (
        canonical(prefix) != PREVIOUS_TASKS
        or canonical(previous) != PREVIOUS_BLOCKS
        or hashlib.sha256(raw).hexdigest() != PREVIOUS_PROGRAM
    ):
        raise ValueError("Changed historical register or evidence")
    for filename, expected in DISCOVERY.items():
        if hashlib.sha256((HERE / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed discovery source {filename}")
    fragment = json.loads((HERE / "libRSI-discovery-extension.json").read_bytes())
    if fragment["schema"] != data["schema"] or fragment["inventory_delta"] != {"DSC": 90}:
        raise ValueError("Incorrect discovery schema or inventory")
    for block, definition in fragment["blocks"].items():
        if data["blocks"][block] != definition:
            raise ValueError("Changed discovery block " + block)
    for supplied, current in zip(fragment["tasks"], data["tasks"][272:], strict=True):
        key = supplied["id"]
        for name in (
            "id",
            "block",
            "owner",
            "priority",
            "feature",
            "objective",
            "existing",
            "depends_on",
            "acceptance",
            "verify",
        ):
            if current.get(name) != supplied[name]:
                raise ValueError(f"Changed {name} for {key}")
        if current.get("integration_references") != supplied["changes"]:
            raise ValueError(f"Lost integration references for {key}")
        limits = current.get("limitations")
        if (
            not isinstance(limits, list)
            or limits[: len(supplied["limitations"])] != supplied["limitations"]
        ):
            raise ValueError(f"Changed limits for {key}")
        if current["status"] == "verified" and not current.get("execution"):
            raise ValueError(f"Missing execution evidence for {key}")
    audit = runpy.run_path(str(HERE / "discovery_evidence.py"))
    audit["validate_history"](data)
    if (HERE / "discovery/qualification.json").exists() or any(
        t["status"] == "verified" for t in data["tasks"][272:]
    ):
        audit["validate_evidence"](data)


def validate_register(data: dict) -> list[tuple[str, ...]]:
    if data.get("schema") != 2 or set(data["blocks"]) != {f"B{i}" for i in range(51)}:
        raise ValueError("Unexpected register schema or integration groups")
    revisions = {
        field: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
        for field, name in (
            ("release_check_sha256", "session-release.sha256"),
            ("session_check_sha256", "session-post.sha256"),
            ("verified_inputs_sha256", "session-final.sha256"),
        )
    }
    functions: dict[str, set[str]] = {}
    tasks = data["tasks"]
    identifiers = {item["id"] for item in tasks}
    expected = {
        f"{prefix}-{n:03d}" for prefix, total in INVENTORY.items() for n in range(1, total + 1)
    }
    if len(identifiers) != len(tasks) or identifiers != expected:
        raise ValueError("Missing, duplicate, or unrecognized work item")
    validate_addendum(data)
    validate_discovery(data)
    for t in tasks:
        if not all(
            t.get(k)
            for k in (
                "objective",
                "acceptance",
                "verify",
                "priority",
                "owner",
                "existing",
                "status",
            )
        ):
            raise ValueError("Incomplete register entry " + t["id"])
        if t["id"].startswith(("EXT-", "ADP-")) and t["status"] == "verified":
            expected_inputs = revisions
            if t["id"].startswith("ADP-"):
                expected_inputs = {
                    "verified_inputs_sha256": hashlib.sha256(
                        (HERE / "adaptive-final.sha256").read_bytes()
                    ).hexdigest()
                }
            nodes = re.findall(r"(tests/test_[a-z0-9_]+\.py)::(test_[a-z0-9_]+)", t["verify"])
            if not nodes or any(t.get(key) != value for key, value in expected_inputs.items()):
                raise ValueError("Missing test or mismatched input manifest for " + t["id"])
            for path, node in nodes:
                if path not in functions:
                    functions[path] = {
                        n.name
                        for n in ast.parse((ROOT / path).read_text()).body
                        if isinstance(n, ast.FunctionDef)
                    }
                if path not in t["evidence"] or node not in functions[path]:
                    raise ValueError("Unknown verification node for " + t["id"])
        if t["status"] not in {"verified", "validating", "inconclusive", "planned", "in progress"}:
            raise ValueError("Unknown status for " + t["id"])
        for path in (t["existing"], *t["changes"], *t["evidence"]):
            resolved = (ROOT / path).resolve()
            if not resolved.is_relative_to(ROOT) or not resolved.exists():
                raise ValueError(f"Invalid evidence or implementation path for {t['id']} ({path})")
    blocks = data["blocks"]
    if set(blocks) != {t["block"] for t in tasks}:
        raise ValueError("Every block must have tracked tasks")
    for task in tasks:
        if task["depends_on"] != blocks[task["block"]]["depends_on"]:
            raise ValueError("Inconsistent prerequisites for " + task["id"])
        if task["status"] == "verified" and not task["evidence"]:
            raise ValueError("Missing verification evidence for " + task["id"])
    graph: TopologicalSorter[str] = TopologicalSorter()
    for name, spec in blocks.items():
        deps = spec["depends_on"]
        if len(deps) != len(set(deps)) or not set(deps) <= blocks.keys():
            raise ValueError("Invalid dependency for " + name)
        graph.add(name, *deps)
    graph.prepare()
    waves = []
    while graph.is_active():
        ready = graph.get_ready()
        waves.append(ready)
        graph.done(*ready)
    return waves


def view(data: dict | None = None) -> str:
    if data is None:
        data = json.loads((HERE / "program.json").read_bytes())
    waves = validate_register(data)
    blocks, tasks = data["blocks"], data["tasks"]
    lines = [
        "# General computational improvement",
        "",
        "Generated by `python docs/implementation/render.py` from [program.json](program.json).",
        "The register has acceptance criteria, owners, dependencies, limitations and verification commands. Empty commit lists indicate working tree changes.",
        "See the [original verification notes](verification.md), [session qualification](session-verification.md) and [adaptive verification](adaptive-verification.md) for the tested revisions, scope and reproduction steps.",
        "The [session addendum](libRSI-implementation-addendum.md) and [32 supplied requirements](libRSI-extension.json) map to B17–B24. See [integrated session review](session-recheck.md) for integration evidence and known limits.",
        "Functional verification does not establish long-term performance. The original matched study was inconclusive about the benefit of recursion.",
        "",
        "Explore [362 work items](program.html) across 51 blocks, 127 prerequisites and 27 integration waves.",
        "The [discovery plan](libRSI-discovery-plan.md) adds [90 requirements](libRSI-discovery-extension.json) in B34–B50. See [discovery qualification](discovery-verification.md) for recorded measurements and scope.",
        "",
        "The inventory covers 197 specification items, 12 audit actions, 11 integrated demonstrations and 32 extension items across B17–B24. B25–B33 add 20 items for exploration, contextual recursion and offline comparisons.",
        "",
        f"Historical baseline `{data['baseline'][:12]}` with development through `{data['reconciled'][:12]}`.",
        "",
        " · ".join(
            f"{n} {state}" for state, n in sorted(Counter(t["status"] for t in tasks).items())
        ),
        "",
    ]
    effects = [t for t in tasks[272:] if t.get("experimental_outcome") or t.get("field_status")]
    if effects:
        lines.extend(
            [
                "## Study and field evidence",
                "",
                "| Item | Delivery | Effect | Field status |",
                "| --- | --- | --- | --- |",
            ]
        )
        for item in effects:
            lines.append(
                f"| {item['id']} | {item['status']} | {item.get('experimental_outcome', 'Unmeasured')} | {item.get('field_status', 'Unobserved')} |"
            )
        lines.append("")
    lines.extend(
        [
            "## Integration graph",
            "",
            "Each arrow is a prerequisite for integration. Teams can work against agreed interfaces in parallel. Final qualification uses the integrated implementations.",
            "",
            "```mermaid",
            "flowchart TD",
        ]
    )
    for name, spec in blocks.items():
        lines.append(f'    {name}["{name} · {spec["name"]}"]')
    for name, spec in blocks.items():
        for parent in spec["depends_on"]:
            lines.append(f"    {parent} --> {name}")
    lines.extend(["```", "", "| Wave | Parallel integration groups | Owners |", "|---|---|---|"])
    order: list[str] = []
    for index, ready in enumerate(waves, 1):
        owners = sorted({item["owner"] for item in tasks if item["block"] in ready})
        lines.append(f"| {index} | {', '.join(ready)} | {', '.join(owners)} |")
        order.extend(ready)
    lines.append("")
    for block in order:
        items = [t for t in tasks if t["block"] == block]
        lines.extend(
            [
                f"## {block} · {blocks[block]['name']}",
                "",
                "| Work | Objective | Owner | State |",
                "|---|---|---|---|",
            ]
        )
        for t in items:
            lines.append(f"| {t['id']} | {t['feature']} | {t['owner']} | {t['status']} |")
        references = list(dict.fromkeys(p for t in items for p in t["evidence"]))
        lines.extend(["", " · ".join(link(p) for p in references if p.endswith(".md")), ""])
        tests = [p for p in references if p.startswith("tests/")]
        lines.extend([" · ".join(link(p) for p in tests), ""])
        findings = list(dict.fromkeys(t["findings"] for t in items if t.get("findings")))
        if findings:
            lines.extend([*["- " + note for note in findings], ""])
    return "\n".join(lines)


if __name__ == "__main__":
    raw = (HERE / "program.json").read_bytes()
    program = json.loads(raw)
    markdown = view(program)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    dashboard = runpy.run_path(str(HERE / "dashboard.py"))["generate"]
    html = dashboard(program, version, hashlib.sha256(raw).hexdigest(), ROOT)
    for dest, content in ((HERE / "program.md", markdown), (HERE / "program.html", html)):
        if "--check" in sys.argv:
            if not dest.exists() or dest.read_bytes() != content.encode():
                raise SystemExit(f"Stale implementation view {dest.name}")
        else:
            dest.write_bytes(content.encode())
