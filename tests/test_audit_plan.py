"""The audit must not silently promote an uninspected requirement or stale evidence."""

from graphlib import CycleError
from pathlib import Path

import pytest

from docs.implementation.audit import plan


def test_three_preserved_registers_and_review_coverage() -> None:
    data = plan.compile_plan()
    tasks, items = data["tasks"], data["items"]
    groups = [tasks[f"A-{i:02d}"]["links"] for i in range(2, 6)]
    assert [len(x) for x in groups] == [196, 166, 12, 20]
    assert set.union(*map(set, groups)) == set(items)
    assert all(items[k]["evidence"] == "S" for k in groups[0])
    for key in groups[0] + groups[1]:
        row = items[key]
        assert row["verdict"] in plan.INSPECTED and row["finding"].strip()
        if row["verdict"] == "covered":
            assert all(data["lines"][ref] > 0 for ref in row["tests"])
    assert not set(plan.FINISHED) & {tasks[k]["state"] for k in ("X-03", "X-04")}
    assert {"X-03", "X-04"} <= set(sum(data["remaining"]["X-05"], []))
    views = plan.render(data)
    assert "T-20" in views["criteria.md"]
    assert "<script src=" not in views["graph.html"]
    assert "__DATA__" not in views["graph.html"]


def test_graph_rejects_cycles_and_unknown_work() -> None:
    with pytest.raises(CycleError):
        plan.waves({"a": ["b"], "b": ["a"]})
    with pytest.raises(ValueError, match="Edges"):
        plan.waves({"a": ["unknown"]})
    with pytest.raises(ValueError, match="Edges"):
        plan.waves({"a": [], "b": ["a", "a"]})
    tasks = {
        "complete": dict(state="measured", needs=[]),
        "other": dict(state="active", needs=[]),
        "gate": dict(state="external", needs=["complete"]),
        "use": dict(state="planned", needs=["gate"]),
    }
    assert plan.remaining(tasks, ["use"]) == [["gate"], ["use"]]


def test_reviews_reject_forged_assertions_and_collisions(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="named pytest case"):
        plan.resolve("tests/test_audit_plan.py", test=True)
    with pytest.raises(ValueError, match="Missing declaration"):
        plan.resolve("tests/test_audit_plan.py::test_missing", test=True)
    one = tmp_path / "review.json"
    one.write_text('{"A":{},"A":{}}')
    with pytest.raises(ValueError, match="Duplicate key"):
        plan.read(one)
    one.write_text('{"A":{"source":[],"tests":[],"verdict":"covered","finding":"yes","gap":""}}')
    with pytest.raises(ValueError, match="Full coverage"):
        plan.review({"A": {}}, [one])
    one.write_text('{"A":{"source":[],"tests":[],"verdict":"gap","finding":"none","gap":"absent"}}')
    with pytest.raises(ValueError, match="repeated"):
        plan.review({"A": {}}, [one, one])
