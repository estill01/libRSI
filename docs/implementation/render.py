"""Regenerate the implementation view from the work and evidence register."""

import ast
import hashlib
import json
import re
import sys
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


def view() -> str:
    data = json.loads((HERE / "program.json").read_text())
    if data.get("schema") != 2 or set(data["blocks"]) != {f"B{i}" for i in range(34)}:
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
    lines = [
        "# General computational improvement",
        "",
        "Generated by `python docs/implementation/render.py` from [program.json](program.json).",
        "The register has acceptance criteria, owners, dependencies, limitations and verification commands. Empty commit lists indicate working tree changes.",
        "See the [original verification notes](verification.md), [session qualification](session-verification.md) and [adaptive verification](adaptive-verification.md) for the tested revisions, scope and reproduction steps.",
        "The [session addendum](libRSI-implementation-addendum.md) and [32 supplied requirements](libRSI-extension.json) map to B17–B24. See [current qualification](session-recheck.md) for integration evidence and known limits.",
        "Functional verification does not establish long-term performance. The original matched study was inconclusive about the benefit of recursion.",
        "",
        "The inventory covers 197 specification items, 12 audit actions, 11 integrated demonstrations and 32 extension items across B17–B24. B25–B33 add 20 items for exploration, contextual recursion and offline comparisons.",
        "",
        f"Baseline `{data['baseline'][:12]}` with development through `{data['reconciled'][:12]}`.",
        "",
        " · ".join(
            f"{n} {state}" for state, n in sorted(Counter(t["status"] for t in tasks).items())
        ),
        "",
    ]
    blocks = data["blocks"]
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
    graph = TopologicalSorter()
    for name, spec in blocks.items():
        if not set(spec["depends_on"]) <= blocks.keys():
            raise ValueError("Unknown dependency for " + name)
        graph.add(name, *spec["depends_on"])
        lines.append(f'    {name}["{name} · {spec["name"]}"]')
    for name, spec in blocks.items():
        for parent in spec["depends_on"]:
            lines.append(f"    {parent} --> {name}")
    graph.prepare()
    lines.extend(["```", "", "| Wave | Parallel integration groups | Owners |", "|---|---|---|"])
    order = []
    index = 1
    while graph.is_active():
        ready = graph.get_ready()
        owners = sorted({item["owner"] for item in tasks if item["block"] in ready})
        lines.append(f"| {index} | {', '.join(ready)} | {', '.join(owners)} |")
        index += 1
        order.extend(ready)
        graph.done(*ready)
    lines.append("")
    if set(blocks) != {t["block"] for t in tasks}:
        raise ValueError("Every block must have tracked tasks")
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
            if t["depends_on"] != blocks[block]["depends_on"]:
                raise ValueError("Inconsistent prerequisites for " + t["id"])
            if t["status"] == "verified" and not t["evidence"]:
                raise ValueError("Missing verification evidence for " + t["id"])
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
    dest = HERE / "program.md"
    if "--check" in sys.argv:
        if dest.read_text() != view():
            raise SystemExit("Stale implementation view")
    else:
        dest.write_text(view())
