"""Release controls. The separately retained integrated measurements qualify the release."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import runpy
import tarfile
import zipfile
from copy import deepcopy
from pathlib import Path

import pytest

from examples import session_math, session_support
from librsi import Action, application_command_from_action, record_from_dict, serialize_record
from librsi.identity import canonical_json, digest
from librsi.sessions import Request, Sessions
from tests.block25_domain_audit import audit_source
from tests.block26_release_audit import (
    EXPECTED_VERSION,
    ReleaseAuditError,
    _audit_payloads,
    _public_sources,
    _validate_record,
)

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "docs/implementation"
GATES = runpy.run_path(str(PROGRAM / "discovery_evidence.py"))


def test_dsc_087_historical(tmp_path):
    from librsi.discovery import Discovery, DiscoveryClient
    from librsi.discovery.client import Discovery as Client
    from librsi.discovery.records import Discovery as HistoricalDiscovery

    assert Discovery is HistoricalDiscovery
    assert DiscoveryClient is Client
    register = json.loads((PROGRAM / "program.json").read_bytes())
    GATES["validate_history"](register)
    assert (
        digest(register["tasks"][:272])
        == "798bbd480c01b853c02b869a874fca565264a3c315c9c023102c6fc17397b399"
    )
    assert (
        digest({f"B{i}": register["blocks"][f"B{i}"] for i in range(34)})
        == "217c4ba5b271a010f0f8cf8b571bd427742dd443c49b7931e89fa090a665fe94"
    )
    histories = gzip.decompress((ROOT / "tests/fixtures/application_actions.json.gz").read_bytes())
    for raw in json.loads(histories).values():
        action = record_from_dict(raw)
        assert isinstance(action, Action)
        assert serialize_record(action) == canonical_json(raw)
        assert application_command_from_action(action).request.record_type == "application_request"

    # Frozen host and request bindings captured from 2eaa70c.
    cases = (
        (
            session_support.registration(),
            session_support.SUPPORT,
            "1e2be537ecbad32eb5d4187a7de4e2bcd969f8290bdbd5ba1211b7f7346bd71b",
            "3c8e2e1267bb9152398b1b958a1157bbb9e1b8a0a5023c459ab28e7f4f3372da",
        ),
        (
            session_support.registration(accuracy=True),
            session_support.ACCURACY,
            "db168cea77f125e7561d6c08b199c0827bf942a1724e37eceabeaa5fd445cab7",
            "da4d5ce358c776b9cbaf49cadfa87067a3b805d06d429b5b5bd94c3da03bf878",
        ),
        (
            session_support.registration(combined=True),
            session_support.COMBINED,
            "46e76130f48e37af94e42dbb1766bdf45594452e946783cf334005d099ced71c",
            "351c8526b5b76d34cd43f95731a85d2874c439397dd348b5ac3fd970fff87d19",
        ),
        (
            session_math.registration(),
            session_math.GOAL,
            "ebb2d66eaac03ff6efa51c43635708424ce8b482be460bf4523da67658a61e15",
            "80b1b5814473402e7bdc011841766ba9eeb68634cd2b8a370613ce1242c5ca9a",
        ),
    )
    for host, objective, binding, root in cases:
        assert host.discovery is None and host.root == binding
        with Sessions(tmp_path / binding, host) as sessions:
            plan = sessions.plan(Request(objective))
            assert "discovery" not in plan and plan["root"] == root
        assert not (tmp_path / binding).exists()
    for injected in (
        "from .project import read_project",
        "from librsi.discovery import client",
        "from librsi.discovery import DiscoveryClient",
        "from subprocess import run",
        "from librsi.service import RegisteredDiscovery",
        "importlib.import_module('librsi.discovery.handoff')",
        "if kind == 'git-repository': pass",
    ):
        assert audit_source(injected, module_name="librsi.discovery.policy")


def test_dsc_088_regression(tmp_path):
    measured = GATES["measured"]
    xml = gzip.decompress((PROGRAM / "discovery/previous-design.xml.gz").read_bytes())
    passed, skipped = measured(xml)
    assert len(passed) == 179 and not skipped
    for corrupt in (
        xml.replace(b'tests="179"', b'tests="178"'),
        xml.replace(b" />", b"><error /></testcase>", 1),
        xml.replace(b" />", b"><failure /></testcase>", 1),
        xml.replace(b" />", b"><skipped /></testcase>", 1),
    ):
        with pytest.raises(ValueError):
            measured(corrupt)

    key = "src/librsi/example.py"
    totals = dict(covered_lines=99, num_statements=100, covered_branches=9, num_branches=20)
    data: dict = dict(
        meta={"branch_coverage": True},
        totals=dict(totals, percent_covered=90),
        files={key: {"summary": dict(totals)}},
    )
    check = GATES["coverage_totals"]
    assert check(data, [key])["percent"] == 90
    with pytest.raises(ValueError, match="all tested"):
        check(data, [key, "src/librsi/forgotten.py"])
    with pytest.raises(ValueError, match="branch"):
        check({**data, "meta": {"branch_coverage": False}}, [key])
    data["files"][key]["summary"]["covered_branches"] = 8
    with pytest.raises(ValueError, match="inconsistent"):
        check(data, [key])
    data["totals"]["covered_branches"] = 8
    data["totals"]["percent_covered"] = 100 * 107 / 120
    with pytest.raises(ValueError, match="90%"):
        check(data, [key])

    # The source archive must identify the pre-run files, never the later checkout.
    receipt = tmp_path / "lane.sha256"
    GATES["snapshot"](receipt)
    inventory = GATES["manifest"](receipt)
    assert inventory["src/librsi/sessions/controller.py"] == GATES["sha"](
        ROOT / "src/librsi/sessions/controller.py"
    )
    assert "docs/implementation/program.json" not in inventory
    assert (
        inventory["docs/implementation/libRSI-discovery-extension.json"]
        == "294b9de5c4a4618fc9cfd8fa9b0fcf602ed8629e114271125fa1263fd3c046a0"
    )
    # Compare study-time inputs to the revision under review, including package data.
    frozen = json.loads((ROOT / "docs/benchmarks/discovery/frozen.json").read_bytes())
    study = GATES["validate_study"]
    prior = {
        **frozen["sources"],
        **{k: v for k, v in inventory.items() if k.startswith("docs/benchmarks/discovery/")},
    }
    assert not study(prior, complete=True)["changed_since_freeze"]
    schema = "src/librsi/providers/compatibility.json"
    assert study({**prior, schema: "0" * 64}, complete=True)["changed_since_freeze"] == [schema]
    proof = "docs/benchmarks/discovery/ml.json.gz"
    with pytest.raises(ValueError, match="study evidence changed"):
        study({**prior, proof: "0" * 64}, complete=True)
    with pytest.raises(FileExistsError):
        GATES["snapshot"](receipt)
    receipt.write_text("0" * 64 + "  ../old.py\n")
    with pytest.raises(ValueError, match="manifest"):
        GATES["manifest"](receipt)


def test_dsc_089_distribution(tmp_path):
    # Use actual source and schema bytes to exercise archive boundaries without installing.
    files = {
        key: (ROOT / key).read_bytes()
        for key in (
            "src/librsi/discovery/contracts.py",
            "src/librsi/providers/compatibility.json",
            "tools/check_install.py",
            "examples/session_support.py",
            "docs/testing.md",
        )
    }
    expected = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    wheel = tmp_path / "sample.whl"
    sdist = tmp_path / "sample.tar.gz"

    def write_wheel(data):
        with zipfile.ZipFile(wheel, "w") as whl:
            for name, raw in data.items():
                if name.startswith("src/"):
                    whl.writestr(name.removeprefix("src/"), raw)

    def write_archive(data, *, link=False):
        with tarfile.open(sdist, mode="w:gz") as archive:
            for name, raw in data.items():
                entry = tarfile.TarInfo(f"librsi-{EXPECTED_VERSION}/{name}")
                entry.size = len(raw)
                if link:
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = "../elsewhere"
                archive.addfile(entry, io.BytesIO(raw))

    write_wheel(files)
    write_archive(files)
    _audit_payloads(wheel, sdist, expected)
    for name in (
        "src/librsi/discovery/contracts.py",
        "src/librsi/providers/compatibility.json",
        "src/librsi/unapproved.py",
        "src/other.pth",
    ):
        write_wheel({**files, name: b"unreviewed"})
        with pytest.raises(ReleaseAuditError, match="wheel payload"):
            _audit_payloads(wheel, sdist, expected)
    write_wheel(files)
    for name in (
        "docs/testing.md",
        "examples/session_support.py",
        "tools/check_install.py",
        ".env",
        "docs/benchmarks/discovery/inputs/unlicensed.json",
    ):
        write_archive({**files, name: b"other"})
        with pytest.raises(ReleaseAuditError, match="sdist payload"):
            _audit_payloads(wheel, sdist, expected)
    write_archive(files, link=True)
    with pytest.raises(ReleaseAuditError, match="unsafe"):
        _audit_payloads(wheel, sdist, expected)


def test_release_recognizes_only_the_reviewed_study_manifests(tmp_path):
    reviewed = _public_sources(ROOT)
    study = "docs/benchmarks/discovery/manifest.json"
    assert reviewed[study] == GATES["STUDY_ARCHIVE"]
    history = "docs/implementation/discovery-history.sha256"
    (tmp_path / history).parent.mkdir(parents=True)
    (tmp_path / history).write_text("0" * 64 + "  docs/benchmarks/other.json\n")
    with pytest.raises(ReleaseAuditError, match="historical"):
        _public_sources(tmp_path)
    (tmp_path / history).write_bytes((ROOT / history).read_bytes())
    altered = json.loads((ROOT / study).read_bytes())
    altered["summary.json"] = "0" * 64
    (tmp_path / study).parent.mkdir(parents=True)
    (tmp_path / study).write_text(json.dumps(altered))
    with pytest.raises(ReleaseAuditError, match="discovery study"):
        _public_sources(tmp_path)


def test_changed_study_source_requires_original_and_retested_correction(tmp_path):
    review_path = GATES["STUDY_REVIEW"]
    compare = GATES["validate_comparison"]
    path = "src/librsi/sessions/example.py"
    original = b"revision = 1\n"
    preserved = review_path + path + ".txt"
    node = "tests/test_dsc_release.py::test_dsc_088_regression"
    before = GATES["digest"](original)
    after = GATES["digest"](b"revision = 2\n")
    files = {path: after, node.split("::")[0]: GATES["sha"](Path(__file__))}
    study = {"changed_since_freeze": [path], "release": "earlier", "tested_sources": "now"}
    compare(files, {"changed_since_freeze": []}, set(), set(), root=tmp_path)
    with pytest.raises(ValueError, match="post-study review"):
        compare(files, study, {node}, set(), root=tmp_path)

    def store(name, data):
        item = tmp_path / name
        item.parent.mkdir(parents=True, exist_ok=True)
        item.write_bytes(data)
        files[name] = GATES["sha"](item)

    change = {"measured": before, "tested": after, "reason": "Correction", "tests": [node]}
    index = {"schema": 1, "measured": "earlier", "tested": "now", "changes": {path: change}}
    store(review_path + "comparison.json", json.dumps(index).encode())
    store("docs/benchmarks/discovery/frozen.json", json.dumps({"sources": {path: before}}).encode())
    for replacement in (None, b"revision = 2\n"):
        if replacement:
            store(preserved, replacement)
        with pytest.raises(ValueError, match="original study source"):
            compare(files, study, {node}, set(), root=tmp_path)
    store(preserved, original)
    compare(files, study, {node}, set(), root=tmp_path)
    with pytest.raises(ValueError, match="unreviewed"):
        compare(files, {**study, "tested_sources": "later"}, {node}, set(), root=tmp_path)
    for passed, skipped in ((set(), set()), ({node + "[a]"}, {node + "[b]"})):
        with pytest.raises(ValueError, match="regression evidence"):
            compare(files, study, passed, skipped, root=tmp_path)
    store(review_path + "extra.py.txt", original)
    with pytest.raises(ValueError, match="unlisted"):
        compare(files, study, {node}, set(), root=tmp_path)


def test_post_study_lineage_preserves_fitted_identities():
    """Check the saved training decisions without executing a held-out application."""
    from librsi.discovery._policy import _clusters
    from librsi.discovery.learning import Episode, ResearchPolicy

    path = ROOT / "docs/benchmarks/discovery/self.json.gz"
    arms = json.loads(gzip.decompress(path.read_bytes()))["arms"]
    for name in ("learner", "without_transfer", "transfer", "frozen"):
        preparation = arms[name]["preparation"]
        history = tuple(Episode(**r) for r in preparation["history"])
        assert len(history) == 96
        assert all(
            row.stage == "generation"
            and not row.lineage
            and row.status == "observed"
            and row.failure is row.proxy is row.direct is None
            and row.reward is not None
            for row in history
        )
        groups = _clusters(history)
        assert len(groups) == 24 and all(groups[row.run_id] == row.run_id for row in history)
        if name != "frozen":
            policy = ResearchPolicy.fit(
                history,
                scope="digits",
                dependencies={"digits": "1"},
                price=0,
                similarity=0.9,
                setup_cost=1,
            )
            assert policy.root == preparation["policy"]
            assert policy.training_cost == preparation["training_cost"]
        if name in ("learner", "without_transfer"):
            decisions = [
                (row["method"], step["policy"], step["decision"])
                for row in arms[name]["attempts"]
                if row["phase"] in ("qualification", "replication")
                for step in row["details"]["generations"]
            ]
            assert decisions == [("base", "adaptive", "direct")] * 1152


def test_dsc_090_evidence(tmp_path):
    register = json.loads((PROGRAM / "program.json").read_bytes())
    validate = runpy.run_path(str(PROGRAM / "render.py"))["validate_register"]
    validate(register)
    task = register["tasks"][-1]
    assert task["id"] == "DSC-090"
    forged = deepcopy(register)
    forged["tasks"][-1].update(status="verified", execution={}, executed_nodes=[])
    with pytest.raises(ValueError, match="DSC-090"):
        validate(forged)
    forged = deepcopy(register)
    forged["tasks"][-1]["verify"] = register["tasks"][272]["verify"]
    with pytest.raises(ValueError, match="DSC-090"):
        validate(forged)
    node = task["verify"].split()[-1]
    file = node.split("::")[0]
    inputs = {file: GATES["sha"](ROOT / file)}
    accepted = GATES["accepted_nodes"]
    assert accepted(task, {node + "[x]", node + "[y]"}, set(), inputs) == [
        node + "[x]",
        node + "[y]",
    ]
    for seen, skipped in (
        ({node + "_different"}, set()),
        ({node + "[x]"}, {node + "[y]"}),
        (set(), {node}),
    ):
        with pytest.raises(ValueError, match="DSC-090"):
            accepted(task, seen, skipped, inputs)
    with pytest.raises(ValueError, match="DSC-090"):
        accepted(task, {node}, set(), {})
    with pytest.raises(ValueError, match="absent"):
        GATES["validate_study"](inputs, complete=True)
    measured = tmp_path / "full.xml.gz"
    measured.write_bytes((PROGRAM / "discovery/previous-design.xml.gz").read_bytes())
    proof = {measured.name: GATES["sha"](measured)}
    GATES["checked_files"](tmp_path, proof)
    measured.write_bytes((PROGRAM / "discovery/previous-ext2.xml.gz").read_bytes())
    with pytest.raises(ValueError, match="changed"):
        GATES["checked_files"](tmp_path, proof)
    measured.unlink()
    with pytest.raises(ValueError, match="artifact"):
        GATES["checked_files"](tmp_path, proof)


def test_additional_regressions_need_provenance_and_every_variant():
    primary = "tests/test_dsc_release.py::test_dsc_089_distribution"
    extra = "tests/test_dsc_invention.py::test_graph_keeps_independent_reference_ports_private"
    paths = [node.split("::")[0] for node in (primary, extra)]
    task = {
        "id": "example",
        "verify": "python -m pytest -q " + primary,
        "regression_selectors": [extra],
        "evidence": paths,
    }
    files = {name: GATES["sha"](ROOT / name) for name in paths}
    cases = [primary, extra + "[a]", extra + "[b]"]
    accept = GATES["accepted_nodes"]
    assert accept(task, set(cases), set(), files) == cases
    for altered in (
        {"regression_selectors": extra},
        {"regression_selectors": [primary]},
        {"regression_selectors": [extra, extra]},
        {"regression_selectors": [extra + "[a]"]},
        {"evidence": paths[:1]},
    ):
        with pytest.raises(ValueError, match="example"):
            accept({**task, **altered}, set(cases), set(), files)
    for passed, skipped in (({primary}, set()), (set(cases[:2]), {cases[2]})):
        with pytest.raises(ValueError, match="example"):
            accept(task, passed, skipped, files)


def test_installed_record_detects_changed_or_extra_modules(tmp_path, monkeypatch):
    import importlib.metadata

    installed_files = runpy.run_path(str(ROOT / "tools/check_install.py"))["installed_files"]

    location = tmp_path / "librsi"
    location.mkdir()
    expected = location / "client.py"
    raw = b"import librsi\n"
    expected.write_bytes(raw)
    approved = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
    metadata = tmp_path / "librsi-0.3.0.dist-info"
    metadata.mkdir()
    (metadata / "RECORD").write_text(f"librsi/client.py,sha256={approved},{len(raw)}\n")
    distribution = importlib.metadata.PathDistribution(metadata)
    monkeypatch.setattr(importlib.metadata, "distribution", lambda _name: distribution)
    assert installed_files() == 1
    unexpected = location / "other.py"
    unexpected.write_text("")
    with pytest.raises(ValueError, match="Unexpected"):
        installed_files()
    unexpected.unlink()
    expected.write_bytes(b"other")
    with pytest.raises(ValueError, match="differs"):
        installed_files()


def test_qualification_requires_a_full_measured_gate_and_independent_charge():
    lane: dict = {
        "artifacts": ["full.xml.gz", "inputs.sha256", "coverage.json.gz", "installed.json"],
        "python": "3.12.14",
        "exit_code": 0,
        "command": "python -m pytest --cov=librsi --cov-branch",
    }
    lanes = {
        k: dict(lane)
        for k in (
            "full",
            "fast",
            "static",
            "dependencies",
            "3.13",
            "3.14",
            "study",
            "build",
            "installed",
        )
    }
    report: dict = {"checks": lanes, "files": dict.fromkeys(lane["artifacts"], "0" * 64)}
    for update in (
        {"command": lane["command"] + " -m fast"},
        {"command": lane["command"] + " tests/test_dsc_release.py"},
        {"command": "python -m pytest"},
        {"artifacts": ["inputs.sha256"]},
        {"exit_code": 1},
        {"exit_code": False},
    ):
        failing = deepcopy(report)
        failing["checks"]["full"].update(update)
        with pytest.raises(ValueError):
            GATES["validate_checks"](failing)
    with pytest.raises(ValueError, match="installed"):
        GATES["validate_installation"]({"isolated": True})


def test_wheel_record_includes_each_payload_once(tmp_path):
    path = tmp_path / "test.whl"
    payload = b"test fixture"
    encoded = base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).decode().rstrip("=")
    row = f"librsi/__init__.py,sha256={encoded},{len(payload)}\n"
    record = f"librsi-{EXPECTED_VERSION}.dist-info/RECORD"
    for candidate in (row, "", row + row, row.replace(encoded, "invalid"), row + "absent,0,0\n"):
        with zipfile.ZipFile(path, "w") as wheel:
            wheel.writestr("librsi/__init__.py", payload)
            wheel.writestr(record, candidate + f"{record},,\n")
        with zipfile.ZipFile(path) as wheel:
            if candidate == row:
                _validate_record(wheel)
            else:
                with pytest.raises(ReleaseAuditError, match="RECORD"):
                    _validate_record(wheel)
