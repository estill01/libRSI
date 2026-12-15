"""One scope for manually prepared trials and module-discovered comparisons."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from librsi.identity import digest
from librsi.observatory import Observatory
from librsi.observatory.opportunities import submit_opportunity
from librsi.resources import AllocationPolicy
from librsi.tuning import TrialTiming

from .test_tuning_batch_plan import BUSY, EXTRA, NET, PERIODS, _batch
from .test_tuning_collection import UNITS, _load
from .test_tuning_timings import _batch as _measured


def test_discovered_capture_without_enough_groups_stays_the_explicit_target(
    tmp_path: Path,
) -> None:
    tax, sales, batch = _batch(tmp_path)

    def collect() -> None:
        for i in range(24, 32):
            tax.busy(i // 4, i)
            sales.net(i, i)

    batch.collect(collect)
    tax.calls.clear()
    sales.calls.clear()
    batch.prepare_many(repeats=1)
    no_action = batch.prioritize(
        available_ns=10**8, policy=PERIODS, target=tax.busy, permitted=[BUSY, sales.net]
    )
    assert no_action.report["target"] == BUSY
    assert no_action.report["trials"][BUSY]["decision"] == "insufficient-groups"
    assert no_action.report["trials"][NET]["decision"] == "outside-target"
    assert no_action.report["trials"][EXTRA]["decision"] == "not-permitted"
    summary = no_action.summary()
    row = summary["candidates"][summary["target"] - 1]
    assert row["capture"]["groups"] == 2 and row["capture"]["accepted"] == 8
    assert summary["state"] == "held" and not no_action.investigation
    with pytest.raises(ValueError, match="no trial"):
        no_action.run()
    with pytest.raises(ValueError, match="only once"):
        batch.prioritize(available_ns=10**8, permitted=[sales.net, NET])
    with pytest.raises(TypeError, match="sequence"):
        batch.prioritize(available_ns=10**8, permitted=NET)
    assert not tax.calls and not sales.calls


def test_scope_release_prevents_callbacks_and_measured_cost_reaches_live_receipt(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [sales.net(i, i) for i in range(100, 108)])
    sales.calls.clear()
    batch.prepare_many(repeats=1)
    revisions = ["protected-current"]

    def screen():
        return batch.prioritize(
            available_ns=10**8,
            policy=PERIODS,
            target=NET,
            permitted=[sales.net],
            current_revision=lambda: revisions[0],
            overhead_ns=5,
        )

    initial = screen()
    assert initial.report["selected"] == NET and not sales.calls
    revisions[0] = "protected-withdrawn"
    with pytest.raises(ValueError, match="host revision"):
        initial.run()
    assert not sales.calls
    revised = screen()
    with Observatory(tmp_path_factory.mktemp("capture-grant")) as owner:
        run = submit_opportunity(owner, revised, submission="approved")
        result = owner.wait(run, timeout=10)
    assert result["state"] == "completed" and not tax.calls
    view = result["outcome"]["evidence"]["decision"]
    assert view["cost_source"] == "measured-estimate" and view["time_coverage"] == 1
    selected = view["candidates"][view["selected"] - 1]
    assert selected["next_cost"] == 10_005
    assert selected["pricing"]["execution_ns"] == 10_000
    assert selected["pricing"]["overhead_ns"] == 5
    assert len(sales.calls) == result["usage"]["compute_units"] == view["application_calls"]
    assert set(item[0] for item in sales.calls) <= set(range(100, 108))
    encoded = json.dumps(result)
    assert not any(
        word in encoded for word in (NET, BUSY, EXTRA, "protected-current", "protected-withdrawn")
    )


def test_measured_summary_reconstructs_history_floor_and_host_execution_price(
    tmp_path: Path,
) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = _measured(app, ranking, 200, price=2)
    policy = AllocationPolicy(periods=2000, initial_fraction=1)
    preview = batch.prioritize(available_ns=10**12, policy=policy)
    trial = preview.report["trials"][UNITS]
    timing = trial["pricing"]["timing"]
    # Synthetic comparable historical receipt. No execution or deployment.
    record = dict(
        schema="librsi.trial-timing/v1",
        decision=digest("prior"),
        shape=timing["shape"],
        runtime=timing["runtime"],
        startup=timing["startup"],
        calls=trial["maximum_calls"],
        maximum_calls=trial["maximum_calls"],
        elapsed_ns=70000,
        ledger_ns=60000,
    )
    earlier = TrialTiming.from_dict({**record, "root": digest(record)})
    decision = batch.prioritize(
        available_ns=10**12, policy=policy, history=[earlier, earlier], require_timing=True
    )
    row = decision.summary()["candidates"][0]
    price = row["pricing"]
    assert price["timing_required"] and price["matched_timings"] == 1
    assert price["forecast_unit"] == "group" and price["forecast_uses"] == 16000
    assert price["callback_ns"] == price["estimated_call_ns"] * row["maximum_calls"] == 11200
    execution = max(price["callback_ns"], price["timing_floor_ns"])
    assert execution == price["execution_ns"] == 70000
    assert price["declared_execution_ns"] == 2 * execution + 28
    total = (
        max(execution, price["declared_execution_ns"])
        + max(price["overhead_ns"], price["setup_ns"])
        + price["serving_ns"]
    )
    assert total == row["next_cost"] == 140028
    assert earlier.root not in json.dumps(row.to_dict()) and not app.events
