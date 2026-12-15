"""Independent denominators, prices and statistical limits on an archived pilot."""

from __future__ import annotations

import gzip
import json

import pytest

from docs.implementation.audit import revision_cost as audit


def test_price_each_stream_once_and_compare_both_scenarios() -> None:
    data = audit.analyze()
    assert data["observations"] == 11520 and data["comparisons"] == 64
    budget = data["sensitivity"]
    assert budget["streams"] == 36 and budget["attempts"] == 72 and not budget["accepted"]
    assert budget["setup_units"] == 5904
    assert budget["mean_setup_points"] == pytest.approx(5904 * 0.05 / 36)
    assert (1 - budget["upper"]) ** 36 == pytest.approx(0.05)
    assert budget["strict_gain_points"] == pytest.approx({"16": 6.41856486, "4": 25.67425943})
    settings = data["settings"]
    assert len(settings) == len({s["scope"] for s in settings}) == 8
    assert [s["violations"] for s in settings] == [6, 48, 3, 4] * 2
    for s in settings:
        assert s["direct_controls"] == ["memory"] and s["streams"] == 36
        assert {
            "protected-loss",
            "insufficient-net-gain/original",
            "insufficient-net-gain/reinvest",
            "insufficient-net-gain/memory",
        } <= set(s["reasons"])
        for k, v in s["effects"].items():
            for row in (v, v["stress_effect"]):
                assert row["n"] == 36 and row["alpha"] == 0.05 / 64
                assert "deltas" not in row
                if k == "original":
                    assert row["upper"] < 0
                elif k != "unchanged":
                    assert row["lower"] < 0
    # The second attempt pays both setup invoices. Its unfavorable effect
    # against ordinary search is identical across the two request regimes.
    for s in settings[4:]:
        assert s["effects"]["original"]["mean"] == pytest.approx(-0.082 / s["jobs"])
    assert (
        settings[-1]["evidence_root"]
        == "6cd72a21e89275f4c9657caba981625148ee993f340e92039a973c6b4e5687c0"
    )


def test_one_success_or_repeated_history_invalidates_the_zero_event_claim() -> None:
    first = json.loads(gzip.decompress(audit.original.MEASUREMENTS.read_bytes()).splitlines()[0])
    with pytest.raises(ValueError, match="identities"):
        audit.sensitivity([first, first])
    first["snapshots"][0]["level"]["accepted"] = True
    with pytest.raises(ValueError, match="zero-event"):
        audit.sensitivity([first])
    first["panels"][0]["jobs"][1]["count"] -= 1
    with pytest.raises(ValueError, match="invoice"):
        audit.invoice(first, (1, "ordinary", 4))
