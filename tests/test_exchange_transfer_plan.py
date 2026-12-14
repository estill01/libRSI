"""Check parallel work queries without running the registered experiments."""

from __future__ import annotations

import runpy
from graphlib import CycleError
from pathlib import Path

import pytest

PROGRAM = Path(__file__).resolve().parents[1] / "docs/implementation/transfer/plan.py"


def test_remaining_recomputes_steps_without_closed_work() -> None:
    plan = runpy.run_path(str(PROGRAM))
    remaining = plan["remaining"]
    rows = {
        "baseline": {"status": "checked", "depends_on": []},
        "cost": {"status": "measured", "depends_on": ["baseline"]},
        "scope": {"status": "active", "depends_on": ["cost"]},
        "examples": {"status": "external", "depends_on": []},
        "compare": {"status": "planned", "depends_on": ["scope", "examples"]},
        "review": {"status": "planned", "depends_on": ["scope"]},
        "other": {"status": "planned", "depends_on": []},
    }
    assert remaining(rows, ["cost"]) == []
    assert remaining(rows, ["review"]) == [["scope"], ["review"]]
    goals = ["review", "compare", "review"]
    assert remaining(rows, goals) == [["examples", "scope"], ["compare", "review"]]
    assert goals == ["review", "compare", "review"]
    assert remaining(rows, list(rows))[0] == plan["ready"](rows)
    rows["scope"]["status"] = "checked"
    assert remaining(rows, goals) == [["examples", "review"], ["compare"]]
    with pytest.raises(KeyError):
        remaining(rows, ["unknown"])
    rows["examples"]["depends_on"] = ["compare"]
    with pytest.raises(CycleError):
        remaining(rows, goals)


def test_remaining_starts_on_the_actual_frontier() -> None:
    plan = runpy.run_path(str(PROGRAM))
    _, rows, _ = plan["load"]()
    waves = plan["remaining"](rows, list(rows))
    assert (waves[0] if waves else []) == plan["ready"](rows)
    positions = {key: i for i, wave in enumerate(waves) for key in wave}
    assert set(positions) == {k for k, t in rows.items() if t["status"] in plan["OPEN"]}
    for key, step in positions.items():
        parents = rows[key]["depends_on"]
        assert step == 1 + max((positions.get(p, -1) for p in parents), default=-1)
