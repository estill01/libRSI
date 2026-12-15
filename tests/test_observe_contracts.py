"""Public observation protocol, including the ownership of mutable evidence."""

import math
from pathlib import Path
from typing import Any

import pytest

from librsi.observatory import Context, Demo, Outcome


def test_an_observation_copies_aggregate_evidence_and_checks_the_next_boundary(
    tmp_path: Path,
) -> None:
    seen: list[dict[str, Any]] = []
    calls: list[int] = []
    context = Context("demo", tmp_path, seen.append, lambda: calls.append(len(seen)))
    measurements = [3, 2]
    context.emit(
        "experiment",
        "Compression",
        sample=dict(
            phase="candidate", metric="size", value=2.5, unit="B", label="trial", direction="min"
        ),
        evidence=dict(measurements=measurements),
        usage={"tokens": 0, "compute_units": 2},
    )
    measurements.clear()
    assert calls == [1] and seen[0]["evidence"] == {"measurements": [3, 2]}
    assert seen[0]["sample"]["value"] == 2.5
    assert seen[0]["usage"] == {"tokens": 0, "compute_units": 2}


@pytest.mark.parametrize(
    "bad",
    [
        {"sample": {"label": "partial"}},
        {"usage": {"compute_units": True}},
        {"usage": {"metrics": -1}},
        {"evidence": {"observation": {"api_key": "private"}}},
        {"evidence": {"measure": math.inf}},
        {"evidence": {"payload": ["a" * 4000] * 5}},
        {"evidence": {"request": {"Authorization": "omitted"}}},
    ],
)
def test_reject_incomplete_unbounded_and_private_observations(
    tmp_path: Path, bad: dict[str, Any]
) -> None:
    log: list[dict[str, Any]] = []
    with pytest.raises(ValueError):
        Context("a", tmp_path, log.append, lambda: None).emit("stage", "pending", **bad)
    assert log == []


def test_catalog_reads_cannot_execute_or_approve_a_proposal() -> None:
    demo = Demo(
        "demo",
        "Rank a method",
        "Try one alternative.",
        "Selection",
        "Compare",
        "Measure",
        (),
        {},
        "Generated",
        lambda _: pytest.fail("ran"),
        requires=("missing_observatory_dependency",),
    )
    assert not demo.describe()["available"] and demo.describe()["setup"]
    result = Outcome(
        "Promising", "Data so far", "observed", "Small sample", "Confirm", observed="B", active="A"
    )
    assert result.to_dict()["approved"] == result.to_dict()["verified"] == ""
    assert result.to_dict()["observed"] != result.to_dict()["active"]
