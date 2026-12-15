"""Support verified economic uses with distinct groups in the captured window."""

from __future__ import annotations

from pathlib import Path

import pytest

from librsi.autonomous import ImpactPolicy
from librsi.resources import AllocationPolicy
from librsi.tuning import Case
from tests.test_tuning_collection import INVOICE, _load


def test_group_horizon_does_not_spend_verification_or_repeat_calls(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([INVOICE], group="order")

    private_orders = range(77_193_140, 77_193_144)

    def work() -> None:
        for order in private_orders:
            for line in (2, 3, 2, 3):
                app.invoice(order, [order, line])

    snapshot = batch.collect(work)[INVOICE]
    assert snapshot["accepted"] == snapshot["duplicates"] == 8
    assert snapshot["groups"] == 4 and snapshot["pending"] == 0
    assert all(str(i) not in str(snapshot.to_dict()) for i in private_orders)
    app.events.clear()
    trial = batch.prepare(
        INVOICE,
        repeats=1,
        impact=ImpactPolicy(
            uses=800, value_per_unit=1e-9, compute_unit_cost=1e-9, per_use_cost=1e-9
        ),
        verification=[Case.call((i, [i]), expected={i: i}) for i in range(200, 208)],
    )
    assert trial.plan["groups"] == 12
    assert batch.summary()[INVOICE]["groups"] == 0
    # At 100 periods only 400 mean group uses are supported, not the
    # 800 implied by the profile, nor 1,200 including verification.
    held = batch.prioritize(available_ns=10**9, policy=AllocationPolicy(periods=100))
    row = held.report["trials"][INVOICE]
    p = row["pricing"]
    assert (p["forecast_unit"], p["captured_groups"], p["observed_calls"]) == ("group", 4, 8)
    assert p["forecast_uses"] == p["uses"] == p["serving_ns"] == 400
    assert p["verification_uses"] == 800
    assert p["execution_ns"] == 1400 * trial.plan["maximum_calls"]
    assert row["decision"] == "unsupported-horizon"
    with pytest.raises(ValueError, match="no trial"):
        held.run()
    ok = batch.prioritize(available_ns=10**9, policy=AllocationPolicy(periods=200))
    selected = ok.report["trials"][INVOICE]
    assert ok.report["selected"] == INVOICE and selected["future_uses"] == 800
    assert selected["remaining_gain_per_use"] == 1000
    assert selected["pricing"]["execution_ns"] == p["execution_ns"]
    assert not app.events


def test_quota_and_smaller_profile_can_each_limit_group_support(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)
    for capacity, wanted in [(4, 4), (16, 8)]:
        batch = ranking.capture_many([app.invoice], capacity=capacity)
        batch.collect(lambda: (app.workflow(100), app.workflow(200)))
        batch.prepare(
            INVOICE,
            repeats=1,
            impact=ImpactPolicy(uses=801, value_per_unit=1, compute_unit_cost=1),
            verification=[Case.call((i, [i]), expected={i: i}) for i in range(400, 408)],
        )
        decision = batch.prioritize(available_ns=10**9, policy=AllocationPolicy(periods=100))
        p = decision.report["trials"][INVOICE]["pricing"]
        assert p["forecast_uses"] == 100 * wanted and p["captured_groups"] == capacity
        assert p["observed_calls"] == 8
        assert decision.report["selected"] is None


def test_unpriced_workload_still_forecasts_outer_invocations(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([INVOICE], capacity=4)
    batch.collect(lambda: app.workflow(50))
    trial = batch.prepare(INVOICE, repeats=1)
    decision = batch.prioritize(available_ns=10**8, policy=AllocationPolicy(periods=100))
    p = decision.report["trials"][INVOICE]["pricing"]
    assert p["forecast_unit"] == "outer-call"
    assert p["forecast_uses"] == 800 and p["captured_groups"] == 4
    assert p["execution_ns"] == trial.plan["maximum_calls"] * 1400
