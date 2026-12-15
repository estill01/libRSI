"""Static suggestions stay separate from authorized, isolated application runs."""

from __future__ import annotations

import json
import sys

import pytest

from examples.discovery_project import GOAL, fixture
from librsi.discovery.isolation import IsolatedPython
from librsi.observatory.contracts import Context
from librsi.observatory.goals import Goals


def test_static_map_never_executes_unknown_code_or_returns_private_names(tmp_path):
    root = tmp_path / "private-project"
    root.mkdir()
    (root / "operator-only.py").write_text("def broken(\n")
    (root / "main.py").write_text("raise RuntimeError('never execute')\n")
    (root / "package.json").write_text(
        '{"name":"operator-only","scripts":{"test":"operator-only-command"}}'
    )
    host = Goals(tmp_path / "state", project=root)
    summary = host.catalog()["project"]
    result = host.preview(dict(target="project", goal=GOAL))
    assert not result["ready"] and result["questions"]
    assert any("parseable" in q for q in result["questions"])
    assert summary["opportunities"] >= 1 and summary["suggestions"]
    public = json.dumps([summary, result])
    assert "operator-only" not in public and str(root) not in public
    assert not (tmp_path / "state").exists()
    with pytest.raises(ValueError, match="outside"):
        Goals(root / "evidence", project=root)


def test_inspected_project_revalidates_source_and_relies_on_native_audit(tmp_path):
    if sys.platform != "linux" or not IsolatedPython().available():
        pytest.skip("This project adapter requires Linux isolation")
    source = tmp_path / "source"
    fixture(source)
    state = tmp_path / "state"
    host = Goals(state, project=source)
    item = host.catalog()["project"]["suggestions"][0]
    assert item["kind"] == "sort-extremum" and item["unit"] == "comparisons"
    payload = dict(target="project", goal=GOAL)
    view = host.preview(payload)
    assert view["ready"] and view["limits"]["evaluations"] == 10
    assert not host.preview({**payload, "max_units": 9})["ready"]
    assert not host.preview({**payload, "goal": "Reduce comparisons and share each answer"})[
        "ready"
    ]
    assert not host.preview({**payload, "reflect": True})["ready"]
    assert not state.exists()
    events: list[dict] = []
    request = dict(payload, root=view["root"])
    path = source / "demand.py"
    before = path.read_bytes()
    path.write_bytes(before + b"\n")
    with pytest.raises(ValueError, match="changed"):
        host.run(request, Context("stale", tmp_path, events.append, lambda: None))
    assert not state.exists() and not events
    path.write_bytes(before)
    approved = host.run(request, Context("first", tmp_path, events.append, lambda: None))
    assert approved.decision == "qualified" and approved.evidence["audit_supported"]
    assert approved.evidence["count"] == 5 and approved.evidence["behavior"] == 1
    assert approved.evidence["baseline"] == 80.8 and approved.evidence["candidate"] == 23
    assert approved.evidence["audit"] == dict(baseline=81.6, candidate=23, count=5, behavior=1)
    scores = [e for e in events if e["sample"]]
    assert [e["sample"]["value"] for e in scores] == [80.8, 23, 81.6, 23]
    assert [e["evidence"]["panel"] for e in scores] == ["Verification"] * 2 + ["Audit"] * 2
    assert all(e["sample"]["phase"] == "qualification" for e in scores)
    assert "Verification on 5" in approved.summary and "Audit on 5" in approved.summary
    assert path.read_bytes() == before
    assert approved.usage["evaluations"] == 10
    assert [e["usage"]["evaluations"] for e in events if e["title"].startswith("Isolated")] == list(
        range(1, 11)
    )
    retained = json.dumps([events, approved.to_dict()])
    assert str(source) not in retained and "demand.py" not in retained
    # A second request in this profile cannot turn old audit cases into new evidence.
    again = Goals(state, project=source).run(
        request, Context("second", tmp_path, events.append, lambda: None)
    )
    assert again.decision == "hold" and again.usage["evaluations"] == 0
    assert "before scoring" in again.summary and "fresh cases" in again.summary
    assert again.approved == "No change authorized."
    assert not again.evidence["audit_supported"] and path.read_bytes() == before
