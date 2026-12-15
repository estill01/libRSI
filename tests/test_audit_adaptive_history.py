"""Small offline checks on the historical adaptive handoff and its recovery tool."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit import recheck_adaptive as audit

DOCS = Path(__file__).resolve().parents[1] / "docs/implementation"
RESULT = DOCS / "audit/evidence/adaptive-history.json"


def test_preserved_tasks_dependencies_and_five_study_archives() -> None:
    result = audit.retained()
    assert result == json.loads(RESULT.read_bytes())["retained"]
    assert result["tasks"] == 272 and result["blocks"] == 34
    assert result["edges"] == 94 and result["waves"] == 18
    assert result["runs"] == {
        "qualification": 1344,
        "session-policies": 768,
        "exploration": 5440,
        "contextual": 12480,
        "contextual/followup": 2048,
    }
    before = {"tasks": [{"id": "old", "enabled": True}], "blocks": {"B0": 1}}
    with pytest.raises(ValueError, match="preserved register"):
        audit._prefix(before, {**before, "tasks": [{"id": "old", "enabled": 1}]})
    with pytest.raises(ValueError, match="preserved register"):
        audit._prefix(before, {**before, "blocks": {"B0": True}})


def test_report_separates_the_two_releases_and_archive_mismatch() -> None:
    history = json.loads(RESULT.read_bytes())["history"]
    assert history["handoff"] == audit.HANDOFF and history["checksums"] == 135
    assert history["adaptive_tree"] == audit.TREE and history["manifest"] == audit.INPUTS
    assert history["regenerated_html"] == audit.LATER != audit.EARLIER
    early, late = history["adaptive_rebuild"], history["integrated_package"]
    for item, path in ((early, "adaptive-verification.md"), (late, "session-recheck.md")):
        record = (DOCS / path).read_text(encoding="utf-8")
        assert item["wheel"] in record and item["expected_sdist"] in record
        assert item["modules"] == 252
    assert early["wheel"] == audit.ADP_WHEEL != late["wheel"]
    assert early["expected_sdist"] == audit.ADP_SDIST != early["sdist"]
    assert early["sdist_identical"] is False and early["member_digest"] == audit.REBUILT_FILES
    assert early["source_matches"] == 413 and early["files"] == 421
    assert late["sdist_identical"] is True and late["sdist"] == late["expected_sdist"]
    assert late["source_matches"] == 415 and late["files"] == 423
    installed = history["adaptive_consumer"]
    assert installed["installed_files"] == 256
    assert set(installed["examples"]) == {"buffer.json", "reuse.json"}


def test_recovery_rejects_substituted_handoff_and_changed_patch_context(tmp_path: Path) -> None:
    handoff, target = tmp_path / "handoff.zip", tmp_path / "restored"
    handoff.write_bytes(b"substitute")
    with pytest.raises(ValueError, match="handoff ZIP"):
        audit.recover(handoff, restore=target)
    assert not target.exists()
    with pytest.raises(ValueError, match="duplicate manifest"):
        audit._manifest(b"123  duplicate\n234  duplicate\n")
    patch = b"@@ -2,2 +2,2 @@\n test\n-before\n+after\n"
    assert audit._text(b"keep\ntest\nbefore\n", patch) == b"keep\ntest\nafter\n"
    with pytest.raises(ValueError, match="patch context"):
        audit._text(b"keep\nwrong\nbefore\n", patch)
    with pytest.raises(ValueError):
        audit._write(target, {"../unexpected": b""})
    assert not (tmp_path / "unexpected").exists()
    with pytest.raises(FileExistsError):
        audit._write(target, {"previous": b""})


def test_consumer_must_match_both_installed_source_and_examples(tmp_path: Path) -> None:
    package = tmp_path / "lib/python3.12/site-packages/librsi"
    package.mkdir(parents=True)
    module = package / "module.py"
    module.write_bytes(b"original")
    example = tmp_path / "sample.json"
    example.write_bytes(b"{}\n")
    source = {"src/librsi/module.py": module.read_bytes()}
    outputs = {"sample.json": example.read_bytes()}
    assert audit._consumer(tmp_path, source, outputs)["installed_files"] == 1
    example.write_bytes(b"{}")
    with pytest.raises(ValueError, match="sample.json"):
        audit._consumer(tmp_path, source, outputs)
    example.write_bytes(outputs["sample.json"])
    module.write_bytes(b"changed")
    with pytest.raises(ValueError, match="installed package contents"):
        audit._consumer(tmp_path, source, outputs)
