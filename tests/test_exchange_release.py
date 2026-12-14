"""Separate the previous discovery receipts from the exchange release surface."""

from __future__ import annotations

import hashlib
import re
import runpy
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from tests.block26_release_audit import (
    ReleaseAuditError,
    _public_sources,
    validate_project_document,
)

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = runpy.run_path(str(ROOT / "docs/implementation/verify_predecessor.py"))


def test_only_reviewed_exchange_assets_ship() -> None:
    assets = {"index.html", "app.css", "app.js"}
    prefix = "src/librsi/exchange/"
    wanted = {prefix + "static/" + name for name in assets}
    sources = _public_sources(ROOT)
    assert {k for k in sources if k.startswith(prefix) and not k.endswith(".py")} == wanted
    assert {p for p in sources if p.startswith("src/librsi/") and p.endswith(".json")} == {
        "src/librsi/providers/compatibility.json",
        "src/librsi/conformance/shared-utilities.json",
    }
    includes = set((ROOT / "MANIFEST.in").read_text().splitlines())
    assert {"include " + path for path in wanted} <= includes
    doc = tomllib.loads((ROOT / "pyproject.toml").read_text())
    validate_project_document(doc, "MIT")
    for drift in (["static/*"], ["static/index.html"], ["*.json", "static/*.js"]):
        doc["tool"]["setuptools"]["package-data"]["librsi.exchange"] = drift
        with pytest.raises(ReleaseAuditError, match="exchange"):
            validate_project_document(doc, "MIT")


def test_generated_module_is_not_a_browser_asset(tmp_path: Path) -> None:
    generated = tmp_path / "src/librsi/exchange/static/generated.py"
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b"")
    with pytest.raises(ReleaseAuditError, match="unapproved source"):
        _public_sources(tmp_path)


def test_verified_inputs_and_original_coverage_are_immutable() -> None:
    files = PREVIOUS["inventory"]()
    assert len(files) == 1126
    assert files["docs/implementation/discovery/qualification.json"] == (
        "6cc8a8e901a8f4931208448ed138d1f6d00f889fce1f2acbb5481fdbd92812fb"
    )
    assert "docs/implementation/discovery/coverage.json.gz" in files
    with zipfile.ZipFile(PREVIOUS["DELTA"]) as originals:
        names = originals.namelist()
        assert len(set(names)) == len(names)
        for name in names:
            assert not PREVIOUS["_immutable"](name)
            assert hashlib.sha256(originals.read(name)).hexdigest() == files[name]


def test_original_copy_never_replaces_history_or_new_modules(tmp_path: Path) -> None:
    restore = PREVIOUS["reconstruct"]
    saved = tmp_path / "data.zip"
    path = "src/librsi/example.py"
    data = b"version = 1\n"
    expected = hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(saved, "w") as archive:
        archive.writestr(path, data)
    dest = tmp_path / "release"
    assert restore(dest, {path: expected}, saved) == 1
    assert (dest / path).read_bytes() == data
    with pytest.raises(ValueError, match="Changed historical"):
        restore(dest, {path: "0" * 64}, saved)
    for name in ("docs/implementation/program.json", "docs/benchmarks/study.json", "../new.py"):
        with zipfile.ZipFile(saved, "w") as archive:
            archive.writestr(name, data)
        files = {name: expected} if name.startswith("docs/") else {path: expected}
        with pytest.raises(ValueError, match="Unexpected"):
            restore(dest, files, saved)
    assert not (tmp_path / "new.py").exists()


def test_delta_requires_the_original_handoff(tmp_path: Path) -> None:
    wrong = tmp_path / "another.zip"
    wrong.write_bytes(b"unverified")
    with pytest.raises(ValueError, match="original libRSI"):
        PREVIOUS["refresh"](wrong, {})


def test_published_guides_link_only_to_shipped_files() -> None:
    """The source kit omits internal trackers, tests and their fixtures."""
    files = _public_sources(ROOT)
    missing = []
    for path in files:
        if path in {"CHANGELOG.md", "README.md"} or re.fullmatch(r"docs/[^/]+\.md", path):
            document = ROOT / path
            for match in re.finditer(
                r'\[[^\]]+\]\(([^)\s]+)(?:\s+"[^"]*")?\)', document.read_text()
            ):
                link = urlsplit(match.group(1))
                if link.scheme or link.netloc or not link.path:
                    continue
                target = (document.parent / unquote(link.path)).resolve().relative_to(ROOT)
                name = target.as_posix()
                if name not in files and not any(item.startswith(name + "/") for item in files):
                    missing.append((path, link.path))
    assert not missing


@pytest.mark.parametrize("event", ["ok", "revision", "omitted", "changed", "extra"])
def test_aud_007_build_contract_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event: str
) -> None:
    """Exercise the real gate over miniature build outputs without installing a wheel."""
    import sys
    from unittest.mock import Mock

    from tools import install_ci_utilities as builder

    packages = {"codex-app-server-client", "embedded-service-contract", "runtime-manifest"}
    assert set(builder.CHECKSUMS) == packages
    assert all(len(bytes.fromhex(value)) == 32 for value in builder.CHECKSUMS.values())
    assert len(bytes.fromhex(builder.REVISION)) == 20
    job = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "python tools/install_ci_utilities.py" in job

    wheels: list[Path] = []
    commands: list[list[object]] = []
    installs: list[list[object]] = []

    def record(args, **kwargs):
        commands.append(args)
        if args[:3] == [sys.executable, "-m", "build"]:
            constraint = args[args.index("--dependency-constraints-txt") + 1]
            assert constraint.read_text() == "hatchling==1.32.0\n"
            dist = args[args.index("--outdir") + 1]
            dist.mkdir(exist_ok=True)
            name = args[-1].name
            target = dist / (name.replace("-", "_") + "-0.1.0-py3-none-any.whl")
            wheels.append(target)
            if event != "omitted" or len(wheels) > 1:
                target.write_bytes(name.encode() if event != "changed" else b"mismatch")
            if event == "extra":
                (dist / "extra.whl").write_bytes(b"extra")
        elif args[:3] == [sys.executable, "-m", "pip"]:
            installs.append(args)

    expected = {name: hashlib.sha256(name.encode()).hexdigest() for name in sorted(packages)}
    monkeypatch.setattr(builder, "CHECKSUMS", expected)
    monkeypatch.setattr(
        builder,
        "subprocess",
        Mock(
            check_call=record,
            check_output=Mock(
                return_value="different" if event == "revision" else builder.REVISION
            ),
        ),
    )
    if event == "ok":
        builder.install(tmp_path)
        assert installs == [
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-deps",
                "--force-reinstall",
                *sorted(wheels),
            ]
        ]
    else:
        with pytest.raises(SystemExit, match="revision" if event == "revision" else "artifacts"):
            builder.install(tmp_path)
        assert not installs
    assert len(wheels) == (0 if event == "revision" else 3)
    assert ["git", "fetch", "--depth=1", builder.REPOSITORY, builder.REVISION] in commands
    assert ["git", "checkout", "--detach", builder.REVISION] in commands
