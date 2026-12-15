"""Resolve reviewed citations to observed test nodes. Local, read-only, no pytest imports."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
type Row = dict[str, Any]
type Index = dict[str, Row]


def planner() -> Any:
    spec = importlib.util.spec_from_file_location("plan", HERE / "plan.py")
    if not spec or not spec.loader:
        raise ImportError("Missing audit planner")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition: object, why: str) -> None:
    if not condition:
        raise ValueError(why)


def digest(name: str) -> str:
    file = ROOT / name.partition("#")[0]
    require(file.is_relative_to(ROOT) and file.resolve() == file, f"Bad path {name}")
    with file.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def historical(data: Row) -> tuple[Index, Index]:
    """Keep one complete report per selector and expose all earlier outcome counts."""
    old = data["historical"]
    reader = planner().checker("historical_cases")
    reports, results, hashes = reader._archives()
    require(reports == old["runs"], "Mismatched command, revision or report")
    groups: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for name, outcomes in results.items():
        for node, outcome in outcomes.items():
            groups[name, node.partition("[")[0]][node] = outcome
    runs: Index = {}
    tests: Index = {}
    for name, run in reports.items():
        require(run["command"] and (run.get("base") or run.get("revision")), name)
        require(digest(run["manifest"]) == run["inputs_sha256"], name)
        runs[name] = dict(run, receipt_sha256=digest(run["receipt"]), kind="historical")
    for ref, row in old["tests"].items():
        selector = reader.COLLECTOR if ref == reader.DEFINITION else ref
        require(selector == row.get("collected_as", ref), f"Unrecognized collector {ref}")
        timeline = {
            key: dict(Counter(groups[key, selector].values()))
            for key in reports
            if (key, selector) in groups
        }
        require(
            timeline == row["history"] and row["run"] == next(reversed(timeline), None),
            f"Missing or changed history for {ref}",
        )
        name = row["run"]
        if name is None:
            require(row["cases"] == 0 and row["outcome"] == "absent", f"Invented case {ref}")
            continue
        cases = groups[name, selector]
        require(
            cases
            and len(cases) == row["cases"]
            and set(cases.values()) == {row["outcome"]}
            and dict(Counter(cases.values())) == row["history"][name],
            f"Unobserved or mixed result {ref}",
        )
        expected = row.get("parameters")
        variants = {f"{selector}[{v}]" for v in expected} if expected else {selector}
        require(variants == cases.keys(), f"Unobserved variant {ref}")
        path = ref.partition("::")[0]
        match = "same" if digest(path) == hashes[name][path] else "changed"
        require(row["test_match"] == match, f"Changed test match {ref}")
        tests[ref] = dict(
            run=name,
            cases=cases,
            history=row["history"],
            test_sha256=hashes[name][path],
            test_match=row["test_match"],
        )
    return runs, tests


def installed(data: Row) -> tuple[Index, Index]:
    """Only accept the pinned, complete isolated reports checked by the planner."""
    plan = planner()
    record = plan.installed_record()
    require(record == data["installed"], "Different installed results")
    runs: Index = {}
    tests: Index = {}
    # Installations of the same named test remain distinct. Prefer this
    # candidate, then the latest observed run for a test absent from it.
    groups: dict[str, list[Row]] = defaultdict(list)
    for run in record["reports"]:
        path = run["receipt"]
        receipt = plan.read(ROOT / path)
        key = "installed/" + Path(path).stem
        require(key not in runs, "Repeated installed report")
        runs[key] = dict(
            kind="installed",
            receipt=path,
            receipt_sha256=run["sha256"],
            command=receipt["command"],
            runner="pytest.main",
            environment=receipt["environment"],
            started=run["started"],
            python=run["python"],
            revision=run["revision"],
            wheel_sha256=run["wheel"],
            archive_sha256=receipt.get("source", receipt.get("archive")),
            changed_inputs=run["changes"],
        )
        for ref, n in run["tests"].items():
            filename = ref.partition("::")[0]
            nodes = {node: "passed" for node in run["cases"] if node.partition("[")[0] == ref}
            require(len(nodes) == n, f"Wrong case count for {ref}")
            groups[ref].append(
                dict(
                    run=key,
                    cases=nodes,
                    test_sha256=receipt["inputs"][filename],
                    test_match="changed" if filename in run["changes"] else "same",
                )
            )
    for ref, observations in groups.items():
        observations.sort(
            key=lambda obs: (
                runs[obs["run"]]["revision"] == record["candidate"],
                runs[obs["run"]]["started"],
            ),
            reverse=True,
        )
        tests[ref] = dict(observations[0], earlier_builds=observations[1:])
    return runs, tests


def reconcile(data: Row) -> Row:
    hruns, old = historical(data)
    iruns, current = installed(data)
    items: Index = {}
    for key, row in data["items"].items():
        refs = row["tests"]
        refs_old = [r for r in refs if r in old]
        refs_new = [r for r in refs if r in current]
        require(
            any(
                set(table[ref]["cases"].values()) == {"passed"}
                for table in (old, current)
                for ref in refs
                if ref in table
            ),
            f"No cited passing execution for {key}",
        )
        on_candidate = [
            ref
            for ref in refs_new
            if iruns[current[ref]["run"]]["revision"] == data["installed"]["candidate"]
        ]
        groups = dict(
            candidate=on_candidate,
            prior_installed_only=[r for r in refs_new if r not in on_candidate],
            historical_only=[r for r in refs_old if r not in current],
            absent=[r for r in refs if r not in old and r not in current],
        )
        require(
            {k: len(v) for k, v in groups.items()} == data["records"].get(key)
            and len(set(refs)) == len(refs),
            f"Inconsistent citation counts for {key}",
        )
        items[key] = dict(historical=refs_old, installed=refs_new, **groups)
    require(items.keys() == data["records"].keys(), "Unexpected citation counts")

    def count(ids: list[str]) -> Row:
        rows = [items[k] for k in ids]
        return dict(
            criteria=len(rows),
            historical=sum(bool(r["historical"]) for r in rows),
            installed=sum(bool(r["installed"]) for r in rows),
            both=sum(bool(r["installed"] and r["historical"]) for r in rows),
            all_citations_observed=sum(not r["absent"] for r in rows),
            candidate=sum(bool(r["candidate"]) for r in rows),
            all_on_candidate=sum(
                len(items[k]["candidate"]) == len(data["items"][k]["tests"]) for k in ids
            ),
        )

    return dict(
        summary=dict(
            **count(list(items)),
            original_module=count(data["tasks"]["A-02"]["links"]),
            cited_functions=len(data["historical"]["tests"]),
            observed_functions=len(
                (old.keys() | current.keys()) & data["historical"]["tests"].keys()
            ),
            historical_reports=len(data["historical"]["runs"]),
            installed_reports=len(iruns),
        ),
        items=items,
        runs=hruns | iruns,
        installed=current,
        historical=old,
    )


def trace(data: Row, index: Row, key: str) -> Row:
    row = data["items"][key]
    item = index["items"][key]
    refs = row["tests"]
    runs: Index = {}
    tests: Index = {}
    for ref in refs:
        result = tests[ref] = dict(line=data["lines"][ref], static_sites=data["sites"][ref])
        for kind in ("historical", "installed"):
            if ref in item[kind]:
                selected = result[kind] = index[kind][ref]
                name = selected["run"]
                runs[name] = index["runs"][name]
                for other in selected.get("earlier_builds", ()):
                    runs[other["run"]] = index["runs"][other["run"]]
                for earlier, counts in selected.get("history", {}).items():
                    if set(counts) - {"passed"}:
                        runs[earlier] = index["runs"][earlier]
    work = {}
    for k, task in data["tasks"].items():
        if key in task["links"]:
            studies = {r: digest(r) for r in task["refs"] if "/evidence/" in r or r.endswith(".md")}
            work[k] = dict(
                title=task["title"],
                state=task["state"],
                effect=task["effect"],
                limit=task["limit"],
                documents=studies,
            )
    return dict(
        criterion=row,
        citations=item,
        tests=tests,
        runs=runs,
        historical_sources=data["historical"]["items"][key]["sources"],
        work=work,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    select = parser.add_mutually_exclusive_group()
    select.add_argument(
        "--id", help="Evidence for a single original, Exchange or transfer criterion"
    )
    select.add_argument("--all", action="store_true", help="Include the joined execution index")
    args = parser.parse_args()
    data = planner().compile_plan(complete=True)
    if args.id is not None and args.id not in data["items"]:
        parser.error(f"Unknown criterion {args.id!r}")
    result = reconcile(data)
    if args.id:
        result = trace(data, result, args.id)
    elif not args.all:
        result = result["summary"]
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
