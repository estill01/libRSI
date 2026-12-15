"""Validate, query and render the operational integration program offline."""

import argparse
import ast
import json
import re
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DONE = {"checked", "measured"}
OPEN = {"active", "planned", "external", "inconclusive"}


def verify(ref):
    path, _, test = ref.partition("::")
    item = (REPO / path).resolve()
    if not item.is_relative_to(REPO) or not item.is_file():
        raise ValueError(f"Missing evidence {ref}")
    if test:
        names = {
            node.name
            for node in ast.walk(ast.parse(item.read_bytes()))
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        if test not in names or not test.startswith("test_"):
            raise ValueError(f"Missing test {ref}")


def load():
    data = json.loads((HERE / "register.json").read_text())
    text = (HERE / "capabilities.md").read_text()
    names = dict(re.findall(r"^### (K\d\d) · (.+)$", text, re.M))
    if (
        data["version"] != 1
        or len(names) != 58
        or any(f'id="{n.lower()}"' not in text for n in names)
        or len(set(re.findall(r"\[(DSC-\d{3})\]", text))) != 90
    ):
        raise ValueError("Incomplete capability index")
    items = {}
    for row in data["items"]:
        key = row["id"]
        if key in items or not re.fullmatch(r"[A-Z][1-9]\d*", key) or key[0] not in data["lanes"]:
            raise ValueError(f"Invalid or duplicate task {key}")
        for attr in ("title", "acceptance", "verify", "effect"):
            if not row[attr].strip():
                raise ValueError(f"Empty {key}.{attr}")
        for attr in ("needs", "capabilities", "evidence"):
            if len(set(row[attr])) != len(row[attr]):
                raise ValueError(f"Duplicate {key}.{attr}")
        if row["state"] not in DONE | OPEN or (row["state"] in DONE and not row["evidence"]):
            raise ValueError(f"Unsupported state or missing receipts for {key}")
        for ref in row["evidence"]:
            verify(ref)
        items[key] = row
    if {k for r in items.values() for k in r["capabilities"]} != names.keys():
        raise ValueError("Capability coverage changed")
    for key, row in items.items():
        if set(row["needs"]) - items.keys():
            raise ValueError(f"Unknown predecessor of {key}")
        waiting = [p for p in row["needs"] if items[p]["state"] not in DONE]
        if row["state"] in DONE and waiting:
            raise ValueError(f"Premature completion of {key} before {waiting}")
        row["waiting"] = waiting
        row["ready"] = row["state"] in {"planned", "active"} and not waiting
    graph = TopologicalSorter({k: r["needs"] for k, r in items.items()})
    graph.prepare()
    waves = []
    while graph:
        wave = sorted(graph.get_ready())
        waves.append(wave)
        graph.done(*wave)
    return dict(data, tasks=items, names=names, waves=waves)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--ready", action="store_true")
    parser.add_argument("--impact", metavar="ID")
    args = parser.parse_args()
    data = load()
    del data["items"]
    if args.impact and args.impact not in data["tasks"]:
        parser.error("unknown task")
    if args.ready or args.impact:
        impacted = {args.impact}
        for wave in data["waves"]:
            for k in wave:
                row = data["tasks"][k]
                if (args.ready and row["ready"]) or (
                    args.impact and impacted.intersection(row["needs"])
                ):
                    impacted.add(k)
                    print(k, row["title"])
        return
    html = (
        (HERE / "graph.in.html")
        .read_text()
        .replace(
            "__PLAN__",
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )
    path = HERE / "graph.html"
    if args.check:
        if not path.is_file() or html != path.read_text():
            raise SystemExit("Regenerate the offline graph using plan.py")
    else:
        path.write_text(html)
    print(
        len(data["tasks"]),
        "tasks,",
        len(data["waves"]),
        "waves,",
        sum(r["ready"] for r in data["tasks"].values()),
        "ready",
    )


if __name__ == "__main__":
    main()
