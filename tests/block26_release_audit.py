"""Exact source and distribution audit for the Block 26 release gate."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import re
import tarfile
import tomllib
import zipfile
from email.parser import Parser
from pathlib import Path
from types import ModuleType
from typing import Any, Literal, NoReturn

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

ReleaseLicense = Literal["pending", "MIT", "Apache-2.0", "no-license"]

EXPECTED_VERSION = "0.3.0"
PYTHON_RANGE = SpecifierSet(">=3.12,<3.15")
# The standalone archive audit runs before extraction or importing project tools.
HISTORY_SHA256 = "e2a61f8b18f9e95a7a7e767270230432f48ec822fbdc7350ce08ee87f15f71f0"
DISCOVERY_SHA256 = "3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d"
EXCHANGE_ASSETS = ("static/index.html", "static/app.css", "static/app.js")
OBSERVATORY_ASSETS = (
    "static/index.html",
    "static/network.js",
    "static/models.js",
    "static/workspace.js",
    "static/reuse.json",
    "static/lessons.js",
    "static/retrieval.json",
    "static/studies.js",
    "static/trace.js",
    "static/learning.js",
    "static/controllers.js",
    "static/runtime.js",
    "static/trials.js",
    "static/followup.js",
    "static/project.js",
    "static/workers.js",
    "static/workers.json",
    "static/targets.js",
    "static/contrasts.js",
    "static/panels.js",
    "static/intelligence.js",
    "static/economics.js",
    "static/history.js",
    "static/goals.js",
    "static/app.css",
    "static/app.js",
    "static/example.json",
)
BUILD_SYSTEM = {
    "requires": ["setuptools==84.2.1", "wheel==0.48.0"],
    "build-backend": "setuptools.build_meta",
}
REQUIRED_SOURCES = (
    "CHANGELOG.md",
    "README.md",
    "docs/api.md",
    "docs/dependencies.md",
    "docs/discovery-guide.md",
    "docs/exchange.md",
    "docs/exchange-operations.md",
    "deploy/exchange/librsi-exchange.service",
    "examples/README.md",
    "examples/shared_learning.py",
    "docs/license-decision.md",
    "docs/migration-0.2.md",
    "docs/release-gate.md",
    "docs/symbolic.md",
    "docs/testing.md",
    "examples/discovery_project.py",
    "examples/local_hypothesis.py",
    "examples/local_validation.py",
    "pyproject.toml",
    "src/librsi/py.typed",
    *(f"src/librsi/exchange/{path}" for path in EXCHANGE_ASSETS),
    *(f"src/librsi/observatory/{path}" for path in OBSERVATORY_ASSETS),
    "tools/check_install.py",
    "tools/qualify_discovery.py",
    "tools/qualify_sessions.py",
    "uv.lock",
)
# Any dependency or range change needs review in addition to a fresh lock.
RUNTIME_REQUIREMENTS = frozenset(
    Requirement(value)
    for value in (
        "jaz-lang>=0.2.1,<0.3",
        "dspy>=3.5,<4",
        "gepa>=0.1.4,<0.2",
        "numpy>=2.5,<3",
        "scipy>=1.18,<2",
        "optuna>=5.1,<6",
        "sympy>=1.14,<2",
        "z3-solver>=5.5,<6",
        "networkx>=3.6,<4",
        "scikit-learn>=1.10,<2",
    )
)
INTERNAL_DISTRIBUTIONS = (
    "codex-app-server-client",
    "embedded-service-contract",
    "runtime-manifest",
)
INTERNAL_IMPORT_ROOTS = (
    "codex_app_server_client",
    "embedded_service_contract",
    "runtime_manifest",
)
PUBLIC_EXTRAS = {"dev", "mcp", "openai", "providers", "server", "service"}
PUBLIC_SCRIPTS = {
    "librsi": "librsi.cli.main:entrypoint",
    "librsi-http": "librsi.http.__main__:entrypoint",
    "librsi-mcp": "librsi.mcp.__main__:entrypoint",
}
REQUIRED_FACADE_EXPORTS = {
    "HypothesisTestResult",
    "LibRSI",
    "LibRSIRun",
    "WorkflowRequest",
}
MIT_LICENSE_TEXT = """MIT License

Copyright (c) 2026 Ethan Stillman

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the \"Software\"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


class ReleaseAuditError(RuntimeError):
    """Raised when source or an artifact violates the release contract."""


def _fail(message: str) -> NoReturn:
    raise ReleaseAuditError(message)


def validate_requirements(requirements: list[str]) -> None:
    """Reject internal artifacts and non-registry public dependency locators."""

    for requirement in requirements:
        try:
            parsed = Requirement(requirement)
        except InvalidRequirement as exc:
            _fail(f"public metadata contains a malformed requirement: {exc}")
        if canonicalize_name(parsed.name) in INTERNAL_DISTRIBUTIONS:
            _fail(f"public metadata requires internal utility: {requirement}")
        if parsed.url:
            _fail(f"public metadata contains a direct dependency locator: {requirement}")


def validate_runtime(requirements: list[str], python_range: str) -> None:
    if SpecifierSet(python_range) != PYTHON_RANGE:
        _fail("Python compatibility differs from the qualified range")
    validate_requirements(requirements)
    if (
        len(requirements) != len(RUNTIME_REQUIREMENTS)
        or {Requirement(value) for value in requirements} != RUNTIME_REQUIREMENTS
    ):
        _fail("runtime dependency set differs from qualified names or ranges")


def validate_lock(lock: dict[str, Any]) -> None:
    """Check critical source and hash properties alongside CI's uv lock check."""
    if SpecifierSet(lock["requires-python"]) != PYTHON_RANGE:
        _fail("lock has a different Python range")
    expected = {canonicalize_name(req.name): req.specifier for req in RUNTIME_REQUIREMENTS}
    seen = set()
    projects = 0
    for package in lock["package"]:
        name = canonicalize_name(package["name"])
        if name == "librsi":
            projects += 1
            if package["source"] != {"editable": "."} or package["version"] != EXPECTED_VERSION:
                _fail("lock must refer to this checkout")
            continue
        if (
            package["source"] != {"registry": "https://pypi.org/simple"}
            or name in INTERNAL_DISTRIBUTIONS
        ):
            _fail(f"unexpected dependency source in lock for {name}")
        artifacts = list(package.get("wheels", []))
        if "sdist" in package:
            artifacts.append(package["sdist"])
        if not artifacts or any(
            not re.fullmatch("sha256:[0-9a-f]{64}", item.get("hash", ""))
            or not item.get("url", "").startswith("https://files.pythonhosted.org/")
            for item in artifacts
        ):
            _fail(f"lock requires public, hashed artifacts for {name}")
        if name in expected:
            if package["version"] not in expected[name]:
                _fail(f"locked version of {name} is outside the qualified range")
            seen.add(name)
    if projects != 1:
        _fail("lock must include exactly one libRSI checkout")
    if seen != set(expected):
        _fail(f"lock omits runtime dependencies: {sorted(set(expected) - seen)}")


def validate_public_exports(module: ModuleType) -> None:
    exports = getattr(module, "__all__", None)
    if not isinstance(exports, list) or any(not isinstance(name, str) for name in exports):
        _fail("librsi.__all__ must be a list of strings")
    if len(exports) != len(set(exports)):
        _fail("librsi.__all__ contains duplicate exports")
    missing = sorted(name for name in exports if not hasattr(module, name))
    if missing:
        _fail(f"librsi.__all__ names missing attributes: {missing}")
    absent_facade = sorted(REQUIRED_FACADE_EXPORTS - set(exports))
    if absent_facade:
        _fail(f"facade-first exports are absent: {absent_facade}")
    if getattr(module, "__version__", None) != EXPECTED_VERSION:
        _fail("runtime version differs from the release version")


def _license_classifier(classifiers: list[str]) -> str | None:
    observed = [item for item in classifiers if item.startswith("License ::")]
    if len(observed) > 1:
        _fail("project metadata contains multiple license classifiers")
    return observed[0] if observed else None


def validate_project_document(document: dict[str, Any], license_choice: ReleaseLicense) -> None:
    if document.get("build-system") != BUILD_SYSTEM:
        _fail("release build backend or pinned requirements differ")
    data = document.get("tool", {}).get("setuptools", {}).get("package-data", {})
    if data.get("librsi.exchange") != list(EXCHANGE_ASSETS):
        _fail("exchange package data must name the three reviewed browser assets")
    if data.get("librsi.observatory") != list(OBSERVATORY_ASSETS):
        _fail("observatory package data must name the reviewed assets and recording")
    project = document.get("project")
    if not isinstance(project, dict):
        _fail("pyproject has no project table")
    if project.get("name") != "libRSI" or project.get("version") != EXPECTED_VERSION:
        _fail("project name/version differs from the release contract")
    dependencies = project.get("dependencies")
    if not isinstance(dependencies, list) or any(
        not isinstance(value, str) for value in dependencies
    ):
        _fail("runtime dependency set must be a list of requirements")
    validate_runtime(dependencies, project.get("requires-python", ""))
    optional = project.get("optional-dependencies")
    if not isinstance(optional, dict) or set(optional) != PUBLIC_EXTRAS:
        _fail("public optional extras differ from the frozen release set")
    requirements: list[str] = []
    for extra, values in optional.items():
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            _fail(f"optional extra {extra} is malformed")
        requirements.extend(values)
    validate_requirements(requirements)
    if optional.get("providers") != optional.get("openai"):
        _fail("providers extra must be the published OpenAI aggregate only")
    scripts = project.get("scripts")
    if scripts != PUBLIC_SCRIPTS:
        _fail("console entrypoints differ from the frozen release set")
    classifiers = project.get("classifiers")
    if not isinstance(classifiers, list) or any(
        not isinstance(value, str) for value in classifiers
    ):
        _fail("project classifiers are malformed")
    observed_classifier = _license_classifier(classifiers)
    observed_license = project.get("license")
    if observed_classifier is not None:
        _fail("project metadata contains a deprecated license classifier")
    if license_choice in {"pending", "no-license"}:
        if observed_license is not None:
            _fail("no-license posture contains a license grant")
    else:
        if observed_license != license_choice:
            _fail("project license expression differs from the selected license")


def validate_public_texts(texts: dict[str, str]) -> None:
    for label, text in texts.items():
        lowered = text.lower()
        if "@v0.2.0" in lowered:
            _fail(f"{label} contains a stale v0.2.0 install target")
        if "librsi[codex]" in lowered:
            _fail(f"{label} presents the internal Codex lane as a public extra")
        if "git+https://github.com/estill01/utils" in lowered:
            _fail(f"{label} presents an internal utility Git dependency")
        if "matching trove classifier" in lowered:
            _fail(f"{label} contains superseded license-classifier guidance")


def validate_source_tree(project_root: Path, license_choice: ReleaseLicense) -> None:
    with (project_root / "pyproject.toml").open("rb") as source:
        document = tomllib.load(source)
    validate_project_document(document, license_choice)
    required = ("MANIFEST.in", *REQUIRED_SOURCES)
    missing = [relative for relative in required if not (project_root / relative).is_file()]
    if missing:
        _fail(f"release source files are absent: {missing}")
    with (project_root / "uv.lock").open("rb") as source:
        validate_lock(tomllib.load(source))
    validate_public_texts(
        {
            relative: (project_root / relative).read_text(encoding="utf-8")
            for relative in (
                "README.md",
                "docs/api.md",
                "docs/license-decision.md",
                "docs/migration-0.2.md",
                "examples/local_hypothesis.py",
                "examples/local_validation.py",
            )
        }
    )
    licenses = sorted(path.name for path in project_root.glob("LICENSE*"))
    if license_choice in {"pending", "no-license"} and licenses:
        _fail(f"no-license posture unexpectedly contains: {licenses}")
    if license_choice in {"MIT", "Apache-2.0"} and licenses != ["LICENSE"]:
        _fail("selected license requires exactly one root LICENSE file")
    if (
        license_choice == "MIT"
        and (project_root / "LICENSE").read_text(encoding="utf-8") != MIT_LICENSE_TEXT
    ):
        _fail("root LICENSE differs from the selected canonical MIT text")
    compatibility = json.loads(
        (project_root / "src/librsi/providers/compatibility.json").read_text(encoding="utf-8")
    )
    if compatibility.get("posture") != "no-license-selected/unpublished":
        _fail("utils compatibility posture overstates upstream authority")
    adapter = compatibility.get("librsi_adapter")
    if not isinstance(adapter, dict) or adapter.get("version") != EXPECTED_VERSION:
        _fail("provider adapter version differs from the release version")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _single(paths: list[Path], label: str) -> Path:
    if len(paths) != 1:
        _fail(f"expected one {label}, observed {[path.name for path in paths]}")
    return paths[0]


def _validate_record(archive: zipfile.ZipFile) -> None:
    """Wheel RECORD covers every member exactly once, including generated metadata."""
    record = f"librsi-{EXPECTED_VERSION}.dist-info/RECORD"
    if record not in archive.namelist():
        _fail("wheel RECORD is absent")
    rows = csv.reader(io.StringIO(archive.read(record).decode("utf-8")))
    expected = {record: ("", "")}
    for name in archive.namelist():
        if name != record:
            raw = archive.read(name)
            value = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
            expected[name] = ("sha256=" + value, str(len(raw)))
    for row in rows:
        if len(row) != 3 or expected.pop(row[0], None) != (row[1], row[2]):
            _fail("wheel RECORD contains an incorrect hash, size or path")
    if expected:
        _fail("wheel RECORD omitted a member")


def _validate_wheel(path: Path, license_choice: ReleaseLicense) -> None:
    with zipfile.ZipFile(path) as archive:
        _validate_record(archive)
        names = set(archive.namelist())
        metadata_name = _single(
            [Path(name) for name in names if name.endswith(".dist-info/METADATA")],
            "wheel METADATA",
        ).as_posix()
        entrypoints_name = _single(
            [Path(name) for name in names if name.endswith(".dist-info/entry_points.txt")],
            "wheel entry_points.txt",
        ).as_posix()
        metadata = Parser().parsestr(archive.read(metadata_name).decode("utf-8"))
        if metadata.get("Name") != "libRSI" or metadata.get("Version") != EXPECTED_VERSION:
            _fail("wheel metadata name/version differs from the release contract")
        requirements = metadata.get_all("Requires-Dist", [])
        validate_requirements(requirements)
        unconditional = [item for item in requirements if "extra ==" not in item]
        validate_runtime(unconditional, metadata.get("Requires-Python", ""))
        classifiers = metadata.get_all("Classifier", [])
        observed_classifier = _license_classifier(classifiers)
        observed_license = metadata.get("License-Expression")
        if observed_classifier is not None:
            _fail("wheel metadata contains a deprecated license classifier")
        if license_choice in {"pending", "no-license"}:
            if observed_license:
                _fail("wheel grants a license under a no-license posture")
        else:
            if observed_license != license_choice:
                _fail("wheel license expression differs from the selection")
        license_files = metadata.get_all("License-File", [])
        embedded_license_names = sorted(
            name for name in names if name.endswith(".dist-info/licenses/LICENSE")
        )
        if license_choice in {"pending", "no-license"}:
            if license_files or embedded_license_names:
                _fail("wheel embeds a license under a no-license posture")
        elif license_files != ["LICENSE"] or len(embedded_license_names) != 1:
            _fail("wheel does not declare and embed the selected root LICENSE")
        if (
            license_choice == "MIT"
            and archive.read(embedded_license_names[0]).decode("utf-8") != MIT_LICENSE_TEXT
        ):
            _fail("wheel LICENSE differs from the selected canonical MIT text")
        required = {
            "librsi/README.md",
            "librsi/__init__.py",
            "librsi/_version.py",
            "librsi/conformance/shared-utilities.json",
            "librsi/exchange/__init__.py",
            *(f"librsi/exchange/{name}" for name in EXCHANGE_ASSETS),
            "librsi/observatory/__init__.py",
            *(f"librsi/observatory/{name}" for name in OBSERVATORY_ASSETS),
            "librsi/providers/compatibility.json",
            "librsi/py.typed",
        }
        absent = sorted(required - names)
        if absent:
            _fail(f"wheel package data is incomplete: {absent}")
        compatibility = json.loads(archive.read("librsi/providers/compatibility.json"))
        if compatibility.get("posture") != "no-license-selected/unpublished":
            _fail("wheel utils posture overstates upstream authority")
        adapter = compatibility.get("librsi_adapter")
        if not isinstance(adapter, dict) or adapter.get("version") != EXPECTED_VERSION:
            _fail("wheel provider adapter version differs from the release version")
        first_parts = {Path(name).parts[0] for name in names}
        embedded = sorted(set(INTERNAL_IMPORT_ROOTS) & first_parts)
        if embedded:
            _fail(f"wheel embeds internal utility packages: {embedded}")
        entrypoints = archive.read(entrypoints_name).decode("utf-8")
        if entrypoints.splitlines() != [
            "[console_scripts]",
            *(f"{key} = {target}" for key, target in PUBLIC_SCRIPTS.items()),
        ]:
            _fail("wheel console entrypoints differ from the approved commands")


def _validate_sdist(path: Path, license_choice: ReleaseLicense) -> None:
    with tarfile.open(path, mode="r:gz") as archive:
        members = {member.name for member in archive.getmembers() if member.isfile()}
        roots = {Path(name).parts[0] for name in members}
        if roots != {f"librsi-{EXPECTED_VERSION}"}:
            _fail(f"sdist root differs from version: {sorted(roots)}")
        root = next(iter(roots))
        required = {f"{root}/{relative}" for relative in REQUIRED_SOURCES}
        absent = sorted(required - members)
        if absent:
            _fail(f"sdist source surface is incomplete: {absent}")
        forbidden_release_paths = (
            f"{root}/docs/implementation/",
            f"{root}/docs/tracker.md",
            f"{root}/tests/",
        )
        leaked = sorted(
            name
            for name in members
            if any(name == prefix or name.startswith(prefix) for prefix in forbidden_release_paths)
        )
        if leaked:
            _fail(f"sdist contains internal implementation evidence: {leaked}")
        for import_root in INTERNAL_IMPORT_ROOTS:
            prefix = f"{root}/{import_root}/"
            if any(name.startswith(prefix) for name in members):
                _fail(f"sdist embeds internal utility package {import_root}")
        pyproject_file = archive.extractfile(f"{root}/pyproject.toml")
        if pyproject_file is None:
            _fail("sdist pyproject is unreadable")
        document = tomllib.loads(pyproject_file.read().decode("utf-8"))
        validate_project_document(document, license_choice)
        lock_file = archive.extractfile(f"{root}/uv.lock")
        if lock_file is None:
            _fail("sdist dependency lock is unreadable")
        lock = lock_file.read()
        if lock != (Path(__file__).parents[1] / "uv.lock").read_bytes():
            _fail("sdist dependency lock differs from this checkout")
        validate_lock(tomllib.loads(lock.decode("utf-8")))
        public_texts: dict[str, str] = {}
        for relative in (
            "README.md",
            "docs/api.md",
            "docs/license-decision.md",
            "docs/migration-0.2.md",
            "examples/local_hypothesis.py",
            "examples/local_validation.py",
        ):
            member = archive.extractfile(f"{root}/{relative}")
            if member is None:
                _fail(f"sdist public file is unreadable: {relative}")
            public_texts[relative] = member.read().decode("utf-8")
        validate_public_texts(public_texts)
        license_members = sorted(
            name
            for name in members
            if Path(name).parent == Path(root) and Path(name).name.startswith("LICENSE")
        )
        if license_choice in {"pending", "no-license"} and license_members:
            _fail(f"sdist unexpectedly contains a license: {license_members}")
        if license_choice in {"MIT", "Apache-2.0"} and license_members != [f"{root}/LICENSE"]:
            _fail("sdist does not contain the selected root LICENSE")
        if license_choice == "MIT":
            license_file = archive.extractfile(f"{root}/LICENSE")
            if license_file is None or license_file.read().decode("utf-8") != MIT_LICENSE_TEXT:
                _fail("sdist LICENSE differs from the selected canonical MIT text")


def _public_sources(project: Path) -> dict[str, str]:
    """Expected public payload, including the reviewed historical evidence only."""
    files = {
        *REQUIRED_SOURCES,
        "LICENSE",
        "MANIFEST.in",
        "examples/sequence_oracle.cpp",
        "examples/data/scifact-split.json",
        "src/librsi/conformance/shared-utilities.json",
        "src/librsi/providers/compatibility.json",
    }
    for pattern in (
        "src/librsi/**/*.py",
        "src/librsi/README.md",
        "examples/**/*.py",
        "benchmarks/**/*.py",
        "docs/*.md",
        "skills/**/*.md",
        "docs/assets/**/*.png",
        "docs/assets/**/*.svg",
        "docs/assets/**/*.webp",
    ):
        files.update(p.relative_to(project).as_posix() for p in project.glob(pattern))
    # This is public distribution content. Never infer permission to ship a
    # local submission or a user's exchange records from its file extension.
    if any(
        name.startswith(("src/librsi/exchange/static/", "src/librsi/observatory/static/"))
        and name not in REQUIRED_SOURCES
        for name in files
    ):
        _fail("unapproved source in static assets")
    files.discard("docs/tracker.md")
    recorded = {}
    history = project / "docs/implementation/discovery-history.sha256"
    if not history.is_file() or _sha256(history) != HISTORY_SHA256:
        _fail("changed historical study inventory")
    for line in history.read_text().splitlines():
        value, name = line.split("  ", 1)
        if name.startswith("docs/benchmarks/"):
            recorded[name] = value
    folder = "docs/benchmarks/discovery/"
    archive = project / folder / "manifest.json"
    if not archive.is_file() or _sha256(archive) != DISCOVERY_SHA256:
        _fail("missing or changed discovery study inventory")
    studies = {
        "inputs/LICENSE.md",
        "inputs/README.md",
        "inputs/jobshop.json.gz",
        "inputs/names.json",
        "protocol.json",
        "frozen.json",
        "controls.json",
        "summary.json",
        *(
            f"{domain}.{ext}"
            for domain in ("retrieval", "llm", "math", "software", "operations", "ml", "self")
            for ext in ("lock.json", "json.gz")
        ),
    }
    included = json.loads(archive.read_bytes())
    if set(included) != studies:
        _fail("incomplete or unreviewed discovery study inventory")
    for name, value in included.items():
        recorded[folder + name] = value
    files.update(recorded)
    files.add(folder + "manifest.json")
    # Pin the public job-shop data, its license and the dependency name list.
    authorized = {
        "inputs/jobshop.json.gz": "bec705c49d7731cb5cd38b1f32c4ef5b43046244c2950f015b2d9533ed0dd386",
        "inputs/LICENSE.md": "f668208af306779b5a02edf16e60706b2f95419301ceeac1187a1f168a6f52c4",
        "inputs/names.json": "d728e09a7198042dc72b2d84aaeeef6ed3f7f9cbca9259c03ee1ca62acb880ce",
    }
    if any(recorded.get(folder + k) != v for k, v in authorized.items()):
        _fail("missing or altered discovery input or license")
    result = {}
    for name in sorted(files):
        path = project / name
        if (
            Path(name).is_absolute()
            or any(part.startswith(".") for part in Path(name).parts)
            or not path.resolve().is_relative_to(project.resolve())
            or path.is_symlink()
            or not path.is_file()
            or re.search(r"(?:^|/)(?:credentials?|secrets?|private[-_]key)(?:[./]|$)", name, re.I)
        ):
            _fail(f"unsafe or absent release source {name}")
        result[name] = _sha256(path)
        if name in recorded and result[name] != recorded[name]:
            _fail(f"study data drift {name}")
    return result


def _compare_payload(label: str, actual: dict[str, str], expected: dict[str, str]) -> None:
    if actual != expected:
        drift = sorted(
            k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k)
        )
        _fail(f"{label} payload differs from reviewed sources: {drift}")


def _audit_payloads(wheel: Path, sdist: Path, expected: dict[str, str]) -> None:
    """Do not extract an archive before checking every path, type and payload."""
    metadata = {
        f"librsi-{EXPECTED_VERSION}.dist-info/{f}"
        for f in (
            "METADATA",
            "WHEEL",
            "RECORD",
            "entry_points.txt",
            "top_level.txt",
            "licenses/LICENSE",
        )
    }
    package = {
        k.removeprefix("src/"): v for k, v in expected.items() if k.startswith("src/librsi/")
    }
    with zipfile.ZipFile(wheel) as whl:
        if len(set(whl.namelist())) != len(whl.namelist()):
            _fail("duplicate wheel member")
        contents = {}
        for entry in whl.infolist():
            if (entry.external_attr >> 16) & 0o170000 not in (0, 0o100000):
                _fail("non-regular wheel member")
            if entry.filename not in metadata:
                contents[entry.filename] = hashlib.sha256(whl.read(entry)).hexdigest()
        _compare_payload("wheel", contents, package)
    generated = {
        "PKG-INFO",
        "setup.cfg",
        *(
            f"src/libRSI.egg-info/{f}"
            for f in (
                "PKG-INFO",
                "SOURCES.txt",
                "dependency_links.txt",
                "entry_points.txt",
                "requires.txt",
                "top_level.txt",
            )
        ),
    }
    with tarfile.open(sdist, mode="r:gz") as tar:
        contents = {}
        seen: set[str] = set()
        for member in tar:
            path = Path(member.name)
            if (
                member.name in seen
                or path.as_posix() != member.name
                or ".." in path.parts
                or not path.parts
                or path.parts[0] != f"librsi-{EXPECTED_VERSION}"
                or not (member.isfile() or member.isdir())
            ):
                _fail(f"unsafe or duplicate source member {member.name}")
            seen.add(member.name)
            name = "/".join(path.parts[1:])
            if member.isdir() or name in generated:
                continue
            stream = tar.extractfile(member)
            if stream is None:
                _fail(f"unreadable sdist source {name}")
            contents[name] = hashlib.sha256(stream.read()).hexdigest()
        _compare_payload("sdist", contents, expected)


def audit_distributions(dist: Path, license_choice: ReleaseLicense) -> dict[str, str]:
    wheel = _single(sorted(dist.glob("*.whl")), "wheel")
    sdist = _single(sorted(dist.glob("*.tar.gz")), "sdist")
    _audit_payloads(wheel, sdist, _public_sources(Path(__file__).resolve().parents[1]))
    _validate_wheel(wheel, license_choice)
    _validate_sdist(sdist, license_choice)
    return {wheel.name: _sha256(wheel), sdist.name: _sha256(sdist)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument(
        "--license",
        choices=("pending", "MIT", "Apache-2.0", "no-license"),
        default="pending",
    )
    args = parser.parse_args(argv)
    project_root = Path(__file__).parents[1]
    validate_source_tree(project_root, args.license)
    print(json.dumps(audit_distributions(args.dist, args.license), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
