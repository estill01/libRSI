"""A manifest is a local measurement lead, never permission to run its contents."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.understand import understand
from librsi.identity import digest
from librsi.tuning.activity import Activity
from librsi.tuning.workspace import workspace


def _write(root: Path, path: str, body: str) -> Path:
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(body, encoding="utf-8")
    return file


def test_mixed_workspace_ranks_python_and_named_foreign_targets_on_one_window(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path,
        "index.py",
        "raise RuntimeError('never load')\ndef top(xs): return sorted(xs)[0]\n",
    )
    web = _write(
        tmp_path,
        "web/package.json",
        json.dumps(
            {
                "name": "@example/store",
                "private": True,
                "main": "./lib/compute.js",
                "bin": {"cart": "bin/cart.js"},
                "scripts": {
                    "test:unit": "run-units",
                    "bench:cart": "run-bench",
                    "dev": "run-dev",
                    "preinstall": "run-forbidden",
                    "lint": "run-lint",
                },
                "dependencies": {"hidden-vendor": "internal-registry"},
            }
        ),
    )
    _write(tmp_path, "Cargo.toml", '[workspace]\nmembers = ["crates/*", "../external"]\n')
    _write(
        tmp_path,
        "crates/catalog/Cargo.toml",
        """
[package]
name = "shop-items"
[lib]
[[bin]]
name = "listing"
[[test]]
name = "parity"
[[bench]]
name = "lookup"
""",
    )
    _write(tmp_path, "orders/go.mod", "module example.org/internal/orders\ngo 1.22\n")
    _write(tmp_path, "orders/cmd/api/main.go", "unread source")
    _write(tmp_path, "orders/handlers/shop_test.go", "unread assertions")
    report = workspace(tmp_path)
    assert report.application == understand(tmp_path)
    assert report.root == digest(report.to_dict())
    assert {p["id"]: p["name"] for p in report.projects} == {
        "cargo:.": None,
        "node:web": "@example/store",
        "cargo:crates/catalog": "shop-items",
        "go:orders": "orders",
    }
    assert {row["id"]: row["kind"] for row in report.targets} == {
        "node:web:main": "entry",
        "node:web:bin:cart": "entry",
        "node:web:script:test:unit": "test",
        "node:web:script:bench:cart": "benchmark",
        "node:web:script:dev": "entry",
        "node:web:script:lint": "script",
        "cargo:crates/catalog:lib:shop_items": "library",
        "cargo:crates/catalog:bin:listing": "entry",
        "cargo:crates/catalog:test:parity": "test",
        "cargo:crates/catalog:bench:lookup": "benchmark",
        "go:orders:module": "module",
        "go:orders:entry:cmd/api": "entry",
        "go:orders:test:handlers": "test",
    }
    text = json.dumps(report.to_dict())
    assert all(
        omitted not in text
        for omitted in (
            "run-units",
            "run-dev",
            "run-forbidden",
            "run-lint",
            "hidden-vendor",
            "example.org",
            "cart.js",
            "../external",
            "unread",
        )
    )
    assert any("filenames" in limit for limit in report.limits)
    activity = Activity()
    assert not report.rank(activity)
    assert activity.record_total("node:web:script:test:unit", calls=5, elapsed_ns=750)
    assert activity.record_total("cargo:crates/catalog:bench:lookup", calls=6, elapsed_ns=100)
    assert activity.record_total("index:top", calls=3, elapsed_ns=100, failures=2)
    assert activity.record_total("unregistered", calls=10, elapsed_ns=50)
    first, second, third = report.rank(activity, focus="time")
    assert first.component == "node:web:script:test:unit" and first.share == 0.75
    assert first.leads[0]["path"] == "web/package.json" and "setup" in first.leads[0]["reason"]
    assert second.leads[0]["kind"] == "benchmark" and third.leads[0]["kind"] == "sort-extremum"
    assert (
        first.application_root == second.application_root == third.application_root == report.root
    )
    assert report.rank(activity, focus="errors")[0].component == "index:top"
    assert not report.rank(activity, focus="tail") and not report.rank(activity, minimum_calls=7)
    assert workspace(tmp_path).root == report.root
    web.write_text(web.read_text().replace("run-units", "other-task"))
    changed = workspace(tmp_path)
    assert changed.targets == report.targets and changed.root != report.root
    assert changed.rank(activity, focus="time")[0].evidence_root != first.evidence_root


def test_manifest_only_opens_no_source_lockfile_secret_or_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "work"
    outside = _write(tmp_path, "outside/package.json", '{"name":"external"}')
    _write(
        base,
        "package.json",
        '{"name":"@shop/serve","bin":"./cli.js","scripts":{"start":"touch marker"}}',
    )
    _write(base, "cli.js", "unread")
    _write(base, "index.py", "unread")
    _write(base, ".env", "unread")
    _write(base, "package-lock.json", "unread")
    _write(base, "inputs.v1.json", "unread")
    _write(base, "credentials/package.json", '{"name":"private-data"}')
    _write(base, "node_modules/dep/package.json", '{"name":"external"}')
    _write(base, "target/Cargo.toml", '[package]\nname="cached"')
    _write(base, "skip/go.mod", "module local/skipped")
    (base / "redirect").symlink_to(outside.parent, target_is_directory=True)
    (base / "symlink").mkdir()
    (base / "symlink/package.json").symlink_to(outside)
    (base / "hardlink").mkdir()
    (base / "hardlink/package.json").hardlink_to(outside)
    os.mkfifo(base / "Cargo.toml")
    opened: list[str] = []
    original = os.open

    def audit(file: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if not flags & os.O_DIRECTORY:
            opened.append(str(file))
        return original(file, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", audit)
    report = workspace(base, python=False, exclude=("skip",))
    assert opened == ["package.json"] and report.application is None
    assert {r["id"] for r in report.targets} == {"node:.:bin:serve", "node:.:script:start"}
    assert any("disabled" in limit for limit in report.limits)
    assert not (base / "marker").exists()
    with pytest.raises(ValueError, match="symlinks"):
        workspace(base / "redirect")
    with pytest.raises(ValueError, match="symlinks"):
        workspace(base / "redirect" / "subproject")


def test_nested_go_boundaries_include_only_the_nearest_valid_module(tmp_path: Path) -> None:
    _write(tmp_path, "go.mod", "module company.org/group/team // local\n")
    _write(tmp_path, "main.go", "unread")
    _write(tmp_path, "tools/go.mod", "module company.org/tool\n")
    _write(tmp_path, "tools/suite/a_test.go", "unread")
    _write(tmp_path, "tools/suite/b_test.go", "unread")
    _write(tmp_path, "bad/go.mod", "module a\nmodule b\n")
    _write(tmp_path, "bad/main.go", "unread")
    _write(tmp_path, "skip/go.mod", "module ignored")
    _write(tmp_path, "skip/main.go", "unread")
    report = workspace(tmp_path, exclude=["skip/go.mod"])
    assert {row["id"] for row in report.targets} == {
        "go:.:module",
        "go:.:entry:.",
        "go:tools:module",
        "go:tools:test:suite",
    }
    assert report.application is None
    assert "company.org" not in str(report.to_dict())


def test_ambiguous_unsafe_and_unparseable_metadata_never_leaks_fields(tmp_path: Path) -> None:
    manifests = {
        "one/package.json": '{"name":"rejected-one","name":"rejected-two"}',
        "two/package.json": '{"name":"rejected-three","scripts":{"start":"API_KEY=sensitive-value"}}',
        "three/package.json": '{"name":"rejected-four","token":"sensitive-value"}',
        "four/Cargo.toml": '[package]\nname = "rejected-five"\n[[test]]\nname="x"\n[[test]]\nname="x"',
        "five/Cargo.toml": '[package]\nname="rejected-six',
        "six/package.json": '{"name":"rejected-seven", "scripts":[]}',
        "seven/package.json": '{"name":"rejected-eight","data":NaN}',
        "eight/go.mod": "module ../rejected-nine",
        "nine/package.json": '{"name":"ok","main":"../outside.js","bin":"/bin/app","scripts":{"test;bad":"run","start:../../bad":"touch marker"}}',
        "ten/Cargo.toml": '[package]\nname="solo"\n',
    }
    for path, contents in manifests.items():
        _write(tmp_path, path, contents)
    _write(tmp_path, "eleven/go.mod", "").write_bytes(b"\xff")
    report = workspace(tmp_path)
    assert {row["id"] for row in report.targets} == {"node:nine:package", "cargo:ten:package"}
    assert any("malformed" in limit for limit in report.limits)
    assert all(
        term not in str(report.to_dict())
        for term in ("rejected", "sensitive-value", "marker", "outside.js")
    )


def test_bounded_scan_and_partial_python_map_preserve_honest_foreign_leads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = import_module("librsi.tuning.workspace")
    _write(tmp_path, "package.json", '{"name":"store"}')
    _write(tmp_path, "index.py", "def best(xs): return sorted(xs)[0]\n")
    _write(tmp_path, "more/Cargo.toml", '[package]\nname="crate"\n')
    _write(tmp_path, "more/aux.txt", "unread")
    monkeypatch.setattr(module, "_MAX_ENTRIES", 4)
    partial = workspace(tmp_path)
    assert partial.application is None
    assert [r["id"] for r in partial.targets] == ["node:.:package"]
    assert any("scan limits" in item for item in partial.limits)
    assert any("Python map was omitted" in item for item in partial.limits)
    smaller = workspace(tmp_path, exclude=["more"])
    assert smaller.application and smaller.application.entry_points == ("index:best",)
    monkeypatch.setattr(module, "_MAX_ENTRIES", 20)
    monkeypatch.setattr(module, "_MAX_BYTES", 18)
    limited = workspace(tmp_path)
    assert [r["id"] for r in limited.targets] == ["node:.:package"]
    assert any("scan limits" in item for item in limited.limits)
    monkeypatch.setattr(module, "_MAX_FILE", 12)
    assert not workspace(tmp_path).projects
    with pytest.raises(ValueError, match="exclusion"):
        workspace(tmp_path, exclude="more")


def test_mixed_projection_uses_one_screened_snapshot_and_a_distinct_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path, "app.py", "def main(): return 1\n")
    _write(tmp_path, "pyproject.toml", '[project.scripts]\nrun = "app:main"')
    _write(tmp_path, "package.json", '{"name":"store"}')
    _write(tmp_path, "data.v1.json", '{"example":"omitted"}')
    _write(tmp_path, "requirements.txt", "omitted")
    standalone = understand(tmp_path)
    # A second traversal for Python must never bring a previously rejected name back.
    unsafe = "ghp_" + ("a" * 24) + ".py"
    _write(tmp_path, unsafe, "def hidden(): return 2\n")
    _write(tmp_path, "credentials.py", "def hidden(): return 2\n")
    _write(tmp_path, "ignored/__init__.py", "def hidden(): return 2\n")
    opened: list[str] = []
    original = os.open

    def audit(file: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if not flags & os.O_DIRECTORY:
            opened.append(str(file))
        return original(file, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", audit)
    report = workspace(tmp_path, exclude=("ignored",))
    assert sorted(opened) == ["app.py", "package.json", "pyproject.toml"]
    assert report.application and report.application.entry_points == ("app:main",)
    assert set(report.application.inspection.files) == {"app.py", "pyproject.toml"}
    assert len({report.root, report.application.root, standalone.root}) == 3
    assert unsafe not in str(report.to_dict())
    assert any("identity" in text for text in report.limits)


def test_python_budget_is_independent_of_foreign_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = import_module("librsi.tuning.workspace")
    _write(tmp_path, "go.mod", "module example.org/orders\n")
    _write(tmp_path, "app.py", "def run(): return 1\n")
    monkeypatch.setattr(module, "_PYTHON_BYTES", 15)
    report = workspace(tmp_path)
    assert not report.application and report.targets[0]["id"] == "go:.:module"
    assert any("Python map was omitted" in reason for reason in report.limits)


def test_duplicate_script_names_in_independent_projects_are_separate_operations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = import_module("librsi.tuning.workspace")
    for folder in ("services/customer", "services/billing"):
        _write(
            tmp_path, f"{folder}/package.json", '{"name":"@suite/tasks","scripts":{"test":"run"}}'
        )
    _write(
        tmp_path,
        "outside/Cargo.toml",
        '[package]\nname="external"\n[[bench]]\nname="bad"\npath="../outside.rs"',
    )
    report = workspace(tmp_path)
    activity = Activity()
    names = [r["id"] for r in report.targets]
    assert names == ["node:services/billing:script:test", "node:services/customer:script:test"]
    activity.record_total(names[0], calls=3, elapsed_ns=10)
    activity.record_total(names[1], calls=3, elapsed_ns=90)
    first, second = report.rank(activity)
    assert first.share == 0.9 and first.component == names[1]
    assert second.share == 0.1 and second.component == names[0]
    monkeypatch.setattr(module, "_MAX_TARGETS", 1)
    partial = workspace(tmp_path)
    assert len(partial.targets) == 1 and any("scan limits" in s for s in partial.limits)
    monkeypatch.setattr(module, "_MAX_MANIFESTS", 1)
    assert len(workspace(tmp_path, exclude=("outside",)).projects) == 1


def test_replaced_manifest_descriptor_is_rejected_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path, "package.json", '{"name":"expected"}')
    _write(tmp_path, "replacement.json", '{"name":"unexpected"}')
    original = os.open

    def raced(file: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        name = "replacement.json" if file == "package.json" else file
        return original(name, flags, *args, **kwargs)

    @contextmanager
    def no_reads(fd: int, *args: Any, **kwargs: Any) -> Iterator[object]:
        try:
            yield object()  # Any attempt to call read() on this descriptor fails the test.
        finally:
            os.close(fd)

    monkeypatch.setattr(os, "open", raced)
    monkeypatch.setattr(os, "fdopen", no_reads)
    report = workspace(tmp_path, python=False)
    assert not report.projects and not report.targets
    assert any("unreadable" in item for item in report.limits)


def test_untrackable_python_ids_are_visible_without_breaking_other_rankings(tmp_path: Path) -> None:
    _write(tmp_path, "app.py", f"def {'a' * 260}(xs): return sorted(xs)[0]\n")
    _write(tmp_path, "package.json", '{"name":"store"}')
    report = workspace(tmp_path)
    assert report.application and len(report.application.components[0]["id"]) > 256
    assert any("cannot be ranked" in item for item in report.limits)
    activity = Activity()
    activity.record_total("node:.:package", calls=4, elapsed_ns=32)
    assert report.rank(activity)[0].component == "node:.:package"


def test_cli_mixed_and_metadata_only_projections_do_not_expose_or_execute_scripts(tmp_path, capsys):
    from librsi.cli.main import main
    from librsi.tuning import workspace as inspect_workspace

    _write(
        tmp_path,
        "app.py",
        "raise RuntimeError('must not run')\ndef example(x): return sorted(x)[0]\n",
    )
    _write(
        tmp_path,
        "web/package.json",
        json.dumps({"name": "web", "scripts": {"test": "echo PRIVATE_COMMAND"}}),
    )
    common = ["inspect", str(tmp_path)]
    assert main([*common, "--workspace"]) == 0
    text = capsys.readouterr().out
    assert "PRIVATE_COMMAND" not in text
    result = json.loads(text)
    assert result["root"] == inspect_workspace(tmp_path).root == digest(result["map"])
    assert main([*common, "--workspace", "--human"]) == 0
    text = capsys.readouterr().out
    assert "app:example" in text and "node:web:script:test" in text
    assert "PRIVATE_COMMAND" not in text
    assert main([*common, "--manifests-only"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["map"]["application"] is None and "app:example" not in str(data)
    assert data["root"] == inspect_workspace(tmp_path, python=False).root != result["root"]
    assert main([*common, "--manifests-only", "--human"]) == 0
    text = capsys.readouterr().out
    assert "node:web:script:test" in text and "Static analysis only" in text
