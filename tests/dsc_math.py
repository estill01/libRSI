"""Integration contract for the integer-domain discovery scenario."""

from __future__ import annotations

import math
from pathlib import Path

from examples.discovery_math import demonstrate, registration, summary
from librsi.discovery.contracts import Development
from librsi.identity import FrozenMap


def exercise(tmp_path: Path) -> None:
    host = registration()
    assert host.discovery and host.discovery.propose
    assert [candidate["method"] for candidate in host.candidates] == ["profile"]
    assert not host.discovery.propose(Development(FrozenMap(host.initial), (), FrozenMap()))
    report = demonstrate(tmp_path)
    assert report["audit_supported"] and report["status"] == "completed"
    assert report["active"] == report["baseline"] == host.initial
    assert report["recommended"] == {"method": "route", "solver": "product", "cut": 3}
    attempts = {row["method"]: row for row in report["rounds"]}
    assert set(attempts) == {"profile", "capped", "product", "dispatch"}
    assert attempts["profile"]["diagnostic"]
    wrong = attempts["capped"]["search"]
    assert wrong["candidate"] < wrong["baseline"] and not wrong["feasible"]
    assert wrong["metrics"]["exact"]["failed_cases"] > 0
    assert "confirmation" not in attempts["capped"]
    assert not attempts["product"]["qualified"]
    winner = attempts["dispatch"]
    assert winner["qualified"]
    gates = [winner[key] for key in ("search", "confirmation", "verification")] + [report["audit"]]
    assert len({r["cohort"] for r in gates}) == 4
    assert len({r["evidence"]["policy"] for r in gates}) == 1
    assert len({r["evidence"]["router_artifact"] for r in gates}) == 1
    assert all("bins" not in r["evidence"] for r in gates[1:])
    # Replaying with the cost of the alternative raised on development
    # should remove the dispatch option entirely, independent of final scores.
    history = []
    for name in ("profile", "capped", "product"):
        measured = attempts[name]["search"]
        history.append(FrozenMap({"method": name, "search": measured}))
    view = Development(FrozenMap(host.initial), tuple(history), FrozenMap())
    assert host.discovery.propose(view)[0].config == report["recommended"]
    changed = history[-1].to_dict()
    bins = changed["search"]["evidence"]["bins"]
    changed["search"]["evidence"]["bins"] = {k: v + 200 for k, v in bins.items()}
    history[-1] = FrozenMap(changed)
    assert not host.discovery.propose(
        Development(FrozenMap(host.initial), tuple(history), FrozenMap())
    )
    data = summary(report)["audit"]
    assert data["matched"] == data["eligible"] == 20
    assert data["direct_wins"] == data["alternative_wins"] == 10
    assert data["fallbacks"] == 1 and data["dispatch_units"] == 2
    assert data["routed_units"] < min(data["direct_units"], data["alternative_units"])
    assert math.isclose(data["routed_units"] - data["best_assignment_units"], data["gap_units"])
    assert data["gap_units"] == 1.15
    for times in (data["elapsed_seconds"], *data["control_seconds"].values()):
        assert 0 < times["median"] <= times["p95"]
    audit = next(r for r in report["receipts"] if r["stage"] == "audit")
    # Both controls are re-run on the audit panel as paid diagnostics.
    assert (
        audit["actual"]["compute_units"]
        == round(20 * (2 * data["direct_units"] + data["alternative_units"] + data["routed_units"]))
        + 2
    )
    assert report["spent"]["compute_units"] == sum(
        r["actual"]["compute_units"] for r in report["receipts"]
    )
    reopened = demonstrate(tmp_path)
    assert (
        reopened["outcome_root"] == report["outcome_root"] and reopened["spent"] == report["spent"]
    )


def test_dsc_079_math(tmp_path: Path) -> None:
    exercise(tmp_path)
