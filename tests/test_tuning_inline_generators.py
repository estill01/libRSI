"""Only fresh, directly consumed generator expressions can be profiled inline."""

from dataclasses import replace
from functools import partial
from pathlib import Path
from sys import monitoring
from types import ModuleType

import pytest

from librsi.tuning import Project, TrialEstimate, prioritize, profile_workload, profiling, scout

_SOURCE = """from typing import Literal

def total(n, *, mode: Literal["sum", "formula"] = "sum"):
    if mode == "formula":
        return n * (n - 1) // 2
    return sum(i for i in range(n))

def replay(first=2, count=3):
    for n in range(first, first + count):
        total(n)

def nested():
    return sum(sum(i for i in row) for row in [[1, 2], [3, 4, 5]])

def movable(operation):
    return operation(sum(i for i in row) for row in [[1, 2], [3, 4, 5]])

def mixed():
    original = movable(list)
    escaped = movable(iter)
    assert original == list(escaped)

def scaled(scale):
    return sum(scale(i) for i in range(7))

def rescued():
    try:
        return sum(1 // i for i in range(3))
    except ZeroDivisionError:
        return 0

def deferred(previous=None):
    fresh = (i for i in range(4))
    if previous is None:
        return fresh
    return sum(previous)

def reenter():
    return deferred(deferred())

def paused():
    stream = (i for i in range(5))
    first = next(stream)
    for _ in range(20):
        pass
    return first + sum(stream)

def consume(stream):
    return sum(stream)

def shadowed(sum=consume):
    return sum(i for i in range(5))

def named():
    yield 3
    yield 4

def use_named():
    return sum(named())

def partial_read():
    return next(i for i in range(5))

def direct(operation):
    return operation(i for i in range(4))
"""


@pytest.fixture
def host(tmp_path: Path) -> ModuleType:
    path = tmp_path / "fees.py"
    path.write_text(_SOURCE, encoding="utf-8")
    app = ModuleType("fees")
    exec(compile(_SOURCE, str(path), "exec", dont_inherit=True), vars(app))
    return app


def test_scout_counts_expression_segments_for_coverage_only(
    tmp_path: Path, host: ModuleType
) -> None:
    project = Project.inspect(tmp_path)
    plain = profile_workload(tmp_path, host.replay)
    assert plain.matched_calls == plain.matched_segments == 4
    assert plain.unmapped_calls == 12 and plain.call_coverage == 0.25
    assert not plain.inline_generators
    ranking = scout(project, host.replay, allow=[host.total], inline_generators=True)
    report = ranking.profile
    assert report.inline_generators and report.unmapped_calls == 0
    assert report.call_coverage == report.time_coverage == 1
    assert report.matched_calls == 4 and report.matched_segments == 16
    row = next(r for r in report.functions if r.component == "fees:total")
    assert row.calls == row.outer_calls == 3 and row.generator_segments == 12
    assert 0 < row.generator_self_ns <= row.self_ns == row.total_ns
    assert ranking.lead.outer_calls == ranking.lead.observed["calls"] == 3
    assert ranking.lead.observed["elapsed_ns"] == row.self_ns
    rare = scout(project, report, allow=[host.total], inline_generators=True, minimum_calls=4)
    assert rare.lead is None and rare.skipped == {"fees:total": "insufficient-calls"}
    window = ranking.capture()
    assert window.collect(lambda: host.replay(20, 6))["accepted"] == 6
    offer = TrialEstimate(window.prepare(), next_cost=5, remaining_gain_per_use=1)
    decision = prioritize(
        report, [offer], application=project.application, unit="cents", available=5
    )
    assert decision.report["trials"]["fees:total"]["future_uses"] == 3
    assert decision.investigation is None

    with pytest.raises(ValueError, match="inline_generators"):
        scout(project, report, allow=[host.total])
    with pytest.raises(ValueError, match="inline_generators"):
        scout(project, plain, allow=[host.total], inline_generators=True)
    ran = []
    with pytest.raises(TypeError, match="inline_generators"):
        profile_workload(tmp_path, lambda: ran.append(1), inline_generators=1)
    with pytest.raises(TypeError, match="inline_generators"):
        scout(project, lambda: ran.append(2), allow=[host.total], inline_generators="yes")
    assert not ran


def test_nested_segments_exclude_external_calls_and_caught_unwinds(
    tmp_path: Path, host: ModuleType
) -> None:
    for fn, segments in ((host.nested, 10), (host.rescued, 1)):
        report = profile_workload(tmp_path, fn, inline_generators=True)
        (row,) = report.functions
        assert row.calls == 1 and row.generator_segments == segments
        assert row.total_ns == row.self_ns == report.matched_self_ns
        assert row.recursive_calls == row.exceptional_exits == 0
        assert report.unmapped_calls == 0 and not report.hotspots

    def external(n):
        return n * 3

    outside = profile_workload(tmp_path, partial(host.scaled, external), inline_generators=True)
    (row,) = outside.functions
    assert row.calls == 1 and row.generator_segments == 8
    assert outside.unmapped_calls == 7 and outside.call_coverage == 9 / 16
    assert row.total_ns == row.self_ns + outside.unmapped_self_ns
    assert 0 < row.generator_self_ns < row.self_ns


def test_only_supported_direct_sites_can_authorize_expression_time(
    tmp_path: Path, host: ModuleType
) -> None:
    for target in (sum, min, max, list, tuple):
        fn = partial(host.direct, target)
        report = profile_workload(tmp_path, fn, inline_generators=True)
        (row,) = report.functions
        assert row.generator_segments == 5 and not report.unmapped_calls
    for fn in (host.reenter, host.paused, host.shadowed, host.use_named, host.partial_read):
        report = profile_workload(tmp_path, fn, inline_generators=True)
        assert report.unmapped_calls > 0
        assert not any(r.generator_segments or r.generator_self_ns for r in report.functions)


def test_earlier_direct_use_cannot_authorize_a_later_escaped_generator(
    tmp_path: Path, host: ModuleType
) -> None:
    report = profile_workload(tmp_path, host.mixed, inline_generators=True)
    row = next(r for r in report.functions if r.component == "fees:movable")
    assert row.calls == 2 and row.generator_segments == 10
    assert report.matched_segments == 13 and report.unmapped_calls == 10
    assert report.call_coverage == 13 / 23


def test_missing_instruction_positions_leave_the_work_unmapped(
    tmp_path: Path, host: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = profiling.dis.get_instructions

    def without_positions(code):
        for instruction in original(code):
            yield instruction._replace(positions=None)

    monkeypatch.setattr(profiling.dis, "get_instructions", without_positions)
    report = profile_workload(tmp_path, host.replay, inline_generators=True)
    assert report.unmapped_calls == 12 and report.matched_segments == report.matched_calls == 4


def test_generator_suspension_does_not_run_the_expression_clock(
    tmp_path: Path, host: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = Project.inspect(tmp_path).application
    window = profiling._Window(tmp_path, app, inline_generators=True)
    owner = host.total.__code__
    sites = profiling._direct_sites(owner)
    ((offset, child),) = sites.items()
    # Replay known monitoring events without reserving the real profiler.
    window.sites = {id(owner): sites, id(child): {}}
    clock = 0
    monkeypatch.setattr(profiling, "perf_counter_ns", lambda: clock)
    window._enter(owner, 0)
    clock += 3
    window._call(owner, offset, sum, None)
    window._enter(child, 0)
    clock += 7
    window._leave(child, 0, 1)
    clock += 10_000
    window._enter(child, 0)
    clock += 11
    window._leave(child, 0, None)
    window._consumed(owner, offset, sum, None)
    clock += 5
    window._leave(owner, 0, None)
    report = window.report(app, clock, minimum_calls=1)
    (row,) = report.functions
    assert row.generator_self_ns == 18 and row.generator_segments == 2
    assert row.self_ns == row.total_ns == 10_026 and row.calls == 1


def test_expression_evidence_is_checked_and_binds_the_accounting_mode(
    tmp_path: Path, host: ModuleType
) -> None:
    app = Project.inspect(tmp_path).application
    report = profile_workload(tmp_path, host.nested, inline_generators=True)
    (row,) = report.functions

    def evidence(record):
        return record.rank(application=app, minimum_calls=1)[0].evidence_root

    root = evidence(report)
    altered = replace(row, generator_segments=row.generator_segments + 1)
    assert evidence(replace(report, functions=(altered,))) != root
    altered = replace(row, generator_self_ns=0)
    assert evidence(replace(report, functions=(altered,))) != root
    for invalid in (
        replace(report, inline_generators=False),
        replace(report, inline_generators=1),
        replace(report, functions=(replace(row, generator_segments=0),)),
        replace(report, functions=(replace(row, generator_segments=True),)),
        replace(report, functions=(replace(row, generator_self_ns=row.self_ns + 1),)),
    ):
        with pytest.raises(ValueError):
            evidence(invalid)


def test_failed_and_interrupted_profiles_restore_local_calls(
    tmp_path: Path, host: ModuleType
) -> None:
    slot = monitoring.PROFILER_ID
    code = host.total.__code__
    failure = LookupError("original")

    def interrupted():
        assert host.total(7) == 21
        assert monitoring.get_local_events(slot, code) == monitoring.events.CALL
        raise failure

    def disabled():
        assert host.total(5) == 10
        monitoring.set_local_events(slot, code, 0)

    with pytest.raises(LookupError) as error:
        profile_workload(tmp_path, interrupted, inline_generators=True)
    assert error.value is failure
    assert monitoring.get_tool(slot) is None and monitoring.get_local_events(slot, code) == 0
    with pytest.raises(ValueError, match="monitoring changed"):
        profile_workload(tmp_path, disabled, inline_generators=True)
    assert monitoring.get_tool(slot) is None and monitoring.get_local_events(slot, code) == 0
    assert profile_workload(tmp_path, host.replay).unmapped_calls == 12
