"""Imported by test_dsc_scenarios at the register's canonical node."""

from pathlib import Path

from examples.discovery_learning import run


def test_dsc_080_learning(tmp_path: Path) -> None:
    result = run(tmp_path / "first")
    assert result == run(tmp_path / "replay")
    for name in ("initial", "fresh"):
        cycle = result[name]
        training = cycle["training"]
        learned = cycle["adapted"]
        assert len(training) == 3
        assert set(cycle["sources"]) == {row["finding"] for row in training}
        for row in training:
            assert row["invoice"]["by_stage"]["acquisition"]["dollars"] == 2
            assert row["selected"] is None and row["cost"] == 10
        assert cycle["qualification"]["qualified"] and cycle["transfer"]["qualified"]
        assert learned["policy"]["source"] == cycle["policy"]
        sources = learned["policy"]["estimates"]["threshold"]["sources"]
        assert set(sources) == {r["development_root"] for r in training}
        assert learned["action"] == "threshold" and learned["selected"] == {"method": "threshold"}
        assert learned["gain"] == 0.5 and cycle["control"]["action"] == "direct"
        assert learned["gain"] > cycle["control"]["gain"]
    assert result["initial"]["adapted"]["cost"] == result["initial"]["control"]["cost"] == 32
    drift = result["reversal"]
    assert drift["transfer"]["status"] == "rejected"
    assert drift["monitor"]["retired"] and drift["monitor"]["forgetting"] == 0.25
    assert set(drift["withdrawn"]) == set(result["initial"]["sources"])
    assert drift["fallback"]["action"] == "direct" and drift["fallback"]["selected"] is None
    assert result["initial"]["policy"] != result["fresh"]["policy"]
    assert result["initial"]["procedure"] != result["fresh"]["procedure"]
    assert set(result["initial"]["sources"]).isdisjoint(result["fresh"]["sources"])
    costs = result["accounting"]
    assert len(set(costs["invoices"])) == 11 and costs["external_charges"] == 0
    assert costs["sessions"] == 6 * 10 + 3 * 32 + 2 * 8
    assert costs["research"] == 2 * 2 + 2 * (12 * 4 * 8 + 1) + 3 * (12 * 3 * 8 + 1) + 16
    assert costs["total"] == costs["sessions"] + costs["research"] == 1829
