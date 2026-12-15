"""Prepare a measured selection without losing an under-supported sibling."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from librsi.autonomous import Budget, ImpactPolicy
from librsi.identity import digest
from librsi.resources import AllocationPolicy, Cancelled
from librsi.tuning import CaptureSet, Case, FunctionProfile, ProfileReport, Trial, scout, study
from librsi.tuning import collection as preparation

SOURCE = """from typing import Literal

calls = []
offset = 0
def busy(team, invoice, *, index: Literal[0, 1] = 0):
    calls.append(("busy", team, invoice, index))
    return invoice + offset

def extra(team, invoice, *, page: Literal[4, 8] = 4):
    calls.append(("extra", team, invoice, page))
    return {invoice}
"""
USABLE = """from typing import Literal

calls = []
def net(team, invoice, *, method: Literal["scan","direct"] = "scan"):
    calls.append((team, invoice, method))
    return sum((invoice, team)) if method == "scan" else team + invoice
"""
BUSY, EXTRA, NET = "tax:busy", "tax:extra", "sales:net"
PERIODS = AllocationPolicy(periods=500)


def _batch(tmp_path: Path) -> tuple[ModuleType, ModuleType, CaptureSet]:
    def loaded(name: str, source: str) -> ModuleType:
        path = tmp_path / f"{name}.py"
        path.write_text(source)
        app = ModuleType(name)
        exec(compile(source, str(path), "exec", dont_inherit=True), vars(app))
        return app

    tax, sales = loaded("tax", SOURCE), loaded("sales", USABLE)

    def replay() -> None:
        for i in range(8):
            tax.busy(i // 4, i)
            tax.extra(i, i)
            sales.net(i, i)

    measured = scout(tmp_path, replay, modules=[tax, sales])
    # A repeatable host clock, distinct from the real replay and fresh calls below.
    fixed = ProfileReport(
        measured.application.root,
        (
            FunctionProfile(BUSY, 8, 0, 0, 92000, 92000),
            FunctionProfile(EXTRA, 8, 0, 0, 3000, 3000),
            FunctionProfile(NET, 8, 0, 0, 5000, 5000),
        ),
        0,
        0,
        100000,
        (),
    )
    ranking = scout(tmp_path, fixed, modules=[tax, sales])
    assert ranking.lead and ranking.lead.component == BUSY and ranking.lead.share == 0.92
    batch = ranking.capture_many([tax.busy, tax.extra, NET], group="team")
    tax.calls.clear()
    sales.calls.clear()
    return tax, sales, batch


def _operation_time(sales: ModuleType, patch: pytest.MonkeyPatch, direct: int) -> None:
    # Keep the real application, ledger and host clock. The purpose of
    # these tests is to exercise both branches of the accounting decision.
    active = False
    now = 0

    def read() -> int:
        nonlocal active, now
        if active:
            now += 800 if sales.calls[-1][-1] == "scan" else direct
        active = not active
        return now

    patch.setattr(study, "time", SimpleNamespace(perf_counter_ns=read))


def test_prepare_supported_five_percent_operation_and_explain_held_leaders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tax, sales, batch = _batch(tmp_path)

    def replay() -> None:
        for i in range(100, 108):
            tax.busy(i // 4, i)
            tax.extra(i, i)
            sales.net(i, i)

    batch.collect(replay)
    tax.calls.clear()
    sales.calls.clear()
    review = batch.prepare_many(budget=Budget(compute_units=16), repeats=1)
    assert review[BUSY]["state"] == "insufficient-groups"
    assert review[BUSY]["counts"]["groups"] == 2 and review[BUSY]["counts"]["accepted"] == 8
    assert (
        review[EXTRA]["state"] == "incomplete-capture"
        and review[EXTRA]["counts"]["unsupported"] == 8
    )
    assert review[NET]["state"] == "prepared"
    assert all(not r["bytes"] for r in batch.summary().values())
    declined = batch.prioritize(available_ns=10**8, policy=PERIODS, maximum_calls=15)
    assert not declined.investigation
    assert declined.report["trials"][NET]["decision"] == "call-limit"
    ready = batch.prioritize(available_ns=10**8, policy=PERIODS, maximum_calls=16)
    doc = ready.report.to_dict()
    root = doc.pop("root")
    assert digest(doc) == root and doc["schema"] == "librsi.collection-decision/v1"
    assert doc["selected"] == NET and not doc["deployment_authorized"]
    rows = doc["trials"]
    assert set(rows) == set(batch.components)
    assert rows[NET]["share"] == 0.05 and rows[NET]["pricing"]["execution_ns"] == 16 * 625
    for name in (BUSY, EXTRA):
        assert rows[name]["decision"] == review[name]["state"] and "pricing" not in rows[name]
    assert not sales.calls and not tax.calls
    _operation_time(sales, monkeypatch, 200)
    result = ready.run()
    assert result.config == {"method": "direct"}
    assert not tax.calls and len(sales.calls) == result.result.resource_usage["compute_units"] == 16
    assert not result.result.adopted and ready.timing and ready.timing.decision == root
    with pytest.raises(RuntimeError):
        batch.prepare_many()
    with pytest.raises(RuntimeError):
        batch.prepare(BUSY)


def test_costlier_candidate_stops_before_qualification_and_has_no_full_timing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [sales.net(i, i) for i in range(20, 28)])
    sales.calls.clear()
    batch.prepare_many(repeats=1)
    choice = batch.prioritize(available_ns=10**8, policy=PERIODS)
    _operation_time(sales, monkeypatch, 1200)
    report = choice.run()
    sample = choice.timing
    assert sample and not sample.complete and sample.maximum_calls == 16
    assert len(sales.calls) == sample.calls == report.result.resource_usage["compute_units"] == 12
    assert {order for order, _, _ in sales.calls} == set(range(20, 26))
    assert not tax.calls and not report.config and not report.result.adopted
    assert choice.run() is report and len(sales.calls) == 12


def test_all_held_plan_keeps_conflicts_missing_data_and_overrides(tmp_path: Path) -> None:
    tax, sales, batch = _batch(tmp_path)

    def replay() -> None:
        tax.busy(80, 20)
        vars(tax)["offset"] = 10
        tax.busy(80, 20)
        sales.net(100, 100, method="direct")

    batch.collect(replay)
    tax.calls.clear()
    sales.calls.clear()
    batch.prepare_many()
    with pytest.raises(ValueError, match="nanoseconds"):
        batch.prioritize(available_ns=10**8, policy=PERIODS, overhead_ns=-1)
    choice = batch.prioritize(available_ns=10**8, policy=PERIODS)
    assert choice.investigation is None
    assert {k: r["decision"] for k, r in choice.report["trials"].items()} == {
        BUSY: "conflicting-answers",
        EXTRA: "no-observations",
        NET: "incomplete-capture",
    }
    assert choice.report["trials"][NET]["capture"]["counts"]["overrides"] == 1
    with pytest.raises(ValueError, match="no trial"):
        choice.run()
    assert not tax.calls and not sales.calls


def test_checked_prices_and_sparse_evidence_do_not_expand_permission(tmp_path: Path) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [sales.net(i, i) for i in range(12, 20)])
    sales.calls.clear()
    policy = ImpactPolicy(uses=4000, value_per_unit=1e-9, compute_unit_cost=1e-9)
    with pytest.raises(ValueError, match="together"):
        batch.prepare_many(impact=policy)
    with pytest.raises(ValueError, match="exactly once"):
        batch.prepare_many(budget={NET: Budget(compute_units=64)})
    with pytest.raises(TypeError, match="Budget"):
        batch.prepare_many(budget=False)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="repeats"):
        batch.prepare_many(repeats=0)
    assert batch.summary()[NET]["retained"] == 8
    fresh = [Case.call((i, i), expected=2 * i) for i in range(400, 404)]
    report = batch.prepare_many(
        verification={BUSY: [], EXTRA: [], NET: fresh},
        impact=policy,
        budget={
            tax.busy: Budget(compute_units=1),
            tax.extra: Budget(compute_units=0),
            sales.net: Budget(compute_units=24),
        },
        repeats=1,
    )
    assert report[NET]["state"] == "prepared"
    decision = batch.prioritize(
        available_ns=10**8, policy=PERIODS, call_floor_ns={BUSY: 1, EXTRA: 5, NET: 700}
    )
    assert decision.report["selected"] == NET
    row = decision.report["trials"][NET]
    assert row["maximum_calls"] == 24 and row["pricing"]["estimated_call_ns"] == 700
    assert row["pricing"]["forecast_unit"] == "group" and row["pricing"]["forecast_uses"] == 4000
    batch.cancel()
    with pytest.raises(Cancelled):
        decision.run()
    assert not sales.calls and not tax.calls


def test_unavailable_plans_report_native_blockers_without_execution(tmp_path: Path) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [sales.net(i, i) for i in range(20, 28)])
    sales.calls.clear()
    report = batch.prepare_many(budget=Budget(compute_units=1))
    assert report[NET]["state"] == "blocked" and report[NET]["blockers"]
    screen = batch.prioritize(available_ns=10**8, policy=PERIODS)
    assert screen.report["trials"][NET]["decision"] == "unavailable"
    assert not screen.investigation and not tax.calls and not sales.calls


def test_malformed_later_comparison_releases_earlier_plans(tmp_path: Path) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [(tax.busy(i, i), sales.net(i, i)) for i in range(90, 98)])
    tax.calls.clear()
    sales.calls.clear()
    fresh = [Case.call((i, i), expected=i) for i in range(200, 206)]
    reused = [Case.call((i, i + 1), expected=2 * i + 1) for i in range(90, 96)]
    with pytest.raises(ValueError, match="disjoint"):
        batch.prepare_many(
            verification={BUSY: fresh, EXTRA: [], NET: reused},
            impact=ImpactPolicy(uses=1000, value_per_unit=1e-9, compute_unit_cost=1e-9),
        )
    assert all(not row["bytes"] for row in batch.summary().values())
    with pytest.raises(Cancelled):
        batch.prioritize(available_ns=10**8)
    assert not tax.calls and not sales.calls


@pytest.mark.parametrize("change", ["cancel", "disk", "function"])
def test_change_during_final_plan_never_returns_a_partial_batch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    tax, sales, batch = _batch(tmp_path)
    batch.collect(lambda: [(tax.busy(i, i), sales.net(i, i)) for i in range(90, 98)])
    tax.calls.clear()
    sales.calls.clear()
    saved: list[Trial] = []
    waiting, release = Event(), Event()
    inner = preparation.shape

    def pause(trial: Trial) -> str:
        result = inner(trial)
        saved.append(trial)
        if len(saved) == 2:
            waiting.set()
            assert release.wait(5)
        return result

    monkeypatch.setattr(preparation, "shape", pause)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(batch.prepare_many)
        try:
            assert waiting.wait(5)
            with pytest.raises(RuntimeError):
                batch.prepare(BUSY)
            with pytest.raises(RuntimeError):
                batch.prioritize(available_ns=10**8)
            if change == "cancel":
                batch.cancel()
            elif change == "disk":
                (tmp_path / "tax.py").write_text(SOURCE + "\n# next revision\n")
            else:
                vars(tax)["busy"] = sales.net
        finally:
            release.set()
        error: Any = Cancelled if change == "cancel" else ValueError
        with pytest.raises(error):
            future.result()
    assert len(saved) == 2 and all(not trial.available for trial in saved)
    assert not tax.calls and not sales.calls
