"""The two clean builds share all payload bytes and their tested inputs."""

from __future__ import annotations

import io
import tarfile
from copy import deepcopy
from pathlib import Path

import pytest

from docs.implementation.audit import candidate as c


def test_record_binds_sources_generated_members_and_both_wheels() -> None:
    receipt = c.reviewed()
    changes = c.changed(c.ROOT, receipt["inputs"])
    assert "src/librsi/objectives.py" in changes
    ranking = c.reviewed(c.CURRENT)
    assert ranking["members"] == 366 and ranking["sdist_files"] == 911
    assert len(ranking["inputs"]) == 905
    assert "src/librsi/tuning/study.py" in c.changed(c.ROOT, ranking["inputs"])
    routing = c.reviewed(c.ROUTING)
    assert routing["members"] == 371 and routing["sdist_files"] == 919
    assert len(routing["inputs"]) == 913
    pilot = c.reviewed(c.TARGETS["61d6206"])
    assert pilot["members"] == 384 and pilot["sdist_files"] == 936
    assert len(pilot["inputs"]) == 930
    latest = c.reviewed(c.LATEST)
    failed = c.reviewed(c.PRECHECK)
    consumer = c.reviewed(c.CONSUMER)
    assert failed["revision"] != consumer["revision"]
    assert failed["inputs"] == consumer["inputs"]
    assert consumer["revision"] != latest["revision"]
    assert len(c.changed(c.ROOT, consumer["inputs"])) == 18
    assert c.changed(c.ROOT, consumer["inputs"]) == c.changed(c.ROOT, failed["inputs"])
    assert (
        latest["members"] == 393 and latest["sdist_files"] == 951 and len(latest["inputs"]) == 945
    )
    assert not c.changed(c.ROOT, latest["inputs"])
    assert {
        "src/librsi/search/history.py",
        "src/librsi/tuning/routing.py",
        "docs/tuning-service.md",
    } <= latest["inputs"].keys() - ranking["inputs"].keys()
    with pytest.raises(ValueError, match="wrong candidate"):
        c.validate(ranking, c.LATEST)
    with pytest.raises(ValueError, match="wrong candidate"):
        c.validate(latest)
    with pytest.raises(ValueError, match="wrong candidate"):
        c.validate(receipt, c.CURRENT)
    mixed = deepcopy(latest)
    mixed["artifacts"] = receipt["artifacts"]
    with pytest.raises(ValueError, match="disagreement"):
        c.validate(mixed, c.LATEST)
    assert receipt["members"] == 365 and receipt["sdist_files"] == 910
    assert len(receipt["inputs"]) == 904
    for key in (c.WHEEL, c.SDIST):
        forged = deepcopy(receipt)
        forged["builds"][1]["rebuilt"][key] = "unreviewed"
        with pytest.raises(ValueError, match="disagreement"):
            c.validate(forged)
    forged = deepcopy(receipt)
    forged["inputs"]["LICENSE"] = "unreviewed"
    with pytest.raises(ValueError, match="payload"):
        c.validate(forged)


def test_one_replaced_member_cannot_pass_as_an_independent_rebuild(tmp_path: Path) -> None:
    inputs = {"src/librsi/module.py": "v1"}
    tar = {**dict.fromkeys(c.GENERATED, "metadata"), **inputs}
    assert c.check_payload(tar, inputs, inputs) == inputs
    newer = {"src/librsi/module.py": "v2"}
    with pytest.raises(ValueError, match="sdist"):
        c.check_payload({**tar, **newer}, inputs, inputs)
    with pytest.raises(ValueError, match="wheel"):
        c.check_payload(tar, inputs, newer)
    with pytest.raises(ValueError, match="unexpected generated"):
        c.check_payload({**tar, "unlisted.txt": "new"}, inputs, inputs)
    with pytest.raises(ValueError, match="distribution"):
        c.artifacts(tmp_path)


def test_duplicate_archive_entries_are_not_silently_collapsed(tmp_path: Path) -> None:
    path = tmp_path / "fake.tar"
    with tarfile.open(path, "w") as stream:
        for value in (b"a", b"b"):
            member = tarfile.TarInfo("item.py")
            member.size = 1
            stream.addfile(member, io.BytesIO(value))
    with pytest.raises(ValueError, match="unexpected archive member"):
        c.read_tar(path)
