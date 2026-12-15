"""Reuse successful content checks without weakening project freshness."""

from __future__ import annotations

import hashlib
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery import onboarding
from librsi.identity import FrozenMap
from librsi.resources import Cancelled
from librsi.tuning import Case, Project

from .test_tuning_batch import _setup


class _Count:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls = 0
        self.original = onboarding._SECRET
        monkeypatch.setattr(onboarding, "_SECRET", self)

    def search(self, data: bytes) -> re.Match[bytes] | None:
        self.calls += 1
        return self.original.search(data)


def _rewrite(file: Path, data: bytes) -> None:
    before = file.stat()
    assert len(data) == before.st_size
    file.write_bytes(data)
    os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))


def test_choice_screen_reuse_keeps_fresh_reads_and_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    count = _Count(monkeypatch)
    trial, module, file = _setup(tmp_path)
    original = file.read_bytes()
    checks = count.calls
    assert checks >= 1
    rows = [Case.call((37, [0] * n)) for n in (8, 1, 9)]
    one = trial.choice_for(37, [0] * 8)
    assert [c["method"] for c in trial.choices_for(rows)] == ["index", "scan", "scan"]
    assert one == {"method": "index"} and count.calls == checks and not module.calls
    _rewrite(file, original.replace(b"300", b"301"))
    with pytest.raises(ValueError, match="project changed"):
        trial.choices_for(rows)
    assert count.calls == checks + 1
    _rewrite(file, original)
    assert trial.choice_for(37, [0] * 8) == one and count.calls == checks + 1
    trial.cancel()
    with pytest.raises(Cancelled):
        trial.choice_for(37, [0] * 8)
    assert not module.calls


def test_constructed_or_replaced_projects_cannot_claim_a_previous_screen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    count = _Count(monkeypatch)
    program = tmp_path / "rates.py"
    program.write_bytes(b"ordinary = 10\n")
    project = Project.inspect(tmp_path)
    direct = Project(project.directory, project.application, project.exclude)
    copied = replace(project)
    assert count.calls == 1 and direct == copied == project
    project.check()
    assert count.calls == 1
    direct.check()
    copied.check()
    assert count.calls == 3

    _rewrite(program, b"password = 10\n")
    pin = hashlib.sha256(program.read_bytes()).hexdigest()
    inspection = replace(project.application.inspection, files=FrozenMap({program.name: pin}))
    forged = replace(project.application, inspection=inspection)
    for current in (
        project,
        Project(tmp_path, forged, ()),
        replace(project, application=forged),
    ):
        with pytest.raises(ValueError, match="project changed"):
            current.check()
    assert count.calls == 6
    assert not Project.inspect(tmp_path).application.inspection.files


def test_additions_and_previously_filtered_files_are_screened_by_exact_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    count = _Count(monkeypatch)
    source = b'{"token": "example"}\n'
    (tmp_path / "rates.py").write_bytes(source)
    project = Project.inspect(tmp_path, exclude=("unrelated/*",))
    assert tuple(project.application.inspection.files) == ("rates.py",)
    resource = tmp_path / "rates-v1.json"
    resource.write_bytes(source)
    (tmp_path / "unrelated").mkdir()
    (tmp_path / "unrelated" / "helper.py").write_text("x = 5\n")
    # The data rule excludes these bytes only outside Python files.
    project.check()
    project.check()
    assert count.calls == 3
    _rewrite(resource, source.replace(b"token", b"count"))
    with pytest.raises(ValueError, match="project changed"):
        project.check()
    resource.unlink()
    nested = tmp_path / "parts"
    nested.mkdir()
    alias = nested / "rates.py"
    alias.write_bytes(source)
    with pytest.raises(ValueError, match="project changed"):
        project.check()
    assert count.calls == 5
    alias.unlink()
    project.check()
    assert count.calls == 5


@pytest.mark.parametrize("rule", ["_SECRET", "_DATA_SECRET"])
def test_changed_content_policy_invalidates_unchanged_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rule: str
) -> None:
    (tmp_path / "stations-v1.json").write_text('{"district": 7}\n')
    project = Project.inspect(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(onboarding, rule, re.compile(b"district"))
        with pytest.raises(ValueError, match="project changed"):
            project.check()
    project.check()


@pytest.mark.parametrize("change", ["removed", "symlink", "hardlink", "size"])
def test_screen_reuse_never_bypasses_descriptor_or_size_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    program = tmp_path / "rates.py"
    program.write_bytes(b"total = 6\n")
    project = Project.inspect(tmp_path)
    if change == "size":
        monkeypatch.setattr(onboarding, "_MAX_FILE", 1)
    elif change == "hardlink":
        os.link(program, tmp_path / "other.txt")
    else:
        moved = program.rename(tmp_path / "other.txt")
        if change == "symlink":
            program.symlink_to(moved)
    with pytest.raises(ValueError, match="project changed"):
        project.check()


def test_concurrent_project_checks_share_no_mutable_file_state(tmp_path: Path) -> None:
    file = tmp_path / "rates.py"
    file.write_bytes(b"total = 6\n")
    first = Project.inspect(tmp_path)
    _rewrite(file, b"total = 7\n")
    second = Project.inspect(tmp_path)

    def fresh(project: Project) -> bool:
        try:
            project.check()
        except ValueError as error:
            assert "project changed" in str(error)
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as workers:
        checks = (first, second) * 12
        assert tuple(workers.map(fresh, checks)) == (False, True) * 12
        _rewrite(file, b"total = 6\n")
        assert tuple(workers.map(fresh, checks)) == (True, False) * 12
