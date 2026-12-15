"""A local pass and even exact blind agreement cannot establish independence."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from docs.implementation.audit.compatibility import packet, subgroup, subgroup_reader
from docs.implementation.audit.compatibility.reference import canonical
from docs.implementation.operations.transfer import readiness, review

from .test_exchange_field import DESIGN, _roster
from .test_exchange_field import ledger as ledger
from .test_exchange_field import source as source


def test_power_and_mapping_checks_never_open_a_panel_or_give_scope() -> None:
    data = readiness.report()
    assert data == json.loads((readiness.HERE / "readiness.json").read_bytes())
    assert data["gates"] == {
        "T-13": "external",
        "T-14": "external",
        "T-15": "awaiting T-13 and T-14",
    }
    assert not data["authorized"] and data["scope"] == [] and data["kind"] == "synthetic"
    field = data["field"]
    original = field["original"]
    assert original["first_size"] is None and original["any_mix_ceiling"] == 43
    for group in original["groups"]:
        assert group["projection"]["required_effect"] == 53
        assert group["vs_blanket_ceiling"] == 33 and group["blockers"] == ["held_loss"]
    assert field["adjacent"]["1026"]["possible"] is False
    first = field["adjacent"]["1028"]
    assert first["possible"] and first["reservation"] == 67848
    assert first["projection"] == field["sensitivity"]["first_size"]["projection"]
    assert data["subgroup"]["matches"] == 23 and data["scoped"]["matches"] == 33
    assert data["scoped"]["refusals"]["binding_measure"] == 2
    replay = data["scoped"]["original_receipt_replays"]
    assert replay["published-cooling"] and sum(replay.values()) == 1
    assert not replay["different-source-same-values"] and not replay["same-values-new-revision"]


def test_raw_blind_reply_is_frozen_before_any_scoring(tmp_path: Path, monkeypatch) -> None:
    sent = tmp_path / "packet.zip"
    sent.write_bytes(packet.packet())
    reply = tmp_path / "reply"
    reply.write_bytes(b'  {"unfinished": true}\n')
    folder = tmp_path / "review"
    calls = []

    def never(raw):
        calls.append(raw)
        raise ValueError("score attempted")

    monkeypatch.setattr(packet, "review", never)
    seal = review.retain("scoped", sent, reply, folder)
    assert not calls and (folder / "reply.json").read_bytes() == reply.read_bytes()
    reply.write_bytes(b"new attempt")
    with pytest.raises(FileExistsError):
        review.retain("scoped", sent, reply, folder)
    with pytest.raises(ValueError, match="different|Different"):
        review.compare(folder, "0" * 64)
    assert not calls
    with pytest.raises(ValueError, match="score attempted"):
        review.compare(folder, seal)
    assert calls == [b'  {"unfinished": true}\n']
    with pytest.raises(ValueError, match="packet revision"):
        review.retain("subgroup", sent, reply, tmp_path / "other")
    with pytest.raises(ValueError, match="public checkout"):
        review.retain("scoped", sent, reply, review.ROOT / "private")


@pytest.mark.parametrize("changed", ["reply.json", "packet.zip", "assessment", "receipt.json"])
def test_modified_input_cannot_travel_with_the_original_receipt(
    tmp_path: Path, changed: str
) -> None:
    sent = tmp_path / "packet.zip"
    sent.write_bytes(subgroup.packet())
    reply = tmp_path / "reply"
    reply.write_bytes(canonical(subgroup_reader.submission(sent.read_bytes())))
    assessment = tmp_path / "notes"
    assessment.write_text("Synthetic local control. No independent authorship.")
    folder = tmp_path / "review"
    seal = review.retain("subgroup", sent, reply, folder, assessment)
    result = review.compare(folder, seal)
    assert result["comparison"]["matches"] == 23 and result["scope"] == []
    assert result["assessment_received"] and not result["independence_verified"]
    assert result["status"] == "external"
    target = folder / changed
    target.write_bytes(target.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="receipt|changed"):
        review.compare(folder, seal)


def test_standalone_review_keeps_disagreement_details_out_of_stdout(tmp_path: Path) -> None:
    sent = tmp_path / "packet.zip"
    sent.write_bytes(packet.packet())
    reply = tmp_path / "reply"
    key = next(iter(packet.opaque(packet.panel())))
    reply.write_bytes(
        canonical(
            dict(
                packet_sha256=packet.digest(sent.read_bytes()),
                answers={key: {"unsupported": "private interpretation"}},
            )
        )
    )
    folder = tmp_path / "retained"
    command = [sys.executable, "-ISB", review.__file__]
    seal = subprocess.check_output(
        [*command, "retain", "scoped", sent, reply, folder], text=True, cwd=tmp_path
    ).strip()
    assert len(seal) == 64 and not (folder / "comparison.json").exists()
    for _ in range(2):
        result = subprocess.run(
            [*command, "compare", folder, seal], text=True, capture_output=True, cwd=tmp_path
        )
        assert result.returncode == 1 and not result.stderr
        assert "external" in result.stdout and "private interpretation" not in result.stdout
    data = json.loads((folder / "comparison.json").read_bytes())
    assert data["comparison"]["unsupported"] == {key: "private interpretation"}
    assert data["comparison"]["differences"] and not data["assessment_received"]
    assert data["status"] == "external" and not data["scope"]


def test_only_a_release_current_through_cutoff_can_reserve_the_panel(ledger, source) -> None:
    release = source["release"]
    families = _roster(2)
    for state in ("superseded", "pending"):
        with pytest.raises(ValueError, match="release must be current"):
            ledger.register(
                DESIGN, families, **(source | {"release": replace(release, state=state)})
            )
    with pytest.raises(ValueError, match="release must be current"):
        ledger.register(replace(DESIGN, cutoff=release.package.expires_at), families, **source)
    # Refusals cannot consume a fresh roster. Registration itself opens no outcomes.
    registered = ledger.register(DESIGN, families, **source)
    assert ledger.read(registered.root) == registered
