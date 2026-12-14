"""Map archived selectors to actual test names and verified release inputs."""

from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import math
import runpy
import statistics
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STORE = HERE / "evidence"
DSC = runpy.run_path(str(HERE.parent / "discovery_evidence.py"))
PAST = runpy.run_path(str(HERE.parent / "verify_predecessor.py"))
INVENTORY = runpy.run_path(str(HERE / "inventory.py"))
PACKING = runpy.run_path(str(HERE / "packing_check.py"))
GRAPH = runpy.run_path(str(HERE / "architecture.py"))
HOST = runpy.run_path(str(HERE / "host.py"))
FIX = runpy.run_path(str(HERE / "followup.py"))
sha = INVENTORY["sha"]
require = PACKING["require"]
type Row = dict[str, Any]
type Manifest = dict[str, str]

INPUT_DIGEST = FIX["NEW"]
COMPAT_DIGEST = "82f779816ebb08a25dff12d3cc2a56df5e22326f31374ffa3bc076f87a53d1f2"
TRACE_DIGEST = "73affc30a5cbb1f21c1e29b18a67e0a2929add23df6299415f7649ce491aa1c2"
TRACE_COLUMNS = {
    "block": "block",
    "feature": "feature",
    "status": "register_status",
    "acceptance": "acceptance",
    "verify": "recorded_verification",
    "changes": "changes",
    "evidence": "artifacts",
}
PROBES = {"catalog": 32, "library": 128, "sessions": 16, "discovery": 16, "improvement": 128}
PRIMARY = (
    ("catalog", "recipient"),
    ("library", "get"),
    ("sessions", "start"),
    ("discovery", "start"),
    ("improvement", "start"),
)


def read(name: str) -> Row:
    path = STORE / name
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def sources() -> Manifest:
    path = STORE / "inputs.sha256"
    require(sha(path) == INPUT_DIGEST, "Changed candidate inventory")
    require(
        path.read_bytes() == INVENTORY["snapshot"](), "Current checkout differs from the candidate"
    )
    return DSC["manifest"](path)


def _nodes(path: Path) -> tuple[set[str], float]:
    raw = gzip.decompress(path.read_bytes())
    nodes, skipped = DSC["measured"](raw)
    require(not skipped, f"Unexpected skip in {path.name}")
    suite = ET.fromstring(raw).find("testsuite")
    if suite is None:
        raise ValueError(f"No suite in {path.name}")
    return nodes, float(suite.attrib["time"])


def _locate(
    row: Row, originals: zipfile.ZipFile, names: set[str], moved: dict[str, dict[int, int]]
) -> str:
    ref = row["implementation_ref"]
    path, start = ref.rsplit(":", 1)
    index = int(start)
    current = (ROOT / path).read_text(encoding="utf-8").splitlines()
    changed = path in names
    prior = originals.read(path).decode().splitlines() if changed else current
    require(
        prior[index - 1].strip() == row["implementation_line"], f"Missing original anchor {ref}"
    )
    if not changed:
        return ref
    # Match entire shared line spans in context, not an arbitrary text hit.
    if path not in moved:
        moved[path] = {
            a + i + 1: b + i + 1
            for a, b, length in difflib.SequenceMatcher(
                None, prior, current, autojunk=False
            ).get_matching_blocks()
            for i in range(length)
        }
    if ref == "src/librsi/discovery/economics.py:115":
        # DSC-024 now resolves shared prerequisites over the whole static menu.
        mark = current.index("def static_paths(") + 1
    else:
        mark = moved[path][index]
        require(current[mark - 1] == prior[index - 1], f"Changed anchor {ref}")
    return f"{path}:{mark}"


def trace(archive: Manifest, live: Manifest) -> tuple[Row, set[str]]:
    """Check the frozen crosswalk before deriving contemporary line references."""
    require(sha(STORE / "traceability.json.gz") == TRACE_DIGEST, "Wrong historical crosswalk")
    matrix = read("traceability.json.gz")
    program = json.loads((HERE.parent / "program.json").read_bytes())
    tasks = {task["id"]: task for task in program["tasks"]}
    require(
        len(tasks) == len(program["tasks"]) == 362 and tasks.keys() == matrix["items"].keys(),
        "Missing historical work",
    )
    require(
        len(program["blocks"]) == 51 and program["blocks"].keys() == matrix["blocks"].keys(),
        "Block drift",
    )
    require(
        all(archive.get(p) == h for p, h in matrix["linked_source_sha256"].items()),
        "Unrecognized predecessor source",
    )
    require(matrix["source"]["sha256"] == PAST["HANDOFF"], "Wrong original handoff")
    blocks = matrix["blocks"]
    for key, block in program["blocks"].items():
        entry = blocks[key]
        require(all(entry[k] == block[k] for k in ("name", "depends_on")), f"Block mismatch {key}")
        require(
            entry["wave"] == 1 + max((blocks[b]["wave"] for b in entry["depends_on"]), default=0),
            f"Invalid wave {key}",
        )
        require(
            entry["items"] == [k for k, row in tasks.items() if row["block"] == key],
            f"Mismatched block {key}",
        )
    require(
        sum(len(r["depends_on"]) for r in blocks.values()) == 127
        and max(r["wave"] for r in blocks.values()) == 27,
        "Predecessor graph drift",
    )
    history = ROOT / matrix["junit"]["path"]
    require(sha(history) == matrix["junit"]["compressed_sha256"], "Wrong predecessor test report")
    old, _ = _nodes(history)
    require(
        len(old) == 2034 and matrix["junit"]["cases"].keys() <= old, "Invalid historical test count"
    )
    for selector, cases in matrix["selector_cases"].items():
        require(
            sorted(cases) == DSC["select"](old, selector),
            f"Incorrect historical selector {selector}",
        )
    moved: dict[str, dict[int, int]] = {}
    with zipfile.ZipFile(PAST["DELTA"]) as originals:
        names = set(originals.namelist())
        for key, task in tasks.items():
            row = matrix["items"][key]
            require(
                all(task[k] == row[v] for k, v in TRACE_COLUMNS.items()),
                f"Requirement changed {key}",
            )
            if key.startswith("DSC-"):
                require(
                    DSC["task_digest"](task) == row["recorded_task_sha256"], f"Wrong DSC task {key}"
                )
            require(
                set(row["illustrative_executed_cases"]) <= old, f"Missing historical example {key}"
            )
            require(
                bool(row["illustrative_executed_cases"]) == (key != "AUD-007"),
                f"Missing direct example {key}",
            )
            for name in (*task["changes"], *task["evidence"]):
                if name not in live:
                    require(
                        any(f.startswith(name.rstrip("/") + "/") for f in live),
                        f"Missing {key} input {name}",
                    )
            selectors = row["pytest_selectors"] + row["additional_regression_selectors"]
            cases = {case for selector in selectors for case in matrix["selector_cases"][selector]}
            require(len(cases) == row["matched_cases"], f"Wrong historical matches {key}")
            row["candidate_ref"] = _locate(row, originals, names, moved)
            row["changed_inputs"] = [
                k for k in task["changes"] if k in live and archive.get(k) != live[k]
            ]
            row["priority"] = task["priority"]
            row["owner"] = task["owner"]
    require(
        Counter(row["evidence_class"] for row in matrix["items"].values())
        == {"R": 90, "N": 60, "S": 196, "B": 15, "U": 1},
        "Evidence classification changed",
    )
    require(
        [k for k, row in tasks.items() if row["status"] != "verified"] == ["E2E-009"],
        "Historical conclusion drift",
    )
    return matrix, old


def _source_digest(manifest: Manifest) -> str:
    names = {
        name.removeprefix("src/librsi/"): value
        for name, value in manifest.items()
        if name.startswith("src/librsi/") and name.endswith(".py")
    }
    return hashlib.sha256(json.dumps(names, sort_keys=True).encode()).hexdigest()


def _costs(samples: list[Row]) -> Row:
    result = {}
    for unit in ("cpu_ms", "wall_ms"):
        values = [row[unit] for row in samples]
        require(
            all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in values),
            "Invalid timing",
        )
        result[unit] = dict(min=min(values), median=statistics.median(values), max=max(values))
    return result


def times(archive: Manifest, live: Manifest, *, correction: bool = False) -> Row:
    """Validate like-for-like workloads. Report regressions as well as improvements."""
    sizes = {"improvement": PROBES["improvement"]} if correction else PROBES
    prefix = "calibration-" if correction else ""
    samples: Row = {}
    checks: Row = {}
    versions = set()
    for label, manifest in (("old", archive), ("new", live)):
        revision = _source_digest(manifest)
        runs = [read(f"{prefix}{label}-{key}.json") for key in ("a", "b")]
        for run in runs:
            require(
                run["inputs"] == revision and run["runs"].keys() == sizes.keys(),
                "Mismatched installed sources",
            )
            versions.add((run["python"], run["sqlite"]))
        for case, size in sizes.items():
            pair = [doc["runs"][case] for doc in runs]
            require(
                all(len(item["subsequent"]) == 3 and item["size"] == size for item in pair),
                "Probe size drift",
            )
            rows = [r for group in pair for r in group["subsequent"]]
            for row in [*(group["first"] for group in pair), *rows]:
                # Timings, OS page allocation and serialized time fields may vary.
                evidence = {
                    k: v for k, v in row["check"].items() if k not in ("account_chars", "db_bytes")
                }
                require(
                    evidence == checks.setdefault(case, evidence),
                    f"Changed bill or result in {case}",
                )
            for op in rows[0]:
                if op == "check":
                    continue
                key = f"{case}.{op}"
                data = samples.setdefault(key, dict(primary=(case, op) in PRIMARY))
                data[label] = _costs([row[op] for row in rows])
    require(
        len(versions) == 1 and all("new" in r and "old" in r for r in samples.values()),
        "Environment or measurement drift",
    )
    if correction:
        return {"samples": samples, "checks": checks, "python_sqlite": list(versions.pop())}
    require(
        checks["discovery"] == checks["sessions"]
        and checks["sessions"]["calls"] == 98
        and checks["sessions"]["spent"] == {"dollars": 49},
        "Unexpected session bill",
    )
    require(
        checks["improvement"]["units"] == checks["improvement"]["calls"] == 640,
        "Unexpected improvement bill",
    )
    require(
        checks["catalog"]["retained"] == 31 and checks["library"]["retained"] == 63,
        "Invalidation mismatch",
    )
    return {"samples": samples, "checks": checks, "python_sqlite": list(versions.pop())}


def selection() -> list[Row]:
    report = read("selection.json")
    require(
        report["samples"] == 5 and [case["releases"] for case in report["runs"]] == [24, 240],
        "Wrong scan sizes",
    )
    for case in report["runs"]:
        n = case["releases"]
        require(case["reports"] == n // 3, "Incorrect report count")
        for label, calls in (
            ("embedded", 0),
            ("http", n // 12),
            ("separate_http", n + math.ceil(n / 48)),
        ):
            result = case[label]
            repeat = result["subsequent"]
            require(
                len(repeat) == 5
                and result["warmed_requests"] == calls
                and all(row["requests"] == calls for row in repeat),
                "Incorrect request count",
            )
            require(
                result["warmed_selects"] > 0
                and all(r["body_bytes"] == result["warmed_bytes"] for r in repeat),
                "Traffic mismatch",
            )
            times = _costs(repeat)
            for unit in ("wall", "cpu"):
                require(
                    times[unit + "_ms"]["median"] == result["warmed_median_ms"][unit],
                    "Mismatched scan median",
                )
    return report["runs"]


def installed(live: Manifest) -> Row:
    builds = read("builds.json")
    require(builds["first"] == builds["second"] and len(builds["first"]) == 2, "Unequal builds")
    require(
        builds["inputs"] == INPUT_DIGEST
        and sha(STORE / "versions.txt") == builds["versions"]
        and sha(STORE / "runtime.txt") == builds["runtime"],
        "Installed input or dependency drift",
    )
    require(
        all(builds["previous"][k] != v for k, v in builds["first"].items()),
        "Candidate and predecessor conflated",
    )
    original = read("integrated-builds.json")
    require(
        original["inputs"] == FIX["OLD"]
        and original["first"] == original["second"]
        and original["first"][HOST["WHEEL"]] == FIX["PILOT_WHEEL"]
        and original["versions"] == builds["versions"]
        and original["previous"] == builds["previous"],
        "Mismatched integrated distribution",
    )
    intermediate = read("preparation-builds.json")
    require(
        intermediate["inputs"] == FIX["MIDDLE"]
        and intermediate["first"] == intermediate["second"]
        and intermediate["first"][HOST["WHEEL"]] == FIX["MIDDLE_WHEEL"]
        and builds["first"][HOST["WHEEL"]] == FIX["FINAL_WHEEL"]
        and intermediate["versions"] == builds["versions"]
        and intermediate["previous"] == builds["previous"],
        "Mismatched corrected distributions",
    )
    audit = read("certified-install.json")
    setup = read("rc-install.json")
    initial = read("install.json")
    require(
        all(doc.pop("import_seconds") > 0 for doc in [audit, setup, initial])
        and audit == setup == initial
        and read("certified-sessions.json") == read("sessions.json")
        and read("certified-pack-http.json") == read("pack-http.json")
        and read("rc-sessions.json") == read("sessions.json")
        and read("rc-pack-http.json") == read("pack-http.json"),
        "Corrected wheel diverged from prior examples",
    )
    DSC["validate_installation"](read("rc-discovery.json"))
    DSC["validate_installation"](read("certified-discovery.json"))
    require(
        audit["exchange"] == "private, 3 web assets, embedded"
        and audit["recommendation"] == "qualified",
        "Incomplete wheel",
    )
    require(
        audit["verified_members"] == len([p for p in live if p.startswith("src/librsi/")]),
        "Wheel member mismatch",
    )
    DSC["validate_installation"](read("discovery.json"))
    sessions = read("sessions.json")
    for key in ("accuracy", "combined"):
        case = sessions[key]
        require(
            case["status"] == "paused"
            and case["audit_supported"]
            and case["spent"] == {"dollars": 83}
            and case["target_met"]
            and case["reason"] == "diminishing_returns",
            "Missing pause on diminishing returns",
        )
    require(
        sessions["accuracy"]["audit"]["accuracy"]["relative"] == 0.125,
        "Unexpected support accuracy",
    )
    require(
        sessions["quadratic"]["audit_supported"]
        and sessions["quadratic"]["recommended"] == {"method": "quadratic-fit"},
        "Mathematics gate failed",
    )
    require(
        all(
            sessions[k]["recommended"] is None and not sessions[k]["audit_supported"]
            for k in ("overfit", "slow_tail")
        ),
        "An adverse control was accepted",
    )
    require(sessions["missing_survey"]["status"] == "needs-information", "Missing survey accepted")
    practice = (STORE / "operator.txt").read_text()
    require(
        "Private Application research 0" in practice
        and "Restore checks 3 4 True" in practice
        and "Separate public origin prepared" in practice,
        "Incomplete private or public operation drill",
    )
    browser = read("browser.json")
    require(
        browser["engine"] == "Chromium"
        and not browser["errors"]
        and browser["synthetic"]
        and browser["initial"] == browser["final"] == 10
        and browser["reports"] == 11
        and len(browser["resolutions"]) == 3
        and "withdraw" in browser["flow"]
        and "outside minimum" in browser["private"],
        "Incomplete browser interaction",
    )
    for image, width in (
        ("01-registry", 1440),
        ("02-fit", 1440),
        ("03-contrary", 1440),
        ("04-phone", 390),
        ("05-review", 1360),
    ):
        data = (STORE / (image + ".png")).read_bytes()
        require(
            data[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(data[16:20]) == width,
            "Missing or different viewport",
        )
    first = read("pack-embedded.json")
    second = read("pack-http.json")
    require(
        first.pop("transport") == "embedded"
        and second.pop("transport") == "loopback"
        and first == second,
        "HTTP and local demonstrations differ",
    )
    return PACKING["check"](second)


def compatibility(live: Manifest, passed: set[str] | None) -> Row:
    """Use original execution IDs and account for changed tests in later passes."""
    early = STORE / "compatibility.sha256"
    require(sha(early) == COMPAT_DIGEST, "Wrong early inventory")
    prior = DSC["manifest"](early)
    different = sorted(k for k in live if live[k] != prior.get(k))
    changed = {k for k in different if k.startswith("tests/test_")}
    require(
        changed
        == {f"tests/test_exchange_{s}.py" for s in ("release", "workers", "example", "selector")},
        "Changed supplementary tests",
    )
    results: Row = {}
    controls: tuple[set[str], set[str], set[str], set[str]] | None = None
    for lane in ("3.13", "3.14"):
        original, old_time = _nodes(STORE / f"initial-{lane}.xml.gz")
        latest, new_time = _nodes(STORE / f"{lane}.xml.gz")
        corrected, delta_time = _nodes(STORE / f"prepare-{lane}.xml.gz")
        screen, screen_time = _nodes(STORE / f"screen-{lane}.xml.gz")
        require(
            len(screen) == 10
            and FIX["CALIBRATION"] in screen
            and screen <= _nodes(STORE / "screen-3.12.xml.gz")[0],
            "Different calibration controls",
        )
        combined = original | latest
        require(
            len(corrected) == 8
            and FIX["CASE"] in corrected
            and len(combined | corrected) == 221
            and corrected <= _nodes(STORE / "fix.xml.gz")[0],
            "Different correction tests",
        )
        files = {n.split("::")[0] for n in latest}
        require(
            changed <= files
            and len(original) == 153
            and len(latest) == 88
            and len(combined) == 216,
            "Missing compatibility test coverage",
        )
        if controls is not None:
            require(
                controls == (original, latest, corrected, screen), "Interpreter case sets differ"
            )
        if passed:
            require(
                combined | screen | corrected <= passed,
                "Compatibility node missing from complete run",
            )
            require(
                latest == {n for n in passed if n.split("::")[0] in files},
                "A focused test was omitted",
            )
        controls = original, latest, corrected, screen
        results[lane] = dict(
            earlier=len(original),
            earlier_seconds=old_time,
            later=len(latest),
            later_seconds=new_time,
            distinct=len(combined),
            correction=len(corrected),
            correction_seconds=delta_time,
            calibration=len(screen),
            calibration_seconds=screen_time,
            all_distinct=len(combined | corrected | screen),
        )
    return dict(versions=results, changed=different)


def full(live: Manifest, old: set[str], matrix: Row) -> tuple[Row, set[str]]:
    success, seconds = FIX["first_run"]()
    passed, additions = FIX["add_passes"](success, _nodes)
    prior, replacement = FIX["moved_argument"](PAST["DELTA"])
    require(old - passed == {prior} and replacement in passed, "Unmapped prior case")
    original_names = (old - {prior}) | {replacement}
    report = read("coverage.json.gz")
    first_totals = DSC["coverage_totals"](report, FIX["version"](live))
    rows, totals = FIX["coverage"](report, first_totals)
    report = {"files": rows}
    require(len(passed) == 2226 and totals["modules"] == 310, "Test or module count changed")
    packages: dict[str, Counter[str]] = {}
    for name, measures in report["files"].items():
        scope = name.split("/")[2]
        package = packages.setdefault("top level" if scope.endswith(".py") else scope, Counter())
        package.update(
            {
                k: measures["summary"][k]
                for k in ("num_statements", "covered_lines", "num_branches", "covered_branches")
            }
        )
        package["modules"] += 1
    breakdown: Row = {}
    for key, package in packages.items():
        breakdown[key] = dict(package)
        breakdown[key]["percent"] = round(
            100
            * (package["covered_lines"] + package["covered_branches"])
            / (package["num_statements"] + package["num_branches"]),
            3,
        )
    matched = set()
    for key, row in matrix["items"].items():
        selectors = row["pytest_selectors"] + row["additional_regression_selectors"]
        cases = {n for selector in selectors for n in DSC["select"](passed, selector)}
        matched.update(cases)
        if not selectors:
            if key == "AUD-007":
                cases.update(
                    DSC["select"](
                        passed,
                        "tests/test_exchange_release.py::test_aud_007_build_contract_offline",
                    )
                )
            else:
                cases.update(row["illustrative_executed_cases"])
        require(cases and cases <= passed, f"Unresolved test reference {key}")
        row["candidate_cases"] = len(cases)
        source, number = row["candidate_ref"].rsplit(":", 1)
        coverage = report["files"].get(source)
        row["line_status"] = "outside runtime coverage"
        if coverage:
            line = int(number)
            row["line_status"] = (
                "executed"
                if line in coverage["executed_lines"]
                else "unexecuted"
                if line in coverage["missing_lines"]
                else "non-executable"
            )
    return dict(
        **additions,
        initial_coverage=first_totals,
        passed=len(passed),
        previous=len(old),
        additional=len(passed - original_names),
        renamed_case={prior: replacement},
        seconds=seconds,
        selector_matches=len(matched),
        coverage=totals,
        packages=breakdown,
    ), passed


def register(live: Manifest, passed: set[str] | None) -> Row:
    work = json.loads((HERE / "register.json").read_bytes())
    items = work["items"]
    ids = {f"REV-{i}" for i in range(1, 5)} | {f"EX-{i}" for i in range(1, 9)}
    require(
        len(items) == len(ids) and {t["id"] for t in items} == ids, "Incomplete review register"
    )
    require(
        work["predecessor"]["program_sha256"] == live["docs/implementation/program.json"],
        "Predecessor drift",
    )
    waves: dict[str, int] = {}
    for task in items:
        key = task["id"]
        incoming = task["depends_on"]
        require(
            set(incoming) <= waves.keys() and len(set(incoming)) == len(incoming),
            f"Broken prerequisite {key}",
        )
        wave = 1 + max((waves[d] for d in incoming), default=0)
        require(task["wave"] == wave, f"Unexpected wave {key}")
        waves[key] = wave
        require(
            all(
                task[f]
                for f in ("owner", "scope", "acceptance", "limit", "sources", "tests", "results")
            ),
            f"Incomplete contract {key}",
        )
        require(
            set(task["sources"] + task["tests"]) <= live.keys(), f"Unresolved sources for {key}"
        )
        if passed:
            require(task["status"] == "verified", f"Undelivered item {key}")
            require(
                all((STORE / name).is_file() for name in task["results"]), f"Missing evidence {key}"
            )
            tests = set()
            for selector in task["tests"]:
                cases = DSC["select"](passed, selector)
                require(bool(cases), f"Missing test execution {selector}")
                tests.update(cases)
            task["case_count"] = len(tests)
    require(
        max(waves.values()) == 7 and sum(len(t["depends_on"]) for t in items) == 20,
        "Missing review dependencies",
    )
    for item in work["findings"]:
        require(
            item["file"] in live and item["test"].split("::")[0] in live, "Missing finding source"
        )
        if passed:
            cases = DSC["select"](passed, item["test"])
            require(bool(cases), f"Finding without a passing regression {item['title']}")
            item["cases"] = len(cases)
    require(len(work["findings"]) == 16 and len(work["opportunities"]) == 7, "Incomplete findings")
    return work


def kit_run(data: Row) -> Row:
    deps = HOST["dependencies"]()
    required = dict(
        line.split()[0].split("==", 1)
        for line in deps.decode().splitlines()
        if line and not line.startswith(" ")
    )
    require(
        data["browser"] in (None, read("browser.json"))
        and data["requirements"] == hashlib.sha256(deps).hexdigest()
        and len(required) == 14,
        "Changed server closure or user journey",
    )
    rows = data["measurements"]
    require(
        [r["python"] for r in rows] == ["3.12.14", "3.13.5", "3.14.10"]
        and 0 < data["archive_bytes"] < 1_000_000
        and all(
            r["packages"] == required
            and r["restored"]
            and (r["releases"], r["assets"], r["readers"]) == (10, 3, 4)
            and 0 < r["installed_bytes"] < 15_000_000
            for r in rows
        ),
        "Unexpected server environment or behavior",
    )
    return data


def public(host: Row) -> Row:
    record = read("public.json")
    runpy.run_path(str(HERE / "public_check.py"))["validate"](record)
    require(
        record["wheel"] == FIX["FINAL_WHEEL"]
        and record["kit"] == host["archive"]
        and record["actions"]
        == [
            "create",
            *(["grant"] * 4),
            "submit",
            "published",
            "replicate",
            "replicate",
            "withdraw",
        ],
        "Public exercise did not use the correct builds or transitions",
    )
    for key, owner in (
        ("offer", "origin"),
        ("corroborate", "north"),
        ("use", "owner"),
        ("dispute", "east"),
    ):
        gain = (
            math.fsum(PACKING["score"](f"outside-{owner}-{i}", owner == "east") for i in range(512))
            / 512
        )
        require(
            abs(gain - record["steps"][key]["gain"]) < 1e-14,
            "Changed public exercise result for " + owner,
        )
    return record


def review(*, pending: bool = False) -> Row:
    live = sources()
    integrated = FIX["version"](live)
    original = kit_run(read("host.json"))
    interim = kit_run(read("rc-host.json"))
    host = kit_run(read("certified-host.json"))
    require(
        original["browser"] == read("browser.json")
        and original["archive"] == read("integrated-server-kit.json")[HOST["PYZ"]]
        and host["browser"] == original["browser"]
        and interim["archive"] == read("preparation-server-kit.json")[HOST["PYZ"]]
        and host["archive"] == read("server-kit.json")[HOST["PYZ"]]
        and host["requirements"] == interim["requirements"] == original["requirements"],
        "Server build drift",
    )
    archive = PAST["inventory"]()
    matrix, old = trace(archive, live)
    passed = None
    run = None
    if not pending:
        run, passed = full(live, old, matrix)
    work = register(live, passed)
    architecture = GRAPH["compare"](archive, live, PAST["DELTA"])
    now = architecture["current"]
    require(
        now["modules"] == 310
        and architecture["previous"]["modules"] == 298
        and not now["eager_cycles"]
        and not now["areas"]["exchange"]["imported_by"],
        "Check runtime import changes",
    )
    if run:
        require(
            {k: a["modules"] for k, a in now["areas"].items()}
            == {k: a["modules"] for k, a in run["packages"].items()},
            "Runtime package count differs between static review and coverage",
        )
    benchmarks = times(archive, integrated)
    corrected = times(archive, live, correction=True)
    require(
        corrected["checks"]["improvement"] == benchmarks["checks"]["improvement"]
        and corrected["python_sqlite"] == benchmarks["python_sqlite"]
        and set(corrected["samples"]) == {"improvement.start", "improvement.replay"},
        "Finalist correction changed improvement probe",
    )
    return dict(
        architecture=architecture,
        host=host,
        public=public(host),
        integrated_builds=read("integrated-builds.json"),
        pilot=FIX["pilot"](),
        preparation_builds=read("preparation-builds.json"),
        reserve=FIX["reserve_study"](),
        program=work,
        matrix=matrix,
        full=run,
        inputs=len(live),
        builds=read("builds.json"),
        compatibility=compatibility(integrated, passed),
        packing=installed(live),
        benchmarks=benchmarks,
        corrected_times=corrected,
        selection=selection(),
    )
