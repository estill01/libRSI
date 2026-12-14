"""Reconcile the original release run and a narrow follow-up without rewriting either."""

from __future__ import annotations

import ast
import difflib
import gzip
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STORE = HERE / "evidence"
OLD = "f4cce3c93a60bfce21c5eec5408a8d86513151850b5a7dd4cf4c4c3ccbbc545b"
MIDDLE = "1adcbb9fecfa55b864e87aa7394caf4a30e64f3525a45f23c0d7cce31f22d1b9"
CHANGED = "src/librsi/sessions/rounds.py"
CASE = "tests/test_session_integration.py::test_setup_rechecks_serving_point_after_adoption"
NEW = "f61c5c20468ed321e9580f869cba8fbc1fbd2360c68b8d2ec89e60af24aebd3b"
ENGINE = "src/librsi/autonomous/engine.py"
NEW_TESTS = "tests/test_exchange_calibration.py"
CALIBRATION = (
    "tests/test_calibrated_evaluation.py::test_direct_constraints_validation_and_monitoring"
)
FAILURES = {
    CASE: "assert 'inadequate_evidence' == 'budget_exhausted'",
    CALIBRATION: "assert 'no-eligible-proposal' == 'qualified'",
}
MIDDLE_WHEEL = "d7885dd84b28cbfabcc1b42ebcdec63bbe861206a17a2428d90b5808c5eedae2"
FINAL_WHEEL = "64a55c850e7a66888a511e20e0aee831ec3373d09d42d6cacffad92c859a708f"
type Row = dict[str, Any]


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def version(inputs: dict[str, str]) -> dict[str, str]:
    """Attribute reused results only to unchanged files, retaining each input snapshot."""

    def prior(key: str, digest: str) -> dict[str, str]:
        raw = (STORE / (key + ".sha256")).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, "Unexpected " + key + " inventory")
        result = {line[66:]: line[:64] for line in raw.decode().splitlines()}
        require(len(result) == 1172, "Incomplete " + key + " inventory")
        return result

    before = prior("integrated", OLD)
    first = prior("preparation", MIDDLE)
    require(
        before.keys() == first.keys() and {k for k in first if before[k] != first[k]} == {CHANGED},
        "Unexpected first correction",
    )
    require(
        inputs.keys() == first.keys() | {NEW_TESTS}
        and {k for k in first if first[k] != inputs[k]} == {ENGINE, "docs/autonomous.md"},
        "Unexpected final correction",
    )
    for name in (CHANGED, ENGINE, "docs/autonomous.md"):
        original = gzip.decompress((STORE / ("integrated-" + Path(name).name + ".gz")).read_bytes())
        require(hashlib.sha256(original).hexdigest() == before[name], "Missing original " + name)
    return before


def first_run() -> tuple[set[str], float]:
    """Require both observed failures and their original reasons, with zero skips."""
    doc = ET.fromstring(gzip.decompress((STORE / "full.xml.gz").read_bytes()))
    (suite,) = list(doc.iter("testsuite"))
    require(
        all(
            suite.get(k) == str(v)
            for k, v in {"tests": 2218, "failures": 2, "errors": 0, "skipped": 0}.items()
        ),
        "Unexpected integrated result counts",
    )
    successes: set[str] = set()
    failures: set[str] = set()
    for case in suite.iter("testcase"):
        parts = case.attrib["classname"].split(".")
        require(parts[0] == "tests" and all(k.isidentifier() for k in parts), "Unknown test path")
        at = next(i for i, k in enumerate(parts) if k.startswith("test_"))
        name = "/".join(parts[: at + 1]) + ".py"
        node = "::".join([name, *parts[at + 1 :], case.attrib["name"]])
        require(
            (ROOT / name).is_file()
            and node not in successes | failures
            and case.find("error") is None
            and case.find("skipped") is None,
            f"Missing or duplicate test {node}",
        )
        failure = case.find("failure")
        if failure is None:
            successes.add(node)
        else:
            detail = failure.attrib["message"]
            require(node in FAILURES and FAILURES[node] in detail, "Different original failure")
            failures.add(node)
    require(len(successes) == 2216 and failures == FAILURES.keys(), "Unexpected failing tests")
    return successes, float(suite.attrib["time"])


def add_passes(
    successes: set[str], nodes: Callable[[Path], tuple[set[str], float]]
) -> tuple[set[str], Row]:
    correction, time1 = nodes(STORE / "fix.xml.gz")
    related, time2 = nodes(STORE / "prepare-3.12.xml.gz")
    screen, time3 = nodes(STORE / "screen-3.12.xml.gz")
    installed, time4 = nodes(STORE / "wheel.xml.gz")
    added = {v for v in screen if v.startswith(NEW_TESTS + "::")}
    require(
        len(correction) == 17
        and len(related) == 8
        and not correction & related
        and correction - successes == {CASE}
        and related <= successes
        and len(screen) == 20
        and len(added) == 8
        and screen - successes == added | {CALIBRATION}
        and installed == FAILURES.keys(),
        "Incomplete follow-up test evidence",
    )
    all_cases = correction | related | screen | installed
    return successes | all_cases, dict(
        initial_passed=len(successes),
        initial_failed=sorted(FAILURES),
        followup_passed=len(all_cases),
        followup_seconds=round(time1 + time2 + time3 + time4, 3),
        preparation_cases=len(correction | related),
        calibration_cases=len(screen),
        wheel_cases=len(installed),
        new_controls=len(added),
        changed_sources=[CHANGED, ENGINE],
    )


def _replace_module(name: str, filename: str) -> Row:
    measured = json.loads(gzip.decompress((STORE / filename).read_bytes()))
    require(
        measured["meta"]["branch_coverage"] and set(measured["files"]) == {name},
        "Wrong follow-up coverage scope",
    )
    unit = measured["files"][name]
    prior = STORE / ("integrated-" + Path(name).name + ".gz")
    old = gzip.decompress(prior.read_bytes()).decode().splitlines()
    new = (ROOT / name).read_text().splitlines()
    edits = [
        (a, b, c, d)
        for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        if tag != "equal"
    ]
    if name == CHANGED:
        require(
            all(1042 <= a <= b <= 1052 and 1042 <= c <= d <= 1055 for a, b, c, d in edits)
            and len(edits) >= 1,
            "Unexpected change outside paid setup",
        )
        lines = {1046, 1047, 1048, 1049, 1053, 1054}
        branches = {(1046, 1047), (1046, 1055), (1048, 1049), (1048, 1055)}
    else:
        require(
            name == ENGINE
            and all(295 <= a <= b <= 334 and 295 <= c <= d <= 349 for a, b, c, d in edits)
            and len(edits) >= 1,
            "Unexpected change outside finalist selection",
        )
        lines = {300, 305, 306, 307, 312, 318, 319, 340, 348, 349}
        branches = {(306, 307), (306, 312), (312, 318), (312, 319), (348, 349), (348, 350)}
    touched = {n + 1 for _, _, a, b in edits for n in range(a, b)}
    covered = set(unit["executed_lines"])
    edges = {tuple(edge) for edge in unit["executed_branches"]}
    require(
        covered >= lines
        and edges >= branches
        and not touched.intersection(unit["missing_lines"])
        and not any(a in touched for a, _ in unit["missing_branches"]),
        "Changed branches are not covered in " + name,
    )
    for field in ("num_statements", "covered_lines", "num_branches", "covered_branches"):
        n = unit["summary"][field]
        require(
            n == measured["totals"][field] and type(n) is int and n >= 0, "Invalid coverage count"
        )
    require(
        len(covered) == unit["summary"]["covered_lines"]
        and len(edges) == unit["summary"]["covered_branches"]
        and len(covered) + len(unit["missing_lines"]) == unit["summary"]["num_statements"]
        and len(edges) + len(unit["missing_branches"]) == unit["summary"]["num_branches"],
        "Coverage count mismatch",
    )
    return unit


def coverage(report: Row, measured: Row) -> tuple[Row, Row]:
    """Use the focused counts for both changed modules, never sum overlapping runs."""
    rows = {
        **report["files"],
        CHANGED: _replace_module(CHANGED, "fix.json.gz"),
        ENGINE: _replace_module(ENGINE, "engine.json.gz"),
    }
    counts: Row = {
        k: sum(item["summary"][k] for item in rows.values())
        for k in ("num_statements", "covered_lines", "num_branches", "covered_branches")
    }
    combined = (
        100
        * (counts["covered_lines"] + counts["covered_branches"])
        / (counts["num_statements"] + counts["num_branches"])
    )
    require(
        combined >= 90 and measured["percent"] >= 90,
        "Line and branch coverage is below the original gate",
    )
    counts.update(percent=round(combined, 4), modules=len(rows))
    return rows, counts


def followup_cases(path: Path, measured: Callable[..., tuple[set[str], set[str]]]) -> Row:
    """Check that each reported selector actually executed on the designated source."""
    name = path.name.split(".xml")[0]
    log = ("confirm-fix" if name == "fix" else name) + ".log.gz"
    body = gzip.decompress((STORE / log).read_bytes()).decode()
    raw = gzip.decompress(path.read_bytes())
    cases, skipped = measured(raw)
    (command,) = re.findall(r"^\+ (taskset .+)$", body, re.M)
    selectors = [s for s in command.split() if s.startswith("tests/")]

    def matches(case: str, selector: str) -> bool:
        return case == selector or case.startswith((selector + "[", selector + "::"))

    latest = name.startswith("screen-") or name == "wheel"
    digest = NEW if latest else MIDDLE
    check = "certified" if latest else "corrected"
    if name == "wheel":
        require(
            set(cases) == FAILURES.keys()
            and FINAL_WHEEL in body
            and "installed modules" in body
            and "site-packages/librsi/__init__.py" in body,
            "Missing installed repeat of original failures",
        )
    if name in ("fix", "screen-3.12"):
        coverage_file = "fix.json.gz" if name == "fix" else "engine.json.gz"
        content = gzip.decompress((STORE / coverage_file).read_bytes())
        require(
            hashlib.sha256(content).hexdigest() in body and "coverage run --branch" in command,
            "Follow-up coverage output differs",
        )
    require(
        not skipped
        and f"{len(cases)} passed" in body
        and digest in body
        and body.count("sha256sum --quiet -c $LAB/" + check + ".sha256") == 2
        and hashlib.sha256(raw).hexdigest() in body
        and all(any(matches(c, s) for c in cases) for s in selectors)
        and all(any(matches(c, s) for s in selectors) for c in cases),
        f"Follow-up execution mismatch for {name}",
    )
    (python,) = re.findall(r"^(3\.1[234]\.\d+) \(", body, re.M)
    return dict(
        python=python,
        passed=len(cases),
        exit_code=0,
        inputs="inputs.sha256" if latest else "preparation.sha256",
        inputs_sha256=digest,
        command=command,
        junit_sha256=hashlib.sha256(raw).hexdigest(),
        log="evidence/" + log,
    )


PILOT_MANIFEST = "0abec79d1ba699d9c9afb665f7446a6418d4b378688b4fa687244d688d4a5b7c"
PILOT_WHEEL = "f20b6b96f78c045147ebf8202d299afef1fe0c44f357da260a782508d6f4c311"


RESERVE_MANIFEST = "1d9c2d9025d737712efaa3bd5314d04d49d5bd636a044c1a25981f894c6ee862"


def pilot_files(*, reserve: bool = False) -> dict[str, bytes]:
    name = "reserve" if reserve else "pilot"
    expected = RESERVE_MANIFEST if reserve else PILOT_MANIFEST
    wheel = MIDDLE_WHEEL if reserve else PILOT_WHEEL
    summary = (STORE / (name + "-summary.json")).read_bytes()
    with zipfile.ZipFile(STORE / (name + ".zip")) as bundle:
        manifest = bundle.read("manifest.sha256")
        require(hashlib.sha256(manifest).hexdigest() == expected, "Unexpected pilot manifest")
        files = {"manifest.sha256": manifest}
        for line in manifest.decode().splitlines():
            digest, name = line.split("  ")
            raw = bundle.read(name)
            require(hashlib.sha256(raw).hexdigest() == digest, f"Pilot input changed {name}")
            files[name] = raw
        require(
            sorted(files) == sorted(bundle.namelist()) and len(files) == (15 if reserve else 11),
            "Unexpected pilot assets",
        )
        require(
            json.loads(files["data/run.json"])["wheel"] == wheel
            and files["data/summary.json"] == summary,
            "Different pilot release or summary",
        )
    return files


def recheck_pilot(*, reserve: bool = False) -> None:
    """Replay the pinned independent calculation in a disposable directory."""
    with tempfile.TemporaryDirectory(prefix="rsix-verify-") as work:
        for name, body in pilot_files(reserve=reserve).items():
            file = Path(work) / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(body)
        # Use this checkout when verifying an extracted handoff.
        for path in ["checks.py", "verify.py"] if reserve else ["verify.py"]:
            command = (
                "import runpy,sys;sys.path.insert(0,sys.argv.pop());"
                "runpy.run_path(sys.argv.pop(),run_name='__main__')"
            )
            subprocess.run(
                [sys.executable, "-IB", "-c", command, path, str(ROOT / "src")],
                cwd=work,
                check=True,
            )


def pilot() -> Row:
    """Recalculate primary contrasts from the measured integer outcomes."""
    summary = json.loads((STORE / "pilot-summary.json").read_bytes())
    receipts = pilot_files()["data/campaigns.jsonl"]
    require(
        summary["measurements_sha256"] == hashlib.sha256(receipts).hexdigest()
        and summary["freeze_sha256"]
        == "8efa59dc7f9329d11b3088c8dbd45f96dafb39b29e6d5cc78fbc774686804d87"
        and summary["receipt_counts"]
        == {"search": 48, "confirmation": 42, "verification": 42, "audit": 42}
        and summary["terminal_batches"] == 6144
        and summary["paired_decisions"] == 24
        and summary["recipient_holds"] == 7
        and summary["exchange_issued"] == 17,
        "Pilot summary mismatch",
    )
    rows = [json.loads(line) for line in receipts.splitlines()]
    require(len(rows) == 24 and len(summary["comparisons"]) == 4, "Unexpected pilot sizes")
    for key, result in summary["comparisons"].items():
        group = [r for r in rows if "_".join(r["key"][:2]) == key]
        require(
            [r["key"][2] for r in group] == list(range(6))
            and all(len(r["terminal"]) == 256 for r in group),
            "Missing campaign or terminal sample",
        )
        gain = math.fsum((b - a) / opt for r in group for a, b, opt in r["terminal"]) / 1536
        require(abs(result["exchange_minus_local"] - gain) < 1e-14, "Pilot effect changed")
    return summary


def reserve_study() -> Row:
    """Derive the reserve pilot's paired means from all four thousand terminal batches."""
    files = pilot_files(reserve=True)
    summary = json.loads(files["data/summary.json"])
    raw = files["data/campaigns.jsonl"]
    require(
        summary["measurements_sha256"] == hashlib.sha256(raw).hexdigest()
        and summary["freeze_sha256"]
        == "f25e65ae53b1e39f19a34d9dbd0d95f358e74b003786dac0139440c0e239d9c0"
        and files["original.py"] == pilot_files()["pilot.py"]
        and summary["decisions"] == 48
        and summary["terminal_cases"] == 4096
        and summary["stages"]
        == {"search": 48, "confirmation": 42, "verification": 41, "audit": 40},
        "Reserve study inputs changed",
    )
    data = [json.loads(line) for line in raw.splitlines()]
    require(len(data) == 16, "Missing scheduling decisions")
    for name in ("stable", "mixed"):
        cases = [row for row in data if row["key"][0] == name]
        require(
            [c["key"][1] for c in cases] == list(range(8))
            and all(len(c["terminal"]) == 256 for c in cases),
            "Missing decision groups",
        )
        pop = summary["populations"][name]
        effects = pop["reserve_minus"]
        for i, arm in enumerate(("local", "unreserved", "reserve")):
            ratio = math.fsum(t[i] / t[3] for r in cases for t in r["terminal"]) / 2048
            require(
                abs(pop["policies"][arm]["mean_quality"] - ratio) < 1e-14,
                "Changed scheduling quality",
            )
            if arm in effects:
                gain = math.fsum((t[2] - t[i]) / t[3] for r in cases for t in r["terminal"]) / 2048
                require(
                    abs(effects[arm]["quality_delta"] - gain) < 1e-14, "Changed scheduling contrast"
                )
    return summary


def moved_argument(delta: Path) -> tuple[str, str]:
    """Pytest numbers long arguments by index. Check the original syntax and assertion."""
    path = "tests/test_block25_cross_domain_agnosticism.py"
    name = "test_domain_audit_rejects_repository_fields_software_branches_and_adapter_leaks"

    def cases(blob: bytes) -> tuple[list[str], list[str]]:
        (fn,) = (
            node
            for node in ast.parse(blob).body
            if isinstance(node, ast.FunctionDef) and node.name == name
        )
        (decorator,) = fn.decorator_list
        if not isinstance(decorator, ast.Call) or not isinstance(
            decorator.args[1], (ast.Tuple, ast.List)
        ):
            raise ValueError("Unexpected test parametrization")
        return [ast.dump(v) for v in decorator.args[1].elts], [ast.dump(v) for v in fn.body]

    with zipfile.ZipFile(delta) as archive:
        original, check = cases(archive.read(path))
    current, body = cases((ROOT / path).read_bytes())
    require(
        check == body
        and len(original) == 30
        and len(current) == 36
        and set(original) <= set(current)
        and original[15] == current[21],
        "Unverified pytest parameter change",
    )

    def node(i: int) -> str:
        return f"{path}::{name}[source{i}-software-only target branch: software-repository]"

    return node(15), node(21)
