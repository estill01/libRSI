"""Validate, query and render the operational integration program offline."""

import argparse
import ast
import json
import re
import subprocess
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DONE = {"checked", "measured"}
BLOB = "https://github.com/estill01/libRSI/blob/"
OPEN = {"active", "planned", "external", "inconclusive"}


def verify(ref):
    path, _, test = ref.partition("::")
    item = (REPO / path).resolve()
    if (
        not re.fullmatch(r"[\w./-]+", path)
        or item != REPO / path
        or Path(path).is_absolute()
        or not item.is_file()
    ):
        raise ValueError(f"Missing evidence {ref}")
    if not test:
        return None
    matches = [
        node.lineno
        for node in ast.parse(item.read_bytes()).body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == test
    ]
    if len(matches) != 1 or not test.startswith("test_"):
        raise ValueError(f"Missing or ambiguous top-level test {ref}")
    return matches[0]


def inventory(text, baseline):
    """Keep the original scope, evidence and links separate from later work."""
    pattern = r"^<a id=\"(k\d\d)\"></a>\n\n### (K\d\d) · ([^\n]+)\n\n(.*?)(?=\n\n<a id|\n\n## )"
    capabilities = {}
    for anchor, key, name, body in re.findall(pattern, text, re.M | re.S):
        what, how, view, evidence, followup, links = body.split("\n\n")
        if (
            key.lower() != anchor
            or key in capabilities
            or not what.startswith("**")
            or not view.startswith("**Observatory.** ")
            or not evidence.startswith("**Evidence.** ")
            or not followup.startswith("**Next step.** ")
        ):
            raise ValueError(f"Check capability fields for {key}")
        label, description = what[2:].split("** ", 1)
        sources = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", links)
        prefix = BLOB + baseline + "/"
        if not sources or any(not url.startswith(prefix) for _, url in sources):
            raise ValueError(f"Check pinned sources for {key}")
        capabilities[key] = dict(
            name=name,
            assessment=label,
            description=description,
            mechanics=how,
            observatory=view.split("** ", 1)[1],
            evidence=evidence.split("** ", 1)[1],
            next_step=followup.split("** ", 1)[1],
            sources=sources,
        )
    ids = re.findall(r"\[(DSC-\d{3})\]", text)
    if set(capabilities) != {f"K{i:02}" for i in range(1, 59)} or sorted(ids) != [
        f"DSC-{i:03}" for i in range(1, 91)
    ]:
        raise ValueError("Incomplete capability index or Discovery crosswalk")
    return capabilities


def current_routes(text, inventory):
    """Resolve one public operating path per pinned capability."""
    routes = {}
    for line in text.splitlines():
        if not line.startswith("| [K"):
            continue
        cells = line.strip("|").split("|")
        if len(cells) != 4:
            raise ValueError("Invalid current capability row")
        ident, target, inspect, boundary = (v.strip() for v in cells)
        id_link = re.fullmatch(r"\[(K\d\d)\]\(graph\.html#\1\)", ident)
        guide = re.fullmatch(r"\[([^\]]+)\]\(([\w./-]+\.md)\)", target)
        if not id_link or not guide or not inspect or not boundary:
            raise ValueError(f"Invalid current capability or guide {ident}")
        key = id_link[1]
        if key not in inventory or key in routes:
            raise ValueError(f"Unknown or duplicate current capability {key}")
        path = Path(guide[2])
        source = (HERE / path).resolve()
        if path.is_absolute() or not source.is_relative_to(REPO) or not source.is_file():
            raise ValueError(f"Missing or external guide for {key}")
        routes[key] = dict(
            title=guide[1],
            guide=source.relative_to(REPO).as_posix(),
            inspect=inspect,
            boundary=boundary,
        )
    if routes.keys() != inventory.keys():
        raise ValueError(f"Missing current capabilities {sorted(inventory.keys() - routes.keys())}")
    return routes


def load():
    data = json.loads((HERE / "register.json").read_text())
    if data["version"] != 1 or not re.fullmatch("[a-f0-9]{40}", data["baseline"]):
        raise ValueError("Check register version and baseline")
    capabilities = inventory((HERE / "capabilities.md").read_text(), data["baseline"])
    names = {key: entry["name"] for key, entry in capabilities.items()}
    sites = {}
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
            if ref not in sites:
                sites[ref] = verify(ref)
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
    routes = current_routes((HERE / "current.md").read_text(), capabilities)
    return dict(
        data,
        tasks=items,
        names=names,
        waves=waves,
        sites=sites,
        inventory=capabilities,
        current=routes,
    )


def check_baseline(data):
    """Verify pinned source locations with Git, without executing the archived code."""
    revision = data["baseline"]
    sites = {}
    for entry in data["inventory"].values():
        for _, url in entry["sources"]:
            path, sep, line = url.removeprefix(BLOB + revision + "/").partition("#L")
            sites.setdefault(path, []).append(int(line) if sep else None)
    for path, lines in sorted(sites.items()):
        content = subprocess.check_output(
            ["git", "cat-file", "blob", revision + ":" + path], cwd=REPO
        )
        count = len(content.splitlines())
        if any(n is not None and not 1 <= n <= count for n in lines):
            raise ValueError(f"Invalid line reference in {path}")
    print(f"{sum(map(len, sites.values()))} pinned references in {len(sites)} files at {revision}")


def portable_root(data):
    """Pin links in a detached download to the source revision that supplied them."""

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()

    files = {ref.partition("::")[0] for ref in data["sites"]}
    files.update(route["guide"] for route in data["current"].values())
    files.update(
        str((HERE / name).relative_to(REPO))
        for name in (
            "plan.py",
            "graph.in.html",
            "graph.css",
            "graph.js",
            "register.json",
            "capabilities.md",
            "current.md",
            "README.md",
        )
    )
    revision = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "--untracked-files=all", "--", *sorted(files)):
        raise SystemExit("Portable links need committed graph inputs and receipts")
    return BLOB + revision + "/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument(
        "--check-baseline",
        action="store_true",
        help="Verify the capability links against their original Git tree",
    )
    mode.add_argument("--ready", action="store_true")
    mode.add_argument("--impact", metavar="ID")
    mode.add_argument(
        "--capability", metavar="KNN", help="Print the baseline and current work as JSON"
    )
    mode.add_argument(
        "--portable",
        type=Path,
        metavar="OUTPUT",
        help="Write a new HTML file with evidence links pinned to HEAD",
    )
    args = parser.parse_args()
    data = load()
    del data["items"]
    if args.check_baseline:
        check_baseline(data)
        return
    if args.capability:
        key = args.capability.upper()
        if key not in data["inventory"]:
            parser.error("unknown capability")
        print(
            json.dumps(
                dict(
                    baseline=data["baseline"],
                    capability=key,
                    original=data["inventory"][key],
                    current=data["current"][key],
                    tasks=[t for t in data["tasks"].values() if key in t["capabilities"]],
                ),
                indent=2,
                ensure_ascii=False,
            )
        )
        return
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
    data["root"] = portable_root(data) if args.portable else "../../../"
    html = (
        (HERE / "graph.in.html")
        .read_text()
        .replace("/* style */", (HERE / "graph.css").read_text())
        .replace("/* program */", (HERE / "graph.js").read_text())
        .replace(
            "__PLAN__",
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )
    path = HERE / "graph.html"
    if args.portable:
        with args.portable.open("x", encoding="utf-8") as export:
            export.write(html)
    elif args.check:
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
