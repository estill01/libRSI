"""Replaying the first installed comparison must keep the controls and native interval."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from docs.implementation.audit.application_costs import root
from docs.implementation.audit.routing import price_consumer as consumer


@pytest.fixture(scope="module")
def accounts() -> dict[str, Any]:
    return consumer.review()


def test_full_clock_alone_erases_one_gain_without_changing_an_overall_hold(accounts):
    assert set(accounts) == {"312", "313", "314"}
    for tag, lower, total in (
        ("312", -0.3006423929883889, 6.618070720),
        ("313", 1.6212127176708422, 6.656846127),
        ("314", 0.9005483035100729, 5.418723569),
    ):
        row = accounts[tag]
        assert row["report_root"] == consumer.ROOTS[tag] and row["total_cost"] == total
        changed = row["panels"]["changed"]
        assert set(changed) == {"baseline", "hand", "index"}
        assert max(v["projection"]["upper"] for v in changed.values()) < 0
        pair = row["panels"]["mix"]["baseline"]
        assert pair["original_projection"]["clears_net"]
        assert pair["projection"]["lower"] == pytest.approx(lower, abs=1e-12)
        assert pair["projection"]["clears_net"] is (tag != "312")
        added = [r for r in row["reasons"] if r["reason"] == "additional-cost"]
        assert added == (
            [dict(panel="mix", control="baseline", reason="additional-cost")]
            if tag == "312"
            else []
        )
        assert row["original_accepted"] is row["accepted"] is row["deployment_authorized"] is False


def test_rehashed_price_cannot_hide_double_charging_or_changing_the_interval(accounts):
    raw = consumer.independent.read()
    original = next(
        e["value"]["report"]
        for e in raw["files"]["events"]
        if e["tag"] == "312" and e["action"] == "follow"
    )
    checked = consumer.independent.verify(raw)["observations"]["312"]["follow"]
    for change in ("charge", "upper", "hold", "control"):
        row = deepcopy(accounts["312"])
        if change == "charge":
            row["total_cost"] += checked["host_ns"]["data"] / 1e9
        if change == "upper":
            row["panels"]["mix"]["hand"]["projection"]["upper"] += 1
        if change == "hold":
            row["reasons"].pop()
        if change == "control":
            del row["panels"]["changed"]["hand"]
        row["root"] = root(row)
        with pytest.raises(ValueError):
            consumer.compare(row, original, checked)
