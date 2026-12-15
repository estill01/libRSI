"""One workflow, separate scopes and ledgers. No selection based on value inspection."""

from __future__ import annotations

import pickle
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from librsi.autonomous import ImpactPolicy
from librsi.resources import AllocationPolicy, Cancelled
from librsi.tuning import Case, FunctionProfile, ProfileReport, Scout, scout
from librsi.tuning.profiling import _monitor

SOURCE = """from typing import Literal
events = []
def units(order, quantities, *, strategy:Literal["recursive","bulk"]="recursive"):
    events.append(("units",order,strategy))
    if order<0: raise LookupError("missing")
    if strategy=="bulk":return sum(quantities)
    return (quantities[0]+units(order,quantities[1:])) if quantities else 0

def invoice(order, quantities, *, mode:Literal["scan","sum"]="scan"):
    events.append(("invoice",order,mode))
    return {order:units(order, quantities) if mode=="scan" else sum(quantities)}

def unlisted(order,*,chunk:Literal[1,2]=1):
    return order*chunk

def workflow(start):
    events.append(("workflow",start,"enter"))
    return [invoice(i,[i,2]) for i in range(start,start+8)]
"""
INVOICE = "orders:invoice"
UNITS = "orders:units"


def _load(tmp_path: Path, *, measured: bool = True) -> tuple[ModuleType, Scout]:
    path = tmp_path / "orders.py"
    path.write_text(SOURCE)
    app = ModuleType("orders")
    exec(compile(SOURCE, str(path), "exec", dont_inherit=True), vars(app))
    ranking = scout(tmp_path, lambda: app.workflow(1), allow=[app.invoice, app.units])
    app.events.clear()
    if measured:
        return app, ranking
    report = ProfileReport(
        ranking.application.root,
        (
            FunctionProfile(INVOICE, 8, 0, 0, 8000, 11200),
            FunctionProfile(UNITS, 24, 16, 0, 3200, 3200),
        ),
        0,
        0,
        11200,
        (),
    )
    return app, scout(
        tmp_path, report, allow=[app.invoice, app.units], minimum_calls=8, minimum_time_coverage=1
    )


def test_one_fresh_workflow_handles_nesting_recursion_and_independent_quotas(
    tmp_path: Path,
) -> None:
    app, ranking = _load(tmp_path)
    batch = ranking.capture_many(
        [app.invoice, UNITS],
        group="order",
        capacity={app.units: 6, INVOICE: 8},
        max_bytes={app.invoice: 8192, UNITS: 4096},
    )
    assert batch.components == (INVOICE, UNITS)
    with pytest.raises(RuntimeError, match="complete"):
        batch.prepare(UNITS)
    with pytest.raises(TypeError, match="serialized"):
        pickle.dumps(batch)
    assert not app.events
    results = []
    counts = batch.collect(lambda: results.extend(app.workflow(50)))
    assert results == [{i: i + 2} for i in range(50, 58)]
    assert len(app.events) == 1 + 8 * 4
    assert counts[INVOICE]["accepted"] == 8 and counts[INVOICE]["max_bytes"] == 8192
    assert counts[UNITS]["accepted"] == 6 and counts[UNITS]["after_capacity"] == 2
    assert counts[UNITS]["max_bytes"] == 4096
    assert counts[INVOICE]["failed"] == counts[UNITS]["dropped"] == 0
    app.events.clear()
    with pytest.raises(RuntimeError, match="fresh"):
        batch.collect(lambda: app.workflow(50))
    with pytest.raises(ValueError, match="at least"):
        batch.prioritize(available_ns=9)
    invoice = batch.prepare(INVOICE, repeats=1)
    units = batch.prepare(app.units, repeats=1)
    assert invoice.plan["group_argument"] == units.plan["group_argument"] == "order"
    assert not app.events and invoice.available and units.available
    choice = batch.prioritize(
        available_ns=10**12,
        policy=AllocationPolicy(periods=10**8),
        maximum_calls=units.plan["maximum_calls"],
    )
    assert choice.report["selected"] == UNITS
    assert choice.report["trials"][INVOICE]["decision"] == "call-limit"
    assert choice.report["trials"][UNITS]["pricing"]["omissions"] == {"after_capacity": 2}
    assert not app.events
    selected = choice.run()
    assert selected.plan == units.plan and not selected.result.adopted
    assert app.events and {op for op, _, _ in app.events} == {"units"}
    assert {i for _, i, _ in app.events} == set(range(50, 56))
    assert selected.result.resource_usage["compute_units"] <= units.plan["maximum_calls"]
    assert invoice.available and batch.summary()[INVOICE]["bytes"] == 0
    batch.cancel()
    assert not invoice.available
    with pytest.raises(Cancelled):
        choice.run()


def test_measured_caps_host_prices_and_impact_horizon_can_reverse_the_ranking(
    tmp_path: Path,
) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([INVOICE, app.units], group="order")
    batch.collect(lambda: app.workflow(21))
    app.events.clear()
    fresh = [Case.call((i, [i, 2]), expected={i: i + 2}) for i in range(100, 106)]
    policy = ImpactPolicy(
        uses=5,
        value_per_unit=0.1,
        compute_unit_cost=0.1,
        setup_cost=100000,
        per_use_cost=0.11,
        minimum_net=1.01,
        cost_per_second=1,
    )
    invoice = batch.prepare(app.invoice, impact=policy, verification=fresh, repeats=1)
    units = batch.prepare(UNITS, repeats=1)
    plan = AllocationPolicy(periods=100)
    decision = batch.prioritize(
        available_ns=2000000,
        policy=plan,
        call_floor_ns={INVOICE: 10, UNITS: 600},
        overhead_ns={INVOICE: 3, UNITS: 5},
    )
    bill = decision.report["trials"][INVOICE]
    other = decision.report["trials"][UNITS]
    assert bill["activity_rank"] == 1 and decision.report["selected"] == UNITS
    price = bill["pricing"]
    assert price["estimated_call_ns"] == 1400 and bill["remaining_gain_per_use"] == 1000
    assert price["execution_ns"] == 1400 * invoice.plan["maximum_calls"]
    assert price["uses"] == bill["future_uses"] == 5
    assert price["serving_ns"] == 6 and price["minimum_net_ns"] == 11
    assert price["declared_ns"] == 1_000_001 + invoice.plan["maximum_calls"]
    assert bill["next_cost"] == price["execution_ns"] + price["setup_ns"] + 6
    assert bill["decision"] == "low-value" and price["setup_covered"]
    assert other["future_uses"] == 800 and other["pricing"]["observed_calls"] == 8
    assert other["next_cost"] == units.plan["maximum_calls"] * 600 + 5
    assert decision.report["minimum_time_coverage"] == 1 and decision.report["minimum_calls"] == 8
    assert decision.report["application_root"] == ranking.application.root
    # A revised funding cap cannot silently continue with an unfunded alternative.
    denied = batch.prioritize(
        available_ns=other["next_cost"] - 1, policy=plan, call_floor_ns=600, overhead_ns=5
    )
    assert not denied.investigation and denied.report["trials"][UNITS]["decision"] == "unfunded"
    assert not app.events and invoice.available and units.available
    for invalid in (-1, True, 1.5, 1 << 63):
        with pytest.raises(ValueError):
            batch.prioritize(available_ns=invalid)  # type: ignore[arg-type]


def test_missing_approval_duplicate_or_mixed_keys_never_run_the_application(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path)
    for invalid in ([], [app.unlisted], [app.invoice, INVOICE], [UNITS, "other"]):
        with pytest.raises(ValueError):
            ranking.capture_many(invalid)
    for caps in ({UNITS: 6}, {UNITS: 6, app.units: 6}, {app.invoice: 6, app.units: 6, INVOICE: 8}):
        with pytest.raises(ValueError, match="exactly once"):
            ranking.capture_many([INVOICE, UNITS], capacity=caps)
    assert not app.events
    batch = ranking.capture_many([app.invoice])
    batch.collect(lambda: app.workflow(51))
    assert tuple(batch.summary()) == (INVOICE,)
    with pytest.raises(ValueError, match="outside"):
        batch.prepare(app.units)


def test_failure_or_monitor_change_discards_all_retained_rows(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path)
    monitor = sys.monitoring
    slot = monitor.PROFILER_ID

    def fail() -> None:
        app.workflow(201)
        raise LookupError("host cancelled its own replay")

    def mask() -> None:
        app.workflow(201)
        monitor.set_local_events(slot, app.units.__code__, 0)

    for callback, error in ((fail, LookupError), (mask, ValueError)):
        batch = ranking.capture_many([INVOICE, UNITS])
        with pytest.raises(error):
            batch.collect(callback)
        assert all(
            row["state"] == "cancelled" and not row["bytes"] for row in batch.summary().values()
        )
        assert monitor.get_tool(slot) is None
        assert all(
            monitor.get_local_events(slot, fn.__code__) == 0 for fn in (app.invoice, app.units)
        )
        with pytest.raises(Cancelled):
            batch.prepare(INVOICE)
    assert (
        ranking.capture_many([INVOICE, UNITS]).collect(lambda: app.workflow(90))[UNITS]["accepted"]
        == 8
    )


def test_no_second_dispatch_or_leaked_rows_after_cancellation(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path)
    batch = ranking.capture_many([app.invoice, app.units])
    ready, release = threading.Event(), threading.Event()

    def replay() -> None:
        app.workflow(20)
        ready.set()
        assert release.wait(5)
        assert app.invoice(112, [3, 4]) == {112: 7}

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(batch.collect, replay)
        try:
            assert ready.wait(5)
            assert batch.summary()[UNITS]["retained"] == 8
            # Calls from this thread are outside the collection.
            app.invoice(300, [100, 1])
            assert batch.summary()[INVOICE]["accepted"] == 8
            with pytest.raises(RuntimeError):
                batch.collect(lambda: app.workflow(300))
            with pytest.raises(RuntimeError):
                batch.prepare(INVOICE)
            batch.cancel()
        finally:
            release.set()
        with pytest.raises(Cancelled):
            future.result()
    assert len([entry for entry in app.events if entry[0] == "workflow"]) == 1
    assert all(not info["retained"] for info in batch.summary().values())


def test_refuse_partial_tool_setup_without_leaving_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, ranking = _load(tmp_path)
    monitor = sys.monitoring
    one, two = app.invoice.__code__, app.units.__code__
    for invalid in ((), (one, one)):
        with pytest.raises(ValueError, match="distinct"):
            _monitor(lambda: pytest.fail("unexpected application"), {}, "multi", code=invalid)
    original = monitor.get_local_events
    with monkeypatch.context() as patch:

        def existing(slot: int, code: Any) -> int:
            return monitor.events.PY_START if code is two else original(slot, code)

        patch.setattr(monitor, "get_local_events", existing)
        with pytest.raises(RuntimeError, match="existing local"):
            ranking.capture_many([app.invoice, app.units]).collect(lambda: app.workflow(20))
    assert monitor.get_tool(monitor.PROFILER_ID) is None
    assert original(monitor.PROFILER_ID, one) == original(monitor.PROFILER_ID, two) == 0
    assert not app.events


def test_omissions_in_one_window_do_not_contaminate_another(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)

    def replay() -> None:
        app.workflow(11)
        with pytest.raises(LookupError):
            app.units(-1, [5])

    batch = ranking.capture_many([app.invoice, app.units])
    summary = batch.collect(replay)
    assert summary[UNITS]["failed"] == 1 and summary[INVOICE]["failed"] == 0
    with pytest.raises(ValueError, match="partial"):
        batch.prepare(UNITS)
    batch.prepare(UNITS, allow_partial=True)
    batch.prepare(INVOICE)
    decision = batch.prioritize(available_ns=10**9, policy=AllocationPolicy(periods=10**4))
    assert decision.report["trials"][UNITS]["decision"] == "incomplete-capture"
    assert decision.report["selected"] == INVOICE


@pytest.mark.parametrize("cancelled", [False, True])
def test_an_unfundable_quote_does_not_suppress_a_sibling(tmp_path: Path, cancelled: bool) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([app.invoice, app.units])
    batch.collect(lambda: app.workflow(21))
    policy = ImpactPolicy(uses=10, value_per_unit=1e-300, compute_unit_cost=0, setup_cost=1e100)
    invoice = batch.prepare(
        INVOICE,
        impact=policy,
        verification=[Case.call((i, [i]), expected={i: i}) for i in range(900, 904)],
    )
    if cancelled:
        invoice.cancel()
    batch.prepare(UNITS)
    screen = batch.prioritize(available_ns=10**10, policy=AllocationPolicy(periods=10000))
    assert screen.report["selected"] == UNITS
    rejected = screen.report["trials"][INVOICE]
    assert rejected["decision"] == ("unavailable" if cancelled else "unfunded")
    assert (
        rejected["next_cost"]
        == rejected["pricing"]["total_ns"]
        == 10**400 + rejected["pricing"]["execution_ns"]
    )
    with pytest.raises(ValueError):
        batch.prioritize(available_ns=10**10, call_floor_ns=2**63)


def test_screen_cannot_send_a_short_forecast_to_a_more_optimistic_review(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([app.invoice])
    batch.collect(lambda: app.workflow(21))
    app.events.clear()
    policy = ImpactPolicy(uses=50000, value_per_unit=1e-9, compute_unit_cost=1e-9)
    batch.prepare(
        INVOICE,
        impact=policy,
        verification=[Case.call((i, [i]), expected={i: i}) for i in range(900, 904)],
    )
    early = batch.prioritize(available_ns=10**8, policy=AllocationPolicy(periods=120))
    row = early.report["trials"][INVOICE]
    assert row["decision"] == "unsupported-horizon"
    assert (row["pricing"]["forecast_uses"], row["pricing"]["verification_uses"]) == (960, 50000)
    with pytest.raises(ValueError, match="no trial"):
        early.run()
    assert not app.events
    later = batch.prioritize(available_ns=10**8, policy=AllocationPolicy(periods=6251))
    assert later.report["selected"] == INVOICE
    assert later.report["trials"][INVOICE]["future_uses"] == 50000
    assert not app.events


def test_fixed_study_cost_must_survive_into_the_actual_impact_check(tmp_path: Path) -> None:
    app, ranking = _load(tmp_path, measured=False)
    batch = ranking.capture_many([INVOICE, UNITS])
    batch.collect(lambda: app.workflow(50))
    app.events.clear()
    policy = ImpactPolicy(
        uses=1200, value_per_unit=1e-9, compute_unit_cost=1e-9, setup_cost=0.000170
    )
    for name in (INVOICE, UNITS):
        cases = [
            Case.call((i, [i]), expected={i: i} if name == INVOICE else i) for i in range(901, 906)
        ]
        batch.prepare(name, verification=cases, impact=policy, repeats=1)
    decision = batch.prioritize(
        available_ns=10**9,
        policy=AllocationPolicy(periods=150, initial_fraction=1),
        overhead_ns={INVOICE: 170001, UNITS: 170000},
    )
    assert not app.events
    assert decision.report["trials"][INVOICE]["decision"] == "unpriced-overhead"
    assert decision.report["selected"] == UNITS
    row = decision.report["trials"][UNITS]
    assert row["pricing"]["setup_ns"] == 170000
    assert row["next_cost"] == 170000 + row["maximum_calls"] * 400
    result = decision.run()
    assert result.plan["impact"]["setup_cost"] == policy.setup_cost
    assert result.plan["impact"]["uses"] == row["future_uses"]
    if result.impact:
        assert result.impact["total_cost"] >= policy.setup_cost
