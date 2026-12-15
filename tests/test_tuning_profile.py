"""The caller provides trusted executable fixtures. The profiler only scans and observes."""

from __future__ import annotations

import cProfile
import sys
import threading
import weakref
from pathlib import Path
from sys import monitoring
from textwrap import dedent
from types import FunctionType, ModuleType

import pytest

from librsi.discovery.understand import understand
from librsi.tuning.profiling import profile_workload


def _module(path: Path, source: str) -> ModuleType:
    trusted = dedent(source).lstrip()
    path.write_text(trusted, encoding="utf-8")
    module = ModuleType(path.stem)
    exec(compile(trusted, str(path), "exec"), vars(module))
    return module


def test_nested_self_time_recursion_and_static_leads(tmp_path: Path) -> None:
    mod = _module(
        tmp_path / "pricing.py",
        """
        def highest(values):
            return sorted(values)[-1]
        class Quote:
            def price(self, depth):
                if depth:
                    return self.price(depth - 1)
                return highest([20, 30, 10])
        def replay():
            quote = Quote()
            for _ in range(20):
                assert quote.price(2) == 30
        """,
    )
    app = understand(tmp_path)
    report = profile_workload(tmp_path, mod.replay, application=app)
    assert report.application_root == app.root
    rows = {row.component: row for row in report.functions}
    outer, price, highest = (rows["pricing:" + key] for key in ("replay", "Quote.price", "highest"))
    assert (outer.calls, price.calls, highest.calls) == (1, 60, 20)
    assert price.recursive_calls == 40 and price.exceptional_exits == 0
    assert highest.total_ns == highest.self_ns > 0
    assert price.total_ns == price.self_ns + highest.total_ns
    assert outer.total_ns == outer.self_ns + price.total_ns
    assert report.wall_ns >= outer.total_ns == report.matched_self_ns
    assert report.matched_calls == 81 and report.unmapped_calls == 0
    assert report.unmapped_self_ns == 0
    assert report.call_coverage == report.time_coverage == 1.0
    leads = {item.component: item for item in report.hotspots}
    assert set(leads) == {"pricing:highest", "pricing:Quote.price"}
    assert leads["pricing:highest"].leads[0]["kind"] == "sort-extremum"
    for key, lead in leads.items():
        assert lead.application_root == app.root
        assert lead.observed["calls"] == rows[key].calls
        assert lead.observed["elapsed_ns"] == rows[key].self_ns
        assert lead.observed["p95_floor_ns"] is None
        assert lead.share == rows[key].self_ns / report.matched_self_ns
        assert lead.focus == "time" and lead.dropped == 0
    assert report.hotspots[0].share >= report.hotspots[-1].share


def test_unmapped_coverage_no_import_or_values(tmp_path: Path) -> None:
    mod = _module(
        tmp_path / "reader.py",
        """
        def read(item):
            local_marker = "payload-line-14971"
            return item
        """,
    )
    (tmp_path / "unrelated.py").write_text('raise AssertionError("do not import me")')
    references = []

    class Private:
        def __repr__(self):
            raise AssertionError("must not inspect workload arguments or results")

    def customer_trace():
        value = Private()
        references.append(weakref.ref(value))
        return mod.read(value)

    report = profile_workload(tmp_path, customer_trace, minimum_calls=1)
    assert references[0]() is None
    assert report.matched_calls == report.unmapped_calls == 1
    assert report.call_coverage == 0.5
    assert report.time_coverage == report.matched_self_ns / (
        report.matched_self_ns + report.unmapped_self_ns
    )
    assert report.hotspots[0].share == 1.0
    assert report.functions[0].component == "reader:read"
    for private in (
        "payload-line-14971",
        "customer_trace",
        str(tmp_path),
        "Private",
        "local_marker",
    ):
        assert private not in repr(report)
    empty = profile_workload(tmp_path, [].clear)
    assert empty.functions == empty.hotspots == ()
    assert empty.call_coverage is empty.time_coverage is None


def test_changed_or_replaced_files_and_exclusions(tmp_path: Path) -> None:
    target = tmp_path / "task.py"
    mod = _module(target, "def run(): return 3")
    ignored = tmp_path / "generated.py"
    ignored.write_text("x = 1")
    app = understand(tmp_path, exclude=("generated.py",))
    ran = []

    def work() -> None:
        ran.append(mod.run())
        ignored.write_text("x = 2")

    with pytest.raises(ValueError, match="since inspection"):
        profile_workload(tmp_path, work, application=app)
    assert not ran
    report = profile_workload(tmp_path, work, application=app, exclude=("generated.py",))
    assert report.matched_calls == 1 and ran == [3]
    with pytest.raises(ValueError, match="during profiling"):
        profile_workload(tmp_path, lambda: target.write_text("def run(): return 4"))

    def replace() -> None:
        replacement = tmp_path / "updated"
        replacement.write_bytes(target.read_bytes())
        replacement.replace(target)

    with pytest.raises(ValueError, match="during profiling"):
        profile_workload(tmp_path, replace)
    assert monitoring.get_tool(monitoring.PROFILER_ID) is None


def test_duplicate_code_aliases_and_stale_locations(tmp_path: Path) -> None:
    target = tmp_path / "api.py"
    mod = _module(target, "def calculate(): return 5")
    code = mod.calculate.__code__
    duplicate = FunctionType(code.replace(), {})
    with pytest.raises(ValueError, match="ambiguous"):
        profile_workload(tmp_path, lambda: (mod.calculate(), duplicate()))
    alias = tmp_path / "alternate.py"
    alias.symlink_to(target)
    variants = (
        code.replace(co_filename=str(alias)),
        code.replace(co_filename="api.py"),
        code.replace(co_firstlineno=2),
        code.replace(co_qualname="Other.calculate"),
        code.replace(co_name="different"),
    )
    report = profile_workload(tmp_path, lambda: [FunctionType(c, {})() for c in variants])
    assert report.matched_calls == 0 and report.unmapped_calls >= len(variants)
    assert report.call_coverage == report.time_coverage == 0.0
    assert report.functions == report.hotspots == ()
    (tmp_path / "src").mkdir()
    (tmp_path / "src/api.py").write_bytes(target.read_bytes())
    ambiguous = profile_workload(tmp_path, mod.calculate, minimum_calls=1)
    assert not ambiguous.functions and ambiguous.unmapped_calls == 1


def test_only_calling_thread_and_exceptional_exits(tmp_path: Path) -> None:
    mod = _module(
        tmp_path / "compute.py",
        """
        def cost(n):
            if n < 0:
                raise LookupError("omitted")
            return n * 2
        def stream():
            yield cost(8)
            yield cost(9)
        def invoke():
            try:
                cost(-1)
            except LookupError:
                pass
            gen = stream()
            assert next(gen) == 16
            gen.close()
        """,
    )

    def replay() -> None:
        worker = threading.Thread(target=mod.invoke)
        worker.start()
        worker.join()
        mod.invoke()

    report = profile_workload(tmp_path, replay, minimum_calls=1)
    rows = {row.component: row for row in report.functions}
    assert set(rows) == {"compute:cost", "compute:invoke"}
    assert rows["compute:invoke"].calls == 1
    assert rows["compute:cost"].calls == 2
    assert rows["compute:cost"].exceptional_exits == 1
    leads = {item.component: item for item in report.hotspots}
    assert leads["compute:cost"].observed["failed"] == 1
    assert report.unmapped_calls >= 3
    assert report.matched_self_ns + report.unmapped_self_ns <= report.wall_ns


def test_callback_failures_release_slot_and_preserve_the_exception(tmp_path: Path) -> None:
    failure = KeyboardInterrupt("stop")
    slot = monitoring.PROFILER_ID

    def abort() -> None:
        assert monitoring.get_tool(slot)
        raise failure

    with pytest.raises(KeyboardInterrupt) as captured:
        profile_workload(tmp_path, abort)
    assert captured.value is failure
    assert monitoring.get_tool(slot) is None and monitoring.get_events(slot) == 0
    monitoring.use_tool_id(slot, "cleanup-check")
    try:
        for event in ("PY_START", "PY_RETURN", "PY_RESUME", "PY_THROW", "PY_YIELD", "PY_UNWIND"):
            assert (
                monitoring.register_callback(slot, getattr(monitoring.events, event), None) is None
            )
    finally:
        monitoring.free_tool_id(slot)
    assert profile_workload(tmp_path, lambda: None).unmapped_calls == 1


def test_leave_existing_cprofile_and_legacy_hooks_intact(tmp_path: Path) -> None:
    ran = []
    profiler = cProfile.Profile()
    slot = monitoring.PROFILER_ID
    profiler.enable()
    try:
        owner = monitoring.get_tool(slot)
        events = monitoring.get_events(slot)
        with pytest.raises(RuntimeError, match="existing profiler"):
            profile_workload(tmp_path, lambda: ran.append(1))
        assert monitoring.get_tool(slot) == owner
        assert monitoring.get_events(slot) == events
    finally:
        profiler.disable()
    assert profiler.getstats() and not ran

    def legacy(frame, event, arg) -> None:
        pass

    previous = sys.getprofile()
    sys.setprofile(legacy)
    try:
        with pytest.raises(RuntimeError, match="existing profiler"):
            profile_workload(tmp_path, lambda: ran.append(2))
        assert sys.getprofile() is legacy
    finally:
        sys.setprofile(previous)
    assert not ran


def test_reservation_and_invalid_callbacks_fail_without_execution(tmp_path: Path) -> None:
    ran = []
    slot = monitoring.PROFILER_ID
    monitoring.use_tool_id(slot, "other profiler")
    try:
        with pytest.raises(RuntimeError, match="existing profiler"):
            profile_workload(tmp_path, lambda: ran.append(1))
        assert monitoring.get_tool(slot) == "other profiler"
    finally:
        monitoring.free_tool_id(slot)

    async def pending() -> None:
        ran.append(2)

    with pytest.raises(TypeError, match="synchronous"):
        profile_workload(tmp_path, pending)
    with pytest.raises(TypeError, match="completion"):
        profile_workload(tmp_path, lambda: pending())
    with pytest.raises(ValueError, match="positive"):
        profile_workload(tmp_path, lambda: ran.append(3), minimum_calls=True)
    with pytest.raises(TypeError, match="sequence"):
        profile_workload(tmp_path, lambda: ran.append(4), exclude="*.py")
    with pytest.raises(ValueError, match="aliases"):
        profile_workload(tmp_path / ".." / tmp_path.name, lambda: ran.append(5))
    assert not ran
    assert monitoring.get_tool(slot) is None and monitoring.get_events(slot) == 0


def test_event_accounting_excludes_callback_overhead_and_recursive_overlap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drive the monitoring callbacks directly with a known clock and interleaved frames."""
    from librsi.tuning import profiling

    module = _module(tmp_path / "worker.py", "def run(): return 42")
    application = understand(tmp_path)
    window = profiling._Window(tmp_path, application)
    target = module.run.__code__
    external = test_event_accounting_excludes_callback_overhead_and_recursive_overlap.__code__
    # Each boundary consumes one extra clock tick inside the profiler.
    ticks = iter((0, 1, 5, 6, 16, 17, 19, 20, 33, 34, 42, 43))
    monkeypatch.setattr(profiling, "perf_counter_ns", ticks.__next__)
    window._enter(target, 0)
    window._enter(external, 0)
    window._leave(external, 2, None)
    window._enter(target, 0)
    window._unwind(target, 2, LookupError())
    window._leave(target, 2, None)
    report = window.report(application, 43, minimum_calls=1)
    (row,) = report.functions
    assert row.self_ns == 4 + 2 + 13 + 8
    assert report.unmapped_self_ns == 10
    assert row.total_ns == report.matched_self_ns + report.unmapped_self_ns == 37
    assert row.recursive_calls == row.exceptional_exits == 1
    assert report.time_coverage == 27 / 37
    assert report.call_coverage == 2 / 3
    assert report.hotspots[0].observed["elapsed_ns"] == 27


def test_concurrent_measurement_cannot_steal_the_active_slot(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    app = _module(tmp_path / "job.py", "def job(): return 5")
    ran = []
    with ThreadPoolExecutor(max_workers=1) as pool:

        def outer() -> None:
            owner = monitoring.get_tool(monitoring.PROFILER_ID)
            assert owner
            contender = pool.submit(profile_workload, tmp_path, lambda: ran.append(1))
            with pytest.raises(RuntimeError, match="existing profiler"):
                contender.result(timeout=5)
            assert monitoring.get_tool(monitoring.PROFILER_ID) == owner
            assert app.job() == 5

        report = profile_workload(tmp_path, outer)
    assert not ran and report.matched_calls == 1
    assert monitoring.get_tool(monitoring.PROFILER_ID) is None


def test_decorators_coroutines_and_resumptions_stay_unmapped(tmp_path: Path) -> None:
    app = _module(
        tmp_path / "routes.py",
        """
        class Service:
            @staticmethod
            def get():
                return 3
        async def fetch():
            return 4
        def values():
            yield 5
            yield 6
        def run():
            assert Service.get() == 3
            try:
                fetch().send(None)
            except StopIteration as end:
                assert end.value == 4
            assert list(values()) == [5, 6]
        """,
    )
    report = profile_workload(tmp_path, app.run, minimum_calls=1)
    assert [row.component for row in report.functions] == ["routes:run"]
    assert report.matched_calls == 1 and report.unmapped_calls == 5
    assert report.call_coverage == 1 / 6
    assert report.functions[0].total_ns == report.matched_self_ns + report.unmapped_self_ns


def _profile_trial(tmp_path: Path):
    from librsi.tuning import Case, Project, prepare

    module = _module(
        tmp_path / "engine.py",
        """
        from __future__ import annotations
        from typing import Literal
        calls = []
        def pages(items, *, batch: Literal[1, 8] = 1):
            calls.append(batch)
            return (items + batch - 1) // batch
        def replay():
            for items in (10, 15, 22, 30):
                assert pages(items) == items
        """,
    )
    project = Project.inspect(tmp_path)
    report = profile_workload(
        tmp_path, module.replay, application=project.application, minimum_calls=10
    )
    cases = [Case(size) for size in (41, 54, 67, 80, 93, 106)]
    trial = prepare(
        module.pages,
        cases,
        project=project,
        objective="minimize pages",
        measure=lambda value, case: {"pages": value},
    )
    return module, project, report, trial


def test_choose_measured_profile_under_budget_before_running(tmp_path: Path) -> None:
    from librsi.tuning import select

    host, project, report, trial = _profile_trial(tmp_path)
    app = project.application
    assert report.time_coverage == 1 and not report.hotspots
    calls = trial.plan["maximum_calls"]
    assert select(report, [trial], application=app, maximum_calls=calls - 1) is None
    assert select(report, [trial], application=app, minimum_calls=5) is None
    plan = select(report, [trial], application=app, maximum_calls=calls)
    assert host.calls == [1] * 4 and plan and not plan.alternatives
    assert plan.lead.component == "engine:pages" and plan.lead.focus == "time"
    row = next(f for f in report.functions if f.component == plan.lead.component)
    assert plan.lead.share == row.self_ns / report.matched_self_ns
    assert plan.lead.observed["elapsed_ns"] == row.self_ns
    assert plan.run().config == {"batch": 8}
    assert len(host.calls) == 4 + calls
    assert select(report, [trial], application=app) is None


def test_profile_selection_requires_the_same_source_inventory(tmp_path: Path) -> None:
    from librsi.tuning import Case, Project, prepare, select

    host, project, report, trial = _profile_trial(tmp_path)
    unbound = prepare(
        host.pages,
        [Case(n) for n in range(12, 20)],
        name="engine:pages",
        objective="minimize pages",
        measure=lambda v, case: {"pages": v},
    )
    with pytest.raises(ValueError, match="inspected project"):
        select(report, [unbound], application=project.application)
    with pytest.raises(ValueError, match="inspected application"):
        select(report, [trial])
    (tmp_path / "new.py").write_text("def other(): return True")
    changed = Project.inspect(tmp_path)
    with pytest.raises(ValueError, match="same inspected application"):
        select(report, [], application=changed.application)
    with pytest.raises(ValueError, match="same inspected application"):
        select(report, [trial], application=changed.application)
    plan = select(report, [trial], application=project.application)
    assert plan
    with pytest.raises(ValueError, match="changed"):
        plan.run()
    assert host.calls == [1] * 4


def test_coverage_uses_all_frames_and_rejects_malformed_profile_totals(tmp_path: Path) -> None:
    from dataclasses import replace

    from librsi.tuning import Activity, FunctionProfile, select

    host, project, report, trial = _profile_trial(tmp_path)
    app = project.application
    rows = (
        FunctionProfile("engine:pages", 20, 2, 1, 30, 39),
        FunctionProfile("engine:replay", 2, 0, 0, 10, 60),
    )
    adjusted = replace(report, functions=rows, unmapped_calls=2, unmapped_self_ns=60, wall_ns=120)
    assert adjusted.time_coverage == 0.4 and adjusted.call_coverage == 22 / 24
    assert select(adjusted, [trial], application=app) is None
    selected = select(adjusted, [trial], application=app, minimum_time_coverage=0.4)
    assert selected and selected.lead.share == 0.75
    stored = replace(adjusted, hotspots=(selected.lead,))
    assert select(stored, [trial], application=app) is None
    errors = select(adjusted, [trial], application=app, minimum_time_coverage=0.4, focus="errors")
    assert errors and errors.lead.focus == "errors" and errors.lead.share == 1
    assert errors.lead.evidence_root != selected.lead.evidence_root
    for updated in (replace(adjusted, unmapped_self_ns=59), replace(adjusted, wall_ns=119)):
        lead = select(updated, [trial], application=app, minimum_time_coverage=0.4)
        assert lead and lead.lead.evidence_root != selected.lead.evidence_root
    for broken in (
        replace(adjusted, wall_ns=99),
        replace(adjusted, unmapped_calls=-1),
        replace(adjusted, functions=rows[:1] * 2),
        replace(adjusted, functions=(replace(rows[0], component="absent"),)),
        replace(adjusted, functions=(replace(rows[0], recursive_calls=20),)),
        replace(adjusted, functions=(replace(rows[0], total_ns=110),)),
        replace(adjusted, functions=(replace(rows[0], exceptional_exits=21),)),
    ):
        with pytest.raises(ValueError):
            select(broken, [trial], application=app)
    for invalid in (1.1, -0.1, True, float("nan")):
        with pytest.raises(ValueError, match="time coverage"):
            select(adjusted, [trial], application=app, minimum_time_coverage=invalid)
    for unsupported in ("work", "tail"):
        with pytest.raises(ValueError, match="self time"):
            select(adjusted, [trial], application=app, focus=unsupported)
    with pytest.raises(ValueError, match="time coverage"):
        select(Activity(), [trial], application=app, minimum_time_coverage=0.2)
    assert host.calls == [1] * 4
