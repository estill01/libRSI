"""Verify the discovery release kit against the accompanying implementation, offline."""

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

BASE = "2eaa70cfc76a8a990da292e39afd43ce7098b62c"
INPUTS = "8a6a875035d10caa6d843878be575da0084b736933d5fcf0221c652493fc2c65"
KIT = Path(__file__).resolve().parent


def require(check: bool, problem: str) -> None:
    if not check:
        raise SystemExit(problem)


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_hashes(table: Path, root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for record in table.read_text(encoding="utf-8").splitlines():
        expected, name = record.split("  ", 1)
        path = root / name
        require(
            bool(name)
            and name not in result
            and not path.is_symlink()
            and path.resolve().is_relative_to(root)
            and path.is_file(),
            f"Invalid or missing entry {name}",
        )
        require(expected == sha(path), f"Changed file {path}")
        result[name] = expected
    require(bool(result), f"Empty manifest {table}")
    return result


def cases(path: Path) -> set[tuple[str, str]]:
    tree = ElementTree.fromstring(gzip.decompress(path.read_bytes()))
    suite = tree.findall(".//testsuite")
    require(len(suite) == 1, f"Multiple or missing suites in {path}")
    entries = tree.findall(".//testcase")
    for entry in entries:
        require(
            entry.find("error") is None and entry.find("failure") is None,
            f"Failed test {entry.attrib}",
        )
    passed = {
        (node.attrib["classname"], node.attrib["name"])
        for node in entries
        if node.find("skipped") is None
    }
    require(
        len(passed) + int(suite[0].attrib["skipped"])
        == len(entries)
        == int(suite[0].attrib["tests"]),
        f"Case count mismatch in {path}",
    )
    return passed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Full implementation tree with tests and docs/implementation"
    )
    parser.add_argument(
        "--outcomes",
        action="store_true",
        help="Use SciPy to reconstruct both studies from stored observations",
    )
    args = parser.parse_args()
    source = args.source.resolve()
    docs = source / "docs" / "implementation"
    receipt = docs / "discovery"

    def check(script: Path, *argv: str, quiet: bool = False) -> None:
        subprocess.run(
            [sys.executable, "-IB", str(script), *argv],
            check=True,
            cwd=source,
            stdout=subprocess.DEVNULL if quiet else None,
        )

    require(sha(KIT / "inputs.sha256") == INPUTS, "Incorrect input inventory")
    inputs = read_hashes(KIT / "inputs.sha256", source)
    print(f"Verified {len(inputs):,} source, test and evidence files", flush=True)
    distributions = read_hashes(KIT / "distributions.sha256", KIT)
    comparator = KIT / "evidence" / "comparator" / "librsi-0.3.0-py3-none-any.whl"
    require(
        sha(comparator) == "7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9",
        "The historical comparator changed",
    )
    check(source / "tests" / "block26_release_audit.py", str(KIT), "--license", "MIT")
    check(docs / "render.py", "--check")
    check(docs / "discovery_evidence.py", "check")
    report = json.loads((receipt / "qualification.json").read_bytes())
    require(
        report["revision"] == f"{BASE}+{INPUTS}",
        "Source revision does not match the tested release",
    )
    require(
        report["checks"]["canonical"]["distributions"] == distributions,
        "Consumer distributions differ from the release qualification",
    )
    for name in (
        "runtime.txt",
        "installed-versions.txt",
        "inputs.sha256",
        "installed.json",
        "session-outcomes.json",
        "install-check.json",
    ):
        require(sha(KIT / name) == report["files"][name], f"Installed evidence changed for {name}")
    for domain in ("support", "project", "math", "learning"):
        name = f"installed-{domain}.json"
        require(
            sha(KIT / "report" / name) == report["files"][name], f"Observation changed for {domain}"
        )
    full = cases(receipt / "full.xml.gz")
    fast = cases(receipt / "fast.xml.gz")
    require(fast <= full, "Missing fast checks in integrated run")
    for lane in ("3.13", "3.14"):
        require(cases(receipt / (lane + ".xml.gz")) == fast, f"Different fast checks for {lane}")
    print(
        f"Reconciled {len(full):,} integrated passes and the same {len(fast):,} fast passes on all three Python versions"
    )
    with TemporaryDirectory() as temp:
        rebuilt = Path(temp) / "local.html"
        check(KIT / "report" / "render.py", str(source), str(rebuilt), quiet=True)
        require(sha(rebuilt) == sha(KIT / "report.html"), "Decision report differs from its data")
    print("Decision report reproduces exactly", flush=True)
    if args.outcomes:
        tool = docs / "verify_discovery_outcomes.py"
        check(tool, "--prior-wheel", str(comparator))
        check(tool, "--prior-wheel", str(comparator), "--public-regression")
    print(
        "Discovery candidate checks passed. This check reuses recorded observations and does not rerun trials."
    )


if __name__ == "__main__":
    main()
