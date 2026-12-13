"""Three independent native admissions, including a drift-triggered replacement."""

from pathlib import Path

import pytest

from examples.continuous_improvement import run
from librsi.autonomous import RSI


@pytest.mark.slow
def test_transfer_drift_replacement_and_restart(tmp_path: Path) -> None:
    profile = tmp_path / "meal-planning"
    report = run(profile)
    assert report["monitoring"] == {
        "before": "retain",
        "after": "deactivate",
        "reason": "protected_failure",
        "violations": ["surplus"],
    }
    assert report["packed_after_restart"] == {"north": 64, "south": 61}
    assert report["south"]["transferred_from_north"] is True

    first, second, replacement = RSI.open(profile).history()
    assert first["recursion"]["levels"][-1]["depth"] == 1
    proposal = second["experiments"][0]
    assert proposal["strategy"] == "transfer"
    assert proposal["forecast"]["source"] == first["discoveries"][0]
    assert proposal["config"] == first["active"]
    assert second["active"] in replacement["rejected_candidates"]

    roots = set()
    evidence: set[str] = set()
    for name, result, extra, saving, limit in (
        ("north", first, 4, 8, 80),
        ("south", second, 4, 8, 24),
        ("replacement", replacement, 1, 2, 22),
    ):
        assert result["disposition"] == report[name]["verification"] == "verified"
        assert result["native_root"] == report[name]["native_root"]
        assert result["native_root"]
        roots.add(result["native_root"])
        assert result["active"] == {"extra": extra}
        assert report[name]["extra"] == extra
        assert report[name]["mean_saving"] == saving
        assert result["improvements"]["qualification"]["accepted"]
        assert result["verification"]["repeated_cases"] == 0
        assert result["resource_usage"]["evaluations"] <= limit
        assert result["resource_usage"]["model_calls"] == 0
        splits = result["evidence"]["splits"]
        for stage in ("development", "qualification", "verification"):
            payloads = splits[stage]["payloads"]
            assert len(payloads) >= 2 and evidence.isdisjoint(payloads)
            evidence.update(payloads)
    assert len(roots) == 3
    with pytest.raises(ValueError, match="fresh directory"):
        run(profile)
