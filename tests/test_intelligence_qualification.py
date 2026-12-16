"""Cross-installation publication rehearsals must keep their synthetic scope."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from librsi.exchange.portable import Publication
from librsi.identity import digest

HERE = (
    Path(__file__).resolve().parents[1]
    / "docs/implementation/operations/intelligence/qualification"
)


def test_correction_preserves_the_warning_without_independent_credit() -> None:
    archive = json.loads((HERE / "archive-v1.json").read_bytes())
    stable = json.loads((HERE / "rehearsal-v1.json").read_bytes())
    assert archive["report"] == digest(stable)
    chain = archive["chain"]
    assert len({row["comparison"] for row in chain.values()}) == 1
    assert len({row["release_sha256"] for row in chain.values()}) == 3
    first, reported, updated = [
        Publication.from_dict(chain[name]["publication"])
        for name in ("original", "adverse", "correction")
    ]
    assert not first.release.replications
    assert first.release.root == reported.release.root != updated.release.root
    assert first.knowledge == reported.knowledge != updated.knowledge
    assert reported.release.replications == updated.release.replications
    (warning,) = updated.release.replications
    assert warning.origin == first.release.root
    assert (
        warning.actor != first.release.publisher
        and warning.organization == first.release.organization
    )
    assert warning.evidence.to_dict() == stable["original"]["trials"]["shift"]["observed"]
    assert warning.evidence.breaches == warning.evidence.groups == 64
    assert stable["notice"] == dict(
        without_consent="refused", shared=digest(warning.evidence.to_dict())
    )
    assert not stable["independent"] and stable["field_effect"] == "unmeasured"
    assert stable["original"]["authority"]["advice"] == "leased"
    for phase in ("warning", "correction", "withdrawal"):
        rights = stable[phase]["authority"]
        assert rights["advice"] == "refused" and rights["approvals"] == 1
        assert rights["shift"] == "hold" and rights["fresh"] == "eligible"
    assert stable["correction"]["action"] == "unchanged"
    assert "breaches" in stable["correction"]["reasons"]
    assert stable["withdrawal"]["versions"] == ["withdrawn"] * 2


def test_four_screens_charge_the_extra_uncertainty_up_front() -> None:
    historical = json.loads((HERE.parent / "metered/publication-v1.json").read_bytes())["recipient"]
    current = json.loads((HERE / "rehearsal-v1.json").read_bytes())["original"]["trials"]
    assert current["shift"] == historical["shift"]
    assert current["fresh"]["observed"] == historical["fresh"]["observed"]
    for screens, rows in ((3, historical), (4, current)):
        penalty = 3000 * math.sqrt(math.log(4 * screens / 0.05) / 32)
        for label, gain in (("forecast", 1800), ("conditional", 1560)):
            net = 1000 * (gain - penalty - 100) - 50_000 - 64_000
            assert rows["fresh"][label + "_net_microUSD"] == round(net)


def test_offline_replay_cannot_establish_current_rights(tmp_path: Path) -> None:
    command = [sys.executable, "-IB", str(HERE / "replay.py")]
    result = json.loads(subprocess.check_output(command, cwd=tmp_path, timeout=30))
    assert result["historical"] == ["supported", "unresolved", "unresolved"]
    assert not result["current_authority"] and not result["independent_qualification"]
    file = tmp_path / "other.json"
    archive = json.loads((HERE / "archive-v1.json").read_bytes())
    # Even an internally consistent old snapshot cannot substitute for the corrected release.
    archive["chain"]["correction"] = archive["chain"]["adverse"]
    file.write_text(json.dumps(archive))
    pins = sha256(file.read_bytes()).hexdigest()
    failed = subprocess.run(
        [*command, "--archive", str(file), "--expected", pins],
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
    )
    assert failed.returncode != 0 and b"Incorrect correction" in failed.stderr


@pytest.mark.slow
def test_loopback_rehearsal_uses_new_release_ids_and_isolated_roles(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")
    bindings = tmp_path / "fresh.json"
    script = HERE / "rehearsal.py"
    body = subprocess.check_output(
        [sys.executable, "-IB", str(script), "--development", "--bindings", str(bindings)],
        cwd=tmp_path,
        timeout=160,
    )
    assert body == (HERE / "rehearsal-v1.json").read_bytes()
    record = json.loads(bindings.read_bytes())
    saved = json.loads((HERE / "archive-v1.json").read_bytes())
    assert record["builds"] == {} and record["report"] == saved["report"]
    for stage, row in record["chain"].items():
        assert row["package_root"] != saved["chain"][stage]["package_root"]
        assert row["publication_sha256"] == digest(row["publication"])
    assert list(tmp_path.iterdir()) == [bindings]


def test_lineage_preserves_direct_access_and_blocks_both_descendants() -> None:
    phases = json.loads((HERE / "lineage-v1.json").read_bytes())["phases"]
    pins = json.loads((HERE / "lineage-pins-v1.json").read_bytes())
    original, copy = "original", "replication"
    assert phases["receive"]["source_groups"] == 2
    assert phases["receive"]["connected_groups"] == 1
    assert len({row["history"] for row in phases.values()}) == 1
    packs = {pins[k]["pack"] for k in ("replication", "recipient", "downstream")}
    for phase, row in phases.items():
        assert set(row["affected"]) == packs
        assert row["retained_gain"] == 1560
        if phase in ("receive", "reopen"):
            assert row["active"] == [original, copy, "recipient"]
            assert row["blocked"] == row["incoming_blocked"] == 0
            assert row["state"] == "permitted"
        else:
            assert row["state"] == "stale"
            assert row["blocked"] == row["incoming_blocked"] + 1
    assert phases["narrow"]["active"] == phases["correct"]["active"] == [original, copy]
    assert phases["narrow"]["blocked"] == 2 and "not_current" in phases["narrow"]["reasons"]
    assert phases["correct"]["blocked"] == 3 and "corrected" in phases["correct"]["reasons"]
    assert phases["withdraw"]["blocked"] == 3 and phases["withdraw"]["active"] == [copy]


@pytest.mark.slow
def test_live_lineage_reopens_all_five_phases(tmp_path: Path) -> None:
    output = subprocess.check_output(
        [sys.executable, "-IB", str(HERE / "lineage.py")], cwd=tmp_path, timeout=150
    )
    assert output == (HERE / "lineage-v1.json").read_bytes()
    assert not list(tmp_path.iterdir())
