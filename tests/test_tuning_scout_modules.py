"""Opt-in discovery within loaded modules, with separate replay and trial authority."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path
from types import GenericAlias, ModuleType
from typing import Any, Literal

import pytest

from librsi.autonomous import Budget
from librsi.tuning import NoEligibleControls, Project, scout

_OPERATIONS = """from __future__ import annotations
from typing import Literal

calls = []
def dispatch(order, *, batch: Literal[1, 4] = 1):
    calls.append((order, batch))
    return order * 2

def pack(order, *, width=1, priority=False):
    return order

def cold(order, *, size: Literal[8, 16] = 8):
    raise AssertionError("never part of this workload")

def normalize(order):
    return order

def workflow(start=1):
    for order in range(start, start + 6):
        dispatch(order)
        pack(order)

def variable(*items, size: Literal[1, 2] = 1):
    return items

def stream(order, *, mode: Literal[1, 2] = 1):
    yield order

async def fetch(order, *, mode: Literal[1, 2] = 1):
    return order

@normalize
def wrapped(order, *, mode: Literal[1, 2] = 1):
    return order

class Driver:
    def process(self, order, *, size: Literal[1, 2] = 1):
        return order

def __dir__():
    raise AssertionError("unexpected directory query")

def __getattr__(name):
    raise AssertionError("unexpected dynamic lookup")

alias = dispatch
"""

_ONE = """from __future__ import annotations
from typing import Literal
def total(n, *, size: Literal[1, 2] = 1):
    return n * 2
"""


def _loaded(file: Path, source: str, *, name: str | None = None) -> ModuleType:
    file.write_text(source, encoding="utf-8")
    host = ModuleType(name or file.stem)
    host.__file__ = str(file)
    exec(compile(source, str(file), "exec", dont_inherit=True), vars(host))
    return host


def test_mixed_module_to_bounded_trial_without_a_function_list(tmp_path: Path) -> None:
    host = _loaded(tmp_path / "orders.py", _OPERATIONS)
    (tmp_path / "other.py").write_text('raise AssertionError("unexpected import")')
    (tmp_path / "test_orders.py").write_text(
        "from orders import dispatch\ndef test_dispatch():\n    assert dispatch(-1) == -2\n"
    )
    project = Project.inspect(tmp_path)
    ranking = scout(project, host.workflow, modules=[host])
    assert ranking.application is project.application
    assert ranking.controls == {
        "orders:dispatch": {"batch": (1, 4)},
        "orders:cold": {"size": (8, 16)},
    }
    assert ranking.lead and ranking.lead.component == "orders:dispatch"
    assert ranking.skipped["orders:pack"] == "no-literal-controls"
    assert ranking.skipped["orders:cold"] == "insufficient-calls"
    assert ranking.skipped["orders:variable"] == "variable-signature"
    assert ranking.skipped["orders:stream"] == "generator-or-coroutine"
    assert ranking.skipped["orders:fetch"] == "asynchronous"
    assert ranking.skipped["orders:wrapped"] == "decorated"
    assert ranking.skipped["orders:Driver.process"] == "method"
    assert host.calls == [(n, 1) for n in range(1, 7)]
    with pytest.raises(ValueError, match="eligible"):
        ranking.capture(component="orders:cold")

    window = ranking.capture(group="order", capacity=6)
    assert window.collect(lambda: host.workflow(20))["accepted"] == 6
    assert host.calls[6:] == [(n, 1) for n in range(20, 26)]
    host.calls.clear()

    def requests(answer, case):
        order, batch = host.calls[-1]
        assert case.value == order and answer == 2 * order
        return {"requests": (order + batch - 1) // batch}

    trial = window.prepare(
        objective="minimize requests", measure=requests, budget=Budget(compute_units=16)
    )
    assert trial.plan["regression_cases"] == 1
    assert trial.plan["maximum_calls"] == 16 and not host.calls
    result = trial.run()
    assert result.config == {"batch": 4} and result.fallback == {"batch": 1}
    assert len(host.calls) == result.result.resource_usage["compute_units"] == 16
    assert set(n for n, _ in host.calls) == {-1, *range(20, 26)}
    assert host.dispatch(60) == 120 and host.calls[-1] == (60, 1)


def test_menu_and_profile_reuse_never_authorize_imports_or_aliases(tmp_path: Path) -> None:
    host = _loaded(tmp_path / "orders.py", _OPERATIONS)
    foreign = _loaded(tmp_path / "other.py", _ONE)
    vars(host)["imported"] = foreign.total
    del foreign.__file__  # The inspected name and exact code filename still resolve this host.
    workloads = []

    def replay():
        workloads.append(1)
        host.workflow()
        for n in range(6):
            host.imported(n)

    widths = [1, 3]
    ranking = scout(tmp_path, replay, modules=[host], spaces={host.pack: {"width": widths}})
    widths.append(20)
    assert ranking.controls["orders:pack"] == {"width": (1, 3)}
    assert {r.component for r in ranking.opportunities} == {"orders:pack", "orders:dispatch"}
    assert any(row.component == "other:total" for row in ranking.profile.functions)
    assert not any("imported" in k or "alias" in k for k in ranking.controls)
    with pytest.raises(ValueError, match="eligible"):
        ranking.capture_many([host.imported])
    both = scout(tmp_path, ranking.profile, modules=(host, foreign))
    assert {r.component for r in both.opportunities} == {"orders:dispatch", "other:total"}
    assert "orders:pack" not in both.controls
    assert workloads == [1]
    combined = both.capture_many([p.component for p in both.opportunities], capacity=6)
    summaries = combined.collect(replay)
    assert workloads == [1, 1] and all(row["accepted"] == 6 for row in summaries.values())
    combined.cancel()


def test_explicit_permissions_and_menus_fail_before_execution(tmp_path: Path) -> None:
    host = _loaded(tmp_path / "ops.py", _ONE)
    other = _loaded(tmp_path / "foreign.py", _ONE)
    replayed: list[int] = []

    def replay():
        replayed.append(1)

    invalid: tuple[dict[str, Any], ...] = (
        {},
        {"allow": [host.total], "modules": [host]},
        {"modules": ["ops"]},
        {"modules": []},
        {"modules": [host, host]},
        {"modules": [host], "spaces": {other.total: {"size": [1, 3]}}},
        {"modules": [host], "spaces": {host.total: {"size": [2, 3]}}},
        {"modules": [host], "spaces": {host.total: {"n": [1, 3]}}},
    )
    for options in invalid:
        with pytest.raises((ValueError, TypeError)):
            scout(tmp_path, replay, **options)
    narrowed = Project.inspect(tmp_path, exclude=["foreign.py"])
    with pytest.raises(ValueError, match="inspected"):
        scout(narrowed, replay, modules=[other])
    other.__file__ = host.__file__
    with pytest.raises(NoEligibleControls) as rejected:
        scout(tmp_path, replay, modules=[other])
    assert "ops:total" in rejected.value.skipped
    assert not replayed


def test_incompatible_tests_block_controls_and_no_substitutes_are_inferred(tmp_path: Path) -> None:
    host = _loaded(
        tmp_path / "ops.py",
        _ONE
        + """
def a(v): return v
def b(v): return v
""",
    )
    (tmp_path / "test_ops.py").write_text(
        "from ops import a, b, total\ndef test_examples():\n"
        "    assert total(9, size=1) == 18\n"
        "    assert a(1) == 1\n    assert a(2) == 2\n"
        "    assert b(1) == 1\n    assert b(2) == 2\n"
    )
    with pytest.raises(NoEligibleControls) as absent:
        scout(tmp_path, lambda: pytest.fail("ran workload"), modules=[host], match_tests=True)
    assert absent.value.skipped == {
        "ops:total": "incompatible-project-tests",
        "ops:a": "no-literal-controls",
        "ops:b": "no-literal-controls",
    }


def test_unsuitable_loaded_members_never_trigger_attribute_hooks(tmp_path: Path) -> None:
    class Lazy(ModuleType):
        def __getattribute__(self, key):
            pytest.fail("forced a lazy module to load")

    class Proxy:
        def __getattribute__(self, key):
            pytest.fail("inspected an opaque object")

    class Custom(dict):
        def __iter__(self):
            pytest.fail("read a custom dictionary")

        def get(self, name, default=None):
            pytest.fail("queried a custom dictionary")

    class Name(str):
        def __eq__(self, other):
            pytest.fail("compared a custom string")

        def __ne__(self, other):
            pytest.fail("compared a custom string")

    def fail():
        pytest.fail("ran workload")

    host = _loaded(tmp_path / "ops.py", _ONE)
    with pytest.raises(TypeError, match="plain"):
        scout(tmp_path, fail, modules=[Lazy("ops")])
    for field, replacement in (
        ("__kwdefaults__", Custom(size=1)),
        ("__annotations__", Custom(size="Literal[1, 2]")),
        ("__name__", Name("total")),
        ("__qualname__", Name("total")),
        ("__code__", host.total.__code__.replace(co_filename=Name(host.__file__))),
        ("__wrapped__", Proxy()),
    ):
        host = _loaded(tmp_path / "ops.py", _ONE)
        setattr(host.total, field, replacement)
        with pytest.raises(NoEligibleControls):
            scout(tmp_path, fail, modules=[host])
    vars(host)["total"] = Proxy()
    with pytest.raises(NoEligibleControls) as missing:
        scout(tmp_path, fail, modules=[host])
    assert missing.value.skipped == {"ops:total": "unavailable-binding"}
    if sys.version_info >= (3, 14):
        # Format.STRING can recurse into the arguments of a generic alias
        # in an explicitly replaced annotation dictionary.
        host = _loaded(tmp_path / "ops.py", _ONE.partition("\n")[2])
        host.total.__annotations__ = {"size": Literal[1, 2], "n": GenericAlias(list, Proxy())}
        with pytest.raises(NoEligibleControls):
            scout(tmp_path, fail, modules=[host])


def test_coroutine_marker_only_excludes_the_marked_function(tmp_path: Path) -> None:
    host = _loaded(tmp_path / "orders.py", _OPERATIONS)
    inspect.markcoroutinefunction(host.cold)
    ranking = scout(tmp_path, host.workflow, modules=[host])
    assert ranking.controls == {"orders:dispatch": {"batch": (1, 4)}}
    assert ranking.skipped["orders:cold"] == "unsupported-signature"


def test_changed_source_defaults_and_declarations_cannot_authorize_collection(
    tmp_path: Path,
) -> None:
    path = tmp_path / "ops.py"
    for stale, expected in (
        (_ONE.replace("n * 2", "n * 3"), "unverified-source-or-defaults"),
        (_ONE.replace(" = 1", " = 2"), "unverified-source-or-defaults"),
        (_ONE.replace("1, 2", "1, 3"), "unverified-controls"),
    ):
        host = _loaded(path, _ONE)
        path.write_text(stale)
        with pytest.raises(NoEligibleControls) as absent:
            scout(tmp_path, lambda: pytest.fail("ran workload"), modules=[host])
        assert absent.value.skipped == {"ops:total": expected}
    host = _loaded(path, _ONE)
    host.total.__annotations__["size"] = "Literal[1, 4]"
    with pytest.raises(NoEligibleControls) as absent:
        scout(tmp_path, lambda: pytest.fail("ran workload"), modules=[host])
    assert absent.value.skipped == {"ops:total": "unverified-controls"}


def test_rebinding_stops_the_next_authority_transition(tmp_path: Path) -> None:
    host = _loaded(tmp_path / "ops.py", _ONE)
    original = host.total

    def replay():
        for n in range(6):
            original(n)

    def replace_during_profile():
        replay()
        vars(host)["total"] = lambda n: n

    with pytest.raises(ValueError, match="binding changed"):
        scout(tmp_path, replace_during_profile, modules=[host], minimum_time_coverage=0)
    vars(host)["total"] = original
    ranking = scout(tmp_path, replay, modules=[host], minimum_time_coverage=0)
    vars(host)["total"] = None
    with pytest.raises(ValueError, match="binding changed"):
        ranking.capture()
    vars(host)["total"] = original
    sample = ranking.capture()
    sample.collect(replay)
    trial = sample.prepare()
    vars(host)["total"] = None
    with pytest.raises(ValueError, match="binding changed"):
        trial.run()
    assert trial.available


def test_rebinding_within_challenger_stops_further_calls_without_rescanning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.tuning import project

    host = _loaded(
        tmp_path / "orders.py",
        _OPERATIONS.replace(
            "    return order * 2", "    if batch == 4: hook()\n    return order * 2"
        ),
    )
    ranking = scout(tmp_path, host.workflow, modules=[host])
    window = ranking.capture()
    assert window.collect(lambda: host.workflow(30))["accepted"] == 6
    host.calls.clear()
    changes: list[int] = []

    def rebind():
        changes.append(len(host.calls))
        vars(host)["dispatch"] = None

    vars(host)["hook"] = rebind
    trial = window.prepare(
        objective="minimize calls",
        measure=lambda result, case: {"calls": 4 / host.calls[-1][1]},
        budget=Budget(compute_units=12),
    )
    assert trial.plan["maximum_calls"] == 12
    scans: list[int] = []
    inventory = project._inventory

    def count(*args, **kwargs):
        scans.append(len(host.calls))
        return inventory(*args, **kwargs)

    monkeypatch.setattr(project, "_inventory", count)
    with pytest.raises(ValueError, match="binding changed"):
        trial.run()
    assert changes == [len(host.calls)]
    assert host.calls[-1][1] == 4 and len(host.calls) < 12
    assert scans == [0]


def test_control_limit_counts_candidates_but_ignores_untuned_helpers(tmp_path: Path) -> None:
    source = _ONE + "".join(f"def helper{i}(n, *, enabled=False): return n\n" for i in range(70))
    host = _loaded(tmp_path / "ops.py", source)
    ranking = scout(
        tmp_path, lambda: [host.total(i) for i in range(6)], modules=[host], minimum_time_coverage=0
    )
    assert len(ranking.controls) == 1 and len(ranking.skipped) == 70
    source = "from typing import Literal\n" + "".join(
        f"def fee{i}(n, *, size: Literal[1, 2]=1): return n\n" for i in range(65)
    )
    host = _loaded(tmp_path / "ops.py", source)
    with pytest.raises(ValueError, match="64"):
        scout(tmp_path, lambda: pytest.fail("ran workload"), modules=[host])


def test_annotation_expressions_are_never_evaluated_during_discovery(tmp_path: Path) -> None:
    prefix = "from __future__ import annotations\n" if sys.version_info < (3, 14) else ""
    host = _loaded(
        tmp_path / "ops.py",
        prefix
        + """from typing import Literal
def forbidden():
    raise AssertionError("forced an annotation")
def total(n: forbidden(), *, size: Literal[1, 2] = 1): return n
def workflow():
    for i in range(6): total(i)
""",
    )
    ranking = scout(tmp_path, host.workflow, modules=[host])
    assert ranking.controls == {"ops:total": {"size": (1, 2)}}
    if sys.version_info >= (3, 14):

        def replacement(format: int) -> Any:
            pytest.fail("called a custom annotation provider")

        host.total.__annotate__ = replacement
        with pytest.raises(NoEligibleControls):
            scout(tmp_path, lambda: pytest.fail("ran workload"), modules=[host])
