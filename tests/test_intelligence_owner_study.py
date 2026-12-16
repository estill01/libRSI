"""A host can use the same owner gates for search and infrastructure."""

import json
import runpy
from pathlib import Path

from librsi.identity import FrozenMap, digest

HERE = (
    Path(__file__).resolve().parents[1] / "docs/implementation/operations/intelligence/improvement"
)


def test_protected_regression_and_monitored_reversal_are_preserved_without_deployment():
    scope = runpy.run_path(str(HERE / "owner.py"))
    result = FrozenMap(scope["exercise"]()).to_dict()
    assert result == json.loads((HERE / "results-v1.json").read_bytes())
    first, second = result["matching"]
    assert any(reason["reason"] == "constraint" for reason in first["holds"])
    assert first["qualified"] is None and first["active"] == second["active"]
    assert second["prior"] == digest(first) and second["qualified"] == {"rule": "format"}
    assert second["panels"]["legacy"]["baseline"]["wins"] == 8
    original, recovery = result["storage"]
    later = result["monitoring"]
    assert original["qualified"] == {"page": 8}
    assert original["active"] == later["active"] == recovery["active"] == {"page": 1}
    assert (later["actual"], later["before"], later["losses"]) == (11, 4, 8)
    assert result["review"]["primary_met"] and result["review"]["status"] == "adverse"
    assert recovery["prior"] == result["review"]["outcome"]
    assert recovery["qualified"] == {"page": "adaptive"}
    assert set(recovery["panels"]["mixed"]) == {"baseline", "quartet", "eight"}
    assert all(row["losses"] == 0 for row in recovery["panels"]["mixed"].values())
    assert sum(row["calls"] for row in (first, second, original, recovery, later)) == 376
    assert not result["deployed"]
