"""A batch can share parsing within one synchronous step only."""

from __future__ import annotations

import asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from librsi.discovery import onboarding
from librsi.resources import AllocationPolicy, Cancelled
from librsi.tuning import Capture, Project, Trial, scout
from librsi.tuning import project as project_module

_APP = """from typing import Literal
def high(values, *, method: Literal["sort", "scan"] = "sort"):
    return sorted(values)[-1] if method == "sort" else max(values)

def low(values, *, method: Literal["sort", "scan"] = "sort"):
    return sorted(values)[0] if method == "sort" else min(values)

def replay(start=1):
    for i in range(start, start + 6):
        high([i, i+1])
        low([i, i+1])
"""
_TESTS = """from orders import high, low
def test_orders():
    assert high([-2, -1]) == -1
    assert low([-2, -1]) == -2
"""
_NAMES = ("orders:high", "orders:low")


def _load(path: Path) -> ModuleType:
    source = path / "orders.py"
    source.write_text(_APP)
    (path / "test_orders.py").write_text(_TESTS)
    host = ModuleType("orders")
    host.__file__ = str(source)
    exec(compile(_APP, str(source), "exec", dont_inherit=True), vars(host))
    return host


def _reads(monkeypatch: pytest.MonkeyPatch) -> Counter[str]:
    counts: Counter[str] = Counter()
    original = onboarding._read

    def read(fd: int, name: str, path: str, checked: Any) -> bytes | None:
        counts[path] += 1
        return original(fd, name, path, checked)

    monkeypatch.setattr(onboarding, "_read", read)
    return counts


def test_one_static_analysis_and_one_module_compile_per_phase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = _load(tmp_path)
    project = Project.inspect(tmp_path)
    counts = _reads(monkeypatch)
    original = project_module._compile_module
    compiled = []

    def compile_one(data: bytes, path: Path) -> Any:
        compiled.append(path.name)
        return original(data, path)

    monkeypatch.setattr(project_module, "_compile_module", compile_one)
    for _ in range(2):
        counts.clear()
        compiled.clear()
        with project._binding_phase(_NAMES):
            first, (high,) = project.bind(host.high)
            second, (low,) = project.bind(host.low)
            assert (first, second) == _NAMES
            assert high.expected == -1 and low.expected == -2
            assert counts == {"orders.py": 1, "test_orders.py": 1}
        assert counts == {"orders.py": 2, "test_orders.py": 2}
        assert compiled == ["orders.py"]


def test_opening_multiple_windows_shares_reads_but_never_across_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = _load(tmp_path)
    ranking = scout(tmp_path, host.replay, modules=[host])
    counts = _reads(monkeypatch)
    batch = ranking.capture_many(_NAMES, capacity=6)
    assert counts == {"orders.py": 2, "test_orders.py": 2}
    counts.clear()

    def change() -> None:
        assert counts == {"orders.py": 1, "test_orders.py": 1}
        host.replay(30)
        (tmp_path / "test_orders.py").write_text(_TESTS + "\n")

    with pytest.raises(ValueError, match="project changed"):
        batch.collect(change)
    assert counts == {"orders.py": 2, "test_orders.py": 2}
    assert all(
        row["state"] == "cancelled" and row["bytes"] == 0 for row in batch.summary().values()
    )


@pytest.mark.parametrize("names", [_NAMES[:1], _NAMES])
def test_read_count_through_pricing_is_independent_of_the_number_of_operations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]
) -> None:
    host = _load(tmp_path)
    ranking = scout(tmp_path, host.replay, modules=[host])
    counts = _reads(monkeypatch)
    batch = ranking.capture_many(names, capacity=6)
    batch.collect(lambda: host.replay(30))
    assert counts == {"orders.py": 4, "test_orders.py": 4}
    plans = batch.prepare_many(repeats=1)
    assert all(plans[name]["state"] == "prepared" for name in names)
    assert counts == {"orders.py": 6, "test_orders.py": 6}
    quote = batch.prioritize(available_ns=10**10, policy=AllocationPolicy(periods=1000))
    assert set(quote.report["trials"]) == set(names)
    assert counts == {"orders.py": 7, "test_orders.py": 7}
    batch.cancel()


def test_exit_drift_discards_every_prepared_trial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = _load(tmp_path)
    ranking = scout(tmp_path, host.replay, modules=[host])
    batch = ranking.capture_many(_NAMES, capacity=6)
    batch.collect(lambda: host.replay(30))
    issued: list[Trial] = []
    prepare = Capture.prepare

    def interrupted(window: Capture[..., Any], **options: Any) -> Trial:
        trial = prepare(window, **options)
        issued.append(trial)
        if len(issued) == len(_NAMES):
            (tmp_path / "test_orders.py").write_text(_TESTS + "\n")
        return trial

    monkeypatch.setattr(Capture, "prepare", interrupted)
    with pytest.raises(ValueError, match="project changed"):
        batch.prepare_many(repeats=1)
    assert len(issued) == len(_NAMES) and not any(t.available for t in issued)
    with pytest.raises(Cancelled):
        batch.prioritize(available_ns=10**10)


@pytest.mark.parametrize("stop", ["normal", "exception", "changed"])
def test_a_copied_context_cannot_reuse_any_panel_after_exit(tmp_path: Path, stop: str) -> None:
    host = _load(tmp_path)
    project = Project.inspect(tmp_path)
    tests = tmp_path / "test_orders.py"
    changed = _TESTS.replace("== -1", "== -3")
    try:
        with project._binding_phase(_NAMES):
            project.bind(host.high)
            copied = copy_context()
            if stop == "exception":
                raise RuntimeError("cancelled")
            if stop == "changed":
                tests.write_text(changed)
    except RuntimeError as exc:
        assert stop == "exception" and str(exc) == "cancelled"
    except ValueError as exc:
        assert stop == "changed" and "project changed" in str(exc)
    else:
        assert stop == "normal"
    tests.write_text(changed)
    with pytest.raises(ValueError, match="project changed"):
        copied.run(project.bind, host.low)
    with pytest.raises(ValueError, match="project changed"), project._binding_phase(_NAMES):
        pytest.fail("a new phase accepted stale project data")


def test_binding_is_scoped_to_one_approved_component_and_one_project(
    tmp_path: Path,
) -> None:
    host = _load(tmp_path)
    project = Project.inspect(tmp_path)
    other = replace(project)
    assert project == other and project is not other
    tests = tmp_path / "test_orders.py"
    with project._binding_phase((_NAMES[0],)):
        tests.write_text(_TESTS.replace("== -1", "== -3"))
        with pytest.raises(ValueError, match="project changed"):
            other.bind(host.high)
        with pytest.raises(ValueError, match="project changed"):
            project.bind(host.low)
        with pytest.raises(ValueError, match="project changed"):
            project.check()
        tests.write_text(_TESTS)
        _, (first,) = project.bind(host.high)
        first.arguments()[0][0].append(0)
        _, (again,) = project.bind(host.high)
        assert again.arguments() == (([-2, -1],), {})


def test_thread_inheriting_the_context_cannot_use_the_parent_phase(tmp_path: Path) -> None:
    host = _load(tmp_path)
    project = Project.inspect(tmp_path)
    tests = tmp_path / "test_orders.py"
    with ThreadPoolExecutor(max_workers=1) as pool, project._binding_phase(_NAMES):
        tests.write_text(_TESTS + "\n")
        call = pool.submit(copy_context().run, project.bind, host.high)
        with pytest.raises(ValueError, match="project changed"):
            call.result()
        tests.write_text(_TESTS)
        assert project.bind(host.high)[0] == _NAMES[0]


def test_child_task_cannot_use_the_parent_phase(tmp_path: Path) -> None:
    host = _load(tmp_path)
    project = Project.inspect(tmp_path)
    tests = tmp_path / "test_orders.py"

    async def bind() -> None:
        with pytest.raises(ValueError, match="project changed"):
            project.bind(host.high)

    async def start() -> str:
        with project._binding_phase(_NAMES):
            tests.write_text(_TESTS + "\n")
            await asyncio.create_task(bind())
            tests.write_text(_TESTS)
            return project.bind(host.high)[0]

    assert asyncio.run(start()) == _NAMES[0]


def test_only_verified_maps_and_unambiguous_selected_examples_are_usable(
    tmp_path: Path,
) -> None:
    host = _load(tmp_path)
    (tmp_path / "test_orders.py").write_text(_TESTS + "    assert high([-2, -1]) == 7\n")
    project = Project.inspect(tmp_path)
    forged = replace(project, application=replace(project.application, components=()))
    with pytest.raises(ValueError, match="map changed"), forged._binding_phase(_NAMES):
        pytest.fail("a matching inventory alone cannot verify an altered map")
    with project._binding_phase(_NAMES):
        assert project.bind(host.low)[1][0].expected == -2
        with pytest.raises(ValueError, match="conflicting expected results"):
            project.bind(host.high)


@pytest.mark.parametrize("change", ["defaults", "binding"])
def test_phase_rechecks_the_loaded_module_and_previously_bound_callable(
    tmp_path: Path, change: str
) -> None:
    host = _load(tmp_path)
    project = scout(tmp_path, host.replay, modules=[host])._project
    error = "loaded function differs" if change == "defaults" else "module binding changed"
    with pytest.raises(ValueError, match=error), project._binding_phase(_NAMES):
        project.bind(host.high)
        project.bind(host.low)
        if change == "defaults":
            host.high.__kwdefaults__["method"] = "scan"
        else:
            vars(host)["high"] = host.low


def test_substitutes_share_the_phase_and_must_still_be_the_original_implementation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = """def high(values):
    return sorted(values)[-1]
def scan(values):
    return max(values)
def replay():
    for i in range(6):
        high([i, i+1])
"""
    file = tmp_path / "orders.py"
    file.write_text(source)
    host = ModuleType("orders")
    exec(compile(source, str(file), "exec", dont_inherit=True), vars(host))
    (tmp_path / "test_orders.py").write_text(
        "from orders import high, scan\ndef test_pricing():\n"
        "    assert high([-4, 1]) == 1\n    assert high([-5, 2]) == 2\n"
        "    assert scan([-4, 1]) == 1\n    assert scan([-5, 2]) == 2\n"
    )
    ranking = scout(tmp_path, host.replay, allow=[host.high, host.scan], match_tests=True)
    name = "orders:high"
    assert ranking.substitutes[name] == ("orders:scan",)
    calls = _reads(monkeypatch)
    with ranking._project._binding_phase((name,)):
        ranking.capture(component=name).cancel()
        assert calls == {"orders.py": 1, "test_orders.py": 1}
    assert calls == {"orders.py": 2, "test_orders.py": 2}
    with (
        pytest.raises(ValueError, match="implementation changed"),
        ranking._project._binding_phase((name,)),
    ):
        ranking.capture(component=name).cancel()
        # The bytecode is still present in the approved file, under a different name.
        host.scan.__code__ = host.high.__code__
