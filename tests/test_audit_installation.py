"""Read-only checks on retained installation evidence. Never executes a build."""

import hashlib
import json
import re
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/implementation/audit/evidence"


def test_architecture_and_public_guides_expect_computational_dependencies() -> None:
    for name in (
        "docs/implementation/architecture-contract.md",
        "docs/release-gate.md",
        "docs/dependencies.md",
        "README.md",
    ):
        body = (ROOT / name).read_text().lower()
        assert not re.search(
            r"\b(?:zero[- ]dependenc(?:y|ies)|no (?:runtime |external |third.party )?dependencies|standard.library.only)\b",
            body,
        )
    assert "replaceable" in (ROOT / "docs/implementation/architecture-contract.md").read_text()
    assert "computational dependencies" in (ROOT / "docs/release-gate.md").read_text()
    assert "jaz-lang" in (ROOT / "docs/dependencies.md").read_text()


def test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends() -> None:
    data = json.loads((EVIDENCE / "installed-345ed81.json").read_text())
    assert data["commit"].startswith("345ed81") and data["platform"] == "Linux x86_64"
    # Compare to the exact lock used at this checkpoint, even if a later one changes.
    assert data["lock_sha256"] == "35d28342b28011e86435a45e112d14c53b95fe88c323cfd1bf9dda223553bc47"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    versions = data["installs"]
    assert {Version(version).release[:2] for version in versions} == {(3, 12), (3, 13), (3, 14)}
    requirements = [Requirement(text) for text in project["dependencies"]]
    for row in versions.values():
        assert row["recommendation"] == "qualified"
        assert row["verified_members"] == 343 and row["import_seconds"] > 0
        assert set(row["backend_versions"]) == {r.name for r in requirements}
        assert {"jaz-lang", "gepa", "dspy"} <= row["backend_versions"].keys()
        for dep in requirements:
            assert Version(row["backend_versions"][dep.name]) in dep.specifier
    if hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest() == data["lock_sha256"]:
        packages = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
        locked = {(p["name"], p["version"]) for p in packages}
        for row in versions.values():
            assert set(row["backend_versions"].items()) <= locked


def test_wheel_transfer_example_retains_refusals_and_withdrawal() -> None:
    data = json.loads((EVIDENCE / "installed-345ed81.json").read_text())
    result = data["transfer"]
    assert result["sha256"] == data["artifacts"][result["wheel"]]
    assert result["runtime_sources"] == 336
    assert result["trial"] == "eligible" and result["monitor"] == "withdraw"
    assert result["advice"] == ["code", "default"]
    assert result["screens"][1] == "Page transcription violated -3200 ms forecast"
    assert result["validation"][-3:] == [
        "32 queries clear",
        "1 query violated",
        "16 queries inapplicable",
    ]
