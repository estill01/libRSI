"""Observe an existing synchronous workflow without changing its call sites."""

from __future__ import annotations

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import FunctionType, ModuleType

import pytest

from librsi.autonomous import Budget
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Project, capture, profile_workload, scout

SOURCE = """
from __future__ import annotations
from typing import Literal

calls = []
def price(inputs, /, *, region, strategy: Literal["current", "wrong"] = "current"):
    calls.append((region, strategy))
    if region == -1:
        raise LookupError("missing")
    # Mutate the caller's list. Replay must still see the original call.
    first = inputs.pop(0)
    if region == 60 and strategy == "wrong":
        return -10
    return first + region

def walk(n, *, method: Literal[1, 2] = 1):
    return 0 if not n else 1 + walk(n-1)

def opaque(a, *b, size: Literal[1,2]=1):
    return a

def other(v):
    return v + 1

def workflow(first=1):
    for i in range(first,first+6):
        row = [i]
        assert price(row, region=i)==2*i and not row
        other(i)
    assert walk(5)==5
"""


def _load(root: Path) -> ModuleType:
    name = root / "operations.py"
    name.write_text(SOURCE)
    module = ModuleType("operations")
    exec(compile(SOURCE, str(name), "exec", dont_inherit=True), vars(module))
    return module


def _scout(path: Path):
    m = _load(path)
    ranked = scout(path, m.workflow, allow=[m.price, m.opaque, m.other])
    return ranked, m


def test_rank_collect_then_qualify_a_fresh_workflow(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    assert ranked.skipped == {
        "operations:other": "no-literal-controls",
        "operations:opaque": "variable-signature",
    }
    assert ranked.lead and ranked.lead.component == "operations:price"
    assert ranked.controls[ranked.lead.component] == {"strategy": ("current", "wrong")}
    assert ranked.profile.time_coverage == 1 and len(m.calls) == 6
    with pytest.raises(ValueError, match="eligible"):
        ranked.capture(component="operations:other")
    window = ranked.capture(group="region")
    original = m.price
    result = window.collect(lambda: m.workflow(55))
    assert result["retained"] == result["accepted"] == 6 and not result["dropped"]
    assert m.price is original and len(m.calls) == 12
    assert sys.monitoring.get_tool(sys.monitoring.PROFILER_ID) is None
    assert sys.monitoring.get_local_events(sys.monitoring.PROFILER_ID, m.price.__code__) == 0
    seen = []

    def assess(value, case):
        args, kwargs = case.arguments()
        region = kwargs["region"]
        assert args == ([region],) and value in (2 * region, -10)
        seen.append(region)
        return {"work": int(m.calls[-1][1] == "current")}

    trial = window.prepare(objective="minimize work", measure=assess)
    assert not seen and len(m.calls) == 12 and trial.plan["maximum_calls"] == 12
    # Wrong wins development but violates the last group's exact answer.
    outcome = trial.run()
    assert len(seen) == 12 and set(seen) == set(range(55, 61))
    assert not outcome.config and trial.choice() == {"strategy": "current"}
    assert outcome.result.improvements["qualification"]["violations"] == ("matches_reference",)


def test_coverage_and_eligibility_fail_closed_before_execution(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    with pytest.raises(ValueError, match="eligible controls"):
        scout(tmp_path, m.workflow, allow=[m.other])
    with pytest.raises(ValueError, match="register each"):
        scout(tmp_path, m.workflow, allow=[m.price, m.price])
    with pytest.raises(ValueError, match="coverage"):
        scout(tmp_path, m.workflow, allow=[m.price], minimum_time_coverage=True)
    report = replace(
        ranked.profile,
        unmapped_calls=20,
        unmapped_self_ns=2 * ranked.profile.wall_ns,
        wall_ns=4 * ranked.profile.wall_ns,
    )
    cold = scout(tmp_path, report, allow=[m.price])
    assert cold.lead is None and cold.skipped["operations:price"] == "insufficient-coverage"
    with pytest.raises(ValueError):
        cold.capture()
    rare = scout(tmp_path, ranked.profile, allow=[m.price], minimum_calls=10)
    assert rare.lead is None and rare.skipped["operations:price"] == "insufficient-calls"
    assert len(m.calls) == 6
    # A source change between registration and collection never starts the new workload.
    window = ranked.capture()
    (tmp_path / "operations.py").write_text(SOURCE + "\n# changed revision")
    with pytest.raises(ValueError, match="changed"):
        window.collect(m.workflow)
    with pytest.raises(ValueError, match="changed"):
        ranked.capture()
    assert len(m.calls) == 6


def test_permission_to_observe_never_approves_replay_or_expands_the_budget(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture(capacity=4)
    summary = window.collect(lambda: m.workflow(17))
    assert summary["accepted"] == 4 and summary["after_capacity"] == 2
    assert summary["pending"] == 0 and len(m.calls) == 12
    with pytest.raises(RuntimeError, match="fresh window"):
        window.collect(m.workflow)
    job = window.prepare(budget=Budget(compute_units=1))
    assert not job.plan["ready"]
    with pytest.raises(BudgetExceeded):
        job.run()
    assert len(m.calls) == 12


def test_capture_thread_depth_drops_and_cleanup(tmp_path: Path) -> None:
    m = _load(tmp_path)
    project = Project.inspect(tmp_path)
    window = capture(m.walk, project=project)

    def trees():
        for n in range(6, 11):
            assert m.walk(n) == n

    assert window.collect(trees)["accepted"] == 5
    assert window.activity.snapshot()["operations"]["operations:walk"]["calls"] == 5
    calls = capture(m.price, project=project)

    def workflow():
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(m.workflow, 100).result()
        with pytest.raises(LookupError):
            m.price([1], region=-1)
        m.price([5], region=5, strategy="wrong")
        m.workflow()
        assert calls([6], region=6) == 12
        with pytest.raises(RuntimeError, match="wait"):
            calls.prepare()

    report = calls.collect(workflow)
    assert report["accepted"] == 6 and report["failed"] == 1 and report["overrides"] == 1
    assert report["duplicates"] == 1 and report["dropped"] == 1
    with pytest.raises(ValueError, match="omitted"):
        calls.prepare()
    assert calls.prepare(allow_partial=True).plan["ready"]


def test_ambiguous_alias_never_supplies_examples_or_breaks_workload(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture()
    shadow = FunctionType(m.price.__code__, {"calls": []})
    seen = []

    def workflow():
        m.workflow()
        seen.append(shadow([3], region=6, strategy="current"))

    with pytest.raises(ValueError, match="incomplete collection"):
        window.collect(workflow)
    assert seen == [9] and window.summary()["retained"] == 0
    assert sys.monitoring.get_tool(sys.monitoring.PROFILER_ID) is None


def test_workload_cancellation_and_exception_keep_the_original_callable(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    calls = ranked.capture()

    def stop():
        m.workflow(21)
        t = threading.Thread(target=calls.cancel)
        t.start()
        t.join()
        m.workflow(31)

    with pytest.raises(Cancelled):
        calls.collect(stop)
    assert len(m.calls) == 18 and not calls.summary()["retained"]
    calls = ranked.capture()
    error = LookupError()

    def raised():
        m.workflow(20)
        raise error

    with pytest.raises(LookupError) as caught:
        calls.collect(raised)
    assert caught.value is error
    assert calls.summary()["state"] == "cancelled" and not calls.summary()["bytes"]
    assert sys.monitoring.get_tool(sys.monitoring.PROFILER_ID) is None
    with pytest.raises(ValueError, match="inspected"):
        capture(m.price).collect(m.workflow)
    assert len(m.calls) == 24


def test_scout_never_reuses_a_changed_menu(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    m.price.__annotations__["strategy"] = "Literal['current','new']"
    with pytest.raises(ValueError, match="controls changed"):
        ranked.capture()
    assert len(m.calls) == 6


def test_scout_rejects_stale_literal_choices_before_the_replay(tmp_path: Path) -> None:
    m = _load(tmp_path)
    # Signature defaults and function bytecode remain identical.
    (tmp_path / "operations.py").write_text(SOURCE.replace('"wrong"]', '"reviewed"]'))
    with pytest.raises(ValueError, match="controls differ"):
        scout(tmp_path, m.workflow, allow=[m.price])
    assert not m.calls


def test_scout_checks_literal_controls_without_evaluating_other_annotations(tmp_path: Path) -> None:
    prefix = "from __future__ import annotations\n" if sys.version_info < (3, 14) else ""
    source = (
        prefix
        + """
from typing import Literal
def dangerous():
    raise AssertionError("deferred expression evaluated")
def calculate(value: dangerous(), *, strategy: Literal[1, 2] = 1):
    return value
def workflow():
    for value in range(6):
        calculate(value)
"""
    )
    path = tmp_path / "safe.py"
    path.write_text(source)
    module = ModuleType("safe")
    exec(compile(source, str(path), "exec", dont_inherit=True), vars(module))
    ranked = scout(tmp_path, module.workflow, allow=[module.calculate])
    assert ranked.controls["safe:calculate"] == {"strategy": (1, 2)}
    assert ranked.capture().collect(module.workflow)["accepted"] == 6


def test_scout_compiles_each_module_once_per_inventory_and_rechecks_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.tuning import project

    m = _load(tmp_path)
    path = tmp_path / "operations.py"
    original = project._compile_module
    compiled = []

    def record(data: bytes, filename: Path):
        compiled.append((filename, data))
        return original(data, filename)

    monkeypatch.setattr(project, "_compile_module", record)
    allow = [m.price, m.walk, m.opaque, m.other]
    ranked = scout(tmp_path, m.workflow, allow=allow)
    assert len(ranked.controls) == 2
    assert compiled == [(path, SOURCE.encode())] * 2

    def mutate():
        m.workflow()
        m.walk.__kwdefaults__["method"] = 2

    with pytest.raises(ValueError, match="loaded function differs"):
        scout(tmp_path, mutate, allow=allow)
    assert compiled == [(path, SOURCE.encode())] * 4
    path.write_text(SOURCE.replace("method: Literal[1, 2] = 1", "method: Literal[1, 2] = 2"))
    assert scout(tmp_path, m.workflow, allow=allow).controls == ranked.controls
    assert compiled[-2:] == [(path, path.read_bytes())] * 2


@pytest.mark.parametrize("collect", [True, False])
def test_abandoned_profiler_slot_releases_callbacks_and_allows_retry(
    tmp_path: Path, collect: bool
) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture()
    monitor = sys.monitoring
    slot = monitor.PROFILER_ID

    def release() -> None:
        m.workflow()
        monitor.free_tool_id(slot)

    with pytest.raises(ValueError, match="monitoring changed"):
        if collect:
            window.collect(release)
        else:
            profile_workload(tmp_path, release)
    assert not window.summary()["retained"]
    assert monitor.get_tool(slot) is None and monitor.get_events(slot) == 0
    assert monitor.get_local_events(slot, m.price.__code__) == 0
    monitor.use_tool_id(slot, "check")
    try:
        for event in ("PY_START", "PY_RETURN", "PY_RESUME", "PY_THROW", "PY_YIELD", "PY_UNWIND"):
            assert monitor.register_callback(slot, getattr(monitor.events, event), None) is None
    finally:
        monitor.free_tool_id(slot)
    assert ranked.capture().collect(m.workflow)["accepted"] == 6


def test_collection_cleanup_leaves_new_profiler_owner_in_place(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture()
    monitor = sys.monitoring
    slot = monitor.PROFILER_ID

    def replacement(*args):
        return None

    def takeover() -> None:
        m.workflow()
        monitor.free_tool_id(slot)
        monitor.use_tool_id(slot, "host")
        monitor.set_local_events(slot, m.price.__code__, 0)
        monitor.register_callback(slot, monitor.events.PY_UNWIND, replacement)
        monitor.set_events(slot, monitor.events.PY_UNWIND)

    try:
        with pytest.raises(ValueError, match="monitoring changed"):
            window.collect(takeover)
        assert not window.summary()["retained"]
        assert monitor.get_tool(slot) == "host"
        assert monitor.get_events(slot) == monitor.events.PY_UNWIND
        assert monitor.register_callback(slot, monitor.events.PY_UNWIND, None) is replacement
    finally:
        if monitor.get_tool(slot) == "host":
            monitor.set_events(slot, 0)
            for event in ("PY_START", "PY_RETURN", "PY_UNWIND"):
                monitor.register_callback(slot, getattr(monitor.events, event), None)
            monitor.free_tool_id(slot)


def test_collection_is_frozen_even_when_no_calls_are_seen(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture()
    report = window.collect(lambda: None)
    assert report["state"] == "collected"
    assert window([1], region=3) == 4 and window.summary() == report
    with pytest.raises(RuntimeError, match="fresh window"):
        window.collect(m.workflow)
    with pytest.raises(ValueError, match="at least four"):
        window.prepare()


def test_disabling_local_events_cannot_silently_truncate_evidence(tmp_path: Path) -> None:
    ranked, m = _scout(tmp_path)
    window = ranked.capture()
    events = sys.monitoring

    def retire():
        m.workflow()
        events.set_local_events(events.PROFILER_ID, m.price.__code__, 0)
        m.workflow(20)

    with pytest.raises(ValueError, match="monitoring changed"):
        window.collect(retire)
    assert not window.summary()["retained"] and len(m.calls) == 18
    assert events.get_tool(events.PROFILER_ID) is None


def test_frame_access_refusal_never_changes_the_workload(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace

    from librsi.tuning import _collection

    ranked, m = _scout(tmp_path)
    window = ranked.capture()

    def refuse(depth):
        raise PermissionError("private")

    monkeypatch.setattr(_collection, "sys", SimpleNamespace(_getframe=refuse))
    with pytest.raises(ValueError, match="frame access"):
        window.collect(m.workflow)
    assert not window.summary()["retained"] and len(m.calls) == 12
    assert sys.monitoring.get_tool(sys.monitoring.PROFILER_ID) is None


def test_scout_limits_a_measured_shortlist_and_preserves_provenance(tmp_path: Path) -> None:
    from librsi.tuning import FunctionProfile

    ranked, m = _scout(tmp_path)
    profile = replace(
        ranked.profile,
        functions=(
            FunctionProfile("operations:price", 4, 0, 0, 25, 30),
            FunctionProfile("operations:walk", 4, 0, 0, 35, 40),
            FunctionProfile("operations:other", 5, 0, 0, 40, 40),
        ),
        wall_ns=110,
    )
    review = scout(tmp_path, profile, allow=[m.price, m.walk])
    assert [(op.component, op.share) for op in review.opportunities] == [
        ("operations:walk", 0.35),
        ("operations:price", 0.25),
    ]
    assert review.capture().summary()["component"] == "operations:walk"
    alternative = review.capture(component="operations:price", capacity=6)
    assert alternative.collect(lambda: m.workflow(120))["accepted"] == 6
    assert len(m.calls) == 12
    # Retain the entire original denominator even if the faster function is omitted.
    assert review.lead and review.lead.application_root == profile.application_root
    restricted = scout(tmp_path, profile, allow=[m.price])
    assert restricted.lead and restricted.lead.share == 0.25
    assert restricted.lead.evidence_root != review.lead.evidence_root


def test_stockroom_oracle_checks_multiplicity_absence_and_order() -> None:
    from examples.stockroom.run import availability, witness

    request = (9, [(7, 4), (8, 10), (7, -1), (8, -2)], [11, 7, 8, 7])
    expected = witness(request).expected
    assert expected == [0, 3, 8, 3]
    assert availability(*request) == availability(*request, method="index") == expected
