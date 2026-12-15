"""One local replay window never runs a candidate on its own."""

from __future__ import annotations

import copy
import importlib
import pickle
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

import pytest

from librsi.autonomous import Budget, ImpactPolicy
from librsi.resources import Cancelled
from librsi.tuning import Activity, Case, Project, capture, select, study


def _identity(x, *, step: Literal[1, 2] = 1):
    return x


def test_capture_replays_pre_call_inputs_and_original_answers_on_a_frozen_split(monkeypatch):
    tick = 0
    dispatches = []

    class Clock:
        @staticmethod
        def perf_counter_ns():
            return tick

    monkeypatch.setattr(study, "time", Clock)

    def fetch(rows, customer, *, method: Literal["current", "shortcut", "batch"] = "current"):
        nonlocal tick
        dispatches.append((customer, method))
        tick += {"current": 100, "shortcut": 1, "batch": 5}[method]
        # Deliberately consume the input to check isolation of every replay.
        n = rows.pop()
        return [float(n) if method == "shortcut" else n, "private-response-9181"]

    meter = Activity()
    observed = capture(fetch, capacity=6, name="lookup", group="customer", activity=meter)
    for i in range(6):
        original = [i]
        answer = observed(original, customer=f"private-family-{i // 2 if i < 4 else i}")
        assert original == [] and answer == [i, "private-response-9181"]
        original.append(-1)
        answer.clear()
    assert observed.summary()["state"] == "full"
    assert observed([9], "outside") == [9, "private-response-9181"]
    assert observed.summary()["after_capacity"] == 1
    assert observed.activity is meter
    assert meter.snapshot()["operations"]["lookup"]["calls"] == 6
    trial = observed.prepare()
    assert trial.plan["component"] == "lookup"
    assert trial.plan["groups"] == 4 and trial.plan["repeats"] == 3
    assert trial.plan["splits"]["development"] == 4
    assert trial.plan["splits"]["qualification"] == 2
    assert trial.plan["maximum_calls"] == 48
    assert not trial.plan["persistence"] and len(dispatches) == 7
    assert observed.summary()["retained"] == observed.summary()["bytes"] == 0
    with pytest.raises(RuntimeError, match="prepared"):
        observed.prepare()
    with pytest.raises(RuntimeError, match="trial"):
        observed.cancel()
    assert select(meter, [trial], maximum_calls=47) is None
    chosen = select(meter, [trial], maximum_calls=48)
    assert chosen and chosen.trial is trial
    decision = chosen.run()
    assert decision.config == {"method": "batch"} and not decision.result.adopted
    assert decision.result.resource_usage["compute_units"] == 48
    assert len(dispatches) == 7 + 48
    assert all(method != "shortcut" for _, method in dispatches[-12:])
    assert decision.result.improvements["qualification"]["metrics"]["elapsed_ns"]["mean"] == 95
    assert trial.run() is decision and len(dispatches) == 55
    assert observed([10], "later") == [10, "private-response-9181"]
    assert meter.snapshot()["operations"]["lookup"]["calls"] == 6
    for item in (observed, observed.summary(), meter.snapshot(), trial, decision):
        assert "private-" not in repr(item)


def test_custom_measure_has_independent_copies_and_cannot_remove_the_reference_check():
    def normalize(x, *, implementation="safe"):
        return x if implementation == "safe" else x + 1

    measured = []

    def check(value, case):
        assert case.value == case.expected
        measured.append((value, case.value))
        return {"grade": value}

    wrapped = capture(normalize, space={"implementation": ["safe", "unsafe"]})
    for i in range(6):
        assert wrapped(i) == i
    trial = wrapped.prepare(objective="maximize grade", measure=check)
    assert not measured and trial.plan["repeats"] == 1
    assert "matches_reference == 1" in trial.plan["objective"]["constraints"]
    result = trial.run()
    assert result.config is None and trial.choice() == {"implementation": "safe"}
    assert len(measured) == 8
    assert set(x for _, x in measured) == {0, 1, 2, 3}


def test_no_hooks_payload_serialization_or_silent_omissions():
    hazards = []

    class Trap:
        def bad(self, *args, **kwargs):
            hazards.append("hook")
            raise AssertionError("should not touch opaque objects")

        __deepcopy__ = __repr__ = __reduce_ex__ = __sizeof__ = __iter__ = __eq__ = bad

    trap = Trap()
    large = b"x" * 4097

    def host(x, scale=1):
        if x is trap:
            return trap
        if type(x) is str and x == "opaque":
            return trap
        if type(x) is str and x == "large":
            return large
        return x

    wrapped = capture(host, space={"scale": [1, 2]}, max_bytes=4096)
    assert wrapped(trap) is wrapped("opaque") is trap
    assert wrapped(large) is wrapped("large") is large
    alias: list[int] = []
    assert wrapped([alias, alias]) == [alias, alias]
    assert wrapped(7, 2) == wrapped(7, scale=1) == 7
    assert wrapped.summary()["bytes"] == wrapped.summary()["retained"] == 0
    for i in range(4):
        assert wrapped(i) == i
    assert wrapped(x=3) == 3
    counts = wrapped.summary()
    assert counts["accepted"] == counts["retained"] == 4
    assert 0 < counts["bytes"] <= 4096
    assert counts["duplicates"] == 1 and counts["overrides"] == 2
    assert counts["unsupported"] == 3 and counts["too_large"] == 2 and counts["dropped"] == 5
    for fn in (copy.copy, copy.deepcopy, pickle.dumps):
        with pytest.raises(TypeError, match="serialized"):
            fn(wrapped)
    with pytest.raises(ValueError, match="partial"):
        wrapped.prepare()
    trial = wrapped.prepare(allow_partial=True, budget=Budget(evaluations=4, compute_units=23))
    assert not trial.available and "insufficient-measurement-budget" in trial.plan["blockers"]
    assert not hazards


def test_failure_and_contradictory_duplicate_do_not_leave_bad_evidence():
    failure = LookupError("private-host-error")

    def sometimes(x, *, mode: Literal[1, 2] = 1):
        if x is None:
            raise failure
        return x

    observed = capture(sometimes)
    with pytest.raises(LookupError) as error:
        observed(None)
    assert error.value is failure
    assert observed.summary()["failed"] == 1
    assert observed.summary()["bytes"] == observed.summary()["pending"] == 0
    assert observed.activity.snapshot()["operations"]["sometimes"]["failed"] == 1
    assert observed(1) == 1
    assert observed(True) is True
    # The native input fence treats 1 and True as the same input.
    assert observed.summary()["state"] == "conflict"
    assert observed.summary()["retained"] == observed.summary()["bytes"] == 0
    with pytest.raises(RuntimeError, match="conflict"):
        observed.prepare(allow_partial=True)
    assert observed(9) == 9
    assert "private-" not in repr(observed.summary())


def test_late_return_after_cancel_and_quiescent_handoff():
    entered = threading.Event()
    release = threading.Event()

    def host(x, *, mode: Literal[1, 2] = 1):
        if x == 10:
            entered.set()
            assert release.wait(timeout=5)
        return [x]

    window = capture(host)
    for i in range(4):
        assert window(i) == [i]
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(window, 10)
        try:
            assert entered.wait(timeout=5)
            assert window.summary()["pending"] == 1
            with pytest.raises(RuntimeError, match="outstanding"):
                window.prepare()
            window.cancel()
            assert window.summary()["bytes"] == window.summary()["retained"] == 0
            assert window.summary()["pending"] == 0
        finally:
            release.set()
        assert future.result(timeout=5) == [10]
    assert window.summary()["accepted"] == 4
    assert window.activity.snapshot()["operations"]["host"]["calls"] == 4
    window.cancel()
    with pytest.raises(Cancelled):
        window.prepare()
    assert window(42) == [42]
    assert window.summary()["state"] == "cancelled"


def test_concurrent_input_order_and_overlap_do_not_buy_qualification_examples():
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def host(x, *, option: Literal[1, 2] = 1):
        if x == 0 and not entered.is_set():
            entered.set()
            assert release.wait(timeout=5)
        calls.append(x)
        return x

    window = capture(host, capacity=4)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(window, 0)
        try:
            assert entered.wait(timeout=5)
            for i in range(5):
                assert window(i) == i
            assert window.summary()["pending"] == 1
            assert window.summary()["retained"] == 4
            assert window.summary()["overlap"] == 2
        finally:
            release.set()
        assert pending.result(timeout=5) == 0
    assert calls == [0, 1, 2, 3, 4, 0]
    calls.clear()
    trial = window.prepare(allow_partial=True, repeats=1)
    assert trial.plan["groups"] == 4
    result = trial.run()
    assert calls == [0, 1, 0, 1, 2, 3, 2, 3]
    assert result.result.resource_usage["compute_units"] == 8


def test_cancel_while_planning_cannot_deliver_a_trial(monkeypatch):
    module = importlib.import_module("librsi.tuning.capturing")
    entered = threading.Event()
    release = threading.Event()
    prepared = []

    def blocked(*args, **kwargs):
        prepared.append(study.prepare(*args, **kwargs))
        entered.set()
        assert release.wait(timeout=5)
        return prepared[0]

    monkeypatch.setattr(module, "_prepare", blocked)
    window = capture(_identity)
    for i in range(4):
        window(i)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(window.prepare)
        try:
            assert entered.wait(timeout=5)
            with pytest.raises(RuntimeError, match="preparing"):
                window.prepare()
            window.cancel()
        finally:
            release.set()
        with pytest.raises(Cancelled):
            pending.result(timeout=5)
    assert window.summary()["state"] == "cancelled"
    assert len(prepared) == 1 and not prepared[0].available


def test_changed_code_defaults_and_missing_groups_are_not_silently_accepted():
    def host(x, customer, *, mode: Literal[1, 2] = 1):
        return x + mode

    observed = capture(host, group="customer")
    for i in range(4):
        observed(i, "same")
    with pytest.raises(ValueError, match="groups"):
        observed.prepare()
    host.__kwdefaults__ = {"mode": 2}
    assert observed(8, "other") == 10
    assert observed.summary()["state"] == "changed"
    assert observed.summary()["bytes"] == observed.summary()["retained"] == 0
    with pytest.raises(RuntimeError, match="changed"):
        observed.prepare(allow_partial=True)

    def newer(x, customer, *, mode=2):
        return x - mode

    again = capture(host)
    for i in range(4):
        again(i, "same")
    host.__code__ = newer.__code__
    with pytest.raises(RuntimeError, match="changed"):
        again.prepare()
    assert again.summary()["retained"] == 0


def test_project_binding_native_regression_fence_and_source_recheck(tmp_path: Path):
    path = tmp_path / "numbers.py"
    source = (
        "from typing import Literal\n"
        "def lookup(value, *, batch: Literal[1, 2] = 1):\n"
        "    return value\n"
    )
    path.write_text(source)
    (tmp_path / "test_numbers.py").write_text(
        "from numbers import lookup\ndef test_zero():\n    assert lookup(0) == 0\n"
    )
    trusted = ModuleType("numbers")
    exec(compile(source, str(path), "exec", dont_inherit=True), vars(trusted))
    project = Project.inspect(tmp_path)
    with pytest.raises(ValueError, match="name"):
        capture(trusted.lookup, project=project, name="other")
    good = capture(trusted.lookup, project=project)
    overlap = capture(trusted.lookup, project=project)
    stale = capture(trusted.lookup, project=project)
    for i in range(4):
        good(i + 1)
        overlap(i)
        stale(i + 1)
    with pytest.raises(ValueError, match="regression"):
        overlap.prepare()
    assert overlap.summary()["state"] == "failed" and not overlap.summary()["retained"]
    assert stale.summary()["state"] == "open"
    trial = good.prepare(repeats=1)
    assert trial.plan["regression_cases"] == 1
    assert trial.plan["maximum_calls"] == 12
    assert trial.plan["project_root"] == project.application.root
    decision = select(good.activity, [trial], application=project.application)
    assert decision and decision.lead.component == trial.plan["component"] == "numbers:lookup"
    path.write_text(source + "# source changed\n")
    with pytest.raises(ValueError, match="changed"):
        stale.prepare()
    with pytest.raises(ValueError, match="changed"):
        decision.run()
    assert stale.summary()["retained"] == 0


def test_configuration_and_shared_meter_overflow():
    for options in (
        {"capacity": True},
        {"capacity": 3},
        {"max_bytes": 0},
        {"max_bytes": 9 << 20},
        {"group": "unknown"},
        {"group": "step"},
    ):
        with pytest.raises(ValueError):
            capture(_identity, **options)
    with pytest.raises(TypeError, match="function"):
        capture(len)
    with pytest.raises(TypeError, match="Activity"):
        invalid: Any = object()
        capture(_identity, activity=invalid)
    with pytest.raises(ValueError, match="finite"):
        capture(lambda x: x)
    meter = Activity(limit=1)
    meter.record("busy", elapsed_ns=1)
    window = capture(_identity, name="new", activity=meter)
    for x in range(4):
        window(x)
    assert window.summary()["activity_dropped"] == 4
    with pytest.raises(TypeError, match="partial"):
        invalid = 1
        window.prepare(allow_partial=invalid)
    with pytest.raises(ValueError, match="partial"):
        window.prepare()
    trial = window.prepare(allow_partial=True)
    assert select(meter, [trial]) is None


def test_native_impact_receives_only_fresh_families_and_can_veto_a_fast_replay(monkeypatch):
    tick = 0
    calls = []

    class Clock:
        @staticmethod
        def perf_counter_ns():
            return tick

    monkeypatch.setattr(study, "time", Clock)

    def lookup(account, index, *, batch: Literal[1, 2] = 1):
        nonlocal tick
        calls.append((account, index, batch))
        tick += 90 if batch == 1 else 10
        return -1 if batch == 2 and index == 101 else index

    def window():
        wrapped = capture(lookup, group="account")
        for i in range(4):
            wrapped(i, i)
        return wrapped

    policy = ImpactPolicy(uses=10, value_per_unit=1, compute_unit_cost=1)
    fresh = [Case.call((4, 100), expected=100), Case.call((5, 101), expected=101)]
    with pytest.raises(ValueError, match="disjoint"):
        window().prepare(verification=[Case.call((0, 90), expected=90), fresh[0]], impact=policy)
    with pytest.raises(ValueError, match="group differs"):
        window().prepare(
            verification=[Case.call((0, 90), expected=90, group="spoof"), fresh[0]],
            impact=policy,
        )
    trial = window().prepare(verification={"fresh": fresh}, impact=policy, repeats=1)
    assert trial.plan["maximum_calls"] == 12
    assert trial.plan["splits"]["verification"] == 2
    assert not any(x[1] >= 100 for x in calls)
    calls.clear()
    result = trial.run()
    assert result.result.improvements["qualification"]["accepted"]
    assert result.impact and not result.impact["accepted"]
    assert result.impact["total_cost"] == len(calls) == 12
    assert result.impact["panels"]["fresh"]["baseline"]["comparison"]["violations"] == (
        "matches_reference",
    )
    assert {x[0] for x in calls[-4:]} == {4, 5}
    assert result.config is None and trial.choice() == {"batch": 1}


def test_aggregate_quota_reserves_inputs_and_releases_a_rejected_answer():
    probe = capture(_identity)
    probe(b"sample-a")
    unit = probe.summary()["bytes"]
    probe.cancel()
    bounded = capture(_identity, capacity=4, max_bytes=4 * unit - 1)
    for suffix in b"abcd":
        value = b"sample-" + bytes([suffix])
        assert bounded(value) is value
        assert bounded.summary()["bytes"] <= bounded.summary()["max_bytes"]
    state = bounded.summary()
    assert state["too_large"] == 1
    assert state["bytes"] == 3 * unit and state["retained"] == 3
    assert state["pending"] == 0
    bounded.cancel()
    assert bounded.summary()["bytes"] == 0


def test_invalid_group_or_literal_tree_cannot_supply_an_example():
    window = capture(_identity, group="x")
    for item in ("", " name ", None, True, float("nan"), 1 << 1025):
        assert window(item) is item
    assert window.summary()["unsupported"] == 6
    assert window.summary()["bytes"] == 0
    nested = capture(_identity)
    cycle: list[Any] = []
    cycle.append(cycle)
    deep: Any = 1
    for _ in range(40):
        deep = [deep]
    for tree in (cycle, deep, {1.0: "key"}, (b"hello", set[int]())):
        assert nested(tree) is tree
    assert nested.summary()["unsupported"] == 4
    assert nested.summary()["bytes"] == 0
