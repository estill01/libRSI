"""Storage timings are comparable only under the same replay and billing contracts."""

from copy import deepcopy
from typing import Any

import pytest

from docs.implementation.audit import profile_modes as modes


def observed() -> dict[str, Any]:
    import json

    data: dict[str, Any] = json.loads(
        (modes.HERE / "evidence/profile-modes-267148e.json").read_bytes()
    )
    modes.verify(data)
    return data


def test_reviewed_modes_keep_same_work_and_dispatch_counts() -> None:
    record = observed()
    assert set(record["medians"]) == {"delete", "wal", "before", "after"}
    assert len({row["check"]["order"] for row in record["journal"]}) == 1
    assert all(row["issued"] == row["measurements"] == 640 for row in record["journal"])
    assert all(row["check"]["spent"] == {"dollars": 49} for row in record["retry"])
    # No speed assertion. A retained slowdown also needs to be visible.
    for mode in ("delete", "wal"):
        assert record["medians"][mode]["start"]["wall_ms"] > 0


def test_weak_sync_missing_observations_or_changed_work_invalidate_a_comparison() -> None:
    original = observed()
    for key, value in (("synchronous", 1), ("issued", 0), ("measurements", 639), ("commits", 1287)):
        edited = deepcopy(original)
        edited["journal"][1][key] = value
        with pytest.raises(ValueError, match="checkpoint"):
            modes.verify(edited)
    for key in ("retry", "journal"):
        edited = deepcopy(original)
        edited[key][1]["check"]["order"] = "a" * 64
        with pytest.raises(ValueError, match="host order"):
            modes.verify(edited)
        with pytest.raises(ValueError, match="unbalanced"):
            modes.verify({**original, key: original[key][1:]})
    edited = deepcopy(original)
    edited["retry"][2]["repeats"].pop()
    with pytest.raises(ValueError, match="retry bill"):
        modes.verify(edited)
    edited = deepcopy(original)
    edited["medians"]["after"]["first"]["cpu_ms"] += 0.1
    with pytest.raises(ValueError, match="different summary"):
        modes.verify(edited)
