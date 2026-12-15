"""Measured substitutes and counted duplicates must cover the requests served."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import ModuleType
from typing import Literal

import pytest

from librsi.autonomous import ImpactPolicy
from librsi.tuning import Case, capture, prepare, scout


@pytest.mark.parametrize("where", ["qualification", "verification"])
def test_no_projected_gain_for_a_form_that_live_advice_would_decline(where):
    calls = []

    def current(order, qty=1):
        calls.append(100)
        return order * qty

    def indexed(order, qty=1, *, discount=0):
        calls.append(1)
        return order * qty - discount

    def rows(start, *, named=False):
        return [
            Case.call((), {"order": i, "qty": 100}, expected=100 * i)
            if named
            else Case.call((i, 100), expected=100 * i)
            for i in range(start, start + 4)
        ]

    def study(first, last):
        return prepare(
            current,
            rows(1),
            qualification=first,
            verification=last,
            impact=ImpactPolicy(uses=20, value_per_unit=1, compute_unit_cost=1),
            objective="minimize visits",
            measure=lambda result, case: {"visits": calls[-1]},
            alternatives={"indexed": indexed},
        )

    with pytest.raises(ValueError, match="development call form"):
        study(rows(10, named=where == "qualification"), rows(20, named=where == "verification"))
    assert calls == []
    fresh = rows(40)
    trial = study(rows(30), fresh)
    accepted = trial.run()
    assert accepted.config == {"method": "indexed"}
    assert accepted.impact and accepted.impact["accepted"]
    estimate = accepted.impact["panels"]["all"]["baseline"]["comparison"]["metrics"]["visits"]
    assert estimate["candidate"] == 1
    advice = trial.choices_for(fresh)
    calls.clear()
    for case, decision in zip(fresh, advice, strict=True):
        args, kwargs = case.arguments()
        fn = {"current": current, "indexed": indexed}[decision["method"]]
        assert fn(*args, **kwargs) == case.expected
    assert sum(calls) == len(fresh) * estimate["candidate"]
    assert trial.choice_for(order=44, qty=100) == {"method": "current"}


@pytest.mark.parametrize(
    ("first", "later"),
    [
        ([1, 2], (1, 2)),
        (1, True),
        (1, 1.0),
        (0.0, -0.0),
        ([{"a": 1, "b": 2}], [{"b": 2, "a": 1}]),
    ],
)
def test_related_inputs_with_distinct_replays_cannot_increase_frequency(first, later):
    seen = []

    def task(value, *, mode: Literal["current", "shortcut"] = "current"):
        seen.append(value)
        return 10

    window = capture(task)
    assert window(first) == window(later) == 10
    assert seen[0] is first and seen[1] is later
    counts = window.summary()
    assert counts["state"] == "conflict"
    assert counts["retained"] == counts["duplicates"] == counts["bytes"] == 0
    with pytest.raises(RuntimeError, match="conflict"):
        window.prepare(allow_partial=True)


def test_wrapper_cannot_hide_a_changed_default_for_a_substitute():
    def current(cents, fee=0):
        return cents + cents * fee // 100

    def other(cents, fee=1):
        return cents + cents * fee // 100

    window = capture(current, alternatives={"other": other})
    for i in range(11, 15):
        assert window(i) == i
    assert window(400, fee=0) == window(400) == 400
    assert other(400, fee=0) != other(400)
    assert window.summary()["state"] == "conflict"
    assert not window.summary()["duplicates"]
    with pytest.raises(RuntimeError, match="conflict"):
        window.prepare(allow_partial=True)


def test_matching_bindings_can_still_count_equivalent_spellings():
    def current(cents, fee=0):
        return cents + fee

    def other(cents, fee=0):
        return fee + cents

    window = capture(current, alternatives={"other": other})
    for i in range(8):
        assert window(i) == window(fee=0, cents=i) == window(i, 0) == i
    assert window.summary()["duplicates"] == 16
    plan = window.prepare().plan
    assert not plan["capture_omissions"]
    assert sum(panel["requests"] for panel in plan["request_mix"].values()) == 24
    assert sum(panel["distinct"] for panel in plan["request_mix"].values()) == 8


def test_scout_keeps_a_tie_breaker_from_qualifying_on_reordered_requests(tmp_path: Path) -> None:
    program = tmp_path / "ranking.py"
    source = """
from typing import Literal
observed=[]
def best(scores, *, mode: Literal["sorted","first"]="sorted"):
    observed.append(mode)
    if mode=="first":
        return max(scores,key=scores.get)
    lead=max(scores.values())
    return min(s for s in scores if scores[s]==lead)
def replay(start):
    return [best(scores) for n in range(start,start+8)
            for scores in ({"apple":n,"banana":n},{"banana":n,"apple":n})]
"""
    program.write_text(source)
    host = ModuleType("ranking")
    exec(compile(source, str(program), "exec", dont_inherit=True), vars(host))
    ranking = scout(tmp_path, lambda: host.replay(20), allow=[host.best], minimum_time_coverage=0)
    window = ranking.capture(capacity=24)
    received = []
    report = window.collect(lambda: received.extend(host.replay(50)))
    assert received == ["apple"] * 16
    assert host.observed == ["sorted"] * 32
    assert report["state"] == "conflict" and report["retained"] == report["duplicates"] == 0
    with pytest.raises(RuntimeError, match="conflict"):
        window.prepare(allow_partial=True)
    assert host.observed == ["sorted"] * 32


def test_conflicting_replay_discards_pending_rows_without_stopping_the_host():
    first, release = Event(), Event()

    def host(*, mode: Literal["all", "part"] = "all", **scores):
        if next(iter(scores)) == "red":
            first.set()
            assert release.wait(5)
        return min(scores)

    window = capture(host)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(window, red=20, blue=20)
        try:
            assert first.wait(5)
            assert window.summary()["pending"] == 1
            assert window(blue=20, red=20) == "blue"
            assert window.summary()["state"] == "conflict"
        finally:
            release.set()
        assert pending.result(timeout=5) == "blue"
    final = window.summary()
    assert final["accepted"] == final["pending"] == final["bytes"] == 0
    assert final["state"] == "conflict"
