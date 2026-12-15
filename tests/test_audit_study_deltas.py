"""The candidate's regression log must agree with the two study summaries."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from docs.implementation.audit import replay_study as replay


def records() -> tuple[replay.Row, replay.Row, replay.Row, replay.Row]:
    older = replay.HERE.parents[1] / "benchmarks/discovery/summary.json"
    replay.match(replay.ARCHIVE, replay.ZIP_PIN)
    with ZipFile(replay.ARCHIVE) as archive:
        return (
            json.loads(older.read_bytes()),
            json.loads(archive.read("study/summary.json")),
            json.loads(archive.read("study/protocol.json")),
            json.loads(archive.read("check.log")),
        )


def test_replay_checks_target_deltas_against_the_original_release() -> None:
    previous, current, protocol, log = records()
    replay.verify_deltas(previous, current, protocol, log)
    assert len(log["changes"]) == 18 and log["regressions"] == []
    smallest = min(item["delta"] for item in log["changes"].values())
    assert smallest == pytest.approx(-0.005447835390681277)
    with pytest.raises(ValueError, match="releases"):
        replay.verify_deltas(previous, current, protocol, {**log, "previous": current["release"]})
    panel = current["domains"]["self"]["panels"]["replication"]["novel"]
    panel["target"] = "adaptive"
    with pytest.raises(ValueError, match="target arm"):
        replay.verify_deltas(previous, current, protocol, log)


def test_first_study_replays_without_historical_working_tree() -> None:
    result = replay.reconcile(revision="22ee979")
    assert result["revision"] == "22ee979" and not result["source_archive_checked"]
    assert result["counts"]["primary"] == 18 and result["generations"] == 7152
    assert result["labels_sha256"] == (
        "4d6f632f495d5a98fc904e110173514c47bbdfa506bca156b30be00c324b409b"
    )


def test_mismatched_build_source_or_fresh_archive_rejected(tmp_path: Path) -> None:
    selected = replay.history("267148e")
    replay.match(selected.archive, selected.zip_pin)
    with ZipFile(selected.archive) as archive:
        run = json.loads(archive.read("run.json"))
        frozen = json.loads(archive.read("study/frozen.json"))
    current = json.loads((replay.EVIDENCE / "build-267148e.json").read_bytes())
    older = json.loads((replay.EVIDENCE / "build-22ee979.json").read_bytes())
    with pytest.raises(ValueError, match="different source archive"):
        replay.verify_sources(run, older, frozen, None)
    fake = tmp_path / "changed.tar"
    fake.write_bytes(b"different export")
    with pytest.raises(ValueError, match="changed.tar"):
        replay.verify_sources(run, current, frozen, fake)
    lock = frozen["sources"].pop("uv.lock")
    with pytest.raises(ValueError, match="original build inputs"):
        replay.verify_sources(run, current, frozen, None)
    frozen["sources"]["uv.lock"] = lock
    frozen["sources"]["src/librsi/extra.py"] = "new source"
    with pytest.raises(ValueError, match="original build inputs"):
        replay.verify_sources(run, current, frozen, None)


def test_self_consistent_log_cannot_rewrite_a_loss_or_a_panel() -> None:
    previous, current, protocol, log = records()
    key = "math/qualification/all"
    changes = log["changes"]
    changes["math/qualification/other"] = changes.pop(key)
    with pytest.raises(ValueError, match="deltas"):
        replay.verify_deltas(previous, current, protocol, log)
    changes[key] = changes.pop("math/qualification/other")
    changes[key].update(delta=-0.5, regression=True)
    log["regressions"] = [key]
    with pytest.raises(ValueError, match="deltas"):
        replay.verify_deltas(previous, current, protocol, log)


def test_strict_margin_and_an_extra_failure_independently_determine_regression() -> None:
    previous, current, protocol, log = records()
    key = "math/qualification/all"
    margin = protocol["studies"]["math"]["domain"]["margin"]
    before, after = (
        record["domains"]["math"]["panels"]["qualification"]["all"]["arms"]["discovery"]
        for record in (previous, current)
    )
    before["quality"], after["quality"] = margin, 0.0
    change = log["changes"][key]
    change["delta"] = -margin
    replay.verify_deltas(previous, current, protocol, log)
    before["quality"] = 2 * margin
    change["delta"] = -2 * margin
    with pytest.raises(ValueError, match="deltas"):
        replay.verify_deltas(previous, current, protocol, log)
    change["regression"] = True
    with pytest.raises(ValueError, match="regression list"):
        replay.verify_deltas(previous, current, protocol, log)
    log["regressions"] = [key]
    replay.verify_deltas(previous, current, protocol, log)
    after["quality"] = before["quality"]
    after["failed"] += 1
    change.update(delta=0.0, change_in_failures=1)
    replay.verify_deltas(previous, current, protocol, log)
    change["regression"] = False
    log["regressions"] = []
    with pytest.raises(ValueError, match="deltas"):
        replay.verify_deltas(previous, current, protocol, log)
