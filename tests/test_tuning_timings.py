"""A completed investigation may raise the forecast cost of a fresh comparable one."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from librsi.autonomous import ImpactPolicy
from librsi.identity import digest
from librsi.resources import AllocationPolicy, Cancelled
from librsi.tuning import CaptureSet, Case, Scout, TrialTiming, study, timing

from .test_tuning_collection import INVOICE, UNITS, _load


def _batch(
    app: ModuleType,
    ranking: Scout,
    start: int,
    *,
    length: int = 2,
    repeat: int = 1,
    both: bool = False,
    price: float | None = None,
) -> CaptureSet:
    bundle = ranking.capture_many([UNITS, INVOICE] if both else [UNITS], group="order")
    if both:
        bundle.collect(lambda: app.workflow(start))
        bundle.prepare(INVOICE, repeats=repeat)
    else:
        bundle.collect(
            lambda: [app.units(i, [i] + [2] * (length - 1)) for i in range(start, start + 8)]
        )
    if price is None:
        bundle.prepare(UNITS, repeats=repeat)
    else:
        bundle.prepare(
            UNITS,
            repeats=repeat,
            impact=ImpactPolicy(
                uses=16000, value_per_unit=1e-9, compute_unit_cost=1e-9, cost_per_second=price
            ),
            verification=[
                Case.call((i, [i, 2]), expected=i + 2) for i in range(start + 12, start + 18)
            ],
        )
    app.events.clear()
    return bundle


@pytest.fixture
def warm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, Scout]:
    """Control operation observations only. Leave dispatch and ledger clocks real."""
    monkeypatch.setattr(timing, "_startup", lambda: ("warm", digest("warm")))
    app, ranking = _load(tmp_path, measured=False)
    elapsed = 0
    active = False

    def clock() -> int:
        nonlocal elapsed, active
        if active:
            elapsed += 1000 if app.events[-1][-1] == "recursive" else 200
        active = not active
        return elapsed

    monkeypatch.setattr(study, "time", SimpleNamespace(perf_counter_ns=clock))
    return app, ranking


def test_costed_dispatch_reverses_a_fresh_offer_without_reusing_its_result(
    warm: tuple[ModuleType, Scout],
) -> None:
    app, ranking = warm
    policy = AllocationPolicy(periods=5, initial_fraction=1)
    windows = _batch(app, ranking, 20231010)
    first = windows.prioritize(available_ns=6400, policy=policy, timing_scope="my worker")
    assert first.investigation and first.timing is None and not app.events
    original = first.report.to_dict()
    assert original["trials"][UNITS]["next_cost"] == 6400
    report = first.run()
    sample = first.timing
    assert isinstance(sample, TrialTiming) and sample.complete
    assert sample.decision == first.report["root"] and sample.startup == "warm"
    assert (
        sample.calls == sample.maximum_calls == report.result.resource_usage["compute_units"] == 16
    )
    assert sample.ledger_ns > 6400 and sample.elapsed_ns > 6400
    assert any(e[-1] == "bulk" for e in app.events)
    tape = app.events.copy()
    assert first.run() is report and first.timing == sample and tape == app.events
    packed = json.dumps(sample.to_dict())
    assert not any(x in packed for x in ("my worker", "orders", "units", "recursive", '"20231010"'))
    replay = TrialTiming.from_dict(json.loads(packed))
    fresh = _batch(app, ranking, 20240110)
    without = fresh.prioritize(available_ns=6400, policy=policy)
    assert (
        without.investigation
        and without.investigation.trial.plan["workload_root"] != report.plan["workload_root"]
    )
    after = fresh.prioritize(
        available_ns=6400,
        policy=policy,
        history=[sample, replay],
        require_timing=True,
        timing_scope="my worker",
    )
    row = after.report["trials"][UNITS]
    charge = max(sample.elapsed_ns, sample.ledger_ns)
    assert row["decision"] == "unfunded" and row["next_cost"] == charge
    assert row["pricing"]["callback_ns"] == 6400
    assert row["pricing"]["timing"]["matched"] == (sample.root,)
    assert row["pricing"]["execution_ns"] == charge
    assert after.timing is None and not after.investigation and not app.events
    with pytest.raises(ValueError, match="no trial"):
        after.run()
    assert without.investigation.trial.available and original == first.report.to_dict()


def test_changed_structure_or_runtime_requires_a_fresh_cost_estimate(
    monkeypatch: pytest.MonkeyPatch, warm: tuple[ModuleType, Scout]
) -> None:
    app, ranking = warm
    options: dict[str, Any] = dict(available_ns=10**12, policy=AllocationPolicy(periods=10**8))
    first = _batch(app, ranking, 30).prioritize(**options)
    first.run()
    data = first.timing
    assert data
    for bundle, scope in [
        (_batch(app, ranking, 40, length=3), "local"),
        (_batch(app, ranking, 50, repeat=2), "local"),
        (_batch(app, ranking, 60), "another"),
    ]:
        blocked = bundle.prioritize(
            history=[data], timing_scope=scope, require_timing=True, **options
        )
        row = blocked.report["trials"][UNITS]
        assert row["decision"] == "no-comparable-timing" and not blocked.investigation
        assert row["pricing"]["timing"]["different_plan"] == 1
    joint = _batch(app, ranking, 70, both=True)
    actual = joint.prioritize(history=[data], require_timing=True, **options)
    assert actual.report["selected"] == UNITS
    assert actual.report["trials"][INVOICE]["decision"] == "no-comparable-timing"
    monkeypatch.setattr(timing, "_startup", lambda: ("cold", digest("cold")))
    with pytest.raises(ValueError, match="runtime changed"):
        actual.run()
    cold = joint.prioritize(history=[data], require_timing=True, **options)
    timing_info = cold.report["trials"][UNITS]["pricing"]["timing"]
    assert not cold.investigation and timing_info["startup"] == "cold"
    assert timing_info["different_runtime"] == 1 and not timing_info["matched"]
    assert actual.investigation and actual.investigation.trial.available and not app.events


def test_a_full_held_review_counts_time_once_at_the_new_rate(
    warm: tuple[ModuleType, Scout],
) -> None:
    app, ranking = warm
    policy = AllocationPolicy(periods=2000, initial_fraction=1)
    first = _batch(app, ranking, 30, price=100).prioritize(available_ns=10**12, policy=policy)
    assert first.investigation
    report = first.run()
    assert report.impact and not report.impact["accepted"] and not report.config
    sample = first.timing
    assert sample and sample.complete and sample.calls == 28
    direct = _batch(app, ranking, 150, price=2)
    offer = direct.prioritize(history=[sample], available_ns=10**12, policy=policy)
    row = offer.report["trials"][UNITS]
    price = row["pricing"]
    cost = max(sample.ledger_ns, sample.elapsed_ns)
    assert price["timing"]["floor_ns"] == price["execution_ns"] == cost
    assert price["declared_ns"] == 2 * cost + 28 == row["next_cost"]
    assert row["decision"] == "low-value" and not app.events
    dear = direct.prioritize(
        history=[sample], available_ns=10**12, call_floor_ns=cost, policy=policy
    )
    assert dear.report["trials"][UNITS]["next_cost"] == 2 * cost * 28 + 28


def test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample(
    monkeypatch: pytest.MonkeyPatch, warm: tuple[ModuleType, Scout]
) -> None:
    app, ranking = warm
    monkeypatch.setattr(study, "time", SimpleNamespace(perf_counter_ns=lambda: 10))
    policy = AllocationPolicy(periods=2000, initial_fraction=1)
    inputs: dict[str, Any] = dict(available_ns=10**9, policy=policy)
    first = _batch(app, ranking, 400, price=1).prioritize(**inputs)
    assert first.run().impact is None
    early = first.timing
    assert early and early.calls < early.maximum_calls and not early.complete
    other = _batch(app, ranking, 500, price=1)
    check = other.prioritize(history=[early], require_timing=True, **inputs)
    assert (
        not check.investigation
        and check.report["trials"][UNITS]["pricing"]["timing"]["incomplete"] == 1
    )
    current = other.prioritize(history=[early], **inputs)
    assert current.investigation
    work = current.investigation.trial.run()
    assert current.run() is work and current.timing is None
    batch = _batch(app, ranking, 600)
    denied = batch.prioritize(**inputs)
    batch.cancel()
    with pytest.raises(Cancelled):
        denied.run()
    assert denied.timing is None and not app.events


def test_only_distinct_compatible_well_formed_history_can_set_a_floor(
    warm: tuple[ModuleType, Scout],
) -> None:
    app, ranking = warm
    observations = []
    options: dict[str, Any] = dict(available_ns=10**12, policy=AllocationPolicy(periods=10**8))
    for first in (11, 101):
        run = _batch(app, ranking, first).prioritize(**options)
        run.run()
        item = run.timing
        assert item
        observations.append(item)
    batch = _batch(app, ranking, 201)
    selected = batch.prioritize(history=observations, **options)
    learning = selected.report["trials"][UNITS]["pricing"]["timing"]
    assert len(learning["matched"]) == 2
    assert learning["floor_ns"] == max(max(v.ledger_ns, v.elapsed_ns) for v in observations)
    item = observations[0]
    with pytest.raises(ValueError, match="digest"):
        replace(item, elapsed_ns=1)
    invalid = item.to_dict()
    invalid["calls"] = True
    invalid.pop("root")
    with pytest.raises(ValueError, match="invalid"):
        TrialTiming.from_dict({**invalid, "root": digest(invalid)})
    conflict = item.to_dict()
    conflict["elapsed_ns"] += 1
    conflict.pop("root")
    other = TrialTiming.from_dict({**conflict, "root": digest(conflict)})
    with pytest.raises(ValueError, match="conflicting"):
        batch.prioritize(history=[item, other], **options)
    with pytest.raises(TypeError, match="TrialTiming"):
        batch.prioritize(history=[item.to_dict()], **options)  # type: ignore[list-item]
    assert not app.events
