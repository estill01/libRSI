"""Consumer controls for DSC-078, exercised by the integrated scenario suite."""

from __future__ import annotations

import json
from pathlib import Path

from examples.discovery_project import GOAL, run
from librsi.discovery.client import Discovery
from librsi.discovery.onboarding import inspect_project
from tests.test_dsc_onboarding import _require_runner


def exercise(tmp_path: Path) -> None:
    _require_runner()
    directory = tmp_path / "integration"
    result = run(directory, seed=91723)
    assert result["status"] == "completed" and result["qualification"]
    assert result["entry_points"] == ["demand:peak"]
    assert result["active"] == {"selector": "sorted"} and result["change"] == {"selector": "max"}
    assert result["baseline"] > result["recommended"] == 23 and result["behavior"] == 1
    assert result["consumer"]["status"] == "verified" and result["rollback"]["status"] == "restored"
    assert result["rollback"]["source_root"] == result["source_root"]
    assert sum(row["cases"] for row in result["consumer"]["checks"]) == 20
    bundle = json.loads((directory / "bundle.json").read_text())
    assert bundle["root"] == result["bundle_root"] and not bundle["applied"]
    assert "+    return max(samples)" in (directory / "change.patch").read_text()
    assert "+    return sorted(samples)" in (directory / "rollback.patch").read_text()
    assert inspect_project(directory / "restored") == inspect_project(directory / "original")

    missing = tmp_path / "unsupported"
    missing.mkdir()
    (missing / "app.py").write_text("raise AssertionError('preview must never import')\n")
    profile = tmp_path / "unused"
    client = Discovery.project(profile, missing)
    plan = client.preview("project", GOAL)
    assert plan["status"] == "needs-information" and len(plan["questions"]) == 2
    assert client.run("project", GOAL, request_id="empty", plan_root=plan["root"]) == plan
    assert not profile.exists() and len(list(missing.iterdir())) == 1
