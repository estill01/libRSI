"""Explicitly approved controls for existing Python functions without code changes."""

from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from librsi.tuning import Case, NoEligibleControls, scout

SOURCE = """
from __future__ import annotations
from typing import Literal

calls = []

def pack(order, *, batch=1, compact=False):
    calls.append((order, batch, compact))
    return order * 2

def ship(order, *, batch=1, mode: Literal["normal", "priority"]="normal"):
    calls.append((order, batch, mode))
    return order + 1

def special(order, *, required):
    return order

def variable(*orders, batch=1):
    return orders

def workflow(start=0):
    for order in range(start, start + 6):
        pack(order)
        ship(order)
"""


def _load(root: Path) -> ModuleType:
    file = root / "orders.py"
    file.write_text(SOURCE, encoding="utf-8")
    host = ModuleType("orders")
    exec(compile(SOURCE, str(file), "exec", dont_inherit=True), vars(host))
    return host


def test_frozen_explicit_switches_survive_profiling_collection_and_qualification(
    tmp_path: Path,
) -> None:
    host = _load(tmp_path)
    with pytest.raises(NoEligibleControls) as absent:
        scout(tmp_path, host.workflow, allow=[host.pack])
    assert absent.value.skipped == {"orders:pack": "no-literal-controls"}
    assert not host.calls

    sizes = [1, 4]
    switches = [False, True]
    menu: dict[Any, dict[str, list[Any]]] = {host.pack: {"batch": sizes, "compact": switches}}

    def profile() -> None:
        host.workflow()
        sizes.append(16)

    ranked = scout(tmp_path, profile, allow=[host.pack], spaces=menu, minimum_time_coverage=0)
    switches.clear()
    menu.clear()
    assert ranked.lead and ranked.lead.component == "orders:pack"
    assert ranked.controls["orders:pack"] == {"batch": (1, 4), "compact": (False, True)}
    assert len(host.calls) == 12

    def fresh() -> None:
        host.workflow(20)
        host.pack(100, batch=16)

    window = ranked.capture()
    summary = window.collect(fresh)
    assert summary["accepted"] == 6 and summary["overrides"] == 1
    host.calls.clear()

    def measure(value: int, case: Case) -> dict[str, float]:
        order, batch, compact = host.calls[-1]
        assert case.value == order and value == 2 * order
        return {"work": 100 / batch - int(compact)}

    trial = window.prepare(objective="minimize work", measure=measure)
    assert not host.calls and trial.plan["maximum_calls"] == 20
    report = trial.run()
    assert report.fallback == {"batch": 1, "compact": False}
    assert report.config == trial.choice_for(40) == {"batch": 4, "compact": True}
    assert len(host.calls) == report.result.resource_usage["compute_units"] == 20
    assert {order for order, _, _ in host.calls} == set(range(20, 26))
    assert {(b, c) for _, b, c in host.calls} == {(b, c) for b in (1, 4) for c in (False, True)}
    assert host.pack(40, **trial.choice_for(40)) == 80


def test_menu_replaces_only_its_function_controls_and_respects_project_tests(
    tmp_path: Path,
) -> None:
    host = _load(tmp_path)
    fixtures = tmp_path / "test_orders.py"
    fixtures.write_text(
        "from orders import ship\ndef test_ship():\n    assert ship(70, batch=1) == 71\n",
        encoding="utf-8",
    )
    menus = {host.ship: {"batch": (1, 3)}}
    with pytest.raises(NoEligibleControls) as rejected:
        scout(tmp_path, host.workflow, allow=[host.ship], spaces=menus, match_tests=True)
    assert rejected.value.skipped == {"orders:ship": "incompatible-project-tests"}
    assert not host.calls
    with fixtures.open("a", encoding="utf-8") as file:
        file.write("    assert ship(70, batch=3) == 71\n")
    mixed = scout(
        tmp_path, host.workflow, allow=[host.pack, host.ship], spaces={host.pack: {"batch": [1, 2]}}
    )
    assert mixed.controls["orders:ship"] == {"mode": ("normal", "priority")}
    ranked = scout(tmp_path, mixed.profile, allow=[host.ship], spaces=menus, match_tests=True)
    assert len(host.calls) == 12
    assert ranked.controls == {"orders:ship": {"batch": (1, 3)}}
    assert not ranked.substitutes
    window = ranked.capture()
    for order in range(10, 16):
        assert window(order) == order + 1
    assert window(19, batch=1) == 20 and window.summary()["overrides"] == 1
    host.calls.clear()
    trial = window.prepare(
        objective="maximize throughput",
        measure=lambda value, case: {"throughput": host.calls[-1][1]},
    )
    assert trial.plan["regression_cases"] == 1
    assert trial.run().config == {"batch": 3}
    assert len(host.calls) == trial.plan["maximum_calls"] == 16
    assert {mode for _, _, mode in host.calls} == {"normal"}
    assert host.calls.count((70, 3, "normal")) == 2


def test_invalid_function_controls_defaults_and_choices_never_start_workload(
    tmp_path: Path,
) -> None:
    host = _load(tmp_path)
    invalid: list[Any] = [
        [],
        {host.ship: {"batch": [1, 4]}},
        {host.pack: {}},
        {host.pack: {"unknown": [1, 4]}},
        {host.pack: {"order": [1, 4]}},
        {host.special: {"required": [1, 4]}},
        {host.variable: {"batch": [1, 4]}},
        {host.pack: {"compact": [0, 1]}},
        {host.pack: {"batch": [1.0, 4]}},
        {host.pack: {"batch": [2, 4]}},
        {host.pack: {"batch": [1, 1]}},
        {host.pack: {"batch": [1]}},
        {host.pack: {"batch": [1, float("inf")]}},
        {host.pack: {"batch": [1, [4]]}},
        {host.pack: {"batch": "14"}},
        {host.pack: {"batch": list(range(257))}},
    ]
    for spaces in invalid:
        with pytest.raises(ValueError):
            scout(
                tmp_path,
                host.workflow,
                allow=[host.pack, host.special, host.variable],
                spaces=spaces,
            )
    assert not host.calls


def test_explicit_menu_does_not_waive_source_and_default_checks(tmp_path: Path) -> None:
    host = _load(tmp_path)
    menus = {host.ship: {"batch": [1, 4]}}

    def change_default() -> None:
        host.workflow()
        host.ship.__kwdefaults__["batch"] = 4

    with pytest.raises(ValueError, match="loaded function differs"):
        scout(tmp_path, change_default, allow=[host.ship], spaces=menus)
    host.ship.__kwdefaults__["batch"] = 1
    result = scout(tmp_path, host.workflow, allow=[host.ship], spaces=menus)
    host.ship.__kwdefaults__["batch"] = 4
    with pytest.raises(ValueError, match="loaded function differs"):
        result.capture()
    host.ship.__kwdefaults__["batch"] = 1
    old = host.ship.__annotations__["mode"]
    host.ship.__annotations__["mode"] = "Literal['normal', 'drifted']"
    with pytest.raises(ValueError, match="controls changed"):
        result.capture()
    host.ship.__annotations__["mode"] = old
    window = result.capture()
    (tmp_path / "orders.py").write_text(SOURCE + "\n# changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        window.collect(host.workflow)
    assert len(host.calls) == 24
