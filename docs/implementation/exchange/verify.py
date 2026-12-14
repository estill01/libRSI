"""Verify the qualification and handoff from source. No service or network needed.

Normal use is read-only. Recording requires a new qualification file, both
types of distributions, a completed regression run and a tested offline report.
The manifest checks consistency. Validate its origin using an independent copy
of the handoff checksum before trusting a bundle.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import runpy
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RECORD = HERE / "qualification.json"
CHECKS = runpy.run_path(str(HERE / "reconcile.py"))
HOST = CHECKS["HOST"]
STORE: Path = CHECKS["STORE"]
require = CHECKS["require"]
sha = CHECKS["sha"]
read = CHECKS["read"]
type Row = dict[str, Any]


def files() -> dict[str, str]:
    """Include the follow-up tools and generated report, outside the tested input set."""
    result = {}
    for path in sorted(HERE.rglob("*")):
        relative = path.relative_to(HERE)
        if (
            path == RECORD
            or "__pycache__" in relative.parts
            or path.suffix in {".pyc", ".pyo"}
            or any(k.startswith(".") for k in relative.parts)
        ):
            continue
        require(not path.is_symlink() and path.resolve() == path, f"Linked artifact {relative}")
        if path.is_file():
            result[relative.as_posix()] = sha(path)
    return result


def equal(expected: dict[str, str], actual: dict[str, str], category: str) -> None:
    changed = sorted(k for k in set(expected) | actual.keys() if expected.get(k) != actual.get(k))
    require(not changed, f"{category} drift at {changed[:5]}")


def verify_dist(directory: Path, hashes: dict[str, str]) -> None:
    expected = {k: sha(directory / k) for k in hashes}
    equal(hashes, expected, "Distribution")
    with zipfile.ZipFile(directory / HOST["WHEEL"]) as wheel:
        expected_members = HOST["expected"]()
        del expected_members["__main__.py"]
        expected_members["librsi-0.3.0.dist-info/licenses/LICENSE"] = expected_members.pop(
            "LICENSE"
        )
        require(
            {k for k in wheel.namelist() if k.startswith("librsi/")}
            == {k for k in expected_members if k.startswith("librsi/")}
            and all(wheel.read(k) == payload for k, payload in expected_members.items()),
            "Source and installed payload differ",
        )


def log(name: str) -> str:
    return gzip.decompress((STORE / f"{name}.log.gz").read_bytes()).decode()


def checks(result: Row) -> dict[str, Any]:
    """Bind the preserved logs, measured outcomes and test invocations to the report."""
    builds = result["integrated_builds"]
    corrected = result["preparation_builds"]
    current = result["builds"]
    original = read("host.json")
    lines = {
        "historical": [
            "Recovered 58 of 1126 files",
            "Public regression checks 18 flagged []",
            "Verified the restored DSC release.",
        ],
        "static": [
            "All checks passed!",
            "605 files already formatted",
            "372 source files",
            "node --check",
            "No broken requirements found.",
            "uv lock --offline --check",
            "systemd-analyze --user verify",
            "git diff --check",
            builds["module_identity"],
            builds["inputs"],
        ],
        "build": [
            "Matched source inventories, canonical sdists and wheels.",
            "No broken requirements found.",
            *builds["first"].values(),
            builds["inputs"],
        ],
        "consumer": [
            "tools/check_install.py",
            "examples/shared_learning.py --http",
            "qualify_discovery.py --clients",
            "qualify_sessions.py",
            "examples/local_validation.py",
            "examples/local_hypothesis.py",
            "librsi-mcp --help",
            "librsi-http --help",
            "packing_check.py",
            *[
                sha(STORE / name)
                for name in (
                    "discovery.json",
                    "sessions.json",
                    "pack-embedded.json",
                    "pack-http.json",
                    "install.json",
                )
            ],
        ],
        "guide": [(STORE / "operator.txt").read_text().strip()],
        "browser": [read("browser.json")["flow"]],
        "benchmarks": [
            "tests.exchange_performance --packages 24 240 --samples 5",
            *[sha(STORE / f"{name}.json") for name in ("old-a", "new-a", "new-b", "old-b")],
        ],
        "host": [original["archive"], original["requirements"]],
        "delta-static": [
            "All checks passed!",
            "1 file already formatted",
            "no issues found in 1 source file",
            corrected["module_identity"],
            corrected["inputs"],
        ],
        "rebuild": [
            "Matched source inventories, canonical sdists and wheels.",
            "No broken requirements found.",
            *corrected["first"].values(),
            corrected["inputs"],
            "cmp $LAB/installed-rc.txt $LAB/installed-final.txt",
        ],
        "rc-consumer": [
            "tools/check_install.py",
            "qualify_discovery.py",
            "qualify_sessions.py",
            "examples/shared_learning.py --http",
            "cmp $LAB/operator.txt $LAB/rc-guide.txt",
            *[
                sha(STORE / ("rc-" + k + ".json"))
                for k in ("install", "sessions", "discovery", "pack-http")
            ],
        ],
        "rc-host": [
            sha(STORE / "rc-host.json"),
            read("rc-host.json")["archive"],
            read("rc-host.json")["requirements"],
            "systemd-analyze --user verify",
            "sha256sum -c SHA256SUMS",
        ],
        "certified-build": [
            "Matched source inventories, canonical sdists and wheels.",
            "No broken requirements found.",
            "All checks passed!",
            "2 files already formatted",
            "no issues found in 1 source file",
            current["module_identity"],
            current["inputs"],
            *current["first"].values(),
            "cmp $LAB/installed-certified.txt $LAB/installed-final.txt",
        ],
        "certified-consumer": [
            "tools/check_install.py",
            "qualify_discovery.py",
            "qualify_sessions.py",
            "examples/shared_learning.py --http",
            current["first"][HOST["WHEEL"]],
            *[
                sha(STORE / ("certified-" + k + ".json"))
                for k in ("install", "sessions", "discovery", "pack-http")
            ],
        ],
        "certified-host": [
            sha(STORE / "certified-host.json"),
            result["host"]["archive"],
            result["host"]["requirements"],
            "systemd-analyze --user verify",
            "sha256sum -c SHA256SUMS",
            "--chromium",
        ],
        "public": [
            sha(HERE / "public_check.py"),
            sha(STORE / "public.json"),
            "$LAB/certified-install/bin/python -IB docs/implementation/exchange/public_check.py",
            "$LAB/certified-server $LAB/slim-13/bin/python",
        ],
        "calibration-times": [
            current["inputs"],
            "tests/exchange_baseline.py --cases improvement --samples 3",
            *[
                sha(STORE / f"calibration-{name}.json")
                for name in ("old-a", "new-a", "new-b", "old-b")
            ],
        ],
        "tutorial": ["Kit examples verified", "three grants and one matching backup"],
    }
    for name, snippets in lines.items():
        body = log(name)
        require(all(k in body for k in snippets), f"Missing output in {name} log")
    for record, dir_name, log_name in (
        (builds, "final", "build"),
        (corrected, "corrected", "rebuild"),
        (current, "certified", "certified-build"),
    ):
        for key, value in record["first"].items():
            for block in ("first", "second"):
                require(
                    f"{value}  $LAB/{dir_name}/{block}/dist/{key}" in log(log_name),
                    "Unmatched build",
                )
    require(
        json.loads(log("browser").strip().splitlines()[-1]) == read("browser.json"),
        "Mismatched browser output",
    )
    require(
        read("server-kit.json")[HOST["PYZ"]] == result["host"]["archive"]
        and read("server-kit.json")[HOST["REQ"]] == result["host"]["requirements"],
        "Mismatched server artifacts",
    )
    require(
        all(
            sha(ROOT / k) == v
            for k, v in read("server-kit.json").items()
            if k.startswith(("deploy/", "docs/", "examples/"))
        ),
        "Mismatched server guide",
    )
    return {k: {"exit_code": 0, "log": f"evidence/{k}.log.gz"} for k in lines}


def runs() -> Row:
    measured = {}
    for name, count, lane in (
        ("initial-3.13", 153, "3.13.5"),
        ("initial-3.14", 153, "3.14.10"),
        ("3.13", 88, "3.13.5"),
        ("3.14", 88, "3.14.10"),
        ("full", 2216, "3.12.14"),
    ):
        body = log(name)
        initial = name.startswith("initial-")
        manifest = "compatibility.sha256" if initial else "integrated.sha256"
        raw = gzip.decompress((STORE / f"{name}.xml.gz").read_bytes())
        if name == "full":
            cases, _ = CHECKS["FIX"]["first_run"]()
            skipped = set()
        else:
            cases, skipped = CHECKS["DSC"]["measured"](raw)
        commands = re.findall(r"^\+ python -m pytest (.*)$", body, re.M)
        require(
            len(commands) == 1
            and lane in body
            and f"{count} passed" in body
            and len(cases) == count
            and not skipped,
            f"Inconsistent execution for {name}",
        )
        if name == "full":
            require(
                "--cov=librsi --cov-branch" in commands[0]
                and CHECKS["FIX"]["OLD"] in body
                and "2 failed, 2216 passed, 24 warnings" in body
                and all("FAILED " + k in body for k in CHECKS["FIX"]["FAILURES"])
                and "Required test coverage of 90.0% reached" in body
                and all(
                    value in (STORE / "after-full.txt").read_text()
                    for value in [
                        CHECKS["FIX"]["OLD"],
                        hashlib.sha256(raw).hexdigest(),
                        hashlib.sha256(
                            gzip.decompress((STORE / "coverage.json.gz").read_bytes())
                        ).hexdigest(),
                    ]
                ),
                "Missing integrated evidence or post-run check",
            )
        else:
            inputs = "verified.sha256" if initial else "final.sha256"
            require(
                body.count(f"cmp $LAB/{inputs} -") == 2
                and {k.split("::")[0] for k in cases}
                == {part for part in commands[0].split() if part.startswith("tests/test_")},
                f"Different selection or inputs in {name}",
            )
        measured[name] = dict(
            python=lane,
            passed=count,
            failed=sorted(CHECKS["FIX"]["FAILURES"]) if name == "full" else [],
            exit_code=int(name == "full"),
            inputs=manifest,
            inputs_sha256=sha(STORE / manifest),
            command="python -m pytest " + commands[0],
            junit_sha256=hashlib.sha256(raw).hexdigest(),
            log="evidence/" + name + ".log.gz",
        )
    for name in (
        "fix",
        "prepare-3.12",
        "prepare-3.13",
        "prepare-3.14",
        "screen-3.12",
        "screen-3.13",
        "screen-3.14",
        "wheel",
    ):
        measured[name] = CHECKS["FIX"]["followup_cases"](
            STORE / f"{name}.xml.gz", CHECKS["DSC"]["measured"]
        )
    return measured


def summarize(result: Row) -> Row:
    matrix = result["matrix"]
    rows = matrix["items"]
    graph = result["architecture"]["current"]
    work = result["program"]["items"]
    views = read("report-browser.json")
    require(
        views
        == {
            "sha256": sha(HERE / "review.html"),
            "engine": "Chromium",
            "sections": 6,
            "widths": [1440, 390, 320],
            "downloads": 5,
            "errors": [],
            "requests": [],
            "pending": False,
        },
        "Report interactions were exercised on different bytes",
    )
    report = runpy.run_path(str(HERE / "report.py"))["render"](result)
    require(report == (HERE / "review.html").read_bytes(), "Regenerate the offline report")
    return dict(
        schema=1,
        release="libRSI Exchange and project review, local 0.3.0 candidate",
        base=result["builds"]["base"],
        predecessor=result["program"]["predecessor"],
        inputs=result["inputs"],
        inputs_sha256=CHECKS["INPUT_DIGEST"],
        historical_evidence=matrix["counts"]["evidence_classes"],
        historical_status=matrix["counts"]["statuses"],
        trace=dict(
            unique_anchors=len({r["candidate_ref"] for r in rows.values()}),
            anchors=Counter(r["line_status"] for r in rows.values()),
            tasks_with_changed_inputs=sum(bool(r["changed_inputs"]) for r in rows.values()),
            historical_selectors=len(matrix["selector_cases"]),
        ),
        review=dict(
            states=Counter(r["status"] for r in work),
            waves=max(r["wave"] for r in work),
            edges=sum(len(r["depends_on"]) for r in work),
            findings=Counter(r["priority"] for r in result["program"]["findings"]),
            opportunities=len(result["program"]["opportunities"]),
        ),
        architecture=dict(
            modules=graph["modules"],
            lines=graph["lines"],
            edges=graph["possible"],
            module_level=graph["eager"],
            areas=len(graph["areas"]),
        ),
        full=result["full"],
        tests=runs(),
        compatibility=result["compatibility"],
        checks=checks(result),
        distributions=result["builds"]["first"],
        kit=read("server-kit.json"),
        packing=result["packing"],
        public=result["public"],
        timing_operations=len(result["benchmarks"]["samples"]),
        correction_timings=result["corrected_times"],
        integrated_distributions=result["integrated_builds"]["first"],
        pilot={k: v for k, v in result["pilot"].items() if k != "campaigns"},
        reserve={k: v for k, v in result["reserve"].items() if k != "campaigns"},
        preparation_distributions=result["preparation_builds"]["first"],
        limitations=[
            "Controlled local runs with simulated prices. No customer deployment, Internet service, hosted provider or registry upload.",
            "Historical scorecards refer to the reconstructed inputs. No general advantage for recursive search was established.",
            "The complete Python 3.12.14 run had failures. The corrected release uses focused repeats plus earlier results, with no second full run.",
            "Combined coverage replaces the two changed modules with their focused measurements. Python 3.13 and 3.14 had selected runs.",
            "Comparative timings and sharing pilot used the first integrated wheel. The reserve pilot used the intermediate wheel. Six or eight campaigns per condition cannot resolve general effects.",
            "The two distributions and historical comparators retain version 0.3.0. Match file hashes.",
            "Live operator identity, disclosure, availability, external calls, repeated testing and population drift require separate assessment.",
        ],
        files=files(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dist", type=Path, help="Check both supplied distributions and library payload"
    )
    parser.add_argument("--server", type=Path, help="Check the extracted dedicated hosting kit")
    parser.add_argument(
        "--outcomes",
        action="store_true",
        help="Also recheck both historical scorecards with SciPy and replay the sharing pilot",
    )
    parser.add_argument(
        "--record", action="store_true", help="Create a new local record only if none exists"
    )
    args = parser.parse_args()
    if args.record and (not args.server or not args.dist or not args.outcomes or RECORD.exists()):
        parser.error("Recording needs a new record, --dist, --server and --outcomes.")
    earlier = None
    if not args.record:
        earlier = json.loads(RECORD.read_bytes())
        equal(earlier["files"], files(), "Review file")
    result = CHECKS["review"]()
    if args.dist:
        verify_dist(args.dist, result["builds"]["first"])
    if args.server:
        equal(read("server-kit.json"), HOST["verify"](args.server), "Server kit")
    subprocess.run(
        [
            sys.executable,
            "-IB",
            str(HERE.parent / "verify_predecessor.py"),
            *(["--outcomes"] if args.outcomes else []),
        ],
        cwd=ROOT,
        check=True,
    )
    if args.outcomes:
        CHECKS["FIX"]["recheck_pilot"]()
        CHECKS["FIX"]["recheck_pilot"](reserve=True)
    record = summarize(result)
    contents = (
        json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()
    if args.record:
        with RECORD.open("xb") as stream:
            stream.write(contents)
    else:
        require(
            earlier == record and RECORD.read_bytes() == contents, "Qualification summary changed"
        )
    run = record["full"]
    print(
        f"{record['inputs']} inputs, {len(record['files'])} review artifacts, 362 prior items, 12 new tasks."
    )
    print(
        f"Integrated run had {run['initial_passed']} passes and two failures. Both passed on the corrected installed wheel."
    )
    print(
        f"{run['passed']} distinct passes across runs, {run['additional']} added, {run['coverage']['percent']}% combined coverage."
    )
    print(
        "Reconciled source anchors, module graph, recorded checks, timing samples and all nine packing comparisons."
    )
    if args.dist:
        print("Both supplied distribution hashes and the wheel payload match.")
    if args.server:
        print("The standalone server members, dependency lock and operator files match.")
    print("E2E-009 remains inconclusive. No live effectiveness claim.")


if __name__ == "__main__":
    main()
