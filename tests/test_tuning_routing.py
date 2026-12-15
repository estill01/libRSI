"""Exercise a bounded request-size policy on fresh groups and customer-owned functions."""

from typing import Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Case, Route, capture, prepare
from librsi.tuning.routing import _supported


def _examples(base, lengths=(1, 3, 8, 14)):
    return [
        Case.call((key, [key] * n), group=f"group-{key}")
        for key in range(base, base + 4)
        for n in lengths
    ]


def _cost(value, case):
    return {"work": value}


def _compare(fn, **kwargs):
    return prepare(
        fn,
        _examples(0),
        **{
            "route": Route("items"),
            "objective": "minimize work",
            "measure": _cost,
            "qualification": _examples(10),
            **kwargs,
        },
    )


def test_cutoffs_only_from_development_and_charge_every_call_including_holds():
    seen = []

    def read(key, items, *, method: Literal["scan", "index"] = "scan"):
        seen.append((key, len(items), method))
        return 1000 if method == "scan" else (1250 if len(items) < 6 else 500)

    trial = _compare(
        read,
        qualification=_examples(10, (1, 4, 9, 14)),
        verification={"orders": _examples(20)},
        impact=ImpactPolicy(
            uses=100,
            value_per_unit=1,
            compute_unit_cost=1,
            controls={"early": {"route": {"minimum": 3, "setting": {"method": "index"}}}},
        ),
    )
    assert not seen and trial.available
    assert trial.plan["routing"]["cutoffs"] == (3, 8, 14)
    assert trial.plan["routing"]["maximum"] == 14
    with pytest.raises(RuntimeError, match="complete"):
        trial.choice_for(1, [0] * 10)
    verdict = trial.run()
    assert verdict.config == {"route": {"minimum": 8, "setting": {"method": "index"}}}
    assert verdict.impact and verdict.impact["accepted"]
    assert (
        verdict.impact["panels"]["orders"]["early"]["comparison"]["metrics"]["work"]["lower"]
        == 62.5
    )
    assert (
        verdict.result.resource_usage["compute_units"]
        == trial.plan["maximum_calls"]
        == len(seen)
        == 144
    )
    assert all(m == "scan" for k, n, m in seen if n == 1 or k in range(10, 14) and n == 4)
    assert (
        trial.choice_for(50, items=[0] * 8) == trial.choice_for(50, [0] * 14) == {"method": "index"}
    )
    for n in (0, 1, 7, 15, 100):
        assert trial.choice_for(50, [0] * n) == {"method": "scan"}
    assert trial.choice_for(50, "123456789") == {"method": "scan"}
    assert trial.choice_for(items=[0] * 10) == {"method": "scan"}
    assert trial.choice_for(50, [0] * 10, method="scan") == {"method": "scan"}

    class Custom(list):
        def __len__(self):
            pytest.fail("must not invoke an unknown __len__")

    assert trial.choice_for(50, Custom()) == {"method": "scan"}
    assert trial.run() is verdict and len(seen) == 144
    trial.cancel()
    with pytest.raises(Cancelled):
        trial.choice_for(50, [0] * 9)


def test_changed_traffic_vetoes_qualified_route_and_default_is_preserved():
    def read(key, items, *, fast: Literal[0, 1] = 0):
        return 200 + (50 if key >= 20 else -40) * fast

    trial = _compare(
        read,
        route=Route("items", (8,)),
        verification=_examples(20),
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0),
    )
    verdict = trial.run()
    assert verdict.result.improvements["qualification"]["accepted"]
    assert verdict.result.disposition == "impact-hold" and verdict.config is None
    assert verdict.impact and not verdict.impact["accepted"]
    assert trial.choice_for(21, [0] * 8) == {"fast": 0}


def test_unsupported_groups_cannot_suggest_different_cuts_from_held_out_inputs():
    def read(key, items, *, mode: Literal[1, 2] = 1):
        pytest.fail("examine support without application calls")

    short = [Case.call((n, [0] * 8), group="only") for n in range(30, 35)]
    with pytest.raises(ValueError, match="two independent groups"):
        _compare(read, route=Route("items", (8,)), qualification=_examples(40, (1,)) + short)
    with pytest.raises(ValueError, match="two independent groups"):
        _compare(read, qualification=_examples(20, (1, 8)))
    with pytest.raises(ValueError, match="observed development"):
        _compare(read, route=Route("items", (7,)))
    with pytest.raises(ValueError, match="observed development"):
        _compare(read, route=Route("items", (8,), maximum=20))
    with pytest.raises(ValueError, match="other than"):
        _compare(read, route=Route("mode", kind="integer"))
    with pytest.raises(ValueError, match="consistent type"):
        _compare(read, qualification=[*_examples(40), Case.call((50, "abc"))])
    denied = _compare(read, budget=Budget(compute_units=63))
    assert not denied.available
    with pytest.raises(BudgetExceeded):
        denied.run()


def test_integer_route_can_reuse_a_prepared_alternative_with_explicit_maximum():
    def base(name, *, count):
        return 50

    def other(name, *, count):
        assert 3 <= count <= 5
        return 20

    def requests(start):
        return [
            Case.call((f"log-{i}",), dict(count=n), group=str(i))
            for i in range(start, start + 4)
            for n in (-2, 3, 5, 6)
        ]

    trial = prepare(
        base,
        requests(1),
        qualification=requests(10),
        alternatives={"batch": other},
        route=Route("count", (3,), maximum=5, kind="integer"),
        objective="minimize work",
        measure=_cost,
    )
    assert trial.run().config
    assert trial.choice_for("new", count=4) == {"method": "batch"}
    assert all(
        trial.choice_for("new", count=v) == {"method": "current"} for v in (-1, True, 6, 4.0)
    )


def test_capture_route_enforces_reference_on_active_branch():
    calls = []

    def produce(group, items, *, mode: Literal["base", "fast"] = "base"):
        calls.append(mode)
        return sum(items) + int(mode == "fast" and group >= 6)

    def cost(value, case):
        return {"work": int(calls[-1] == "base")}

    window = capture(produce, capacity=16, group="group")
    for i in range(8):
        for n in (1, 8):
            window(i, [i] * n)
    trial = window.prepare(route=Route("items"), measure=cost, objective="minimize work")
    assert trial.plan["routing"]["cutoffs"] == (8,)
    rejected = trial.run()
    assert rejected.config is None and "fast" in calls
    assert trial.choice_for(500, [0] * 8) == {"mode": "base"}


def test_persistent_route_replay_binds_measurement_range_without_rebilling(tmp_path):
    count = 0

    def score(key, items, *, size: Literal[1, 2] = 1):
        nonlocal count
        count += 1
        return 260 - 50 * size

    def open_trial(cut):
        return _compare(
            score,
            route=Route("items", (cut,)),
            profile=RSI.open(tmp_path),
            run_id="routing",
            version="dispatch-data-v1",
            case_key=b"x" * 32,
        )

    first = open_trial(8)
    assert first.run().config is not None
    prior = count
    reopened = open_trial(8)
    assert reopened.run().result.to_dict() == first.run().result.to_dict()
    assert count == prior
    other = open_trial(3)
    assert other.plan["implementation_root"] != first.plan["implementation_root"]
    with pytest.raises((ValueError, RuntimeError)):
        other.run()
    assert count == prior


def test_support_formula_matches_group_enumeration_when_one_group_uses_both_routes():
    rows = [
        (1, "red"),
        (2, "red"),
        (4, "blue"),
        (6, "red"),
        (7, "green"),
        (8, "blue"),
        (8, "brown"),
    ]
    for maximum in (4, 6, 7, 8):
        lo, hi = _supported(rows, maximum)
        for start in range(10):
            on = {k for n, k in rows if start <= n <= maximum}
            off = {k for n, k in rows if not start <= n <= maximum}
            assert (lo <= start <= hi) == (len(on) >= 2 and len(off) >= 2)


@pytest.mark.parametrize("conditional", [True, False])
def test_live_call_must_fit_both_the_current_and_selected_signature(conditional):
    def usual(customer, items, *, currency="USD"):
        return 100

    def indexed(customer, items, /):
        return 20

    trial = _compare(
        usual,
        route=Route("items", (8,)) if conditional else None,
        alternatives={"index": indexed},
    )
    assert trial.run().config
    assert trial.choice_for(21, [1] * 8) == {"method": "index"}
    # Both forms are supported by usual. Neither works with indexed.
    assert trial.choice_for(21, items=[1] * 8) == {"method": "current"}
    assert trial.choice_for(21, [1] * 8, currency="USD") == {"method": "current"}


def test_omitted_default_matches_frame_observations_and_ordinary_cases(tmp_path):
    from types import ModuleType

    from librsi.tuning import Project

    code = """
from typing import Literal
seen = []
def fee(site, *, count=8, speed: Literal["base", "fast"]="base"):
    seen.append(speed)
    return site * count
def workload():
    for site in range(8):
        fee(site, count=1)
        fee(site)
"""
    path = tmp_path / "sales.py"
    path.write_text(code)
    app = ModuleType("sales")
    exec(compile(code, str(path), "exec", dont_inherit=True), vars(app))
    window = capture(app.fee, group="site", project=Project.inspect(tmp_path), capacity=24)
    assert window.collect(app.workload)["accepted"] == 16

    def measure(value, case):
        return {"work": 25 if app.seen[-1] == "fast" else 100}

    route = Route("count", kind="integer")
    trial = window.prepare(route=route, objective="minimize work", measure=measure)
    assert trial.run().config
    assert trial.choice_for(13) == trial.choice_for(13, count=8) == {"speed": "fast"}
    assert trial.choice_for(14, count=1) == {"speed": "base"}

    def cases(start):
        return [
            Case.call((i,), kw, group=str(i))
            for i in range(start, start + 4)
            for kw in ({}, {"count": 1})
        ]

    app.seen.clear()
    same = prepare(
        app.fee,
        cases(20),
        qualification=cases(30),
        route=route,
        objective="minimize work",
        measure=measure,
    )
    assert same.run().config
    assert app.seen.count("fast") == 8
    assert same.choice_for(75) == {"speed": "fast"}


@pytest.mark.parametrize("mismatch", ["positional", "default"])
def test_unseen_forms_cannot_swap_inputs_or_change_an_omitted_default(mismatch):
    seen = []

    def base(order, qty=8):
        seen.append(100)
        return qty * 2

    def swapped(qty, order):
        seen.append(20)
        return qty * 2

    def default(order, qty=1):
        seen.append(20)
        return qty * 2

    variant = swapped if mismatch == "positional" else default

    def cases(start):
        return [
            # Positional calls were observed only on the unchanged branch.
            Case.call((i, q), group=str(i), expected=q * 2)
            if q == 1
            else Case.call((), dict(order=i, qty=q), group=str(i), expected=q * 2)
            for i in range(start, start + 4)
            for q in (1, 8)
        ]

    trial = prepare(
        base,
        cases(0),
        qualification=cases(10),
        alternatives={"fast": variant},
        route=Route("qty", kind="integer"),
        measure=lambda result, case: {"work": seen[-1]},
        objective="minimize work",
    )
    assert trial.run().config
    assert trial.choice_for(order=30, qty=8) == {"method": "fast"}
    assert trial.choice_for(qty=8, order=30) == {"method": "fast"}
    assert trial.choice_for(30, 8) == {"method": "current"}
    assert trial.choice_for(30) == {"method": "current"}
    held = cases(20)
    held[1] = Case.call((20, 8), group="20", expected=16)
    with pytest.raises(ValueError, match="development call form"):
        prepare(
            base,
            cases(0),
            qualification=held,
            alternatives={"fast": variant},
            route=Route("qty", kind="integer"),
        )


def test_automatic_frames_cannot_distinguish_changed_defaults_before_collection(tmp_path):
    from types import ModuleType

    from librsi.tuning import Project

    code = """
def base(order, qty=8):
    return 2*qty
def index(order, qty=1):
    return 2*qty
"""
    path = tmp_path / "orders.py"
    path.write_text(code)
    app = ModuleType("orders")
    exec(compile(code, str(path), "exec", dont_inherit=True), vars(app))
    window = capture(app.base, alternatives={"index": app.index}, project=Project.inspect(tmp_path))
    with pytest.raises(ValueError, match="matching substitute signatures"):
        window.collect(lambda: pytest.fail("ambiguous caller must never run"))
