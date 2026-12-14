"""Capture immutable qualification inputs and reconcile executed discovery checks.

The generated register, views and measurement outputs cannot be inputs to
their own hashes. Pin the requirements, checker, source, tests and study inputs.
"""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import json
import re
import shlex
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HISTORY = "e2a61f8b18f9e95a7a7e767270230432f48ec822fbdc7350ce08ee87f15f71f0"
STUDY_ARCHIVE = "3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d"
STUDY_REVIEW = "docs/implementation/discovery-study-source/"
SOURCES = (
    ".github/workflows",
    "AGENTS.md",
    "CHANGELOG.md",
    "LICENSE",
    "MANIFEST.in",
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "benchmarks",
    "docs",
    "examples",
    "skills",
    "src",
    "tests",
    "tools",
)
GENERATED = {
    "program.json",
    "program.md",
    "program.html",
    "discovery-verification.md",
    "discovery",
}


def sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def inputs() -> dict[str, str]:
    files: dict[str, str] = {}
    for name in SOURCES:
        base = ROOT / name
        if not base.exists():
            raise ValueError(f"missing qualification input {name}")
        for path in base.rglob("*") if base.is_dir() else (base,):
            relative = path.relative_to(ROOT)
            if (
                not path.is_file()
                or any(
                    p.startswith(".") or p.endswith(".egg-info") or p == "__pycache__"
                    for p in relative.parts[1:]
                )
                or path.suffix in {".pyc", ".pyo"}
            ):
                continue
            if path.is_relative_to(HERE) and path.relative_to(HERE).parts[0] in GENERATED:
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(f"unexpected linked input {relative}")
            files[relative.as_posix()] = sha(path)
    return files


def snapshot(destination: Path) -> None:
    """Never replace the stored inputs of an earlier run."""
    files = inputs()
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        for name in sorted(files):
            stream.write(f"{files[name]}  {name}\n")
    print(f"{len(files)} inputs · SHA-256 {sha(destination)}")


def manifest(path: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        fingerprint, name = line.split("  ", 1)
        if (
            name in files
            or not name
            or Path(name).is_absolute()
            or ".." in Path(name).parts
            or len(fingerprint) != 64
            or any(c not in "0123456789abcdef" for c in fingerprint)
        ):
            raise ValueError(f"invalid manifest entry {name}")
        files[name] = fingerprint
    if not files:
        raise ValueError("empty manifest")
    return files


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def measured(xml: bytes) -> tuple[set[str], set[str]]:
    """Require actual pytest cases and retain skipped cases separately."""
    root = ET.fromstring(xml)
    suites = list(root.iter("testsuite"))
    if len(suites) != 1:
        raise ValueError("expected one pytest suite")
    suite = suites[0]
    passed: set[str] = set()
    skipped: set[str] = set()
    for case in suite.iter("testcase"):
        if any(case.find(k) is not None for k in ("failure", "error")):
            raise ValueError(f"failed test {case.get('name')}")
        parts = case.attrib["classname"].split(".")
        if parts[0] != "tests" or len(parts) < 2 or not all(p.isidentifier() for p in parts):
            raise ValueError("unknown test location")
        module = next((i for i, p in enumerate(parts) if p.startswith("test_")), None)
        if module is None or not case.get("name"):
            raise ValueError("unnamed test or module")
        source = "/".join(parts[: module + 1]) + ".py"
        node = "::".join([source, *parts[module + 1 :], case.attrib["name"]])
        if node in passed or node in skipped:
            raise ValueError(f"duplicate result for {node}")
        (passed if case.find("skipped") is None else skipped).add(node)
    expected = dict(tests=len(passed) + len(skipped), skipped=len(skipped), failures=0, errors=0)
    if not passed or any(suite.get(k) != str(v) for k, v in expected.items()):
        raise ValueError("empty or inconsistent test results")
    return passed, skipped


def select(nodes: Iterable[str], selector: str) -> list[str]:
    return sorted(
        n for n in nodes if n == selector or n.startswith((selector + "[", selector + "::"))
    )


def validate_history(program: dict | None = None) -> None:
    """The pre-discovery benchmark, qualification and replay fixtures stay immutable."""
    path = HERE / "discovery-history.sha256"
    if sha(path) != HISTORY:
        raise ValueError("changed historical evidence inventory")
    for name, expected in manifest(path).items():
        if sha(ROOT / name) != expected:
            raise ValueError(f"changed historical evidence {name}")

    program = program or json.loads((HERE / "program.json").read_bytes())
    record = json.loads((HERE / "session-integrated.json").read_bytes())
    previous = {
        **program,
        "tasks": program["tasks"][:272],
        "blocks": {f"B{i}": program["blocks"][f"B{i}"] for i in range(34)},
    }
    raw = (json.dumps(previous, indent=2, ensure_ascii=False) + "\n").encode()
    if (
        record["program_sha256"] != digest(raw)
        or record["installed_outcomes_sha256"] != sha(HERE / "session-outcomes.json")
        or record["requirements_sha256"] != sha(HERE / "libRSI-extension.json")
        or record["addendum_sha256"] != sha(HERE / "libRSI-implementation-addendum.md")
    ):
        raise ValueError("changed predecessor or session qualification")
    tests: dict[str, str] = {}
    inventories = {}
    for lane, revision in (("ext2", "screen"), ("design", "integrated")):
        path = HERE / f"session-{revision}.sha256"
        inventories[lane] = manifest(path)
        xml = gzip.decompress((HERE / f"discovery/previous-{lane}.xml.gz").read_bytes())
        passed, skipped = measured(xml)
        if skipped or record["checks"][lane] != {
            "inputs_sha256": sha(path),
            "passed": len(passed),
            "junit_sha256": digest(xml),
        }:
            raise ValueError(f"changed historical results {lane}")
        tests.update(dict.fromkeys(passed, lane))
    for node, lane in tests.items():
        test = node.split("::")[0]
        if inventories[lane][test] != inventories["design"][test]:
            raise ValueError(f"changed historical test {test}")
    matched = {}
    for task in previous["tasks"][220:252]:
        selected = {}
        for selector in shlex.split(task["verify"]):
            if selector.startswith("tests/"):
                found = select(tests, selector)
                if not found:
                    raise ValueError(f"missing historical test {selector}")
                selected.update({n: tests[n] for n in found})
        matched[task["id"]] = {
            "verify": task["verify"],
            "block": task["block"],
            "passed": selected,
        }
    if matched != record["tasks"] or len(tests) != record["distinct_tests"]:
        raise ValueError("historical per-task qualification changed")


def coverage_totals(report: dict, sources: Iterable[str]) -> dict:
    """Recalculate branch-inclusive coverage from the measured file counts."""
    expected = {s for s in sources if s.startswith("src/librsi/") and s.endswith(".py")}
    if not report["meta"]["branch_coverage"] or set(report["files"]) != expected:
        raise ValueError("branch coverage must cover all tested modules")
    keys = ("covered_lines", "num_statements", "covered_branches", "num_branches")
    totals = {k: 0 for k in keys}
    for name, file in report["files"].items():
        counts = file["summary"]
        if any(type(counts[k]) is not int or counts[k] < 0 for k in keys):
            raise ValueError(f"invalid coverage for {name}")
        if (
            counts["covered_lines"] > counts["num_statements"]
            or counts["covered_branches"] > counts["num_branches"]
        ):
            raise ValueError(f"excess coverage for {name}")
        for key in keys:
            totals[key] += counts[key]
    if not totals["num_branches"] or any(report["totals"][k] != v for k, v in totals.items()):
        raise ValueError("inconsistent branch totals")
    percent = (
        100
        * (totals["covered_lines"] + totals["covered_branches"])
        / (totals["num_statements"] + totals["num_branches"])
    )
    if percent < 90 or abs(percent - report["totals"]["percent_covered"]) > 1e-8:
        raise ValueError("incorrect coverage or failure to meet the 90% gate")
    return {**totals, "percent": round(percent, 4), "modules": len(expected)}


@cache
def test_functions(source: Path) -> dict[str, Path]:
    """Resolve local acceptance definitions without importing executable fixtures."""
    body = ast.parse(source.read_bytes()).body
    definitions = {
        n.name: source
        for n in body
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test_")
    }
    for node in body:
        if not isinstance(node, ast.ImportFrom) or not (node.module or "").startswith("tests."):
            continue
        for alias in node.names:
            name = alias.asname or alias.name
            if name != alias.name or not name.startswith("test_dsc_"):
                continue
            helper = ROOT / ((node.module or "").replace(".", "/") + ".py")
            if helper.is_file() and any(
                isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == name
                for n in ast.parse(helper.read_bytes()).body
            ):
                definitions[name] = helper
    return definitions


def accepted_nodes(
    task: dict, passed: set[str], skipped: set[str], files: dict[str, str]
) -> list[str]:
    """Resolve acceptance first, then any explicitly linked regression cases."""
    primary = shlex.split(task["verify"])[-1]
    extra = task.get("regression_selectors", [])
    if not isinstance(extra, list) or not all(isinstance(s, str) for s in extra):
        raise ValueError(f"{task['id']} has invalid regression selectors")
    selectors = [primary, *extra]
    if len(set(selectors)) != len(selectors):
        raise ValueError(f"{task['id']} repeats an acceptance or regression selector")
    verified = []
    for selector in selectors:
        path, _, name = selector.partition("::")
        matches = select(passed, selector)
        source = ROOT / path
        implementation = (
            test_functions(source).get(name) if path in files and source.is_file() else None
        )
        if (
            implementation is None
            or implementation.relative_to(ROOT).as_posix() not in files
            or (selector != primary and path not in task["evidence"])
            or (
                implementation != source
                and implementation.relative_to(ROOT).as_posix() not in task["evidence"]
            )
            or not matches
            or select(skipped, selector)
        ):
            raise ValueError(f"{task['id']} lacks a passing check at {selector}")
        verified.extend(matches)
    return verified


def validate_study(inventory: dict[str, str], *, complete: bool) -> dict:
    """A harness pass is insufficient to qualify the application and replication runs."""
    base = "docs/benchmarks/discovery/"
    expected = {
        name.removeprefix(base): value for name, value in inventory.items() if name.startswith(base)
    }
    if not {"protocol.json", "manifest.json", "frozen.json", "summary.json"} <= expected.keys():
        raise ValueError("study records absent")
    if any(sha(ROOT / base / name) != expected[name] for name in expected):
        raise ValueError("study evidence changed")
    if expected.pop("manifest.json") != STUDY_ARCHIVE:
        raise ValueError("changed registered study archive")
    if json.loads((ROOT / base / "manifest.json").read_bytes()) != expected:
        raise ValueError("study inventory mismatch")
    summary = json.loads((ROOT / base / "summary.json").read_bytes())
    frozen = json.loads((ROOT / base / "frozen.json").read_bytes())
    if (
        frozen["root"] != summary["execution"]
        or frozen["release"] != summary["release"]
        or frozen["protocol"] != summary["protocol"]
        or frozen["scope"] != summary["scope"]
    ):
        raise ValueError("study and release identities do not agree")
    domains = {"retrieval", "llm", "math", "software", "operations", "ml", "self"}
    if set(summary["domains"]) != domains or summary["field"] != "not-run":
        raise ValueError("incomplete domain inventory or unsupported field claim")
    if complete:
        if (
            summary["complete"] is not True
            or summary["scope"] != "registered"
            or summary["protocol"]
            != "3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6"
        ):
            raise ValueError("unrun or reused study cannot be verified")
        for key, result in summary["domains"].items():
            if (
                result["status"] != "completed"
                or result["attempts"] <= 0
                or result["evidence"] != ("fresh-local-model" if key == "llm" else "offline")
                or set(result["panels"]) != {"qualification", "replication"}
                or key + ".lock.json" not in expected
                or key + ".json.gz" not in expected
            ):
                raise ValueError(f"missing retained comparison for {key}")
    tested = {
        k: v
        for k, v in inventory.items()
        if k in {"pyproject.toml", "uv.lock"}
        or (k.startswith("src/librsi/") and k.endswith((".py", ".json")))
        or (k.startswith("benchmarks/discovery/") and k.endswith(".py"))
    }
    sources = frozen["sources"]
    return {
        "protocol": summary["protocol"],
        "release": summary["release"],
        "execution": summary["execution"],
        "tested_sources": digest(
            json.dumps(tested, sort_keys=True, separators=(",", ":")).encode()
        ),
        "comparison_sha256": inventory.get(STUDY_REVIEW + "comparison.json"),
        "complete": summary["complete"],
        "field": summary["field"],
        "changed_since_freeze": sorted(
            k for k in tested.keys() | sources.keys() if tested.get(k) != sources.get(k)
        ),
    }


def validate_comparison(
    inventory: dict[str, str],
    study: dict,
    passed: set[str],
    skipped: set[str],
    *,
    root: Path = ROOT,
) -> None:
    """Require the exact earlier source and later regression evidence for every changed file."""
    changed = set(study["changed_since_freeze"])
    files = {name: value for name, value in inventory.items() if name.startswith(STUDY_REVIEW)}
    if not changed and not files:
        return
    index = STUDY_REVIEW + "comparison.json"
    if index not in files or files[index] != sha(root / index):
        raise ValueError("missing or changed post-study review")
    review = json.loads((root / index).read_bytes())
    if (
        review["schema"] != 1
        or review["measured"] != study["release"]
        or review["tested"] != study["tested_sources"]
        or set(review["changes"]) != changed
    ):
        raise ValueError("unreviewed post-study revision")
    frozen = json.loads((root / "docs/benchmarks/discovery/frozen.json").read_bytes())["sources"]
    expected = {index}
    for path, change in review["changes"].items():
        before = frozen.get(path)
        if (
            change["measured"] != before
            or change["tested"] != inventory.get(path)
            or not change["reason"].strip()
            or not change["tests"]
            or any(
                "::" not in node
                or not select(passed, node)
                or select(skipped, node)
                or node.split("::")[0] not in inventory
                for node in change["tests"]
            )
        ):
            raise ValueError(f"missing post-study regression evidence for {path}")
        if before is not None:
            copy = STUDY_REVIEW + path + ".txt"
            expected.add(copy)
            if files.get(copy) != before or sha(root / copy) != before:
                raise ValueError(f"missing original study source for {path}")
    if set(files) != expected:
        raise ValueError("unlisted study source")


def task_digest(task: dict) -> str:
    """Exclude only the receipt pointer, which is checked independently."""
    base = {k: v for k, v in task.items() if k != "execution"}
    return digest(
        json.dumps(base, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    )


def execution(qualification: dict, receipt: str) -> dict:
    lane = qualification["checks"]["full"]
    return {
        "revision": qualification["revision"],
        "command": lane["command"],
        "exit_code": lane["exit_code"],
        "python": lane["python"],
        "qualification_sha256": receipt,
    }


def checked_files(bundle: Path, files: dict[str, str]) -> None:
    for name, value in files.items():
        path = bundle / name
        if (
            not name
            or Path(name).name != name
            or path.is_symlink()
            or not path.is_file()
            or sha(path) != value
        ):
            raise ValueError(f"invalid or changed qualification artifact {name}")


def validate_checks(report: dict) -> None:
    lanes = report["checks"]
    required = {
        "full",
        "fast",
        "static",
        "dependencies",
        "3.13",
        "3.14",
        "study",
        "build",
        "installed",
    }
    if not required <= lanes.keys():
        raise ValueError("incomplete qualification checks")
    for name, lane in lanes.items():
        if (
            not lane["command"]
            or not lane["python"]
            or type(lane["exit_code"]) is not int
            or lane["exit_code"] != 0
            or not lane["artifacts"]
            or not set(lane["artifacts"]) <= report["files"].keys()
        ):
            raise ValueError(f"invalid or failed qualification check {name}")
    if not {"full.xml.gz", "coverage.json.gz", "inputs.sha256"} <= set(lanes["full"]["artifacts"]):
        raise ValueError("missing integrated test or branch results")
    command = shlex.split(lanes["full"]["command"])
    if not {"--cov=librsi", "--cov-branch"} <= set(command) or (
        "-m" not in command
        or command.count("-m") != 1
        or any(
            word in ("-k", "--lf", "--last-failed") or word.startswith("tests/") for word in command
        )
    ):
        raise ValueError("wrong regression command")
    if "installed.json" not in lanes["installed"]["artifacts"]:
        raise ValueError("missing installed outcomes")


def validate_evidence(program: dict, *, current: bool = False) -> None:
    bundle = HERE / "discovery"
    path = bundle / "qualification.json"
    if not path.is_file():
        raise ValueError("verified discovery item without a qualification record")
    validate_record(program, json.loads(path.read_bytes()), bundle, sha(path), current=current)


def validate_record(
    program: dict, report: dict, bundle: Path, receipt: str, *, current: bool
) -> None:
    if report.get("schema") != 1:
        raise ValueError("unexpected qualification schema")
    validate_checks(report)
    checked_files(bundle, report["files"])
    files = manifest(bundle / "inputs.sha256")
    input_hash = report["files"]["inputs.sha256"]
    if not re.fullmatch(r"[a-f0-9]{40}\+" + input_hash, report["revision"]):
        raise ValueError("invalid base commit or content revision")
    if current:
        live = inputs()
        changed = sorted(k for k in live.keys() | files.keys() if live.get(k) != files.get(k))
        if changed:
            raise ValueError(f"stale evidence for {changed}")
    passed, skipped = measured(gzip.decompress((bundle / "full.xml.gz").read_bytes()))
    raw = json.loads(gzip.decompress((bundle / "coverage.json.gz").read_bytes()))
    if (
        report["coverage"] != coverage_totals(raw, files)
        or report["passed"] != len(passed)
        or report["skipped"] != sorted(skipped)
    ):
        raise ValueError("changed integrated suite counts")
    executed_files = {node.split("::", 1)[0] for node in passed | skipped}
    required_files = {
        name for name in files if name.startswith("tests/test_") and name.endswith(".py")
    }
    if not required_files <= executed_files:
        raise ValueError(f"missing regression modules {sorted(required_files - executed_files)}")
    if current:
        observed = {node.split("[", 1)[0] for node in passed | skipped}
        required = {
            f"{path}::{fn}" for path in required_files for fn in test_functions(ROOT / path)
        }
        if not required <= observed:
            raise ValueError(f"omitted regression checks {sorted(required - observed)}")
    expected = execution(report, receipt)
    tasks = program["tasks"][272:]
    evidence = {
        *files,
        "docs/implementation/discovery/qualification.json",
        *(f"docs/implementation/discovery/{item}" for item in report["files"]),
    }
    for task in tasks:
        key = task["id"]
        if task_digest(task) != report["tasks"].get(key) or task.get("execution") != expected:
            raise ValueError(f"changed execution record for {key}")
        matches = accepted_nodes(task, passed, skipped, files)
        verification = matches[0].split("::")[0]
        if (
            task.get("executed_nodes") != matches
            or task.get("verified_inputs_sha256") != input_hash
            or not task["changes"]
            or not set(task["changes"]) <= files.keys()
            or not set(task["evidence"]) <= evidence
            or not {
                verification,
                "docs/implementation/discovery/qualification.json",
                "docs/implementation/discovery/inputs.sha256",
            }
            <= set(task["evidence"])
        ):
            raise ValueError(f"unsubstantiated delivery for {key}")
        if task["status"] != "verified" and not (task["findings"] and task.get("next_action")):
            raise ValueError(f"undocumented blocker for {key}")
        if (
            task["block"] in {"B47", "B49"}
            and key != "DSC-086"
            and not {
                "docs/benchmarks/discovery/protocol.json",
                "docs/benchmarks/discovery/summary.json",
                "docs/benchmarks/discovery/manifest.json",
            }
            <= set(task["evidence"])
        ):
            raise ValueError(f"missing study references for {key}")
        if task["block"] == "B49" and not (
            task.get("field_status") and task.get("experimental_outcome")
        ):
            raise ValueError(f"missing scientific or field status for {key}")
    if len(report["tasks"]) != len(tasks):
        raise ValueError("extra qualification item")
    if report.get("study") != validate_study(
        files, complete=any(t["status"] == "verified" for t in tasks[81:84])
    ):
        raise ValueError("missing or stale study source comparison")
    validate_comparison(files, report["study"], passed, skipped)
    installed = json.loads((bundle / "installed.json").read_bytes())
    validate_installation(installed)


def validate_installation(record: dict) -> None:
    """Require the independently reopened grant, service checks and consumer rollback."""
    project = record.get("project") or {}
    if (
        record.get("isolated") is not True
        or not all(
            re.fullmatch("[0-9a-f]{64}", record.get(k, "")) for k in ("planned", "completed")
        )
        or record.get("rejected") != "stale approval before effects"
        or record.get("cli", {}).get("status") != "paused"
        or record["cli"]["spent"] != {"dollars": 83}
        or record["resumed"]["spent"] != {"dollars": 96}
        or record["resumed"]["amount"] != 13
        or record["service"] != {"read": "matched", "http": 200, "read_only": 403, "mcp": "matched"}
        or record["regression"]["rejected_ms"] <= record["regression"]["before_ms"]
        or project.get("qualification") is not True
        or project["status"] != "completed"
        or project["behavior"] != 1
        or project["consumer"]["status"] != "verified"
        or project["rollback"]["status"] != "restored"
        or project["source_root"] != project["rollback"]["source_root"]
        or project["recommended"] >= project["baseline"]
    ):
        raise ValueError("incomplete installed qualification")


def prepare(draft: Path, commands: Path, bundle: Path) -> None:
    """Prepare reviewed task states outside the checkout. Never infer delivery from a test."""
    if bundle.resolve().is_relative_to(ROOT):
        raise ValueError("prepare a review outside the checkout")
    program = json.loads(draft.read_bytes())
    validate_history(program)
    approval = json.loads(commands.read_bytes())
    checks = approval["checks"]
    names = {name for lane in checks.values() for name in lane["artifacts"]}
    if any(Path(n).name != n or not n or (bundle / n).is_symlink() for n in names):
        raise ValueError("qualification artifacts must be regular files in the bundle")
    hashes = {n: sha(bundle / n) for n in names}
    report: dict = {
        "schema": 1,
        "revision": approval["base"] + "+" + hashes["inputs.sha256"],
        "checks": checks,
        "files": hashes,
    }
    validate_checks(report)
    files = manifest(bundle / "inputs.sha256")
    passed, skipped = measured(gzip.decompress((bundle / "full.xml.gz").read_bytes()))
    report.update(
        passed=len(passed),
        skipped=sorted(skipped),
        coverage=coverage_totals(
            json.loads(gzip.decompress((bundle / "coverage.json.gz").read_bytes())), files
        ),
    )
    tasks = program["tasks"][272:]
    if len(tasks) != 90 or any(
        t["status"] not in {"verified", "inconclusive", "validating"} for t in tasks
    ):
        raise ValueError("review all delivery states before preparing a qualification")
    for task in tasks:
        nodes = accepted_nodes(task, passed, skipped, files)
        task["executed_nodes"] = nodes
        task["verified_inputs_sha256"] = hashes["inputs.sha256"]
        task["evidence"] = list(
            dict.fromkeys(
                [
                    nodes[0].split("::")[0],
                    *task["evidence"],
                    "docs/implementation/discovery/inputs.sha256",
                    "docs/implementation/discovery/full.xml.gz",
                    "docs/implementation/discovery/qualification.json",
                ]
            )
        )
    report["tasks"] = {task["id"]: task_digest(task) for task in tasks}
    report["study"] = validate_study(
        files, complete=any(t["status"] == "verified" for t in tasks[81:84])
    )
    record = (json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    for task in tasks:
        task["execution"] = execution(report, digest(record))
    validate_record(program, report, bundle, digest(record), current=True)
    with (bundle / "qualification.json").open("xb") as output:
        output.write(record)
    with (bundle / "program.json").open("xb") as output:
        output.write((json.dumps(program, indent=2, ensure_ascii=False) + "\n").encode())
    print(f"{len(tasks)} task records matched to {len(passed)} passing tests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    capture = actions.add_parser("snapshot", help="capture the current tested inputs")
    capture.add_argument("destination", type=Path)
    actions.add_parser("history", help="verify predecessor studies, fixtures and qualifications")
    actions.add_parser(
        "check", help="require the complete measured revision, including all current inputs"
    )
    review = actions.add_parser(
        "prepare", help="reconcile reviewed task states and measured checks in a staging directory"
    )
    review.add_argument("draft", type=Path)
    review.add_argument("commands", type=Path)
    review.add_argument("bundle", type=Path)
    args = parser.parse_args()
    if args.action == "snapshot":
        snapshot(args.destination)
    elif args.action == "prepare":
        prepare(args.draft, args.commands, args.bundle)
    elif args.action == "history":
        validate_history()
    else:
        program = json.loads((HERE / "program.json").read_bytes())
        validate_history(program)
        validate_evidence(program, current=True)
        print("Discovery qualification matches the current revision")
