"""Only this small, named check set can supply a current observation."""

from __future__ import annotations

import json
import tarfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from docs.implementation.audit import observe as o


def _receipt() -> o.Row:
    """Synthetic phases test admission only. No success records are stored in this fixture."""
    capture = o.Capture()
    cases = [SimpleNamespace(nodeid=node) for node in o.EXPECTED]
    capture.pytest_collection_finish(SimpleNamespace(items=cases))
    for item in cases:
        for phase in ("setup", "call", "teardown"):
            capture.pytest_runtest_logreport(
                SimpleNamespace(nodeid=item.nodeid, when=phase, duration=0.125, outcome="passed")
            )
    return dict(
        schema=o.SCHEMA,
        exit=0,
        collected=capture.nodes,
        tests=capture.phases,
        command=o.ARGS,
        environment=o.FLAGS,
    )


def test_expected_failure_deselection_and_unexpected_phase_do_not_count() -> None:
    good = _receipt()
    o.verify_phases(good)
    node = good["collected"][0]
    for field, value in (
        ("outcome", "skipped"),
        ("expected_failure", True),
        ("phase", "teardown"),
        ("nanoseconds", False),
        ("outcome", "failed"),
    ):
        bad = deepcopy(good)
        bad["tests"][node][1][field] = value
        with pytest.raises(ValueError):
            o.verify_phases(bad)
    bad = deepcopy(good)
    bad["tests"][node].pop()
    with pytest.raises(ValueError, match="incomplete"):
        o.verify_phases(bad)
    ids = good["collected"]
    for changed in (ids[:-1], ids + [node], [*ids[:-1], "test_new"], ids[:-1] + [ids[-2]]):
        with pytest.raises(ValueError):
            o.check_nodes(changed)


def test_pinned_observation_separates_input_drift_from_a_forged_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "example.json"
    files = {"src/librsi/__init__.py": "original"}
    old = dict(files)
    monkeypatch.setattr(o, "inputs", lambda _: files)
    data = _receipt()
    data.update(
        inputs=old,
        revision="synthetic",
        wheel="artifact",
        modules=3,
        dependencies={"pytest": "9"},
        started="2026-01-01",
        python="3",
    )
    file.write_text(json.dumps(data))
    pin = o.digest(file.read_bytes())

    def report() -> o.Row:
        return o.read_report(tmp_path, file, pin=pin, revision="synthetic", wheel="artifact")

    assert not report()["changes"]
    files["src/librsi/__init__.py"] = "new"
    files["tests/other.py"] = "extra"
    assert report()["changes"] == list(files)
    # A fabricated duration leaves all claimed pass fields intact.
    data["tests"][data["collected"][0]][1]["nanoseconds"] += 1
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="unreviewed"):
        report()


def test_candidate_sources_and_installed_bytes_must_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "source"
    module = root / "src/librsi/__init__.py"
    module.parent.mkdir(parents=True)
    module.write_text("from_archive=True")
    key = "src/librsi/__init__.py"
    wheel_name = "librsi/__init__.py"
    files = {key: o.digest(module.read_bytes())}
    archive = tmp_path / "sample.tar"
    with tarfile.open(archive, "w", pax_headers={"comment": "f" * 40}) as stream:
        stream.add(module, arcname=key)
    monkeypatch.setattr(o, "__file__", str(root / o.RUNNER))
    o.archive_check(archive, root, "f" * 40, files)
    with pytest.raises(ValueError, match="revision"):
        o.archive_check(archive, root, "e" * 40, files)
    with pytest.raises(ValueError, match="differs"):
        o.archive_check(archive, root, "f" * 40, {key: o.digest(b"changed")})

    wheel = tmp_path / "dist.whl"
    with ZipFile(wheel, "w") as dist:
        dist.write(module, wheel_name)
    monkeypatch.setattr(o.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(
        o.meta, "distribution", lambda _: SimpleNamespace(locate_file=lambda p: root / "src" / p)
    )
    assert o.installed(wheel, files) == module.parent
    module.write_text("changed")
    with pytest.raises(ValueError, match="installed code"):
        o.installed(wheel, files)
    with pytest.raises(ValueError, match="wheel differs"):
        o.installed(wheel, {key: o.digest(b"changed")})


def test_same_count_with_an_unreviewed_parameter_is_rejected_before_execution() -> None:
    assert len(o.EXPECTED) == 39
    cases = [
        SimpleNamespace(nodeid=node.replace("scoped_owner[False]", "scoped_owner[unknown]"))
        for node in o.EXPECTED
    ]
    with pytest.raises(pytest.UsageError, match="scoped_owner"):
        o.Capture().pytest_collection_finish(SimpleNamespace(items=cases))


def test_only_pinned_first_build_can_use_the_previous_selection() -> None:
    root = Path(__file__).resolve().parents[1]
    path = root / "docs/implementation/audit/evidence/focused-22ee979.json"
    raw = json.loads(path.read_bytes())
    with pytest.raises(ValueError, match="selection"):
        o.verify_phases(raw)
    past = o.read_report(
        root, path, pin=o.FIRST_RECEIPT, revision=raw["revision"], wheel=raw["wheel"]
    )
    assert len(past["tests"]) == 20 and len(past["cases"]) == 32
    assert not any("journal_wal" in ref for ref in past["tests"])
