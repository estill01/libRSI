"""Build the public evidence map and work graph. No project imports, network or test discovery."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import json
import re
from collections import Counter
from functools import cache
from graphlib import TopologicalSorter
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = HERE.parent
# The recorded status is part of the input, never an assertion about the present tree.
PINS = {
    "program.json": "306865346a3d6a7c4974c28232252e8a99f3ca3e94316e9404fd214a9e67bb42",
    "exchange/register.json": "edab9449223da67a73080dc04dc01dcf316a1366fccf52c2e90f08b321cc4db3",
    "transfer/register.json": "53f356b0ab0ddeefeb6d396cbf9496a54d01e499adc61856d9d24b3290330d7d",
    "exchange/evidence/traceability.json.gz": "73affc30a5cbb1f21c1e29b18a67e0a2929add23df6299415f7649ce491aa1c2",
}
INSPECTED = {"covered", "partial", "gap", "inconclusive", "external"}
FINISHED = {"reviewed", "checked", "measured"}
OPEN = {"planned", "active", "implemented", "external"}
LEVELS = {"untested", "not applicable", "mixed", "inconclusive", "adverse", "benefit"}
type Row = dict[str, Any]
type Index = dict[str, Row]


def check(value: object, note: str) -> None:
    if not value:
        raise ValueError(note)


def unique(pairs: list[tuple[str, Any]]) -> Row:
    row = dict(pairs)
    check(len(pairs) == len(row), "Duplicate key in audit input")
    return row


def read(file: Path) -> Row:
    return json.loads(file.read_bytes(), object_pairs_hook=unique)


def pinned(name: str) -> Row:
    data = (PRIOR / name).read_bytes()
    check(hashlib.sha256(data).hexdigest() == PINS[name], f"Changed predecessor {name}")
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def source(path: str) -> Path:
    file = ROOT / path
    check(
        file.is_file() and file.is_relative_to(ROOT) and file.resolve() == file,
        f"Unknown evidence path {path}",
    )
    return file


def _projection(tree: ast.Module) -> ast.FunctionDef | None:
    """Follow the one reviewed SQLite move in 0004ac2, without importing the runtime.

    The archived citations refer to the concrete store. Accept its original
    declaration or the single direct base it moved to. Never search all classes
    for a matching method or guess a resolution order.
    """

    # Use the audit scanner's rule for duplicate, imported and shadowed names.
    bindings = checker("assertion_sites")._symbols
    module = bindings(tree.body)
    store = module.get("SQLiteRuntimeStore")
    if not isinstance(store, ast.ClassDef):
        return None
    namespace = bindings(store.body)
    if "_check_projections" not in namespace:
        parent = module.get("_RuntimeReader")
        if (
            not isinstance(parent, ast.ClassDef)
            or parent.lineno >= store.lineno
            or store.keywords
            or len(store.bases) != 1
            or not isinstance(store.bases[0], ast.Name)
            or store.bases[0].id != parent.name
        ):
            return None
        namespace = bindings(parent.body)
    method = namespace.get("_check_projections")
    return method if isinstance(method, ast.FunctionDef) else None


def declarations(path: str, data: bytes) -> dict[str, ast.AST]:
    """Resolve declaration sites in one file, including the reviewed SQLite move."""
    tree = ast.parse(data, filename=path)
    entries: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            entries[node.name] = node
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                        entries[node.name + "." + child.name] = child
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    entries[target.id] = node
    if path == "src/librsi/runtime/sqlite.py":
        ref = "SQLiteRuntimeStore._check_projections"
        entries.pop(ref, None)
        if method := _projection(tree):
            entries[ref] = method
    return entries


@cache
def symbols(path: str) -> dict[str, ast.AST]:
    return declarations(path, source(path).read_bytes())


def resolve(ref: str, *, test: bool = False) -> int:
    path, _, name = ref.partition("::")
    source(path)
    name = name.replace("::", ".")
    if test:
        check(
            path.startswith("tests/")
            and path.endswith(".py")
            and name.rsplit(".", 1)[-1].startswith("test_"),
            f"Expected a named pytest case, got {ref}",
        )
    if not name:
        return 0
    check(path.endswith(".py"), f"Expected a Python reference for {ref}")
    node = symbols(path).get(name)
    if node is None:
        raise ValueError(f"Missing declaration for {ref}")
    if test:
        check(isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef), f"Not a test {ref}")
    return getattr(node, "lineno", 0)


def history() -> tuple[Index, Index]:
    program = pinned("program.json")
    trace = pinned("exchange/evidence/traceability.json.gz")["items"]
    items: Index = {}
    blocks = {
        key: {"title": row["name"], "needs": row["depends_on"], "members": []}
        for key, row in program["blocks"].items()
    }
    for row in program["tasks"]:
        key, block = row["id"], row["block"]
        original = trace[key]
        check(key not in items and row["acceptance"] == original["acceptance"], key)
        check(row["depends_on"] == blocks[block]["needs"], f"Changed block dependencies {key}")
        blocks[block]["members"].append(key)
        items[key] = dict(
            id=key,
            series="Original",
            title=row["feature"],
            block=block,
            acceptance=row["acceptance"],
            prior=row["status"],
            needs=row["depends_on"],
            evidence=original["evidence_class"],
            previous=row["verify"],
        )
    check(len(items) == 362 and set(items) == set(trace) and len(blocks) == 51, "Program coverage")
    check(sum(r["evidence"] == "S" for r in items.values()) == 196, "Wrong module-level cohort")
    for section, size in (("exchange", 12), ("transfer", 20)):
        rows = pinned(section + "/register.json")["items"]
        check(len(rows) == size, f"Unexpected {section} inventory")
        for row in rows:
            key = row["id"]
            check(key not in items, f"Duplicate {key}")
            items[key] = dict(
                id=key,
                series=section.capitalize(),
                title=row["title"],
                block="",
                acceptance=row["acceptance"],
                prior=row["status"],
                needs=row["depends_on"],
                evidence="X" if section == "exchange" else "T",
                previous=row["limit"],
            )
    waves({k: v["needs"] for k, v in blocks.items()})
    waves({k: v["needs"] for k, v in items.items() if not v["block"]})
    return items, blocks


def review(items: Index, files: list[Path]) -> dict[str, int]:
    lines = {}
    for file in files:
        for key, value in read(file).items():
            check(key in items and "verdict" not in items[key], f"Unknown or repeated {key}")
            check(
                set(value) == {"source", "tests", "verdict", "finding", "gap"}
                and value["verdict"] in INSPECTED
                and value["finding"].strip()
                and (value["verdict"] == "covered" or value["gap"].strip()),
                f"Missing judgment for {key}",
            )
            for field in ("source", "tests"):
                refs = value[field]
                check(
                    isinstance(refs, list) and len(refs) == len(set(refs)), f"Check {key}.{field}"
                )
                if not refs and value["verdict"] == "covered":
                    raise ValueError(f"Full coverage needs source and a named check for {key}")
                for ref in refs:
                    lines[ref] = resolve(ref, test=field == "tests")
            items[key].update(value)
    return lines


def waves(graph: dict[str, list[str]]) -> list[list[str]]:
    for key, parents in graph.items():
        check(
            len(parents) == len(set(parents)) and not set(parents) - graph.keys(),
            f"Edges for {key}",
        )
    queue = TopologicalSorter(graph)
    queue.prepare()
    result = []
    while queue.is_active():
        wave = sorted(queue.get_ready())
        result.append(wave)
        queue.done(*wave)
    return result


def remaining(tasks: Index, targets: list[str]) -> list[list[str]]:
    todo = targets.copy()
    work = {}
    while todo:
        key = todo.pop()
        if tasks[key]["state"] in FINISHED or key in work:
            continue
        work[key] = [p for p in tasks[key]["needs"] if tasks[p]["state"] not in FINISHED]
        todo.extend(work[key])
    return waves(work)


def frontier(tasks: Index) -> dict[str, list[str]]:
    """Partition only the first pending wave by who can supply its inputs."""
    schedule = remaining(tasks, list(tasks))
    first = schedule[0] if schedule else []
    return {
        "ready": [k for k in first if tasks[k]["state"] != "external"],
        "awaiting": [k for k in first if tasks[k]["state"] == "external"],
    }


def checker(name: str) -> Any:
    """Load a sibling by path for isolated CLI and standalone importlib callers."""
    spec = spec_from_file_location(name, HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"Missing audit checker {name}")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def historical_records(items: Index) -> Row:
    return checker("historical_cases").inspect(items)


def installed_record() -> Row:
    """Keep each selection attached to the exact build it exercised."""
    build = checker("candidate")
    candidate = build.reviewed()
    path = HERE / "evidence/focused-267148e.json"
    observation: Row = checker("observe").read_report(
        ROOT,
        path,
        pin="3bbddcf617c783d5e6e4390fe40f0047f3a64220be3ea9f98088d0db509b55a3",
        revision=candidate["revision"],
        wheel=candidate["artifacts"][build.WHEEL],
    )
    check(read(path)["source"] == candidate["archive"], "different observation source")
    transfer: Row = checker("transfer_observe").read_report(
        ROOT,
        HERE / "evidence/transfer-checks-267148e.json",
        pin="4da3c1131c6dde9a30e4ef9df6d330707b78f372d91129b35d30fd0064390aa4",
    )
    ranking: Row = checker("ranking_observe").read_report(
        ROOT,
        HERE / "evidence/ranking-c5d2660.json",
        pin="0cbd422b377d6d4ebda5b35659401df74cade55091af4370ff7ca68378d3edf4",
    )
    routing: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-deea5f9.json",
        pin="a01aa9315e32897d32b069219dd26892be671fbb74f271b1e02715cd8f8802dd",
        target=build.ROUTING,
        selection=HERE / "routing-selection.json",
    )
    followup: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-bab6fae.json",
        pin="a45d94afe488e0ad469615dfd96d079dcd25723195ed0159aac87b7bcc27ea02",
        target=build.FOLLOWUP,
        selection=HERE / "followup-selection.json",
    )
    pricing: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-3239f26.json",
        pin="26edfd5a2175b5ab63b4159eae8556b66a8bdc3c62e27dca0ec8ca878637b31a",
        target=build.ACCOUNTING,
        selection=HERE / "price-selection.json",
    )
    authority: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-eabcdef.json",
        pin="cc0d2597f06fd6783b96cc0d821a22becbce9c2f4ac7130f625fccbfde8a8256",
        target=build.AUTHORITY,
        selection=HERE / "authority-selection.json",
    )
    pilot: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-61d6206.json",
        pin="25f336583c8d12ab08f2853b0531d164b2b61fefce082cc659e4e85de76fd13e",
        target=build.PILOT,
        selection=HERE / "pilot-selection.json",
    )
    consumer: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-2eea04e.json",
        pin="eae3ec074b284cd5e49b9a4aedbc843f3f5767a633e882dea8662a6a8b54ee40",
        target=build.CONSUMER,
        selection=HERE / "consumer-selection.json",
    )
    lifecycle: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/lifecycle-2eea04e.json",
        pin="e8a662771d8ea183131d4b966e97907119f2c931fe762c53d0f9e0247b38928c",
        target=build.CONSUMER,
        selection=HERE / "lifecycle-selection.json",
    )
    activation: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/installed-b28c087.json",
        pin="61074c696907af8f037a641b873457521a10060d909d04e12f61537284d93e18",
        target=build.LATEST,
        selection=HERE / "activation-selection.json",
    )
    repeated: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/lifecycle-b28c087.json",
        pin="73804da12b1bc694bdcb3516d8128ba1a76bcc962230db0b64b01ce0ee11dd33",
        target=build.LATEST,
        selection=HERE / "lifecycle-selection.json",
    )
    contracts: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/contracts-b28c087.json",
        pin="7c2f578e4aafe77b60398299a28f6730abca4f8ddd40a1064c235fc8755dfa32",
        target=build.LATEST,
        selection=HERE / "contracts-selection.json",
    )
    operations: Row = checker("wheel_checks").read_report(
        ROOT,
        HERE / "evidence/operations-b28c087.json",
        pin="56f56505302556571c58c8e4cac6d16f493c754b0ed49fefec29e24fa3bb6476",
        target=build.LATEST,
        selection=HERE / "operations-selection.json",
    )
    reports = [
        observation,
        transfer,
        ranking,
        routing,
        followup,
        pricing,
        authority,
        pilot,
        consumer,
        lifecycle,
        activation,
        repeated,
        contracts,
        operations,
    ]
    check(
        all(observation[k] == transfer[k] for k in ("revision", "wheel", "python")),
        "different installed build",
    )
    check(
        all(consumer[k] == lifecycle[k] for k in ("revision", "wheel", "python")),
        "different lifecycle build",
    )
    check(lifecycle["cases"] == repeated["cases"], "different lifecycle cases")
    return combine_reports(activation["revision"], reports)


def combine_reports(candidate: str, reports: list[Row]) -> Row:
    """Count each function once per build while retaining its individual executions."""
    seen: set[tuple[str, str]] = set()
    builds: dict[str, str] = {}
    tests: Counter[str] = Counter()
    for run in reports:
        revision = run["revision"]
        check(builds.setdefault(revision, run["wheel"]) == run["wheel"], "mixed installation")
        counts = Counter(node.partition("[")[0] for node in run["cases"])
        check(
            len(run["cases"]) == len(set(run["cases"])) and counts == run["tests"],
            "different installed cases",
        )
        for name in counts:
            check((revision, name) not in seen, "repeated observation of one build")
            seen.add((revision, name))
        tests.update(counts)
    check(candidate in builds, "missing candidate observation")
    return dict(
        candidate=candidate,
        reports=reports,
        changes=sorted({name for run in reports for name in run["changes"]}),
        cases=[node for run in reports for node in run["cases"]],
        tests=dict(tests),
    )


def installed_cases(data: Row, key: str) -> Row:
    """Select only citations with an exact observed test function."""
    row = data["tasks"].get(key) or data["items"][key]
    record = data["installed"]
    cases = {
        ref: list(dict.fromkeys(node for node in record["cases"] if node.partition("[")[0] == ref))
        for ref in row.get("tests", row.get("refs", []))
        if ref in record["tests"]
    }
    matches = [
        {
            **{
                k: run[k]
                for k in ("receipt", "sha256", "started", "changes", "revision", "wheel", "python")
            },
            "tests": [key for key in cases if key in run["tests"]],
            "cases": [node for node in run["cases"] if node.partition("[")[0] in cases],
        }
        for run in record["reports"]
        if run["tests"].keys() & cases.keys()
    ]
    return {"cases": cases, "reports": matches}


def citation_counts(items: Index, installed: Row, historical: Row) -> Index:
    """Place a citation once, preferring the candidate to earlier observations."""
    candidate = {
        ref
        for run in installed["reports"]
        if run["revision"] == installed["candidate"]
        for ref in run["tests"]
    }
    any_build = set(installed["tests"])
    archived = {ref for ref, row in historical["tests"].items() if row["run"]}
    counts = {}
    for key, row in items.items():
        refs = set(row.get("tests", ()))
        counts[key] = dict(
            candidate=len(refs & candidate),
            prior_installed_only=len((refs & any_build) - candidate),
            historical_only=len((refs & archived) - any_build),
            absent=len(refs - any_build - archived),
        )
        check(sum(counts[key].values()) == len(row.get("tests", ())), f"Citations for {key}")
    return counts


def compile_plan(*, complete: bool = False) -> Row:
    items, blocks = history()
    lines = review(items, sorted((HERE / "reviews").glob("*.json")))
    counts = Counter(r.get("verdict", "unreviewed") for r in items.values())
    if complete:
        check(not counts["unreviewed"], "Missing criterion-level reviews")
    plan = read(HERE / "register.json")
    check(plan["schema"] == 1, "Unsupported audit format")
    tasks = plan["tasks"]
    graph = {k: row["needs"] for k, row in tasks.items()}
    schedule = waves(graph)
    for task, group in (
        ("A-02", [key for key, row in items.items() if row["evidence"] == "S"]),
        (
            "A-03",
            [
                key
                for key, row in items.items()
                if row["series"] == "Original" and row["evidence"] != "S"
            ],
        ),
        ("A-04", [key for key, row in items.items() if row["series"] == "Exchange"]),
        ("A-05", [key for key, row in items.items() if row["series"] == "Transfer"]),
    ):
        check(tasks[task]["links"] == group, f"Incorrect coverage for {task}")
        if tasks[task]["state"] in FINISHED:
            missing = [key for key in group if "verdict" not in items[key]]
            check(not missing, f"Outstanding reviews for {task} {missing}")
    for key, item in tasks.items():
        check(
            re.fullmatch("[A-Z]+-[0-9]+", key)
            and key not in items
            and key not in blocks
            and item["state"] in (FINISHED | OPEN)
            and item["effect"] in LEVELS
            and item["title"].strip()
            and item["acceptance"].strip()
            and item["limit"].strip()
            and not set(item["links"]) - (items.keys() | blocks.keys()),
            f"Invalid work item {key}",
        )
        if item["state"] in FINISHED:
            check(item["refs"], f"Missing evidence for {key}")
            check(
                all(tasks[p]["state"] in FINISHED for p in item["needs"]), f"Open parent of {key}"
            )
        checks = {r for r in item["refs"] if r.startswith("tests/") and "::test_" in r}
        if item["state"] == "checked":
            check(checks, f"No test {key}")
        if item["state"] == "measured":
            check(item["effect"] not in {"untested", "not applicable"}, f"Missing result {key}")
        for ref in item["refs"]:
            lines[ref] = resolve(ref, test=ref in checks)
    named = {ref for row in items.values() for ref in row.get("tests", ())}
    evidence = {ref for ref in lines if ref.startswith("tests/") and "::test_" in ref}
    sites = checker("assertion_sites").inspect(ROOT, named | evidence)
    historical, installed = historical_records(items), installed_record()
    return dict(
        title=plan["title"],
        sites=sites,
        objective=plan["objective"],
        tasks=tasks,
        waves=schedule,
        remaining={key: remaining(tasks, [key]) for key in tasks},
        items=items,
        historical=historical,
        installed=installed,
        records=citation_counts(items, installed, historical),
        blocks=blocks,
        lines=lines,
        counts=dict(sorted(counts.items())),
        pending=remaining(tasks, list(tasks)),
        **frontier(tasks),
    )


def markdown(data: Row) -> str:
    items, tasks, counts = data["items"], data["tasks"], data["counts"]
    archived = data["historical"]["summary"]
    observed = archived["counts"]
    installed = data["installed"]
    count = sum(bool(installed_cases(data, key)["cases"]) for key in items)
    revision = installed["candidate"]
    current = [r for r in installed["reports"] if r["revision"] == revision]
    earlier = [r for r in installed["reports"] if r["revision"] != revision]
    names = {name for r in current for name in r["tests"]}
    changed = {name for r in current for name in r["changes"]}
    current_count = sum(bool(names.intersection(row.get("tests", ()))) for row in items.values())
    drift = (
        f"{len(changed)} candidate inputs have changed."
        if changed
        else "The recorded candidate inputs match."
    )
    all_refs = archived["all_references"]
    weak = Counter(x.get("verdict", "unreviewed") for x in items.values() if x["evidence"] == "S")
    indirect = sum(bool(x["caveats"]) for x in data["sites"].values())
    module_cases = {
        ref for x in items.values() if x["evidence"] == "S" for ref in x.get("tests", ())
    }
    lines = [
        "# " + data["title"],
        "",
        "[Offline interactive graph](graph.html) · [Criterion review](criteria.md) · "
        "[Work register](register.json) · [Original inputs](../README.md)",
        "",
        data["objective"],
        "",
        "[Release assessment](release.md) · [Verify this snapshot](snapshot.md) · "
        "[Check the installed build](build-activation.md) · [Independent review](compatibility/README.md)",
        "",
        "## Evidence boundaries",
        "",
        "The 362 original requirements, 12 Exchange tasks and 20 transfer tasks retain their original "
        "wording, dependencies and status. The review below reads current implementation and test "
        "paths. It gives no new credit for the status recorded in an earlier register.",
        "",
        "Review | All 394 | Original 196 with module references",
        "--- | ---: | ---:",
    ]
    for verdict in ("covered", "partial", "gap", "inconclusive", "external", "unreviewed"):
        lines.append(f"{verdict} | {counts.get(verdict, 0)} | {weak[verdict]}")
    lines += [
        "",
        "Covered means the reviewer found concrete checks for the stated behavior. Partial means "
        "at least one clause, path or comparable setting needs more evidence. A gap lacks a direct "
        "implementation or check. An inconclusive result does not establish the proposed effect. "
        "An external decision requires independent evidence or authority.",
        "",
        f"Open **Check locations** under a named test in the graph to inspect its assertions. The "
        f"[static index](assertion_sites.py) covers {len(data['sites'])} distinct tests across the "
        f"reviews and work register, including {len(module_cases)} cited by the original 196. "
        f"It follows {indirect} explicitly checked helper calls. A location alone establishes "
        "neither execution of that branch nor adequacy of the assertion. Use the review and "
        "scope alongside the code.",
        "",
        "The current work graph distinguishes review, implementation, focused behavioral checks, "
        "measurement and release decisions. A measured loss or a null result is a finished "
        "measurement. Only separately authorized deployment evidence can establish production "
        "readiness. No general release or field claim follows from this graph.",
        "",
        "[Trace a criterion to commands, cases and hashes](executions.md) · "
        "`python -IB docs/implementation/audit/execution.py --id T-08`",
        "",
        "## Which checks have run",
        "",
        "One named test can support several criteria. Count each cited function once per "
        "criterion, even if it has multiple cases or ran on several builds. A recorded case "
        "establishes neither complete branch coverage nor effectiveness. "
        "See the [module review](module-results.md) for concrete examples.",
        "",
        "Criteria | Total | Any on candidate | All on candidate | All across records | At least one unobserved",
        "--- | ---: | ---: | ---: | ---: | ---:",
    ]
    for label, keys in (
        ("All series", list(items)),
        ("Original module references", tasks["A-02"]["links"]),
    ):
        rows = [data["records"][k] for k in keys]
        observed_all = sum(bool(sum(r.values())) and not r["absent"] for r in rows)
        lines.append(
            f"{label} | {len(rows)} | {sum(bool(r['candidate']) for r in rows)} | "
            f"{sum(0 < r['candidate'] == sum(r.values()) for r in rows)} | "
            f"{observed_all} | {sum(bool(r['absent']) for r in rows)}"
        )
    lines += [
        "",
        "## Installed checks",
        "",
        f"The candidate wheel at `{revision[:7]}` has "
        f"{sum(len(r['cases']) for r in current)} passing cases from {len(names)} distinct "
        "functions across "
        + ", ".join(
            f"[{len(r['cases'])} cases on CPython {r['python']}](evidence/{Path(r['receipt']).name})"
            for r in current
        )
        + f". {drift} {current_count} criteria cite at least one such function.",
        "",
        "Earlier selections include "
        + ", ".join(
            f"[{len(r['cases'])} passing cases on `{r['revision'][:7]}`](evidence/{Path(r['receipt']).name})"
            for r in earlier
        )
        + f". Across all wheels {count} criteria cite at least one selected function. "
        "This does not establish full coverage of those criteria. "
        "Use the **Installed case recorded** filter in the graph or "
        "`python -IB docs/implementation/audit/plan.py --observed T-08` to inspect exact matches.",
        "",
        "[Current build and measured adoption](build-activation.md) · [Previous wheel](build-consumer.md) · "
        "[Lifecycle checks](lifecycle.md) · "
        "[Application measurements](application-results.md) · "
        "[Original serving costs](routing/README.md) · [Matched builds and later checks](routing/serving-results.md) · "
        "[Pilot outcomes](pilot-results.md) · [Selection and rejected attempts](observations.md)",
        "",
        "## Historical test records",
        "",
        f"The [{archived['reports']} archived reports](historical-cases.md) from 2026-12-13 UTC "
        f"record {observed['passed']:,} passes, {observed['failed']} failures, "
        f"{observed['error']} errors and {observed['skipped']} skips, counting repeated executions. "
        "Both [initial Exchange failures](../exchange/evidence/full.xml.gz) passed in "
        "[focused follow-ups](../exchange/evidence/wheel.xml.gz). No second full run followed.",
        "",
        f"Of {archived['unique_tests']} distinct named checks, "
        f"{archived['unique_tests'] - archived['outcomes'].get('absent', 0)} appear in those reports. "
        f"For {all_refs['recorded']} of {archived['criteria']} criteria, every named check has a "
        f"record. For {all_refs['both_same']} criteria, every test file and every listed source "
        "also match the bytes recorded for each check's latest run. These comparisons leave "
        "indirect inputs unverified and establish no current test outcome.",
        "",
        "## Work that can proceed in parallel",
        "",
        "Only unresolved prerequisites count toward each step. A local task can proceed when all "
        "its dependencies are complete. Independent input is needed for external work.",
        "",
        f"**Locally actionable** · {', '.join(data['ready']) or 'None'}",
        "",
        f"**Awaiting independent input** · {', '.join(data['awaiting']) or 'None'}",
        "",
    ]
    lines += [f"{i}. " + ", ".join(group) for i, group in enumerate(data["pending"], 1)]
    lines += ["", "Wave | Task | Needs | State | Effect", "--- | --- | --- | --- | ---"]
    for wave, group in enumerate(data["waves"], 1):
        for key in group:
            row = tasks[key]
            lines.append(
                f"{wave} | [{key}](#{key.lower()}) {row['title']} | "
                f"{', '.join(row['needs']) or '–'} | {row['state']} | {row['effect']}"
            )
    lines += [
        "",
        "## Checking the plan",
        "",
        "Use Python 3.12 or later from this directory. Regenerating the views uses only the "
        "standard library. It does not execute a referenced test, application or experiment.",
        "",
        "```sh",
        "python -IB plan.py --check",
        "python -IB plan.py --ready",
        "python -IB plan.py --awaiting",
        "python -IB plan.py --remaining R-02 X-05",
        "python -IB plan.py --id E2E-009",
        "python -IB plan.py --checks E2E-009",
        "python -IB plan.py --impact H-01",
        "python -IB historical_cases.py --details",
        "```",
        "",
        "For an optional offline browser check use a Python with Playwright installed and "
        "run `python -IB verify_graph.py --chromium /path/to/chromium`. This loads the "
        "generated HTML in memory at desktop and mobile widths, with the network disabled.",
        "",
        "Edit [register.json](register.json) and [criterion reviews](reviews/), then run "
        "`python -IB plan.py`. Add `--complete` to require a judgment for every historical ID. "
        "The checker rejects duplicate reviews, stale views, missing symbols and edges, dependency "
        "cycles and changed historical register digests. The original evidence remains available "
        "even when its illustrative case supplies little support for an individual claim.",
        "",
        "The [snapshot verifier](snapshot.md) checks a frozen revision. Rebuilding the views "
        "does not refresh the reviewed manifest. Keep the previous qualification attached to "
        "its own revision until a new assessment is complete.",
        "",
        "When changing a previously qualified source, stage the intended edits first. Run "
        "`python -IB retain.py --write` and stage `retained.zip`. The [retention tool](retain.py) "
        "copies only additional matched original inputs from the pinned Git revision. "
        "`python -IB ../verify_predecessor.py` checks the reconstructed historical candidate.",
        "",
        "## Acceptance, evidence and limits",
    ]
    for key, row in tasks.items():
        lines += [
            "",
            f"### {key}",
            "",
            f"**{row['title']}**",
            "",
            row["acceptance"],
            "",
            row["limit"],
        ]
        if len(row["links"]) > 10:
            lines += [
                "",
                f"Review [all {len(row['links'])} criteria](graph.html#{key}) in this group.",
            ]
        elif row["links"]:
            lines += ["", "Related work includes " + ", ".join(row["links"]) + "."]
        if row["refs"]:
            lines += [""] + ["- " + link(r, data["lines"]) for r in row["refs"]]
    return "\n".join(lines) + "\n"


def link(ref: str, lines: dict[str, int]) -> str:
    file, _, name = ref.partition("::")
    line = lines[ref]
    anchor = f"#L{line}" if line else ""
    return f"[`{name or Path(file).name}`](../../../{file}{anchor})"


def criteria(data: Row) -> str:
    lines = [
        "# Criterion-level review",
        "",
        "[Interactive evidence map](graph.html) · [Review method and scope](README.md)",
        "",
        "Use each requirement ID to compare its original wording with specific source and test "
        "functions. Read the recorded scope before interpreting the result. Historical evidence "
        "classes are module (S), named selector (N), benchmark (B), utility (U), discovery receipt "
        "(R), Exchange (X) and transfer (T).",
        "",
        "Each named check appears in one group, in order of preference. A candidate case "
        "takes precedence over any earlier wheel, then archived reports, then no recorded "
        "execution. [Inspect exact cases and missing citations](executions.md).",
        "",
        "[Historical records](historical-cases.md) count named checks found in archived reports. "
        "A file match requires the test and all listed sources to match that check's latest "
        "historical input hashes. Neither count reports a current test run.",
        "",
    ]
    current = ""
    for key, row in data["items"].items():
        group = row["block"] or row["series"]
        if current != group:
            current = group
            title = data["blocks"][group]["title"] if row["block"] else "Follow-up"
            lines += [f"## {group} · {title}", ""]
        lines += [
            f"### {key}",
            "",
            f"**{row.get('verdict', 'unreviewed')}** · Earlier register {row['prior']} · "
            f"Evidence class {row['evidence']}",
            "",
            row["acceptance"].strip(),
            "",
        ]
        if "verdict" not in row:
            continue
        lines += [row["finding"], ""]
        if row["gap"]:
            lines += [f"**Limit** — {row['gap']}", ""]
        for field, name in (("source", "Implementation"), ("tests", "Assertions")):
            if row[field]:
                lines += [
                    f"**{name}** — " + ", ".join(link(r, data["lines"]) for r in row[field]),
                    "",
                ]
        record = data["records"][key]
        lines += [
            f"[Cited functions](graph.html#{key}) · {record['candidate']} on candidate · "
            f"{record['prior_installed_only']} on earlier wheels only · "
            f"{record['historical_only']} in archives only · {record['absent']} unobserved",
            "",
        ]
        selection = installed_cases(data, key)
        if selection["cases"]:
            for report in selection["reports"]:
                total = len(report["cases"])
                lines += [
                    f"[Installed cases]({Path(report['receipt']).relative_to(HERE.relative_to(ROOT))}) · "
                    f"{report['revision'][:7]} · {total} passed · "
                    f"{len(report['tests'])} of {len(row['tests'])} cited functions",
                    "",
                ]
        archived = data["historical"]["items"][key]
        lines += [
            f"[Historical records](graph.html#{key}) · {archived['recorded']} of "
            f"{archived['references']} checks recorded · {archived['both_same']} with matching files",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def graph_records(archive: Row) -> Row:
    """Keep selected results and earlier exceptions. Leave complete histories in the checker."""
    tests: Index = {}
    needed: set[str] = set()
    for ref, row in archive["tests"].items():
        run = row["run"]
        if not run:
            continue
        needed.add(run)
        record = dict(run=run, counts=row["history"][run], test_match=row["test_match"])
        if "collected_as" in row:
            record["collected_as"] = row["collected_as"]
        earlier = {
            name: counts
            for name, counts in row["history"].items()
            if name != run and set(counts) - {"passed"}
        }
        if earlier:
            record["earlier"] = earlier
            needed.update(earlier)
        tests[ref] = record
    runs = {
        name: dict(date=row["started"][:10], junit=row["junit"], manifest=row["manifest"])
        for name, row in archive["runs"].items()
        if name in needed
    }
    items = {
        key: {k: row[k] for k in ("recorded", "both_same", "sources")}
        for key, row in archive["items"].items()
    }
    return dict(items=items, tests=tests, runs=runs)


def render(data: Row) -> dict[str, str]:
    payload = dict(data, historical=graph_records(data["historical"]))
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = (HERE / "graph.in.html").read_text()
    check(html.count("__DATA__") == 1, "Missing graph data marker")
    return {
        "README.md": markdown(data),
        "criteria.md": criteria(data),
        "graph.html": html.replace("__DATA__", raw),
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--complete", action="store_true")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--id")
    group.add_argument(
        "--checks", metavar="ID", help="Static assertion ranges for a review or task"
    )
    group.add_argument(
        "--observed", metavar="ID", help="Exact installed cases observed for a review or task"
    )
    group.add_argument("--remaining", nargs="+")
    group.add_argument("--impact")
    group.add_argument("--ready", action="store_true", help="Unblocked local work")
    group.add_argument("--awaiting", action="store_true", help="Independent input needed now")
    args = cli.parse_args()
    data = compile_plan(complete=args.complete)
    tasks = data["tasks"]
    if args.observed:
        if args.observed not in tasks and args.observed not in data["items"]:
            cli.error("Choose an ID in the work register or criterion reviews")
        print(json.dumps(installed_cases(data, args.observed), indent=2))
    elif args.checks:
        row = tasks.get(args.checks) or data["items"].get(args.checks)
        if row is None:
            cli.error("Choose an ID in the work register or criterion reviews")
        refs = row.get("tests", row.get("refs", []))
        found = {ref: data["sites"][ref] for ref in refs if ref in data["sites"]}
        print(json.dumps(found, indent=2, ensure_ascii=False))
    elif args.id:
        item = tasks.get(args.id) or data["items"].get(args.id) or data["blocks"].get(args.id)
        if item is None:
            cli.error("Unknown task or requirement")
        print(json.dumps(item, indent=2, ensure_ascii=False))
    elif args.ready or args.awaiting:
        print(json.dumps(data["ready" if args.ready else "awaiting"]))
    elif args.remaining:
        targets = args.remaining
        if set(targets) - tasks.keys():
            cli.error("Choose IDs in the work register")
        print(json.dumps(remaining(tasks, targets)))
    elif args.impact:
        if args.impact not in tasks:
            cli.error("Choose an ID in the work register")
        affected = {args.impact}
        for wave in data["waves"]:
            for key in wave:
                if affected.intersection(tasks[key]["needs"]):
                    affected.add(key)
        print(json.dumps(sorted(affected - {args.impact})))
    else:
        for name, text in render(data).items():
            target = HERE / name
            if args.check:
                check(target.read_text() == text, f"Regenerate {name} with plan.py")
            else:
                target.write_text(text, encoding="utf-8")
        print(len(tasks), "work items,", len(data["items"]), "criteria", data["counts"])


if __name__ == "__main__":
    main()
