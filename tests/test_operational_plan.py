"""Dependency and handoff evidence checks, without invoking the experiments."""

import json
from graphlib import CycleError
from pathlib import Path

import pytest

from docs.implementation.operations import plan


def test_inventory_and_ready_set_agree_with_current_register():
    current = plan.load()
    tasks = current["tasks"]
    assert len(current["inventory"]) == 58
    assert "AdaptiveLoop.run_task" in current["inventory"]["K02"]["description"]
    assert current["current"].keys() == current["inventory"].keys()
    for route in current["current"].values():
        assert (plan.REPO / route["guide"]).is_file()
        assert route["inspect"] and route["boundary"]
    assert all(data["sources"] and data["evidence"] for data in current["inventory"].values())
    assert set(current["inventory"]) == {k for t in tasks.values() for k in t["capabilities"]}
    levels = {k: n for n, wave in enumerate(current["waves"]) for k in wave}
    assert set(levels) == set(tasks)
    for key, task in tasks.items():
        assert all(levels[p] < levels[key] for p in task["needs"])
        assert task["ready"] == (
            task["state"] in ("planned", "active")
            and all(tasks[p]["state"] in ("checked", "measured") for p in task["needs"])
        )
    for ref, line in current["sites"].items():
        if "::" in ref:
            source, test = ref.split("::")
            assert "def " + test + "(" in (plan.REPO / source).read_text().splitlines()[line - 1]


def test_plan_ignores_neither_a_lost_historical_link_nor_a_live_test(tmp_path: Path, monkeypatch):
    text = (plan.HERE / "capabilities.md").read_text()
    baseline = json.loads((plan.HERE / "register.json").read_text())["baseline"]
    with pytest.raises(ValueError, match="Discovery crosswalk"):
        plan.inventory(text.replace("[DSC-090]", "[DSC-089]"), baseline)
    with pytest.raises(ValueError, match="pinned sources"):
        plan.inventory(text.replace(plan.BLOB + baseline, plan.BLOB + "main"), baseline)
    path = tmp_path / "case.py"
    monkeypatch.setattr(plan, "REPO", tmp_path)
    spec = "case.py::test_candidate"
    path.write_text("def helper():\n    def test_candidate(): pass\n")
    with pytest.raises(ValueError, match="top-level"):
        plan.verify(spec)
    path.write_text("def test_candidate(): pass\n" * 2)
    with pytest.raises(ValueError, match="ambiguous"):
        plan.verify(spec)


def test_graph_refuses_hidden_or_unfinished_dependencies(tmp_path: Path, monkeypatch):
    text = (plan.HERE / "capabilities.md").read_text()
    (tmp_path / "capabilities.md").write_text(text)
    data = json.loads((plan.HERE / "register.json").read_text())
    monkeypatch.setattr(plan, "HERE", tmp_path)
    rows = {row["id"]: row for row in data["items"]}
    register = tmp_path / "register.json"
    rows["A1"]["needs"] = ["Z90"]
    register.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unknown predecessor"):
        plan.load()
    rows["A1"]["needs"] = ["A2"]
    register.write_text(json.dumps(data))
    with pytest.raises(CycleError):
        plan.load()
    rows["A1"]["needs"] = []
    rows["A1"]["state"] = "inconclusive"
    register.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Premature completion"):
        plan.load()


def test_every_historical_capability_has_a_unique_current_path():
    table = (plan.HERE / "current.md").read_text()
    scope = plan.load()["inventory"]
    first = next(row for row in table.splitlines() if row.startswith("| [K02]"))
    assert "learning.md" in first
    for change, error in [
        ("", "Missing current"),
        (first + "\n" + first, "duplicate"),
        (first.replace("#K02", "#K01"), "Invalid current"),
        (first.replace("learning.md", "missing.md"), "Missing or external"),
        (first.replace("learning.md", "/outside.md"), "Missing or external"),
    ]:
        with pytest.raises(ValueError, match=error):
            plan.current_routes(table.replace(first, change), scope)
