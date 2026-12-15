"""Build and query the dependency graph. Uses only the Python standard library."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
from functools import cache
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CLOSED = {"checked", "measured"}
OPEN = {"planned", "active", "external"}


def local(path: str) -> Path:
    item = (REPO / path).resolve()
    if not item.is_relative_to(REPO) or not item.is_file():
        raise ValueError(f"Unknown evidence {path}")
    return item


@cache
def locations(path: Path) -> dict[str, int]:
    return {
        fn.name: fn.lineno
        for fn in ast.walk(ast.parse(path.read_bytes()))
        if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def load() -> tuple[dict, dict[str, dict], list[list[str]]]:
    plan = json.loads((HERE / "register.json").read_text())
    if plan["schema"] != 1 or not plan["items"]:
        raise ValueError("Unsupported or empty register")
    for path, expected in plan["predecessors"].items():
        if hashlib.sha256(local(path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed predecessor {path}")
    rows = {}
    for task in plan["items"]:
        key = task["id"]
        if key in rows or not re.fullmatch("[A-Z]+-[0-9]+", key):
            raise ValueError(f"Invalid or duplicate task {key}")
        if task["status"] not in CLOSED | OPEN:
            raise ValueError(f"Unknown status for {key}")
        for field in ("title", "owner", "acceptance", "verify", "limit"):
            if not task[field].strip() or any(c in task[field] for c in ("|", '"', "\n")):
                raise ValueError(f"Invalid {key}.{field}")
        refs = task["evidence"]
        if task["status"] in CLOSED and not refs:
            raise ValueError(f"Missing evidence for {key}")
        for ref in refs:
            path, _, name = ref.partition("::")
            file = local(path)
            if name and name not in locations(file):
                raise ValueError(f"Unresolved check {ref}")
        rows[key] = task
    dependencies: dict[str, list[str]] = {}
    for key, task in rows.items():
        parents = task["depends_on"]
        if len(parents) != len(set(parents)) or set(parents) - rows.keys():
            raise ValueError(f"Repeated or unknown dependency on {key}")
        if task["status"] in CLOSED and any(rows[p]["status"] in OPEN for p in parents):
            raise ValueError(f"Cannot close {key} before its dependencies")
        dependencies[key] = parents
    return plan, rows, steps(dependencies)


def steps(dependencies: dict[str, list[str]]) -> list[list[str]]:
    graph: TopologicalSorter[str] = TopologicalSorter(dependencies)
    graph.prepare()
    waves = []
    while graph.is_active():
        wave = sorted(graph.get_ready())
        waves.append(wave)
        graph.done(*wave)
    return waves


def remaining(rows: dict[str, dict], targets: list[str]) -> list[list[str]]:
    """Recompute the earliest parallel steps after removing completed work."""
    pending = targets.copy()
    needed: dict[str, list[str]] = {}
    while pending:
        key = pending.pop()
        if key in needed or rows[key]["status"] in CLOSED:
            continue
        parents = rows[key]["depends_on"]
        needed[key] = [p for p in parents if rows[p]["status"] in OPEN]
        pending.extend(needed[key])
    return steps(needed)


def ready(rows: dict[str, dict]) -> list[str]:
    return sorted(
        key
        for key, task in rows.items()
        if task["status"] in OPEN - {"external"}
        and all(rows[p]["status"] in CLOSED for p in task["depends_on"])
    )


def markdown(plan: dict, rows: dict[str, dict], waves: list[list[str]]) -> str:
    edges = sum(len(row["depends_on"]) for row in rows.values())
    lines = [
        "# " + plan["title"],
        "",
        plan["objective"],
        "",
        f"**{len(rows)} tasks · {edges} dependencies · {len(waves)} waves**",
        "",
        "Edit [register.json](register.json) and run `python plan.py` in this directory. "
        "Use `--check` to validate the graph, referenced evidence and generated view. "
        "Use `--ready` for unblocked work, `--remaining ID` for unfinished steps or `--impact ID` for dependent tasks.",
        "",
        "[Interactive graph](graph.html) · [Scope and verification](method.md) · [Graph tool](plan.py)",
        "",
        "[Maintenance decision](assessment.md) · [Installed build](installation.md) · "
        "[Browser checks and screenshots](browser-notes.md) · [Seven-minute tour](../../observatory.md#give-a-seven-minute-tour)",
        "",
        "## Parallel work",
        "",
        "Tasks in a wave have no dependencies on each other. Start any task once its own "
        "parents clear. A checked item has focused behavioral evidence. A measured item has an "
        "experiment, including inconclusive and unfavorable results. External items require "
        "additional inputs or independent observations.",
        "",
        "**Frontier** " + (", ".join(ready(rows)) or "No local tasks ready"),
        "",
        "```mermaid",
        "flowchart TD",
    ]
    for wave in waves:
        for key in wave:
            title = rows[key]["title"]
            lines.append(f'    {key}["{key} · {title}"]')
            lines.extend(f"    {p} --> {key}" for p in rows[key]["depends_on"])
    lines.extend(["```", "", "Wave | Work | Owner | Needs | Status", "--- | --- | --- | --- | ---"])
    for number, wave in enumerate(waves, 1):
        for key in wave:
            item = rows[key]
            parents = ", ".join(item["depends_on"]) or "–"
            lines.append(
                f"{number} | [{key}](#{key.lower()}) {item['title']} | {item['owner']} "
                f"| {parents} | {item['status']}"
            )
    lines.extend(["", "## Acceptance and limits", ""])
    for wave in waves:
        for key in wave:
            task = rows[key]
            lines.extend(
                [
                    f"### {key}",
                    "",
                    task["acceptance"],
                    "",
                    "**Verification** · " + task["verify"],
                    "",
                    task["limit"],
                    "",
                ]
            )
            for evidence in task["evidence"]:
                path, _, name = evidence.partition("::")
                label = name or Path(path).name
                lines.append(f"- [`{label}`]({os.path.relpath(local(path), HERE)})")
            if task["evidence"]:
                lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--ready", action="store_true")
    mode.add_argument("--json", action="store_true")
    mode.add_argument("--impact", metavar="ID")
    mode.add_argument(
        "--remaining",
        nargs="*",
        metavar="ID",
        help="List unfinished work in parallel steps for one or more goals. Defaults to all tasks.",
    )
    args = parser.parse_args()
    plan, rows, waves = load()
    target = HERE / "README.md"
    chart = HERE / "graph.html"
    data = json.dumps(
        {
            "title": plan["title"],
            "objective": plan["objective"],
            "ready": ready(rows),
            "lines": {
                ref: locations(local(path))[name]
                for task in rows.values()
                for ref in task["evidence"]
                for path, _, name in [ref.partition("::")]
                if name
            },
            "waves": waves,
            "remaining": {
                key: remaining(rows, [key]) for key in rows if rows[key]["status"] in OPEN
            },
            "items": rows,
        },
        sort_keys=True,
    ).replace("<", "\\u003c")
    graph = (HERE / "view.html.in").read_text().replace("__DATA__", data)
    if args.ready:
        for key in ready(rows):
            print(key, rows[key]["owner"], rows[key]["status"], rows[key]["title"], sep="\t")
    elif args.remaining is not None:
        targets = args.remaining or list(rows)
        if missing := sorted(set(targets) - rows.keys()):
            parser.error(f"Unknown task(s) {', '.join(missing)}")
        for number, group in enumerate(remaining(rows, targets), start=1):
            for key in group:
                task = rows[key]
                waiting = [p for p in task["depends_on"] if rows[p]["status"] in OPEN]
                print(
                    number,
                    key,
                    task["owner"],
                    task["status"],
                    ",".join(waiting) or "-",
                    task["title"],
                    sep="\t",
                )
    elif args.impact is not None:
        if args.impact not in rows:
            parser.error("Unknown task")
        affected = {args.impact}
        for wave in waves:
            for key in wave:
                if affected.intersection(rows[key]["depends_on"]):
                    affected.add(key)
                    print(key, rows[key]["title"], sep="\t")
    elif args.json:
        print(json.dumps({"ready": ready(rows), "waves": waves, "items": rows}, sort_keys=True))
    elif args.check:
        if target.read_text() != markdown(plan, rows, waves) or chart.read_text() != graph:
            raise SystemExit("Refresh the graph with python plan.py")
        print(f"Checked {len(rows)} items in {len(waves)} dependency waves.")
    else:
        target.write_text(markdown(plan, rows, waves))
        chart.write_text(graph)


if __name__ == "__main__":
    main()
