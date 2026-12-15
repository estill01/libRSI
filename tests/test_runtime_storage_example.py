"""Check the complete consumer's file-size accounting and one-study boundary."""

import runpy
from pathlib import Path

import pytest

from librsi.identity import digest

example = runpy.run_path(str(Path(__file__).parents[1] / "examples/tune_runtime.py"))


def test_short_reuse_window_stops_after_sampling() -> None:
    result = example["run"](1)
    assert not result["trial_bytes"] and "fresh" not in result
    decision = result["decision"]
    assert decision["selected"] is None
    assert {o["decision"] for o in decision["trials"].values()} == {"low-value"}
    assert result["all_file_bytes"] == result["schema_bytes"] + sum(
        map(sum, result["profile_bytes"].values())
    )


def test_actual_sqlite_files_restore_the_same_evidence_and_reconcile_the_trial() -> None:
    result = example["run"]()
    plan = result["decision"].copy()
    root = plan.pop("root")
    assert root == digest(plan)
    assert not plan["deployment_authorized"]
    assert result["active"] == {"compress": False}
    assert plan["selected"] in {"summary", "trace"}
    registered = plan["trials"][plan["selected"]]
    assert 0 < len(result["trial_bytes"]) == result["calls"] <= registered["maximum_calls"] == 24
    sizes = result["profile_bytes"]
    assert len(sizes["summary"]) == 16 and len(sizes["trace"]) == 4
    for name, row in plan["trials"].items():
        assert row["observed"]["work"] == sum(sizes[name])
        assert row["next_cost"] == 36 * max(sizes[name])
    total = result["schema_bytes"] + sum(map(sum, sizes.values())) + sum(result["trial_bytes"])
    if result["suggested"] is not None:
        assert result["qualification"]["accepted"]
        assert result["suggested"] == {"compress": True}
        pairs = result["fresh"]
        assert [p["index"] for p in pairs] == list(range(40, 46))
        saved = 0
        for pair in pairs:
            a, b = pair["plain"], pair["compressed"]
            assert a["intact"] and b["intact"] and a["root"] == b["root"]
            assert a["restored"] == b["restored"]
            total += a["size"] + b["size"]
            saved += a["size"] - b["size"]
        if saved > 0:
            payback = result["break_even_files"]
            assert (payback - 1) * saved < 6 * total <= payback * saved
        else:
            assert result["break_even_files"] is None
    else:
        assert "fresh" not in result
    assert result["all_file_bytes"] == total
    with pytest.raises(ValueError, match="unknown"):
        example["run"](target="unknown")
